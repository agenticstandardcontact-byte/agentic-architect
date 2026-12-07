#!/usr/bin/env python3
"""Fail if a CTA label renders a literal "?" where the arrow entity belongs.

verify_utf8.py cannot see this class: the defect is a bare "?" (U+003F)
authored where "&rarr;" belongs, which is valid UTF-8 and valid HTML. 22
such labels shipped across 7 pages and the encoding sweep stayed silent for
months, because it looks for damage, not for a plausible character in the
wrong place. See affiliate-engine #41.

The arrow is emitted as the ENTITY, never a raw U+2192: the entity is ASCII
on the wire and cannot be lost by a cp1252/ASCII encode on the way out.

Usage:
  python .github/checks/check_cta_arrows.py [ROOT]

Checks:
  1. no "?" immediately before </a>, </span>, </b> or </strong>, except the
     legitimate question marks listed in ALLOWED_QUESTIONS;
  2. the restored arrows are still there: per-file "&rarr;" counts are at
     least ARROW_MIN (minimums, so adding new CTAs never fails the check);
  3. no raw U+2192 in those files.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# A "?" ending a label, immediately followed by a closing tag. Restricted to
# inline and anchor closes so prose ending in a question mark before </p> or
# </h2> does not fire.
LABEL_QUESTION = re.compile(r"\? ?</(?:a|span|b|strong)>")

# Legitimate question marks that do end text adjacent to a close tag. Matched
# as a suffix of the words before the "?", so moving a line does not break the
# allowlist the way a line number would.
ALLOWED_QUESTIONS = (
    "if it is covered",   # contact.html - "Not sure if it is covered?"
    "next post",          # blog/index.html - "Don't want to wait for the next post?"
    "long-form",          # learn/index.html - "Looking for the long-form?"
)

# Minimum "&rarr;" count per file after the #41 restore (22 lost arrows
# restored; 36 entity occurrences in total, including pre-existing ones).
# Lowering a value here is a deliberate decision, never a fix: each number
# is the count measured after the #41 restore, so lowering one silences the
# check for exactly that file and lets a lost arrow ship again. If a card is
# deliberately rolled off the index and its CTA goes with it, lower this
# value in the same PR and say why.
ARROW_MIN = {
    "blog/index.html": 14,
    "blog/01-the-context-tax.html": 5,
    "learn/index.html": 8,
    "learn/cursor-context-tax.html": 2,
    "learn/cursor-hallucinating-dotnet-methods.html": 2,
    "learn/cursor-result-pattern-csharp.html": 2,
    "learn/cursor-scoped-singleton-bug.html": 3,
}


def _before(text: str, index: int, width: int = 60) -> str:
    return text[max(0, index - width):index]


def check_labels(root: Path) -> list[str]:
    errors: list[str] = []
    for path in sorted(root.rglob("*.html")):
        if ".git" in path.parts:
            continue
        rel = path.relative_to(root).as_posix()
        text = path.read_bytes().decode("utf-8", errors="replace")
        for match in LABEL_QUESTION.finditer(text):
            context = _before(text, match.start())
            if any(context.endswith(allowed) for allowed in ALLOWED_QUESTIONS):
                continue
            line = text.count("\n", 0, match.start()) + 1
            snippet = (context[-40:] + "?").replace("\n", " ").strip()
            errors.append(
                "%s:%d: bare '?' before a closing tag where '&rarr;' belongs: ...%s"
                % (rel, line, snippet)
            )
    return errors


def check_arrows(root: Path) -> list[str]:
    errors: list[str] = []
    for rel, minimum in sorted(ARROW_MIN.items()):
        path = root / rel
        if not path.is_file():
            errors.append("%s: file is missing" % rel)
            continue
        text = path.read_bytes().decode("utf-8", errors="replace")
        count = text.count("&rarr;")
        if count < minimum:
            errors.append(
                "%s: only %d '&rarr;' entities, expected at least %d "
                "(a restored arrow was lost or replaced)" % (rel, count, minimum)
            )
        raw = text.count("\u2192")
        if raw:
            errors.append(
                "%s: %d raw U+2192 arrow(s); use the &rarr; entity so the "
                "character cannot be lost in an encode" % (rel, raw)
            )
    return errors


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(".").resolve()
    if not root.is_dir():
        print("ROOT is not a directory: %s" % root, file=sys.stderr)
        return 2

    errors = check_labels(root) + check_arrows(root)
    if errors:
        print("CTA arrow guard FAILED (%d issue(s)):" % len(errors), file=sys.stderr)
        for line in errors:
            print("  " + line, file=sys.stderr)
        return 1

    total = sum(ARROW_MIN.values())
    print(
        "OK: no bare '?' in CTA labels; %d files hold at least %d '&rarr;' "
        "entities (%s)" % (len(ARROW_MIN), total, root)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
