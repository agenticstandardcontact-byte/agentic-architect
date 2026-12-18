"""Tests for the context-tax harness. Stdlib unittest, no network.

    python blog/data/context-tax/harness/test_harness.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HARNESS = Path(__file__).resolve().parent
SITE_DATA = HARNESS.parent
sys.path.insert(0, str(HARNESS))

import prepare  # noqa: E402
import run_session  # noqa: E402
import schema  # noqa: E402
import summarise  # noqa: E402

FIXTURES = HARNESS / "fixtures"
FIXTURE_CSV = FIXTURES / "sessions_fixture.csv"
MINIMAL_TASKS = FIXTURES / "tasks_minimal.json"


def copy_fixture_set(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    (target / "sessions.csv").write_bytes(FIXTURE_CSV.read_bytes())
    (target / "tasks.json").write_text(MINIMAL_TASKS.read_text(encoding="utf-8"), encoding="utf-8")
    (target / "config.json").write_text(
        json.dumps({"operator": "op-test", "machine_id": "test-box", "repo_path": "."}),
        encoding="utf-8",
    )


class SchemaTests(unittest.TestCase):
    def test_fixture_header_is_the_frozen_schema(self):
        header, rows = schema.read_csv(FIXTURE_CSV)
        self.assertEqual(header, schema.COLUMNS)
        self.assertEqual(len(rows), 8)

    def test_discarded_row_needs_a_reason(self):
        row = schema.new_row(
            session_id="s900",
            arm="plain",
            task_id="T01",
            order_index="1",
            operator="op",
            machine_id="m",
            repo_commit="abc",
            start_utc="2026-12-08T09:00:00Z",
            end_utc="2026-12-08T09:10:00Z",
            wall_clock_s="600",
            prompts_sent="1",
            files_changed="1",
            files_out_of_scope="",
            build_runs="0",
            build_failures="0",
            test_runs="1",
            test_failures="0",
            tests_passed="3",
            tests_failed="0",
            rework_incidents="0",
            reanchor_prompts="0",
            rules_attached_observed="",
            cursor_version="2.0",
            model="m",
            dotnet_version="10.0",
            kit_commit="",
            discarded="true",
            discard_reason="",
            notes="",
        )
        problems = schema.validate_row(row)
        self.assertTrue(any("discard_reason" in problem for problem in problems), problems)

    def test_wall_clock_must_match_timestamps(self):
        _, rows = schema.read_csv(FIXTURE_CSV)
        row = dict(rows[0])
        row["wall_clock_s"] = "1"
        problems = schema.validate_row(row)
        self.assertTrue(any("wall_clock_s" in problem for problem in problems), problems)


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.payload = summarise.summarise(FIXTURE_CSV)

    def test_counts_exclude_discarded_rows(self):
        self.assertEqual(self.payload["source_rows"], 8)
        self.assertEqual(self.payload["arms"]["plain"]["n_sessions"], 4)
        self.assertEqual(self.payload["arms"]["kit"]["n_sessions"], 3)
        self.assertEqual(self.payload["arms"]["kit"]["n_discarded"], 1)
        self.assertEqual(len(self.payload["discarded_rows"]), 1)

    def test_medians_are_computed_from_accepted_rows_only(self):
        self.assertEqual(self.payload["arms"]["plain"]["wall_clock_s"]["values"], [600, 720, 540, 780])
        self.assertEqual(self.payload["arms"]["plain"]["wall_clock_s"]["median"], 660.0)
        # the discarded 100s kit run must not enter the kit median
        self.assertEqual(self.payload["arms"]["kit"]["wall_clock_s"]["values"], [480, 540, 600])
        self.assertEqual(self.payload["arms"]["kit"]["wall_clock_s"]["median"], 540.0)

    def test_no_significance_claim(self):
        self.assertFalse(self.payload["significance_claimed"])
        self.assertTrue(self.payload["deltas"]["wall_clock_s_median"]["descriptive_only"])

    def test_regeneration_is_byte_identical(self):
        first = summarise.render(summarise.summarise(FIXTURE_CSV))
        second = summarise.render(summarise.summarise(FIXTURE_CSV))
        self.assertEqual(first, second)
        self.assertNotIn("\r", first)

    def test_check_accepts_a_crlf_checkout_of_the_csv(self):
        # git checks the CSV out with CRLF on Windows; the recorded hash must
        # describe the content, not the clone's line endings.
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            csv_path = target / "sessions.csv"
            csv_path.write_bytes(FIXTURE_CSV.read_bytes())
            out = target / "summary.json"
            out.write_text(
                summarise.render(summarise.summarise(csv_path)), encoding="utf-8", newline="\n"
            )
            self.assertEqual(summarise.main(["--csv", str(csv_path), "--out", str(out), "--check"]), 0)
            crlf = FIXTURE_CSV.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            csv_path.write_bytes(crlf)
            self.assertEqual(summarise.main(["--csv", str(csv_path), "--out", str(out), "--check"]), 0)

    def test_check_flags_a_hand_edited_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            (target / "sessions.csv").write_bytes(FIXTURE_CSV.read_bytes())
            out = target / "summary.json"
            out.write_text(summarise.render(summarise.summarise(target / "sessions.csv")), encoding="utf-8", newline="\n")
            self.assertEqual(summarise.main(["--csv", str(target / "sessions.csv"), "--out", str(out), "--check"]), 0)
            # a Windows checkout with CRLF must still match
            out.write_text(
                summarise.render(summarise.summarise(target / "sessions.csv")),
                encoding="utf-8",
                newline="\r\n",
            )
            self.assertEqual(summarise.main(["--csv", str(target / "sessions.csv"), "--out", str(out), "--check"]), 0)
            out.write_text(out.read_text(encoding="utf-8").replace('"pilot": true', '"pilot": false'), encoding="utf-8", newline="\n")
            self.assertEqual(summarise.main(["--csv", str(target / "sessions.csv"), "--out", str(out), "--check"]), 1)


class OrderTests(unittest.TestCase):
    def test_order_is_abab_and_covers_every_pair(self):
        tasks = json.loads(MINIMAL_TASKS.read_text(encoding="utf-8"))
        order = prepare.build_order(tasks, seed=7)
        slots = order["slots"]
        self.assertEqual(len(slots), len(tasks) * 2)
        for pair_start in range(0, len(slots), 2):
            first, second = slots[pair_start], slots[pair_start + 1]
            self.assertEqual(first["task_id"], second["task_id"])
            self.assertEqual({first["arm"], second["arm"]}, {"plain", "kit"})
        covered = {(slot["task_id"], slot["arm"]) for slot in slots}
        self.assertEqual(covered, {(task["id"], arm) for task in tasks for arm in schema.ARMS})

    def test_same_seed_same_order(self):
        tasks = json.loads(MINIMAL_TASKS.read_text(encoding="utf-8"))
        self.assertEqual(prepare.build_order(tasks, 7), prepare.build_order(tasks, 7))

    def test_check_passes_on_a_prepared_dataset(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            copy_fixture_set(data)
            (data / "sessions.csv").write_text(",".join(schema.COLUMNS) + "\n", encoding="utf-8")
            prepare.main(["order", "--data-dir", str(data), "--seed", "7"])
            prepare.main(["tasks-md", "--data-dir", str(data)])
            summarise.main(["--csv", str(data / "sessions.csv"), "--out", str(data / "summary.json")])
            self.assertEqual(prepare.check(data), [])


class SlotTests(unittest.TestCase):
    def test_discarded_slot_is_retried(self):
        order = {
            "slots": [
                {"order_index": 1, "task_id": "T01", "arm": "plain"},
                {"order_index": 2, "task_id": "T01", "arm": "kit"},
            ]
        }
        _, rows = schema.read_csv(FIXTURE_CSV)
        rows = [row for row in rows if row["task_id"] == "T01" and row["arm"] == "plain"]
        rows.append({**rows[0], "session_id": "s777", "arm": "kit", "discarded": "true", "discard_reason": "operator interruption"})
        slot = run_session.select_slot(order, rows)
        self.assertEqual((slot["task_id"], slot["arm"], slot["attempt"]), ("T01", "kit", 2))

    def test_complete_order_reports_nothing_to_run(self):
        order = {"slots": [{"order_index": 1, "task_id": "T01", "arm": "plain"}]}
        _, rows = schema.read_csv(FIXTURE_CSV)
        with self.assertRaises(run_session.Refused):
            run_session.select_slot(order, [row for row in rows if row["task_id"] == "T01" and row["arm"] == "plain"])


class CaptureTests(unittest.TestCase):
    def test_out_of_scope_files_are_the_ones_outside_the_task_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
            (repo / "src" / "Api").mkdir(parents=True)
            (repo / "docs").mkdir()
            (repo / "src" / "Api" / "Endpoint.cs").write_text("class A {}\n", encoding="utf-8")
            (repo / "docs" / "notes.md").write_text("notes\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-qm", "base"], cwd=repo, check=True)

            (repo / "src" / "Api" / "Endpoint.cs").write_text("class A { int x; }\n", encoding="utf-8")
            (repo / "docs" / "notes.md").write_text("notes changed\n", encoding="utf-8")
            (repo / "src" / "Api" / "New.cs").write_text("class B {}\n", encoding="utf-8")
            (repo / "build" / "out").mkdir(parents=True)
            (repo / "build" / "out" / "log.txt").write_text("log\n", encoding="utf-8")

            changed = run_session.changed_paths(repo)
            self.assertEqual(
                changed,
                ["build/out/log.txt", "docs/notes.md", "src/Api/Endpoint.cs", "src/Api/New.cs"],
            )
            out_of_scope = [path for path in changed if not run_session.is_in_scope(path, ["src/Api"])]
            self.assertEqual(out_of_scope, ["build/out/log.txt", "docs/notes.md"])

    def test_test_counts_are_parsed_from_dotnet_and_pytest_output(self):
        dotnet = "Passed!  - Failed:     0, Passed:    12, Skipped:     0, Total:    12"
        self.assertEqual(run_session.parse_test_counts(dotnet), (12, 0))
        pytest = "2 failed, 15 passed in 3.4s"
        self.assertEqual(run_session.parse_test_counts(pytest), (15, 2))
        self.assertEqual(run_session.parse_test_counts("no tests here"), (None, None))

    def test_full_session_writes_one_valid_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            repo = root / "lab"
            (repo / "src" / "Api").mkdir(parents=True)
            (repo / "docs").mkdir()
            (repo / "checks").mkdir()
            (repo / "src" / "Api" / "Endpoint.cs").write_text("class A {}\n", encoding="utf-8")
            (repo / "docs" / "notes.md").write_text("notes\n", encoding="utf-8")
            (repo / "checks" / "verify.py").write_text("print('Failed: 0, Passed: 3')\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-qm", "base"], cwd=repo, check=True)

            copy_fixture_set(data)
            (data / "sessions.csv").write_text(",".join(schema.COLUMNS) + "\n", encoding="utf-8")
            tasks = [
                {
                    "id": "T01",
                    "title": "Tighten one endpoint",
                    "prompt": "Add validation to the endpoint.",
                    "done_criteria": ["verify exits 0"],
                    "in_scope": ["src/Api"],
                    "verify": f'"{sys.executable}" checks/verify.py',
                }
            ]
            (data / "tasks.json").write_text(json.dumps(tasks), encoding="utf-8")
            (data / "order.json").write_text(json.dumps(prepare.build_order(tasks, 7)), encoding="utf-8")
            (data / "config.json").write_text(
                json.dumps(
                    {
                        "operator": "op-test",
                        "machine_id": "test-box",
                        "repo_path": str(repo),
                        "defaults": {"cursor_version": "2.1.0", "model": "test-model"},
                    }
                ),
                encoding="utf-8",
            )

            (repo / "src" / "Api" / "Endpoint.cs").write_text("class A { int x; }\n", encoding="utf-8")
            (repo / "docs" / "notes.md").write_text("changed\n", encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(HARNESS / "run_session.py"),
                    "--data-dir",
                    str(data),
                    "--non-interactive",
                    "--allow-dirty",
                    "--note",
                    "test run",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

            _, rows = schema.read_csv(data / "sessions.csv")
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row["task_id"], "T01")
            self.assertEqual(row["arm"], "plain")
            self.assertEqual(row["files_out_of_scope"], "docs/notes.md")
            self.assertEqual(row["files_changed"], "2")
            self.assertEqual(row["test_runs"], "1")
            self.assertEqual(row["tests_passed"], "3")
            self.assertEqual(row["tests_failed"], "0")
            self.assertEqual(row["discarded"], "false")
            self.assertEqual(row["cursor_version"], "2.1.0")
            self.assertEqual(schema.validate_row(row), [])

class OperatorAliasTests(unittest.TestCase):
    """The dataset is public: config.json may only carry a pseudonymous alias."""

    def load(self, operator: str) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "sessions.csv").write_text("", encoding="utf-8")
            (data / "config.json").write_text(
                json.dumps({"operator": operator, "machine_id": "test-box", "repo_path": "."}),
                encoding="utf-8",
            )
            return run_session.load_config(data)

    def test_alias_is_accepted(self):
        self.assertEqual(self.load("op-1")["operator"], "op-1")

    def test_personal_name_is_refused(self):
        for value in ("Test " + "Operator", "A " + "Person", "john.doe" + "@example.com"):
            with self.assertRaises(run_session.Refused, msg=value) as caught:
                self.load(value)
            self.assertIn("pseudonymous alias", str(caught.exception))
        with self.assertRaises(run_session.Refused):
            self.load("")

    def test_example_config_uses_an_alias(self):
        example = json.loads(
            (SITE_DATA / "config.example.json").read_text(encoding="utf-8")
        )
        self.assertRegex(example["operator"], run_session.OPERATOR_ALIAS)


class CheckNamesTests(unittest.TestCase):
    """check_names.py reads a local deny-list and never prints the matched name.

    Each case scans its own fixture tree in a temporary directory, so the suite
    needs neither a git index nor the published sessions.csv / summary.json.
    """

    CLEAN = "<h1>Context tax</h1>\n"

    def make_case(self, tmp: str, pages: dict[str, str], names: list[str]) -> tuple[Path, Path]:
        root = Path(tmp) / "tree"
        for relative, text in pages.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
        deny = Path(tmp) / "deny.txt"
        deny.write_text("\n".join(names) + "\n", encoding="utf-8", newline="\n")
        return root, deny

    def run_scan(self, names: list[str], pages: dict[str, str]) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as tmp:
            root, deny = self.make_case(tmp, pages, names)
            env = {
                "AA_NAME_DENYLIST": str(deny),
                "AA_NAME_ROOT": str(root),
                "PATH": os.environ.get("PATH", ""),
            }
            return subprocess.run(
                [sys.executable, str(HARNESS / "check_names.py")],
                capture_output=True,
                text=True,
                env=env,
            )

    def test_clean_list_passes(self):
        absent = "zqx" + "-no-such-name-" + "zqx"
        result = self.run_scan([absent], {"index.html": self.CLEAN})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 deny-listed names found", result.stdout)

    def test_present_name_fails_without_echoing_it(self):
        present = "Agentic " + "Architect"
        result = self.run_scan([present], {"index.html": f"<h1>{present}</h1>\n"})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("index.html", result.stdout)
        self.assertNotIn(present, result.stdout + result.stderr)

    def test_missing_denylist_is_a_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, _ = self.make_case(tmp, {"index.html": self.CLEAN}, ["zqx-no-such-name-zqx"])
            result = subprocess.run(
                [sys.executable, str(HARNESS / "check_names.py")],
                capture_output=True,
                text=True,
                env={"AA_NAME_ROOT": str(root), "PATH": os.environ.get("PATH", "")},
            )
        self.assertEqual(result.returncode, 2)
        self.assertIn("AA_NAME_DENYLIST", result.stdout)


class PinTests(unittest.TestCase):
    """The lab is pinned to one commit: a checkout anywhere else must not be measured."""

    def build(self, tmp: str):
        root = Path(tmp)
        data = root / "data"
        repo = root / "lab"
        (repo / "src" / "Api").mkdir(parents=True)
        (repo / "src" / "Api" / "Endpoint.cs").write_text("class A {}\n", encoding="utf-8")
        git = ["git", "-c", "user.email=test@example.com", "-c", "user.name=test"]
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(git + ["add", "."], cwd=repo, check=True)
        subprocess.run(git + ["commit", "-qm", "pinned"], cwd=repo, check=True)
        pinned = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
        ).stdout.strip()
        (repo / "src" / "Api" / "Later.cs").write_text("class B {}\n", encoding="utf-8")
        subprocess.run(git + ["add", "."], cwd=repo, check=True)
        subprocess.run(git + ["commit", "-qm", "moved on"], cwd=repo, check=True)
        later = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
        ).stdout.strip()

        copy_fixture_set(data)
        (data / "sessions.csv").write_text(",".join(schema.COLUMNS) + "\n", encoding="utf-8")
        tasks = json.loads((data / "tasks.json").read_text(encoding="utf-8"))
        (data / "order.json").write_text(json.dumps(prepare.build_order(tasks, 7)), encoding="utf-8")
        (data / "config.json").write_text(
            json.dumps(
                {
                    "operator": "op-test",
                    "machine_id": "test-box",
                    "repo_path": str(repo),
                    "repo_commit": pinned,
                    "defaults": {"cursor_version": "2.1.0", "model": "test-model"},
                }
            ),
            encoding="utf-8",
        )
        return data, repo, pinned, later

    def preflight(self, data: Path, *extra: str):
        return subprocess.run(
            [
                sys.executable,
                str(HARNESS / "run_session.py"),
                "--data-dir",
                str(data),
                "--non-interactive",
                "--dry-run",
                *extra,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

    def test_checkout_off_the_pin_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, repo, pinned, later = self.build(tmp)
            result = self.preflight(data)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("refused:", result.stdout)
            self.assertIn(f"pins {pinned[:8]}", result.stdout)
            self.assertIn(later[:8], result.stdout)
            self.assertNotIn("slot ", result.stdout)

    def test_the_bypass_needs_the_reason_and_records_nothing_without_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, repo, pinned, later = self.build(tmp)
            blank = self.preflight(data, "--allow-commit-change")
            self.assertEqual(blank.returncode, 1, blank.stdout + blank.stderr)
            self.assertIn("needs the reason", blank.stdout)
            for note in (" ", "\t"):
                self.assertEqual(self.preflight(data, "--allow-commit-change", "--note", note).returncode, 1)
            given = self.preflight(data, "--allow-commit-change", "--note", "operator box drift, logged")
            self.assertEqual(given.returncode, 0, given.stdout + given.stderr)
            self.assertIn(f"repo:    {repo} @ {later[:8]}", given.stdout)

    def test_checkout_on_the_pin_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, repo, pinned, later = self.build(tmp)
            subprocess.run(["git", "checkout", "-q", pinned], cwd=repo, check=True)
            result = self.preflight(data)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(f"repo:    {repo} @ {pinned[:8]}", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
