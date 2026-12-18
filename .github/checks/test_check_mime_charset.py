#!/usr/bin/env python3
"""Self-test for check_mime_charset.py - every case is a defect it must catch.

A guard that passes on today's clean tree proves nothing; these cases are the
shapes that have shipped or nearly shipped, each asserted both ways.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_mime_charset as guard

GOOD = {
    ".csv": "text/csv; charset=utf-8",
    ".xml": "application/xml",
    ".md": "text/markdown; charset=utf-8",
    ".mdc": "text/plain; charset=utf-8",
    ".zip": "application/zip",
}

CASES = [
    ("shipped config shape", dict(GOOD), 0),
    (".mdc back to bare text/plain (#112)", dict(GOOD, **{".mdc": "text/plain"}), 1),
    (".md loses its charset", dict(GOOD, **{".md": "text/markdown"}), 1),
    (".mdc entry removed", {k: v for k, v in GOOD.items() if k != ".mdc"}, 1),
    ("a text/csv entry without charset", dict(GOOD, **{".csv": "text/csv"}), 1),
    ("a blank Content-Type", dict(GOOD, **{".mdc": "   "}), 1),
    ("binary types are not text", dict(GOOD, **{".zip": "application/zip"}), 0),
]


def main():
    failed = 0
    for name, mime, want in CASES:
        got = 1 if guard.violations(mime) else 0
        ok = got == want
        print("%s %s (exit %d, wanted %d)" % ("PASS" if ok else "FAIL", name, got, want))
        failed += 0 if ok else 1
    print("%d of %d cases passed" % (len(CASES) - failed, len(CASES)))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
