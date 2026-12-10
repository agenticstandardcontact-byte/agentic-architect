#!/usr/bin/env python3
"""Fail if text assets are not strict UTF-8 or contain classic mojibake.

B3 guard: prevents the 2026-06-07 CP1252 (byte 0x97) CI incident from
repeating when workflows decode site HTML as UTF-8.

Usage:
  python .github/checks/verify_utf8.py [ROOT]
  ROOT defaults to cwd.

Scope: this sweep catches encoding damage (invalid UTF-8, CP1252 range
bytes, mojibake signatures, stray BOMs). It cannot see a bare "?" that was
authored where an HTML entity belongs, because that is valid UTF-8 and
valid HTML. That class is checked by check_cta_arrows.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKIP_DIR_NAMES = {
    ".git",
    "node_modules",
    ".cursor",
    "__pycache__",
    ".cache",
    "dist",
    "venv",
    ".venv",
}

SUFFIXES = {
    ".html",
    ".htm",
    ".md",
    ".mdc",
    ".xml",
    ".txt",
    ".js",
    ".mjs",
    ".css",
    ".json",
    ".yml",
    ".yaml",
    ".svg",
    ".csv",
    ".py",
    ".toml",
}


def _mojibake(ch: str) -> str:
    """UTF-8 bytes of ch, mis-read as Latin-1 (classic mojibake form)."""
    return ch.encode("utf-8").decode("latin-1")


# Punctuation that often appears mangled after a CP1252/Latin-1 round trip.
MOJIBAKE_SIGNATURES = tuple(
    _mojibake(ch)
    for ch in (
        "\u2014",  # em dash
        "\u2013",  # en dash
        "\u2019",  # right single quote
        "\u2018",  # left single quote
        "\u201c",  # left double quote
        "\u201d",  # right double quote
        "\u2026",  # ellipsis
        # Intentionally omitted: the pound sign. Legitimate copy uses it
        # constantly, and its mangled form is rare next to the dashes and
        # quotes that caused the incidents we care about.
    )
)


def iter_files(root: Path):
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.suffix.lower() not in SUFFIXES:
            continue
        yield path


def check_file(path: Path, root: Path) -> list[str]:
    rel = path.relative_to(root).as_posix()
    raw = path.read_bytes()
    errors: list[str] = []

    if raw.startswith(b"\xef\xbb\xbf"):
        # iter_files only yields suffixes in SUFFIXES, so every file read here
        # is one this checker is responsible for. A second, narrower set here
        # is how arch-core-lite.mdc (.mdc) kept its BOM green until #55.
        errors.append("%s: unexpected UTF-8 BOM" % rel)

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        errors.append("%s: not valid UTF-8 (%s)" % (rel, exc))
        cp1252ish = sorted({b for b in raw if 0x80 <= b <= 0x9F})
        if cp1252ish:
            hexes = ", ".join("0x%02x" % b for b in cp1252ish[:12])
            errors.append("%s: contains CP1252-range bytes (%s)" % (rel, hexes))
        return errors

    for sig in MOJIBAKE_SIGNATURES:
        if sig in text:
            errors.append("%s: mojibake signature present (%r)" % (rel, sig))
            break

    return errors


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        root = Path(argv[1]).resolve()
    else:
        root = Path(".").resolve()

    if not root.is_dir():
        print("ROOT is not a directory: %s" % root, file=sys.stderr)
        return 2

    errors: list[str] = []
    checked = 0
    for path in sorted(iter_files(root)):
        checked += 1
        errors.extend(check_file(path, root))

    if errors:
        print(
            "UTF-8 guard FAILED (%d issue(s) in %d files):" % (len(errors), checked),
            file=sys.stderr,
        )
        for line in errors:
            print("  " + line, file=sys.stderr)
        return 1

    print(
        "OK: %d files are strict UTF-8 with no known mojibake signatures (%s)"
        % (checked, root)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
