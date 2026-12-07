#!/usr/bin/env python3
"""Link guard: every href/src on our own pages must answer.

Why this exists: a header icon pointed at an old github.io URL and returned 404
for months. Nothing tested links, so nothing noticed. The CEO found it on a
phone. This closes the class, not the one instance.

Rules
  * our own domain - any non-2xx is a failure
  * any other host - 404 and 410 are failures
  * anything else that fails (403, 429, 5xx, DNS, timeout) fails too, unless the
    host is in ALLOWLIST and answers with exactly one of the statuses recorded
    there.
  * a 5xx, a 429, or no answer at all is retried - 3 attempts, 2s then 4s, every
    attempt printed - because a busy origin is not a dead page. The waits carry bounded jitter,
and only one request per host is ever in flight, because a burst of
same-host requests retried in lockstep is what got throttled. A definitive
    answer (any 3xx or 4xx, including 404 and 403) is never retried. If the last
    attempt still fails, the job fails on it. Each entry carries a reason. An entry never silences a host: a 404
    from payhip.com still fails, because 404 is not what the entry tolerates.

Own-domain URLs are fetched from --origin, so one script covers both cases.
The workflow serves the checked-out tree on 127.0.0.1 for pull requests, so a
branch that adds a dead internal link goes red before merge; push-to-main and
the weekly run use the live site, which catches a page that deployed wrong.

A browser User-Agent is sent on purpose. A bot UA makes valid amzn.to affiliate
links answer 404, which would invent three defects that do not exist.
"""

from __future__ import annotations

import argparse
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

SITE = "https://agentic-architect.dev"

# Hosts that are "us". Anything not in this set is external.
OWN_HOSTS = {"agentic-architect.dev", "www.agentic-architect.dev"}

# Pages every run must crawl even if they are missing from sitemap.xml.
SEEDS = ["/", "/blog/", "/learn/", "/hardware/", "/stack.html"]

# host -> (statuses tolerated, why). Tolerates one class of refusal, never a
# dead page. Keep the reason specific enough that a reviewer can re-verify it.
ALLOWLIST = {
    "payhip.com": (
        {403},
        "Cloudflare bot protection answers 403 to non-browser clients; "
        "checkout liveness is verified by hand, see #60/#61",
    ),
    "claude.ai": (
        {403},
        "Cloudflare bot protection answers 403 to non-browser clients",
    ),
    "aboutads.info": (
        {429},
        "rate-limits automated clients with 429 on both the GitHub runner "
        "and a local IP; DAA opt-out page linked from the cookie banner",
    ),
}

# Real Chrome on Windows. Keep it current enough to look like a browser.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Retry policy. A 5xx or 429 is "ask again", not "dead": Amazon answers 503 to
# a busy runner on a link that is alive. Anything that answered 3xx or 4xx has
# answered definitively and is never retried - 404/410 are dead and 403/429-on-
# an-allowlisted-host are decisions, not noise. A request that produced no
# status at all (DNS, TLS, timeout) is retried too: nothing was answered, so
# nothing is being silenced. Every attempt is logged; a 5xx that survives all
# three still fails the job.
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
RETRY_ATTEMPTS = 3
RETRY_DELAYS = (2.0, 4.0)

# Up to this many extra seconds, spread across that span. Bounded on purpose:
# jitter exists to break lockstep between same-host retries, not to hide a slow
# origin behind a longer job. It applies to the retry wait only - a definitive
# answer never waits, so the 404 path has no jitter by construction.
JITTER = 0.5

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
}

# Attributes that make the browser fetch something. A dead one is a defect.
LINK_ATTRS = {
    "a": ("href",),
    "area": ("href",),
    "link": ("href",),
    "script": ("src",),
    "img": ("src",),
    "iframe": ("src",),
    "source": ("src",),
    "video": ("src", "poster"),
    "audio": ("src",),
    "embed": ("src",),
    "object": ("data",),
    "form": ("action",),
}

SKIP_PREFIXES = (
    "#",
    "mailto:",
    "tel:",
    "sms:",
    "javascript:",
    "data:",
    "blob:",
    "about:",
    "file:",
)


