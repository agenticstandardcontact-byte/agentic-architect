#!/usr/bin/env python3
"""Self-test for check_cta_arrows.py: each failure pattern, injected and proved.

Why this exists: #12 shipped the base guard, and QA proved by negative test
that the guard passed green on the two defects it was written to catch -
re-authoring "? Read:" at the start of a label, and deleting a restored arrow
that left the file exactly one under a floor that was itself one too low. A
guard that is never shown to fail is not evidence.

Each case copies the live tree into a temporary directory, injects ONE
pattern, runs the guard as a separate process, and asserts exit 1 with the
message that names the pattern. The clean copy is asserted to exit 0 first,
so a mutation that fails for an unrelated reason cannot pass a case.

Usage (from the repo root):
  python .github/checks/test_check_cta_arrows.py

No network, no git, no writes outside a temp dir.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = HERE / "check_cta_arrows.py"
REPO_ROOT = HERE.parents[1]

# The files the guard reads: the seven ARROW_MIN pages, plus contact.html for
# the "Not sure if it is covered?" allowlist entry.
FILES = (
    "blog/index.html",
    "blog/01-the-context-tax.html",
    "learn/index.html",
    "learn/cursor-context-tax.html",
    "learn/cursor-hallucinating-dotnet-methods.html",
    "learn/cursor-result-pattern-csharp.html",
    "learn/cursor-scoped-singleton-bug.html",
    "contact.html",
)

failures: list[str] = []
passes: list[str] = []


def _copy_tree(dst: Path) -> Path:
    for rel in FILES:
        src = REPO_ROOT / rel
        if not src.is_file():
            raise SystemExit("self-test cannot run: %s is missing from %s"
                             % (rel, REPO_ROOT))
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(src.read_bytes())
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


def _write(root: Path, rel: str, text: str) -> None:
    (root / rel).write_bytes(text.encode("utf-8"))


def _read(root: Path, rel: str) -> str:
    return (root / rel).read_bytes().decode("utf-8")


def case(name: str, expect_rc: int, expect_in: str = "", mutate=None) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="cta-selftest-"))
    try:
        _copy_tree(tmp)
        if mutate is not None:
            mutate(tmp)
        result = _run(tmp)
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
        shutil.rmtree(tmp, ignore_errors=True)


# 1. The live tree passes. Without this, every failing case below could be
#    failing for a reason unrelated to its mutation.
case("clean tree passes", 0)


# 2. Label start: "? Read:" where "&rarr; Read:" belongs. This is the exact
#    shape that shipped on four learn pages and that #12's trailing-only rule
#    let through.
def _label_start(root: Path) -> None:
    _mutate(root, "learn/cursor-context-tax.html", ">&rarr; Read:", ">? Read:")


case("label-start '? Read:' fails", 1, "at the start of a label", _label_start)


# 3. Trailing label question, the rule #12 did ship.
def _label_end(root: Path) -> None:
    text = _read(root, "blog/01-the-context-tax.html")
    _write(root, "blog/01-the-context-tax.html", text.replace("</a>", "?</a>", 1))


case("trailing '?' before </a> fails", 1, "before a closing tag", _label_end)


# 4. Floor: one restored arrow deleted from a learn page. At #12's floors
#    (2) this passed; the floor is now the measured count (3), so it fails.
def _arrow_lost(root: Path) -> None:
    _mutate(root, "learn/cursor-hallucinating-dotnet-methods.html", "&rarr;", "")


case("one lost arrow fails the floor", 1, "expected at least 3", _arrow_lost)


# 5. Floor: the fourth learn page sits at 4, so 4 -> 3 must be a failure too.
#    This is the case that proves the floors are per file, not one number.
def _arrow_lost_four(root: Path) -> None:
    _mutate(root, "learn/cursor-scoped-singleton-bug.html", "&rarr;", "")


case("3 of 4 arrows on the fourth page fails", 1, "expected at least 4",
     _arrow_lost_four)


# 6. Raw U+2192 instead of the entity.
def _raw_arrow(root: Path) -> None:
    _mutate(root, "learn/index.html", "&rarr;", "\u2192")


case("raw U+2192 fails", 1, "raw U+2192", _raw_arrow)


# 7. A file the guard watches going missing is a failure, not a skip.
def _file_missing(root: Path) -> None:
    (root / "blog/index.html").unlink()


case("missing watched file fails", 1, "file is missing", _file_missing)


# 8. The allowlist must be doing real work, not swallowing every question:
#    contact.html's "Not sure if it is covered?" is allowed, and changing its
#    wording so it no longer matches must fire. A clean-tree-only case cannot
#    tell an allowlist that works from one that has grown to cover everything.
def _allowlist_break(root: Path) -> None:
    _mutate(root, "contact.html", "if it is covered", "if it is broken")


case("non-allowlisted question fires", 1, "before a closing tag",
     _allowlist_break)


for line in passes:
    print("PASS  " + line)
for line in failures:
    print("FAIL  " + line)

if failures:
    print("\n%d case(s) failed" % len(failures))
    raise SystemExit(1)

print("\nall %d cases passed" % len(passes))
raise SystemExit(0)
