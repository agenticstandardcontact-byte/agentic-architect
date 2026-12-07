#!/usr/bin/env python3
"""Self-test for link_check.py, offline.

Proves two things that matter more than a green run:

  1. the guard goes red on a dead internal link, and names it in the log;
  2. the allowlist tolerates a status without silencing a host, and every
     entry carries a reason.

CI runs this before the real link check, for the same reason
test_check_cta_arrows.py exists: a rule that has gone blind must not pass by
being quiet.

Fixtures are served from 127.0.0.1 on an ephemeral port, so no request leaves
the machine.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