class LinkParser(HTMLParser):
    """Collects every URL the browser would fetch from one page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found = []

    def handle_starttag(self, tag, attrs):
        wanted = LINK_ATTRS.get(tag)
        if not wanted:
            return
        attrs = dict(attrs)
        if tag == "link":
            rel = (attrs.get("rel") or "").lower().split()
            # A connection hint is never fetched: the browser opens a socket to
            # the origin and stops. Checking it would report 404 on a tag that
            # is correct, which is how a guard gets muted.
            if {"preconnect", "dns-prefetch"} & set(rel):
                return
        for name in wanted:
            value = attrs.get(name)
            if value and value.strip():
                self.found.append(value.strip())


def is_own(host):
    return (host or "").lower().rstrip(".") in OWN_HOSTS


def allowlist_key(host):
    host = (host or "").lower().rstrip(".")
    for key in ALLOWLIST:
        if host == key or host.endswith("." + key):
            return key
    return None


def verdict(url, status):
    """Return (state, note) where state is OK, ALLOWED or FAIL.

    status is an int or a string such as "ERR:URLError".
    """
    host = urllib.parse.urlsplit(url).hostname
    ok = isinstance(status, int) and 200 <= status < 300

    if is_own(host):
        if ok:
            return "OK", ""
        return "FAIL", "our domain must answer 2xx"

    if ok:
        return "OK", ""

    key = allowlist_key(host)
    if key:
        tolerated, why = ALLOWLIST[key]
        if status in tolerated:
            return "ALLOWED", why
        return "FAIL", "%s tolerates %s only" % (key, sorted(tolerated))

    if status in (404, 410):
        return "FAIL", "dead link"
    if not isinstance(status, int):
        return "FAIL", "no answer"
    return "FAIL", "non-2xx"


class Fetcher:
    def __init__(self, origin, timeout=20, retries=3, grace=15):
        self.origin = origin.rstrip("/")
        self.timeout = timeout
        self.retries = max(1, retries)
        self.grace = grace
        host = urllib.parse.urlsplit(self.origin).hostname or ""
        self.local = host in ("127.0.0.1", "localhost", "0.0.0.0")
        self.attempts = {}          # url -> (statuses tried, final status)
        self._attempts_lock = threading.Lock()
        self._host_locks = {}       # host -> Lock, one request in flight per host
        self._host_locks_lock = threading.Lock()

    def to_fetch(self, url):
        """Own-domain URLs are fetched from the origin under test."""
        parts = urllib.parse.urlsplit(url)
        if is_own(parts.hostname):
            query = ("?" + parts.query) if parts.query else ""
            return self.origin + parts.path + query
        return url

    def _get(self, url, body):
        request = urllib.request.Request(url, headers=HEADERS, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                code = getattr(response, "status", None) or response.getcode()
                data = response.read() if body else b""
                return int(code), response.geturl(), data
        except urllib.error.HTTPError as exc:
            return int(exc.code), url, b""
        except Exception as exc:  # URLError, timeouts, TLS, DNS...
            return "ERR:%s" % type(exc).__name__, url, b""

    @staticmethod
    def _retryable(status):
        # No status at all means no answer, which is worth asking again.
        return not isinstance(status, int) or status in RETRY_STATUSES

    def _record(self, url, attempts, final):
        with self._attempts_lock:
            self.attempts[url] = (attempts, final)

    def _host_lock(self, host):
        """The lock that makes this host strictly one request at a time."""
        with self._host_locks_lock:
            lock = self._host_locks.get(host)
            if lock is None:
                lock = threading.Lock()
                self._host_locks[host] = lock
            return lock

    def _backoff(self, index):
        """Retry wait: the recorded delay plus bounded jitter.

        Without jitter every retry re-sends a host's requests at the same
        instant, which is the burst that gets a runner throttled.
        """
        base = RETRY_DELAYS[min(index, len(RETRY_DELAYS) - 1)]
        return base + random.uniform(0.0, JITTER)

    def get(self, url, body=False):
        """Serialise per host, then ask.

        One request in flight per hostname, not one per check: a 503 is often
        a burst of our own making, and the retries would otherwise re-send that
        burst in lockstep. Workers still run in parallel across different hosts.
        """
        host = urllib.parse.urlsplit(url).hostname or ""
        with self._host_lock(host):
            return self._get_serialised(url, body)

    def _get_serialised(self, url, body=False):
        target = self.to_fetch(url)
        status, final, data = self._get(target, body)
        attempts = [status]

        for index in range(self.retries - 1):
            if not self._retryable(status):
                break
            time.sleep(self._backoff(index))
            status, final, data = self._get(target, body)
            attempts.append(status)

        # A page that merged seconds ago can still 404 on the live origin
        # while the deploy runs. Recheck once before calling it dead - only on
        # the live site, never against the local server.
        if (
            not self.local
            and self.grace
            and status in (404, 410)
            and is_own(urllib.parse.urlsplit(url).hostname)
        ):
            time.sleep(self.grace)
            status, final, data = self._get(target, body)
            attempts.append(status)

        if len(attempts) > 1:
            self._record(url, attempts, status)

        return status, final, data


def read_sitemap(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as handle:
        xml = handle.read()
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml)


def clean(raw, page_url):
    """Resolve one raw attribute value, or None if it is not a fetchable URL."""
    value = raw.strip()
    if not value or value.lower().startswith(SKIP_PREFIXES):
        return None
    absolute = urllib.parse.urljoin(page_url, value)
    absolute = urllib.parse.urldefrag(absolute)[0]
    parts = urllib.parse.urlsplit(absolute)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    return absolute


def page_label(url):
    parts = urllib.parse.urlsplit(url)
    return parts.path or "/"


def summarise(pages, limit=4):
    if len(pages) <= limit:
        return ", ".join(pages)
    return "%s +%d more" % (", ".join(pages[:limit]), len(pages) - limit)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--origin", default=SITE,
                        help="where our own domain is fetched from")
    parser.add_argument("--site", default=SITE,
                        help="canonical base used to resolve relative links")
    parser.add_argument("--sitemap", default="sitemap.xml")
    parser.add_argument("--seed", action="append", default=None,
                        help="repeatable page path to crawl; defaults to the "
                             "production seeds in SEEDS")
    parser.add_argument("--own-host", action="append", default=None,
                        help="repeatable; defaults to the production hosts")
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--grace", type=int, default=15,
                        help="seconds to wait before failing a fresh 404 on our "
                             "own domain, guarding deploy lag (0 disables)")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args(argv)

    global OWN_HOSTS
    if args.own_host:
        OWN_HOSTS = {host.lower().rstrip(".") for host in args.own_host}

    site = args.site.rstrip("/")
    fetcher = Fetcher(args.origin, args.timeout, args.retries, args.grace)

    seeds = []
    for url in read_sitemap(args.sitemap) + [
        site + path for path in (args.seed or SEEDS)
    ]:
        if is_own(urllib.parse.urlsplit(url).hostname) and url not in seeds:
            seeds.append(url)

    started = time.time()
    links = {}          # url -> [page labels]
    page_rows = []      # (url, status, note) for the seed pages themselves

    for seed in seeds:
        status, _final, data = fetcher.get(seed, body=True)
        state, note = verdict(seed, status)
        if state != "OK":
            page_rows.append((seed, status, note))
            continue
        found = LinkParser()
        try:
            found.feed(data.decode("utf-8", "replace"))
        except Exception as exc:  # malformed HTML must not hide the pages
            page_rows.append((seed, "ERR:%s" % type(exc).__name__,
                              "could not parse"))
            continue
        for raw in found.found:
            url = clean(raw, seed)
            if url is None:
                continue
            links.setdefault(url, [])
            label = page_label(seed)
            if label not in links[url]:
                links[url].append(label)

    def check(url):
        status, _final, _data = fetcher.get(url)
        return url, status

    results = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for url, status in pool.map(check, list(links)):
            results.append((url, status))

    rows = []
    for url, status in results:
        state, note = verdict(url, status)
        rows.append((state, status, url, summarise(links[url]), note))
    for url, status, note in page_rows:
        rows.append(("FAIL", status, url, "(seed page)", note))

    order = {"FAIL": 0, "ALLOWED": 1, "OK": 2}
    rows.sort(key=lambda row: (order[row[0]], row[2]))

    print("")
    print("Link check: origin=%s site=%s" % (args.origin, site))
    print("pages=%d  unique links=%d  seed failures=%d"
          % (len(seeds), len(links), len(page_rows)))
    print("")
    print("%-7s %-72s %-28s %s" % ("STATUS", "URL", "LINKED FROM", "NOTE"))
    print("%-7s %-72s %-28s %s" % ("-" * 6, "-" * 70, "-" * 24, "-" * 20))
    for state, status, url, pages, note in rows:
        print("%-7s %-72s %-28s %s"
              % (status, url, pages[:28], note if state != "OK" else ""))

    if fetcher.attempts:
        print("")
        print("Retries (5xx, 429 and no-answer only; waits %s + up to %gs "
              "jitter; one request per host at a time)"
              % (", ".join("%gs" % d for d in RETRY_DELAYS), JITTER))
        for url in sorted(fetcher.attempts):
            tried, final = fetcher.attempts[url]
            print("  %-72s %s (final %s)"
                  % (url, " -> ".join(str(s) for s in tried), final))

    allowed = sum(1 for row in rows if row[0] == "ALLOWED")
    failed = sum(1 for row in rows if row[0] == "FAIL")
    ok = sum(1 for row in rows if row[0] == "OK")

    print("")
    print("%d ok, %d allowed, %d failed (%.1fs)"
          % (ok, allowed, failed, time.time() - started))

    if failed:
        print("")
        print("FAILURES (%d)" % failed)
        for state, status, url, pages, note in rows:
            if state == "FAIL":
                print("  [%s] %s <- %s" % (note, url, pages))
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
