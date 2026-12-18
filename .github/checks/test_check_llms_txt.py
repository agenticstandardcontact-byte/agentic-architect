"""Self-test for .github/checks/check_llms_txt.py (site#127).

Proves the guard goes red on a hand-edited llms.txt and green on a clean one.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CHECKS = Path(__file__).resolve().parent
ROOT = CHECKS.parents[1]
CHECK = CHECKS / "check_llms_txt.py"
VENDOR_DIR = CHECKS / "llms"


def make_tree(tmp: Path, llms_bytes: bytes) -> Path:
    root = tmp / "repo"
    (root / ".github" / "checks" / "llms").mkdir(parents=True)
    shutil.copyfile(CHECK, root / ".github" / "checks" / "check_llms_txt.py")
    shutil.copyfile(VENDOR_DIR / "generate_llms_txt.py",
                    root / ".github" / "checks" / "llms" / "generate_llms_txt.py")
    (root / "llms.txt").write_bytes(llms_bytes)
    return root


def run(root: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(root / ".github" / "checks" / "check_llms_txt.py"), "--root", str(root), *extra],
        capture_output=True, text=True, encoding="utf-8",
    )


def main() -> int:
    real = (ROOT / "llms.txt").read_bytes()
    failures = []

    with tempfile.TemporaryDirectory() as tmp:
        root = make_tree(Path(tmp), real)
        proc = run(root)
        if proc.returncode != 0:
            failures.append(f"clean file should pass, got {proc.returncode}: {proc.stdout[-400:]}")
        elif "OK: llms.txt is byte-identical" not in proc.stdout:
            failures.append(f"clean file: missing OK line: {proc.stdout[-400:]}")

    with tempfile.TemporaryDirectory() as tmp:
        edited = real.replace(b"https://agentic-architect.dev/", b"https://example.invalid/", 1)
        if edited == real:
            failures.append("test could not mutate the committed llms.txt")
        root = make_tree(Path(tmp), edited)
        proc = run(root)
        if proc.returncode != 1:
            failures.append(f"hand-edited file should fail with 1, got {proc.returncode}: {proc.stdout[-400:]}")
        elif "DRIFT: llms.txt differs from its generator" not in proc.stdout:
            failures.append("hand-edited file: no DRIFT line")
        elif "@@ " not in proc.stdout and "---" not in proc.stdout:
            failures.append("hand-edited file: no diff printed")

    with tempfile.TemporaryDirectory() as tmp:
        edited = real + b"- [Hand added line](https://agentic-architect.dev/x.html)\n"
        root = make_tree(Path(tmp), edited)
        proc = run(root, "--write")
        if proc.returncode != 0:
            failures.append(f"--write should exit 0, got {proc.returncode}: {proc.stdout[-400:]}")
        elif (root / "llms.txt").read_bytes() != real:
            failures.append("--write did not restore the generator bytes")

    for f in failures:
        print(f"FAIL: {f}")
    if failures:
        return 1
    print("OK: check_llms_txt.py fails on drift, passes on a clean file, and --write restores it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
