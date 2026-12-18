"""Fail if a tracked file contains a name from the local deny-list.

The deny-list is a plain text file, one name per line (`#` starts a comment), and
it is NEVER committed: it holds the very strings this scan exists to keep out of
the repo. Point at it with an environment variable so even the file path stays
local.

    set AA_NAME_DENYLIST=%USERPROFILE%\\name-denylist.txt
    python blog/data/context-tax/harness/check_names.py

Run it before every commit that touches this directory, and in CI with the list
supplied as a secret. Matches are reported by file and deny-list line number, so
the name itself never appears in a log.

The scan root is the repository above this file. Set AA_NAME_ROOT to scan another
directory instead - a fixture tree, or a release archive extracted without .git,
which is walked on disk because it carries no index.

Exit codes: 0 clean, 1 a tracked file matched, 2 no usable deny-list.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ENV_VAR = "AA_NAME_DENYLIST"
ROOT_ENV = "AA_NAME_ROOT"


def load_names() -> list[tuple[int, str]]:
    raw = os.environ.get(ENV_VAR, "").strip()
    if not raw:
        print(f"{ENV_VAR} is not set. Point it at the local deny-list file (one name per line).")
        raise SystemExit(2)
    path = Path(os.path.expandvars(os.path.expanduser(raw)))
    if not path.is_file():
        print(f"{ENV_VAR} points at {path}, which is not a file.")
        raise SystemExit(2)
    names: list[tuple[int, str]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        names.append((number, entry.casefold()))
    if not names:
        print(f"{path} has no names in it (one per line, # for comments).")
        raise SystemExit(2)
    return names


def scan_root() -> Path:
    """The tree to scan: AA_NAME_ROOT when set, otherwise the repository above this file."""
    override = os.environ.get(ROOT_ENV, "").strip()
    if override:
        root = Path(os.path.expandvars(os.path.expanduser(override)))
        if not root.is_dir():
            print(f"{ROOT_ENV} points at {root}, which is not a directory.")
            raise SystemExit(2)
        return root.resolve()
    root = Path(__file__).resolve().parents[4]
    if not (root / ".git").exists():
        print(f"could not find the repository root above {Path(__file__).resolve()}.")
        raise SystemExit(2)
    return root


def tracked_files(root: Path) -> list[str]:
    """Paths to scan: the git index, or every file on disk when the tree has no .git."""
    if not (root / ".git").exists():
        return sorted(
            path.relative_to(root).as_posix()
            for path in root.rglob("*")
            if path.is_file() and ".git" not in path.relative_to(root).parts
        )
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"],
        capture_output=True,
        check=True,
    )
    return [name for name in result.stdout.decode("utf-8", "surrogateescape").split("\0") if name]


def main() -> int:
    names = load_names()
    root = scan_root()
    hits: list[tuple[str, int]] = []
    scanned = 0
    for relative in tracked_files(root):
        path = root / relative
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data:
            continue
        scanned += 1
        text = data.decode("utf-8", "ignore").casefold()
        for number, name in names:
            if name in text:
                hits.append((relative, number))
                break
    if hits:
        print(f"{len(hits)} tracked file(s) contain a deny-listed name:")
        for relative, number in hits:
            print(f"  {relative}  (deny-list line {number})")
        print("Rewrite the file to use a pseudonymous alias, then commit again.")
        return 1
    print(f"{scanned} tracked text files scanned, 0 deny-listed names found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
