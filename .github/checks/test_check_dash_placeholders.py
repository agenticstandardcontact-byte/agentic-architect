#!/usr/bin/env python3
"""Self-test for check_dash_placeholders.py: every case must fire or pass.

Run: python .github/checks/test_check_dash_placeholders.py
Proves the guard fails on the defect it exists to catch and stays quiet on
the four look-alikes that are legitimate, so a rule that has gone blind
cannot pass by being silent.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_dash_placeholders import check_tree  # noqa: E402

# (label, file body, expected error count)
CASES = [
    (
        "title with a lost arrow",
        '<title>The Scoped?Singleton DI Bug Your AI Just Suggested</title>',
        1,
    ),
    (
        "label text with a lost arrow",
        "<p>does not replace DI lifetime audits (Scoped?Singleton capture)</p>",
        1,
    ),
    (
        "JSON-LD headline with a literal ?",
        '{"headline": "Cursor Suggested a Scoped?Singleton DI Bug"}',
        1,
    ),
    (
        "nexus of two defects on one line",
        "<title>Read post ? Scoped?Singleton</title>",
        1,
    ),
    (
        "URL query string",
        '<a href="https://agentic-architect.dev/thank-you-free.html?utm_source=email&amp;utm_medium=welcome">x</a>',
        0,
    ),
    (
        "cache-buster query",
        '<meta property="og:image" content="https://agentic-architect.dev/og-image.jpg?v=3" />',
        0,
    ),
    (
        "genuine question mark then a space",
        "<p>Is the process alive? and should check nothing else.</p>",
        0,
    ),
    (
        "nullable C# type in code",
        "<code>public async Task&lt;Order?&gt; GetAsync(int id)</code>",
        0,
    ),
    (
        "comment question mark after a space",
        "<pre>// ? registers IMemoryCache as Singleton</pre>",
        0,
    ),
    (
        "restored arrow entity",
        "<h1>The Scoped&rarr;Singleton DI bug your AI just suggested</h1>",
        0,
    ),
    (
        "raw arrow is not this check's defect",
        "<h1>The Scoped\u2192Singleton DI bug your AI just suggested</h1>",
        0,
    ),
]


def main() -> int:
    failures = 0
    for label, body, expected in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "page.html").write_text(body, encoding="utf-8")
            errors = check_tree(root)
            if len(errors) != expected:
                failures += 1
                print("FAIL  %-45s expected %d, got %d: %s" % (label, expected, len(errors), errors))
            else:
                print("ok    %-45s %d error(s)" % (label, len(errors)))
    if failures:
        print("%d self-test case(s) failed" % failures, file=sys.stderr)
        return 1
    print("self-test OK: %d cases" % len(CASES))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
