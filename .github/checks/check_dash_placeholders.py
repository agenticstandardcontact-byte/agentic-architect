#!/usr/bin/env python3
"""Fail if a literal "?" (U+003F) is authored where an arrow belongs mid-word.

This is the second half of the arrow loss behind affiliate-engine #41/#22.
check_cta_arrows.py owns a "?" that ends or starts a CTA label. It cannot see
"Scoped?Singleton": the "?" is glued between two letters, with no tag on
either side, so no label rule matches it. That is this check.

Cause, measured: the write path is strict UTF-8 and re-encodes nothing - the
generators call Path.write_text(..., encoding="utf-8", newline="\n") with no
errors= argument (affiliate-engine posts/05_cursor_vs_rider.py:314 and :319).
An authored "?" therefore reaches the generated HTML as "?", and an authored
raw U+2192 survives to output as U+2192. A mid-word "?" in a shipped page is
authored source data, not encoding loss. No CP1252 encode or decode site
exists in either tree; the only cp1252 call is the read-side mojibake
detector in this repo at .github/checks/verify_utf8.py:87, which writes
nothing.
A "?" is valid ASCII and valid UTF-8, so verify_utf8.py is blind to it by
design: the sweep looks for damage, not for a plausible character in the
wrong place.

Fix is the entity, not a raw arrow: "&rarr;" is ASCII on the wire and
survives any encode. Inside a <script type="application/ld+json"> block the
entity is NOT decoded (script content is raw text), so JSON-LD uses the JSON
escape \\u2192 instead, which is also ASCII on the wire and is decoded by every
JSON-LD parser.

Usage:
  python .github/checks/check_dash_placeholders.py [ROOT]

A match is a "?" with a letter immediately before AND immediately after, so
these are NOT this defect and do not fire:
  "Order? cached"          - "?" followed by a space
  "<code>Task&lt;Order?&gt;</code>" - "?" followed by "&"
  "// ? registers ..."     - "?" preceded by a space
  any URL query string     - the token before the "?" contains . / : = & # %
                             or is part of a URL, e.g. "?utm_source=email"

Exit 1 on any hit, 0 when clean, 2 when ROOT is not a directory.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# "?" glued between two letters: the #22 shape.
MIDWORD_QUESTION = re.compile(r"(?<=[A-Za-z])\?(?=[A-Za-z])")

# Characters that make the token before the "?" a URL, path, or query string
# rather than a word. "Thank-you-free.html?utm_source" stops at "html".
_URL = re.compile(r"[A-Za-z0-9_./:%#&=~+@\-]*$")
_URL_MARKERS = set("./:=%&#~@")

SUFFIXES = (".html", ".md")


def _token_before(text: str, index: int) -> str:
    return _URL.search(text[:index]).group(0)


def check_file(path: Path, rel: str) -> list[str]:
    errors: list[str] = []
    text = path.read_bytes().decode("utf-8", errors="replace")
    for match in MIDWORD_QUESTION.finditer(text):
        token = _token_before(text, match.start())
        if any(ch in _URL_MARKERS for ch in token):
            continue  # a URL, path or query string, not a word
        line = text.count("\n", 0, match.start()) + 1
        snippet = text[max(0, match.start() - 40):match.start() + 40].replace("\n", " ").strip()
        errors.append(
            "%s:%d: bare '?' (U+003F) mid-word where '&rarr;' (U+2192) belongs: ...%s..."
            % (rel, line, snippet)
        )
    return errors


def check_tree(root: Path) -> list[str]:
    errors: list[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in SUFFIXES:
            continue
        if ".git" in path.parts:
            continue
        errors.extend(check_file(path, path.relative_to(root).as_posix()))
    return errors


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(".").resolve()
    if not root.is_dir():
        print("ROOT is not a directory: %s" % root, file=sys.stderr)
        return 2

    errors = check_tree(root)
    if errors:
        print("Dash placeholder guard FAILED (%d issue(s)):" % len(errors), file=sys.stderr)
        for line in errors:
            print("  " + line, file=sys.stderr)
        return 1

    scanned = sum(1 for p in root.rglob("*") if p.is_file() and p.suffix in SUFFIXES and ".git" not in p.parts)
    print("OK: no mid-word '?' placeholder in %d HTML/Markdown file(s) (%s)" % (scanned, root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
