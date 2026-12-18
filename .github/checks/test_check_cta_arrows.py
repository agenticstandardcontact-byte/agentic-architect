#!/usr/bin/env python3
"""Self-test for check_cta_arrows.py: each failure pattern, injected and proved.

Why this exists: #12 shipped the base guard, and QA proved by negative test
that the guard passed green on the two defects it was written to catch -
re-authoring "? Read:" at the start of a label, and deleting a restored arrow
that left the file exactly one under a floor that was itself one too low. A
guard that is never shown to fail is not evidence.

HERMETIC BY DESIGN. Every injected case runs against a fixture tree built from
this file plus the guard's own ARROW_MIN, never against a copy of a live page.
The first version copied the seven watched pages and asserted exact strings
("&rarr; Read:", "if it is covered"), which made the self-test a second,
stricter copy of the copy pass: #35 rewords CTA labels on four of those pages
on Thursday 10 Dec, and a correct edit would have failed the job with
"self-test cannot run" on the one day the guard must not be an obstacle. The
fixtures are generated from ARROW_MIN with one CTA per required arrow, so
raising a floor can never break this file either.

One case is deliberately NOT hermetic: "live tree passes" runs the guard
against the real repo root. That is the guard's actual target and the floor
check's job, and it asserts no strings - only that the live pages still hold
their arrows.

Usage (from the repo root):
  python .github/checks/test_check_cta_arrows.py

No network, no git, no writes outside a temp dir.
"""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# This file imports the guard to read ARROW_MIN. Never leave a __pycache__
# behind: it would show up as an untracked directory on every local run.
sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
CHECK = HERE / "check_cta_arrows.py"
REPO_ROOT = HERE.parents[1]


def _load_guard():
    spec = importlib.util.spec_from_file_location("check_cta_arrows", CHECK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GUARD = _load_guard()

# One CTA label per required arrow, in the shape the defect class hits: an
# entity right after the opening tag. Built into every fixture below.
HEAD = "<!doctype html>\n<meta charset=\"utf-8\">\n<title>fixture</title>\n"
CTA = '<p><a href="#fixture">&rarr; Read: a fixture label</a></p>\n'
# The live allowlist entry, in its live shape: a question before </strong>.
ALLOWED_HTML = "<p><strong>Not sure if it is covered?</strong> Email anyway.</p>\n"

failures: list[str] = []
passes: list[str] = []


def _fixtures(dst: Path) -> Path:
    """Build the watched files from the guard's own floors - no live pages."""
    for rel, minimum in sorted(GUARD.ARROW_MIN.items()):
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        body = HEAD + CTA * minimum + ALLOWED_HTML
        out.write_bytes(body.encode("utf-8"))
    return dst


def _run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CHECK), str(root)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def _mutate(root: Path, rel: str, old: str, new: str) -> None:
    path = root / rel
    text = path.read_bytes().decode("utf-8")
    if old not in text:
        raise SystemExit("self-test cannot run: %r not found in %s" % (old, rel))
    path.write_bytes(text.replace(old, new, 1).encode("utf-8"))


