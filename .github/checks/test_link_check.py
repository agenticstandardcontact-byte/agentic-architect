#!/usr/bin/env python3
"""Self-test for link_check.py, offline.

Proves four things that matter more than a green run:

  1. the guard goes red on a dead internal link, and names it in the log;
  2. the allowlist tolerates a status without silencing a host, and every
     entry carries a reason;
  3. the retry is bounded and narrow - a 5xx or a 429 gets three attempts,
     a definitive answer gets one - and every attempt is printed, because an
     unlogged retry is a silent one;
  4. only one request per host is in flight at a time, with bounded jitter on
     the waits - the test fails if either is removed, so neither can rot into
     untested machinery.

CI runs this before the real link check, for the same reason
test_check_cta_arrows.py exists: a rule that has gone blind must not pass by
being quiet.

Fixtures are served from 127.0.0.1 on an ephemeral port, so no request leaves
the machine.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "link_check.py")

sys.path.insert(0, HERE)
import link_check  # noqa: E402


class Recorder(SimpleHTTPRequestHandler):
    """Serves the fixture tree and remembers the User-Agent it was sent."""

    user_agents = []
    root = "."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=Recorder.root, **kwargs)

    def log_message(self, *args):  # keep the test output clean
        pass

    def do_GET(self):
        Recorder.user_agents.append(self.headers.get("User-Agent", ""))
        super().do_GET()


def make_tree(root, broken):
    with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as handle:
        handle.write(
            '<html><head><link rel="stylesheet" href="styles.css">'
            '<link rel="preconnect" href="https://fonts.example.invalid">'
            '<link rel="dns-prefetch" href="https://cdn.example.invalid">'
            "</head>"
            "<body>"
            '<a href="ok.html">ok</a>'
            '<a href="#top">fragment</a>'
            '<a href="mailto:hello@example.com">mail</a>'
            '<a href="javascript:void(0)">skipped scheme test</a>'
            "</body></html>"
        )
    with open(os.path.join(root, "ok.html"), "w", encoding="utf-8") as handle:
        handle.write("<html><body>ok</body></html>")
    with open(os.path.join(root, "styles.css"), "w", encoding="utf-8") as handle:
        handle.write("body{}")
    deeper = os.path.join(root, "deep")
    os.makedirs(deeper)
    with open(os.path.join(deeper, "page.html"), "w", encoding="utf-8") as handle:
        handle.write(
            '<html><body><a href="../ok.html">up</a>'
            '<img src="../ok.html"></body></html>'
        )
    # Proves sitemap.xml is crawled: this page is in no other page's markup.
    with open(os.path.join(root, "from-sitemap.html"), "w", encoding="utf-8") as handle:
        broken_link = (
            '<a href="missing-page.html">dead</a>' if broken
            else '<a href="ok.html">fine</a>'
        )
        handle.write("<html><body>%s</body></html>" % broken_link)
    with open(os.path.join(root, "sitemap.xml"), "w", encoding="utf-8") as handle:
        handle.write(
            '<?xml version="1.0" encoding="UTF-8"?><urlset>'
            "<url><loc>PLACEHOLDER/from-sitemap.html</loc></url></urlset>"
        )


class LinkCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="link-check-")
        cls.good = os.path.join(cls.tmp, "good")
        cls.bad = os.path.join(cls.tmp, "bad")
        for root, broken in ((cls.good, False), (cls.bad, True)):
            os.makedirs(root)
            make_tree(root, broken)

        Recorder.root = cls.good
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Recorder)
        cls.port = cls.server.server_address[1]
        cls.base = "http://127.0.0.1:%d" % cls.port
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_check(self, tree, base=None):
        base = base or self.base
        Recorder.root = tree
        sitemap = os.path.join(tree, "sitemap.xml")
        with open(sitemap, encoding="utf-8") as handle:
            xml = handle.read()
        with open(sitemap, "w", encoding="utf-8") as handle:
            handle.write(xml.replace("PLACEHOLDER", base))
        return subprocess.run(
            [
                sys.executable, SCRIPT,
                "--origin", base,
                "--site", base,
                "--own-host", "127.0.0.1",
                "--sitemap", sitemap,
                "--seed", "/index.html",
                "--seed", "/deep/page.html",
                "--retries", "1",
                "--grace", "0",
                "--workers", "2",
            ],
            capture_output=True, text=True, encoding="utf-8", timeout=120,
        )

    def test_connection_hints_are_not_fetched(self):
        # A preconnect is never GET, so a hint at a host that does not exist
        # must not turn the job red - and must not be checked at all.
        result = self.run_check(self.good)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("fonts.example.invalid", result.stdout)
        self.assertNotIn("cdn.example.invalid", result.stdout)

    def test_green_tree_passes(self):
        result = self.run_check(self.good)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 failed", result.stdout)
        self.assertIn("from-sitemap.html", result.stdout)  # sitemap was crawled

    def test_dead_internal_link_fails_and_is_named(self):
        base = "http://127.0.0.1:%d" % self.port
        result = self.run_check(self.bad, base=base)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAILURES (1)", result.stdout)
        self.assertIn(base + "/missing-page.html", result.stdout)
        self.assertIn("our domain must answer 2xx", result.stdout)
        self.assertIn("from-sitemap.html", result.stdout)  # which page links it

    def test_retry_section_lists_every_attempt_and_the_final_status(self):
        # An unlogged retry is a silent one: the log is part of the contract.
        base = self.base

        class StubFetcher(object):
            attempts = {"https://amzn.to/4eQRbEn": ([503, 503, 503], 503)}

            def __init__(self, *args, **kwargs):
                pass

            def get(self, url, body=False):
                return 200, url, b"<html><body>ok</body></html>"

        out = io.StringIO()
        with mock.patch.object(link_check, "Fetcher", StubFetcher):
            with contextlib.redirect_stdout(out):
                link_check.main([
                    "--origin", base,
                    "--site", base,
                    "--own-host", "127.0.0.1",
                    "--sitemap", os.path.join(self.good, "sitemap.xml"),
                    "--seed", "/index.html",
                    "--grace", "0",
                ])
        log = out.getvalue()
        self.assertIn("Retries", log)
        self.assertIn("503 -> 503 -> 503", log)
        self.assertIn("(final 503)", log)

    def test_browser_user_agent_is_sent(self):
        self.run_check(self.good)
        agents = [ua for ua in Recorder.user_agents if ua]
        self.assertTrue(agents, "no request reached the fixture server")
        for agent in agents:
            self.assertIn("Chrome/", agent)
            self.assertNotIn("Python-urllib", agent)


class VerdictTest(unittest.TestCase):
    def test_own_domain_any_non_2xx_fails(self):
        for status in (301, 403, 404, 410, 500, "ERR:URLError"):
            state, _note = link_check.verdict(
                "https://agentic-architect.dev/old-github-io.html", status)
            self.assertEqual(state, "FAIL", status)
        state, _note = link_check.verdict(
            "https://agentic-architect.dev/", 200)
        self.assertEqual(state, "OK")

    def test_external_404_and_410_fail(self):
        for status in (404, 410):
            state, _note = link_check.verdict("https://example.com/x", status)
            self.assertEqual(state, "FAIL", status)

    def test_external_failure_not_on_allowlist_fails(self):
        for status in (403, 429, 500, "ERR:URLError"):
            state, _note = link_check.verdict("https://example.com/x", status)
            self.assertEqual(state, "FAIL", status)

    def test_allowlist_tolerates_its_status_with_a_reason(self):
        for url, status in (
            ("https://payhip.com/b/98aSq", 403),
            ("https://claude.ai/code", 403),
            ("https://www.aboutads.info/choices/", 429),
        ):
            state, note = link_check.verdict(url, status)
            self.assertEqual(state, "ALLOWED", url)
            self.assertTrue(note.strip(), url)

    def test_allowlist_does_not_widen_to_an_unrecorded_status(self):
        # 403 is refused to a browser too: that is a break, not a bot wall.
        state, _note = link_check.verdict(
            "https://www.aboutads.info/choices/", 403
        )
        self.assertEqual(state, "FAIL")

    def test_allowlist_does_not_silence_a_dead_page(self):
        state, note = link_check.verdict("https://payhip.com/b/98aSq", 404)
        self.assertEqual(state, "FAIL")
        self.assertIn("tolerates", note)
        state, _note = link_check.verdict("https://payhip.com/b/98aSq", 410)
        self.assertEqual(state, "FAIL")

    def test_every_allowlist_entry_has_statuses_and_a_reason(self):
        self.assertTrue(link_check.ALLOWLIST)
        for host, (statuses, why) in link_check.ALLOWLIST.items():
            self.assertTrue(statuses, host)
            self.assertGreaterEqual(len(why.strip()), 20, host)
            self.assertFalse(any(s < 400 for s in statuses), host)


class RetryTest(unittest.TestCase):
    """Bounded, narrow, logged: transient failures only, and never a free pass."""

    def fetch(self, statuses):
        calls = []
        sleeps = []
        sequence = list(statuses)
        fetcher = link_check.Fetcher(
            "https://agentic-architect.dev",
            retries=link_check.RETRY_ATTEMPTS,
            grace=0,
        )

        def fake_get(url, body=False):
            calls.append(url)
            status = sequence.pop(0) if len(sequence) > 1 else sequence[0]
            return status, url, b""

        # Jitter pinned to zero here so the recorded waits stay exact; the
        # jitter itself is proved separately in JitterTest.
        with mock.patch.object(link_check.random, "uniform", return_value=0.0):
            with mock.patch.object(fetcher, "_get", side_effect=fake_get):
                with mock.patch.object(link_check.time, "sleep",
                                       side_effect=sleeps.append):
                    status, _final, _data = fetcher.get(
                        "https://amzn.to/4eQRbEn")
        return status, calls, sleeps, fetcher

    def test_5xx_is_retried_three_times_waiting_2s_then_4s(self):
        status, calls, sleeps, fetcher = self.fetch([503, 503, 200])
        self.assertEqual(status, 200)
        self.assertEqual(len(calls), 3)
        self.assertEqual(sleeps, [2.0, 4.0])
        tried, final = fetcher.attempts["https://amzn.to/4eQRbEn"]
        self.assertEqual(tried, [503, 503, 200])
        self.assertEqual(final, 200)

    def test_5xx_that_survives_every_attempt_still_fails_the_job(self):
        status, calls, sleeps, _fetcher = self.fetch([503])
        self.assertEqual(status, 503)
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(sleeps), 2)
        state, _note = link_check.verdict("https://example.com/x", status)
        self.assertEqual(state, "FAIL")

    def test_429_is_retried(self):
        status, calls, _sleeps, _fetcher = self.fetch([429, 200])
        self.assertEqual(status, 200)
        self.assertEqual(len(calls), 2)

    def test_no_answer_is_retried_because_nothing_was_answered(self):
        status, calls, sleeps, _fetcher = self.fetch(["ERR:URLError", 200])
        self.assertEqual(status, 200)
        self.assertEqual(len(calls), 2)
        self.assertEqual(sleeps, [2.0])

    def test_no_answer_that_survives_every_attempt_still_fails(self):
        status, calls, _sleeps, _fetcher = self.fetch(["ERR:URLError"])
        self.assertEqual(status, "ERR:URLError")
        self.assertEqual(len(calls), 3)

    def test_definitive_answers_are_never_retried(self):
        for status in (301, 302, 403, 404, 410):
            got, calls, sleeps, fetcher = self.fetch([status])
            self.assertEqual(got, status)
            self.assertEqual(len(calls), 1, status)
            self.assertEqual(sleeps, [], status)
            self.assertEqual(fetcher.attempts, {}, status)

class PerHostCapTest(unittest.TestCase):
    """One request in flight per host. Fails if the cap is removed."""

    def test_only_one_same_host_request_is_in_flight_at_a_time(self):
        state = {"now": 0, "peak": 0}
        guard = threading.Lock()

        class Slow(SimpleHTTPRequestHandler):
            def do_GET(self):
                with guard:
                    state["now"] += 1
                    state["peak"] = max(state["peak"], state["now"])
                time.sleep(0.15)
                with guard:
                    state["now"] -= 1
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = "http://127.0.0.1:%d/" % server.server_address[1]
            fetcher = link_check.Fetcher(base, retries=1, grace=0)
            urls = [base + "p%d.html" % index for index in range(8)]
            with ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(fetcher.get, urls))
        finally:
            server.shutdown()
            server.server_close()

        self.assertEqual([status for status, _final, _data in results], [200] * 8)
        self.assertEqual(
            state["peak"], 1,
            "per-host cap missing: %d same-host requests were in flight at once"
            % state["peak"])
        self.assertEqual(sorted(fetcher._host_locks), ["127.0.0.1"])


class JitterTest(unittest.TestCase):
    """Bounded jitter on the retry waits, and nothing on the 404 path."""

    def test_jitter_stays_inside_its_bound_and_actually_moves(self):
        fetcher = link_check.Fetcher("https://agentic-architect.dev",
                                     retries=3, grace=0)
        first = [fetcher._backoff(0) for _ in range(200)]
        second = [fetcher._backoff(1) for _ in range(200)]
        last = [fetcher._backoff(7) for _ in range(50)]
        for waits, base in ((first, 2.0), (second, 4.0), (last, 4.0)):
            self.assertGreaterEqual(min(waits), base)
            self.assertLessEqual(max(waits), base + link_check.JITTER + 1e-9)
            self.assertGreater(max(waits) - min(waits), 0.0,
                               "jitter is fixed, so the lockstep is back")

    def test_jitter_applies_to_the_wait_and_never_to_a_definitive_answer(self):
        fetcher = link_check.Fetcher("https://agentic-architect.dev",
                                     retries=3, grace=0)
        with mock.patch.object(link_check.random, "uniform",
                               return_value=link_check.JITTER):
            self.assertAlmostEqual(fetcher._backoff(0), 2.0 + link_check.JITTER)
            self.assertAlmostEqual(fetcher._backoff(1), 4.0 + link_check.JITTER)

        sleeps = []

        def fake_get(url, body=False):
            return 404, url, b""

        with mock.patch.object(fetcher, "_get", side_effect=fake_get):
            with mock.patch.object(link_check.time, "sleep",
                                   side_effect=sleeps.append):
                status, _final, _data = fetcher.get("https://example.com/gone")
        self.assertEqual(status, 404)
        self.assertEqual(sleeps, [], "the 404 path must not wait at all")


if __name__ == "__main__":
    unittest.main(verbosity=2)
