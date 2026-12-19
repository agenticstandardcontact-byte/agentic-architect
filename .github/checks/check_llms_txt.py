#!/usr/bin/env python3
"""Guard: llms.txt is generator output, never hand-edited (site#127).

The generator lives in the private engine repo (`scripts/generate_llms_txt.py`).
Because this repository is public and cannot read that one, a byte-identical copy
of the generator is vendored at `.github/checks/llms/generate_llms_txt.py`, pinned
by the sha256 below. This check runs the vendored copy unmodified in a clean temp
tree shaped like the two checkouts the generator expects, then compares the bytes
it writes against the committed `llms.txt`.

Exit codes: 0 = committed file equals fresh generation, 1 = drift, 2 = setup error.

Use `--write` to make the committed file equal the generator output again.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# sha256 of the vendored generator; keep in step with the engine copy.
VENDOR_SHA256 = "db4586969a4549802b7faf7e1bcc0961d76ccfe82c98077cba66ecd7900e168a"
# blob in agenticstandardcontact-byte/affiliate-engine recorded when vendored.
VENDOR_ENGINE_BLOB = "1a7fbeb0c7141d46c4a15dea1156e5e15e98695d"
VENDOR_REL = ".github/checks/llms/generate_llms_txt.py"
OUTPUT_REL = "llms.txt"
MAX_DIFF_LINES = 60


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def generate(vendor: Path) -> tuple[bytes, str]:
    """Run the vendored generator unmodified; return (bytes it wrote, its stdout)."""
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        scripts = tree / "affiliate-engine" / "scripts"
        scripts.mkdir(parents=True)
        # the generator writes to <root>.parent/"agentic-architect"/llms.txt
        site = tree / "agentic-architect"
        site.mkdir()
        gen = scripts / "generate_llms_txt.py"
        shutil.copyfile(vendor, gen)

        proc = subprocess.run(
            [sys.executable, str(gen)], capture_output=True, text=True, encoding="utf-8"
        )
        out = site / OUTPUT_REL
        if proc.returncode != 0:
            raise RuntimeError(
                f"generator exited {proc.returncode}\nstdout: {proc.stdout}\nstderr: {proc.stderr}"
            )
        if not out.is_file():
            raise RuntimeError(f"generator wrote no {OUTPUT_REL}: {proc.stdout}")
        return out.read_bytes(), proc.stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser(description="fail when llms.txt drifts from its generator")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2]),
                    help="repository root (default: the checkout holding .github/checks)")
    ap.add_argument("--write", action="store_true",
                    help="rewrite the committed llms.txt from a fresh generation")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    vendor = root / VENDOR_REL
    committed_path = root / OUTPUT_REL
    if not vendor.is_file():
        print(f"SETUP: vendored generator missing at {VENDOR_REL}")
        return 2
    vendor_bytes = vendor.read_bytes()
    got = sha256(vendor_bytes)
    if got != VENDOR_SHA256:
        print("SETUP: vendored generator sha256 does not match the pin")
        print(f"  expected {VENDOR_SHA256}")
        print(f"  actual   {got}")
        print("  re-vendor from the engine copy and update VENDOR_SHA256 in the same commit")
        return 2

    try:
        fresh, gen_stdout = generate(vendor)
    except Exception as exc:  # noqa: BLE001 - report, never traceback-hide the cause
        print(f"SETUP: {exc}")
        return 2

    if args.write:
        committed_path.write_bytes(fresh)
        print(f"wrote {OUTPUT_REL} from generator: {len(fresh):,} bytes, sha256 {sha256(fresh)}")
        return 0

    if not committed_path.is_file():
        print(f"DRIFT: {OUTPUT_REL} is missing; the generator writes it")
        return 1

    committed = committed_path.read_bytes()
    print(f"generator: {gen_stdout}")
    print(f"vendored generator: {VENDOR_REL} (engine blob {VENDOR_ENGINE_BLOB}, {len(vendor_bytes):,} bytes)")
    print(f"committed {OUTPUT_REL}: {len(committed):,} bytes, sha256 {sha256(committed)}")
    print(f"fresh generation:     {len(fresh):,} bytes, sha256 {sha256(fresh)}")

    if committed == fresh:
        print(f"OK: {OUTPUT_REL} is byte-identical to a fresh generation")
        return 0

    a = committed.decode("utf-8", "replace").splitlines(keepends=True)
    b = fresh.decode("utf-8", "replace").splitlines(keepends=True)
    diff = list(difflib.unified_diff(a, b, fromfile=f"{OUTPUT_REL} (committed)",
                                     tofile="fresh generation", n=1))
    added = sum(1 for line in diff if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in diff if line.startswith("-") and not line.startswith("---"))

    print(f"DRIFT: {OUTPUT_REL} differs from its generator: "
          f"{added} line(s) added, {removed} line(s) removed")
    print("".join(diff[:MAX_DIFF_LINES]), end="")
    if len(diff) > MAX_DIFF_LINES:
        print(f"... {len(diff) - MAX_DIFF_LINES} more diff line(s) not shown")
    print("fix at source: run the generator (or `python .github/checks/check_llms_txt.py --write`), "
          "never hand-edit llms.txt")
    return 1


if __name__ == "__main__":
    sys.exit(main())
