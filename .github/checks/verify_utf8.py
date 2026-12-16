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

Coverage added by #48: the CP1252 round-trip form of each signature, the
terminal U+FFFD form, C1 control characters, and the mangled pound sign.
Self-test: .github/checks/test_verify_utf8.py.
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

# Characters whose mangled forms mean damage, never legitimate copy. The
# character itself is fine; only the double-encoded form is a signature.
SIGNATURE_CHARS = (
    "\u2014",  # em dash
    "\u2013",  # en dash
    "\u2019",  # right single quote
    "\u2018",  # left single quote
    "\u201c",  # left double quote
    "\u201d",  # right double quote
    "\u2026",  # ellipsis
    # The pound sign used to be omitted here, on the grounds that legitimate
    # copy uses it constantly. That reason applies to the character, not to
    # its mangled form: A-circumflex + pound (C3 82 C2 A3) can only arrive
    # through a double-encoding round trip, so it is a signature like the
    # rest. Ordinary "\u00a3" copy does not match it.
    "\u00a3",  # pound sign
)


def _mojibake(ch: str) -> str:
    """UTF-8 bytes of ch, mis-read as Latin-1 (classic mojibake form)."""
    return ch.encode("utf-8").decode("latin-1")


def _cp1252_mojibake(ch: str) -> str | None:
    """UTF-8 bytes of ch, mis-read as CP1252 (the Windows round trip).

    Undefined CP1252 bytes (0x81, 0x8D, 0x8F, 0x90, 0x9D) make the decode
    fail for some characters; those forms stay covered by the invalid-UTF-8
    branch instead.
    """
    try:
        return ch.encode("utf-8").decode("cp1252")
    except UnicodeDecodeError:
        return None


def _signatures() -> tuple[str, ...]:
    forms: list[str] = []
    for ch in SIGNATURE_CHARS:
        for form in (_mojibake(ch), _cp1252_mojibake(ch)):
            if form and form not in forms:
                forms.append(form)
    return tuple(forms)


MOJIBAKE_SIGNATURES = _signatures()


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

    # U+FFFD is what a lossy decode leaves behind; it is never legitimate in
    # these assets, and it is valid UTF-8, so nothing above would catch it.
    if "\ufffd" in text:
        errors.append("%s: contains U+FFFD replacement character" % rel)

    # C1 controls (U+0080-U+009F) appear only through a mis-read byte range.
    c1 = sorted({ord(ch) for ch in text if 0x80 <= ord(ch) <= 0x9F})
    if c1:
        points = ", ".join("U+%04X" % cp for cp in c1[:12])
        errors.append("%s: contains C1 control characters (%s)" % (rel, points))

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
