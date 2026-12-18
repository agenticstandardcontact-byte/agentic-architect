#!/usr/bin/env python3
"""Fail if a CTA label renders a literal "?" where the arrow entity belongs.

verify_utf8.py cannot see this class: the defect is a bare "?" (U+003F)
authored where "&rarr;" belongs, which is valid UTF-8 and valid HTML. 22
such labels shipped across 7 pages and the encoding sweep stayed silent for
months, because it looks for damage, not for a plausible character in the
wrong place. See affiliate-engine #41.

The arrow is normally written as the ENTITY; a literal U+2192 counts too (#58): the entity is ASCII
on the wire and cannot be lost by a cp1252/ASCII encode on the way out.

Usage:
  python .github/checks/check_cta_arrows.py [ROOT]

Checks:
  1. no "?" immediately before </a>, </span>, </b> or </strong>, except the
     legitimate question marks listed in ALLOWED_QUESTIONS;
  1b. no "?" where a label STARTS, i.e. immediately after the opening tag of
     an inline label element and before the first word ("<a ...>? Read:" for
     "<a ...>&rarr; Read:"). #12 shipped with the trailing rule only, so
     re-authoring "? Read:" passed green; the label start is where the same
     loss actually happened four times in #41. Restricted to the inline
     elements that carry label text, so a prose "?" after <p> or a question
     inside <em> is not this defect;
  2. the restored arrows are still there: per-file "&rarr;" counts are at
     least ARROW_MIN (minimums, so adding new CTAs never fails the check);
  3. a literal U+2192 counts as an arrow (#58), so either form passes.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# A "? " ending a label, immediately followed by a closing tag. Restricted to
# inline and anchor closes so prose ending in a question mark before </p> or
# </h2> does not fire.
LABEL_QUESTION = re.compile(r"\? ?</(?:a|span|b|strong)>")

# A "?" where a label starts: immediately after the opening tag of an inline
# label element, optionally spaced, then a word character.
#
# The element list is the discriminator, so it is deliberately narrow. A bare
# ">" would fire on any tag: QA's negative probes "<p>? Why not." and
# "<em>? yes</em>" are both prose, and the second one is why <em> is NOT in
# this list - a "?" at the start of emphasised prose is not a lost CTA arrow.
# Measured at 4f9a895: all 40 "&rarr;" entities in the watched pages are
# carried by <a> (19) or <span> (20); the fortieth sits in a <title>.
#
# The tag must be an OPENING tag, so a "?" after ">" from any other source
# still needs its element to be one of these. The mid-label hit such as
# "Scoped?Singleton" has no tag before the "?", so this rule does not see it
# even when that text sits inside a label: that is a different defect, owned
# by #49, and it needs its own rule.
LABEL_QUESTION_START = re.compile(
    r"<(?:abbr|strong|span|small|code|a|b)\b[^>]*>\s*\?(?=\s*[A-Za-z0-9])"
)

# Legitimate question marks that do end text adjacent to a close tag. Matched
# as a suffix of the words before the "?", so moving a line does not break the
# allowlist the way a line number would.
ALLOWED_QUESTIONS = (
    "if it is covered",   # contact.html - "<strong>Not sure if it is covered?</strong>"
    "next post",          # blog/index.html - "Don't want to wait for the next post?"
    "long-form",          # learn/index.html - "Looking for the long-form?"
)

# Minimum "&rarr;" count per file after the #41 restore (22 lost arrows
# restored; 40 entity occurrences in the watched pages).
# Lowering a value here is a deliberate decision, never a fix: each number
# is the count measured after the #41 restore, so lowering one silences the
# check for exactly that file and lets a lost arrow ship again. If a card is
# deliberately rolled off the index and its CTA goes with it, lower this
# value in the same PR and say why.
#
# The four learn pages sit at 3/3/3/4, not the 2/2/2/3 first measured: #14
# restored a leading arrow that had been lost on each of them, and the
# earlier floors were set one below the live content, so deleting a restored
# arrow still passed (QA, negative test on #12). Every floor here is now the
# measured count, so one lost arrow is a failure.
ARROW_MIN = {
    "blog/index.html": 14,
    "blog/01-the-context-tax.html": 5,
    "learn/index.html": 8,
    "learn/cursor-context-tax.html": 3,
    "learn/cursor-hallucinating-dotnet-methods.html": 3,
    "learn/cursor-result-pattern-csharp.html": 3,
    "learn/cursor-scoped-singleton-bug.html": 4,
}


def _before(text: str, index: int, width: int = 60) -> str:
    return text[max(0, index - width):index]


def _line(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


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
            snippet = (context[-40:] + "?").replace("\n", " ").strip()
            errors.append(
                "%s:%d: bare '?' before a closing tag where '&rarr;' belongs: ...%s"
                % (rel, _line(text, match.start()), snippet)
            )
        for match in LABEL_QUESTION_START.finditer(text):
            snippet = text[match.start():match.start() + 40].replace("\n", " ").strip()
            errors.append(
                "%s:%d: bare '?' at the start of a label where '&rarr;' belongs: ...%s"
                % (rel, _line(text, match.start()), snippet)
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
        # A literal U+2192 renders exactly like the entity (#58), so
        # normalise it before counting: picking the character must never
        # fail a page that renders correctly.
        normalised = text.replace("\u2192", "&rarr;")
        count = normalised.count("&rarr;")
        if count < minimum:
            errors.append(
                "%s: only %d '&rarr;' entities, expected at least %d "
                "(a restored arrow was lost or replaced)" % (rel, count, minimum)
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
        "OK: no bare '?' in CTA labels (start or end); %d files hold at least "
        "%d '&rarr;' entities (%s)" % (len(ARROW_MIN), total, root)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