def _append(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.write_bytes(path.read_bytes() + text.encode("utf-8"))


def case(name: str, expect_rc: int, expect_in: str = "", mutate=None,
         live: bool = False) -> None:
    tmp = None if live else Path(tempfile.mkdtemp(prefix="cta-selftest-"))
    try:
        root = REPO_ROOT if live else _fixtures(tmp)
        if mutate is not None:
            mutate(root)
        result = _run(root)
        blob = (result.stdout or "") + (result.stderr or "")
        ok = result.returncode == expect_rc and (not expect_in or expect_in in blob)
        if ok:
            passes.append("%s (rc=%d)" % (name, result.returncode))
        else:
            failures.append(
                "%s: expected rc=%d%s, got rc=%d\n%s"
                % (name, expect_rc,
                   (" and %r" % expect_in) if expect_in else "",
                   result.returncode, blob.strip())
            )
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


# 1. The live pages still pass. Not hermetic, and deliberately so: this is the
#    floor check against real content, and it asserts no strings. Without it,
#    every case below could be green about a tree that no longer ships.
case("live tree passes", 0, live=True)


# 2. The fixture tree itself passes. The baseline for every mutation: a
#    mutation that fails for an unrelated reason cannot pass a case.
case("fixture tree passes", 0)


# 3. Label start: "? Read:" where "&rarr; Read:" belongs. This is the exact
#    shape that shipped on four learn pages and that #12's trailing-only rule
#    let through.
def _label_start(root: Path) -> None:
    _mutate(root, "learn/cursor-context-tax.html", ">&rarr; Read:", ">? Read:")


case("label-start '? Read:' fails", 1, "at the start of a label", _label_start)


# 4. Trailing label question, the rule #12 did ship.
def _label_end(root: Path) -> None:
    _mutate(root, "blog/01-the-context-tax.html", "</a>", "?</a>")


case("trailing '?' before </a> fails", 1, "before a closing tag", _label_end)


# 5. Floor: one arrow deleted from a page whose floor is 3. At #12's floors
#    (2) this passed; the floor is now the measured count, so it fails.
def _arrow_lost(root: Path) -> None:
    _mutate(root, "learn/cursor-hallucinating-dotnet-methods.html", "&rarr;", "")


case("one lost arrow fails the floor", 1, "expected at least 3", _arrow_lost)


# 6. Floor: the fourth learn page sits at 4, so 4 -> 3 must be a failure too.
#    This is the case that proves the floors are per file, not one number.
def _arrow_lost_four(root: Path) -> None:
    _mutate(root, "learn/cursor-scoped-singleton-bug.html", "&rarr;", "")


case("3 of 4 arrows on the fourth page fails", 1, "expected at least 4",
     _arrow_lost_four)


# 7. Raw U+2192 is a valid arrow (#58): it renders exactly like the entity.
def _raw_arrow(root: Path) -> None:
    _mutate(root, "learn/index.html", "&rarr;", "\u2192")


case("raw U+2192 counts as an arrow and passes", 0, "", _raw_arrow)


# 8. A file the guard watches going missing is a failure, not a skip.
def _file_missing(root: Path) -> None:
    (root / "blog/index.html").unlink()


case("missing watched file fails", 1, "file is missing", _file_missing)


# 9. The allowlist must be doing real work, not swallowing every question:
#    the "Not sure if it is covered?" shape is allowed, and changing its
#    wording so it no longer matches must fire. A clean-tree-only case cannot
#    tell an allowlist that works from one that has grown to cover everything.
def _allowlist_break(root: Path) -> None:
    _mutate(root, "learn/index.html", "if it is covered", "if it is broken")


case("non-allowlisted question fires", 1, "before a closing tag",
     _allowlist_break)


# 10. NEGATIVE, QA's probe 1: a prose question after a paragraph tag is not a
#     CTA label. The element list is the discriminator; a bare ">" would fire
#     here and turn the guard into a false alarm on ordinary prose.
def _prose_p(root: Path) -> None:
    _append(root, "learn/index.html", "<p>? Why not.</p>\n")


case("prose '?' after <p> passes", 0, "", _prose_p)


# 11. NEGATIVE, QA's probe 2: a question at the start of emphasised prose is
#     prose, not a lost arrow. This is why <em> is not in the element list.
def _prose_em(root: Path) -> None:
    _append(root, "learn/index.html", "<p><em>? yes</em></p>\n")


case("emphasised prose '?' passes", 0, "", _prose_em)


# 12. NEGATIVE: a mid-label "Scoped?Singleton" is a different defect (#49).
#     No tag precedes the "?", so this rule does not see it, by design.
def _mid_label(root: Path) -> None:
    _append(root, "learn/index.html",
            '<p><a href="#x">The Scoped?Singleton DI bug</a></p>\n')


case("mid-label 'Scoped?Singleton' is out of scope", 0, "", _mid_label)


for line in passes:
    print("PASS  " + line)
for line in failures:
    print("FAIL  " + line)

if failures:
    print("\n%d case(s) failed" % len(failures))
    raise SystemExit(1)

print("\nall %d cases passed" % len(passes))
raise SystemExit(0)
