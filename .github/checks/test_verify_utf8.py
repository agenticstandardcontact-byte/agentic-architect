#!/usr/bin/env python3
"""Self-test for verify_utf8.py (ticket #48).

Six fixtures, one per form the guard has to tell apart: the Latin-1 mangled
em dash it always caught, the three forms it used to pass, and one clean
control that must not produce a false positive.

Run: python .github/checks/test_verify_utf8.py
"""
from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import verify_utf8  # noqa: E402


def run_guard(raw: bytes) -> tuple[int, list[str]]:
    """Write one .html fixture into a temp root and run the guard on it."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "page.html").write_bytes(raw)
        errors = verify_utf8.check_file(root / "page.html", root)
        out = io.StringIO()
        with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
            code = verify_utf8.main([argv0(), str(root)])
        return code, errors


def argv0() -> str:
    return "verify_utf8.py"


class GuardCatchesDamage(unittest.TestCase):
    def test_latin1_mangled_em_dash(self):
        # a-circumflex + C1 series: the form the guard has always caught
        code, errors = run_guard(b"<p>a\xc3\xa2\xc2\x80\xc2\x94b</p>\n")
        self.assertEqual(code, 1)
        self.assertTrue(errors)

    def test_cp1252_mangled_em_dash(self):
        # UTF-8 bytes mis-read as CP1252: used to pass clean
        code, errors = run_guard(b"<p>a\xc3\xa2\xe2\x82\xac\xe2\x80\x9db</p>\n")
        self.assertEqual(code, 1)
        self.assertTrue(errors)

    def test_replacement_character(self):
        code, errors = run_guard(b"<p>a\xef\xbf\xbdb</p>\n")
        self.assertEqual(code, 1)
        self.assertTrue(errors)

    def test_pound_mojibake(self):
        code, errors = run_guard(b"<p>a\xc3\x82\xc2\xa3b</p>\n")
        self.assertEqual(code, 1)
        self.assertTrue(errors)

    def test_c1_control(self):
        code, errors = run_guard(b"<p>a\xc2\x9cb</p>\n")
        self.assertEqual(code, 1)
        self.assertTrue(errors)


class GuardKeepsCleanCopy(unittest.TestCase):
    def test_proper_em_dash_and_pound(self):
        text = "<p>\u2014 a real em dash and a real \u00a3 sign</p>\n"
        code, errors = run_guard(text.encode("utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(errors, [])

    def test_bom_still_caught(self):
        code, errors = run_guard(b"\xef\xbb\xbf<p>clean</p>\n")
        self.assertEqual(code, 1)
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main(verbosity=2)
