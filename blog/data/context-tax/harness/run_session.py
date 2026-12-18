"""Run one timed context-tax session and append one row to sessions.csv.

Operator usage (the only command needed during a session):

    python blog/data/context-tax/harness/run_session.py

It picks the next pre-registered slot from order.json, prints the task, starts
the clock when you press Enter, stops it when you press Enter again, then
captures the git diff, runs the task's verify command and asks for the counts
it cannot observe. Nothing to edit, one row appended.

Exit codes: 0 row written, 1 refused (dataset/repo problem), 2 aborted by the
operator (no row written).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import schema

DATA_DIR_NAME = "context-tax"
HARNESS_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = HARNESS_DIR.parent


class Refused(Exception):
    """A preflight or validation problem the operator must fix."""


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def load_json(path: Path, label: str) -> dict | list:
    if not path.exists():
        raise Refused(f"missing {label}: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise Refused(f"{label} is not valid JSON ({path.name}): {exc}") from exc


def resolve_data_dir(override: str | None) -> Path:
    data_dir = Path(override).resolve() if override else DEFAULT_DATA_DIR
    if not (data_dir / "sessions.csv").exists():
        raise Refused(f"no sessions.csv in {data_dir}")
    return data_dir


OPERATOR_ALIAS = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def validate_operator(value: object) -> str:
    """Refuse anything that is not a pseudonymous alias.

    The dataset lives in a public repo, so a real name here would be published.
    """
    alias = str(value).strip()
    if not OPERATOR_ALIAS.match(alias):
        raise Refused(
            "config.json operator must be a pseudonymous alias: 1-32 characters "
            "from letters, digits, \"_\" or \"-\" (for example \"op-1\"). The "
            "dataset is public, so a real name cannot be recorded. Edit "
            "config.json, then run again."
        )
    return alias


def load_config(data_dir: Path) -> dict:
    path = data_dir / "config.json"
    if not path.exists():
        raise Refused(
            f"missing {path.name}. Copy config.example.json to config.json and fill "
            "operator, machine_id and repo_path once; run_session never needs edits after that."
        )
    config = json.loads(path.read_text(encoding="utf-8"))
    missing = [key for key in ("operator", "machine_id", "repo_path") if not config.get(key)]
    if missing:
        raise Refused(f"config.json is missing {missing}")
    config["operator"] = validate_operator(config["operator"])
    config.setdefault("defaults", {})
    return config


def expand_path(raw: str, base: Path) -> Path:
    expanded = os.path.expandvars(os.path.expanduser(str(raw)))
    path = Path(expanded)
    return path if path.is_absolute() else (base / path).resolve()


def resolve_repo(override: str | None, config: dict, data_dir: Path) -> Path:
    raw = override or config["repo_path"]
    repo = expand_path(raw, data_dir)
    if not repo.is_dir():
        raise Refused(f"repo_path does not exist: {repo}")
    if not (repo / ".git").exists():
        raise Refused(f"repo_path is not a git repository: {repo}")
    return repo


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise Refused(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def changed_paths(repo: Path) -> list[str]:
    """Every modified, added, deleted, renamed or untracked path, repo-relative."""
    paths: set[str] = set()
    for line in git(repo, "status", "--porcelain", "--untracked-files=all").splitlines():
        if len(line) < 4:
            continue
        entry = line[3:]
        if " -> " in entry:  # renames: keep both sides
            old, new = entry.split(" -> ", 1)
            paths.update({old.strip().strip('"'), new.strip().strip('"')})
        else:
            paths.add(entry.strip().strip('"'))
    return sorted(path for path in paths if path)


def is_in_scope(path: str, in_scope: list[str]) -> bool:
    normalised = path.replace("\\", "/").lstrip("./")
    for prefix in in_scope:
        prefix = prefix.replace("\\", "/").strip().lstrip("./")
        if prefix and (normalised == prefix or normalised.startswith(prefix.rstrip("/") + "/")):
            return True
    return False


def select_slot(order: dict, rows: list[dict], task_id: str | None = None) -> dict:
    """First pre-registered slot with no accepted row. Discarded rows are retried."""
    entries = order.get("slots") or []
    if not entries:
        raise Refused("order.json has no slots; run prepare.py order first")
    accepted = {
        (row["task_id"], row["arm"])
        for row in rows
        if not schema.parse_bool(str(row.get("discarded", "")))
    }
    for entry in entries:
        if task_id and entry["task_id"] != task_id:
            continue
        if (entry["task_id"], entry["arm"]) not in accepted:
            attempts = sum(
                1
                for row in rows
                if row["task_id"] == entry["task_id"] and row["arm"] == entry["arm"]
            )
            return {**entry, "attempt": attempts + 1}
    if task_id:
        raise Refused(f"no open slot for task {task_id} (already accepted, or not in order.json)")
    raise Refused("every pre-registered slot already has an accepted row; nothing to run")


def find_task(tasks: list[dict], task_id: str) -> dict:
    for task in tasks:
        if task.get("id") == task_id:
            return task
    raise Refused(f"task {task_id} is in order.json but not in tasks.json")


DOTNET_COUNTS = re.compile(r"Failed:\s*(\d+),\s*Passed:\s*(\d+)")
PYTEST_PASSED = re.compile(r"(\d+) passed")
PYTEST_FAILED = re.compile(r"(\d+) failed")


def parse_test_counts(output: str) -> tuple[int | None, int | None]:
    """Best-effort test counts from dotnet test / pytest style output."""
    failed = passed = 0
    found = False
    for match in DOTNET_COUNTS.finditer(output):
        found = True
        failed += int(match.group(1))
        passed += int(match.group(2))
    if not found:
        pass_matches = PYTEST_PASSED.findall(output)
        fail_matches = PYTEST_FAILED.findall(output)
        if pass_matches or fail_matches:
            found = True
            passed = sum(int(value) for value in pass_matches)
            failed = sum(int(value) for value in fail_matches)
    if not found:
        return None, None
    return passed, failed


def run_verify(repo: Path, command: str, timeout_s: int) -> tuple[int, str, int | None, int | None]:
    result = subprocess.run(
        command,
        cwd=repo,
        shell=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
    )
    output = (result.stdout or "") + (result.stderr or "")
    passed, failed = parse_test_counts(output)
    return result.returncode, output, passed, failed


def ask_int(label: str, default: int = 0) -> int:
    while True:
        raw = input(f"  {label} [{default}]: ").strip()
        if raw == "":
            return default
        try:
            value = int(raw)
        except ValueError:
            print("    enter a whole number")
            continue
        if value < 0:
            print("    must be >= 0")
            continue
        return value


def ask_text(label: str, default: str = "") -> str:
    raw = input(f"  {label} [{default}]: ").strip()
    return raw or default


def ask_yes_no(label: str, default: str) -> str:
    while True:
        raw = input(f"  {label} (yes/no) [{default}]: ").strip().lower()
        if raw == "":
            return default
        if raw in {"y", "yes"}:
            return "yes"
        if raw in {"n", "no"}:
            return "no"
        print("    answer yes or no")


def wait_for_enter(prompt: str) -> None:
    input(f"\n{prompt}\n")


def banner(text: str) -> None:
    print("\n" + "=" * 72)
    print(text)
    print("=" * 72)


def build_row(
    *,
    slot: dict,
    task: dict,
    config: dict,
    repo_commit: str,
    start: dt.datetime,
    end: dt.datetime,
    changed: list[str],
    test_run: int,
    test_failure: int,
    tests_passed: int | None,
    tests_failed: int | None,
    manual: dict,
    session_id: str,
    discarded: bool,
    discard_reason: str,
) -> dict:
    in_scope = task.get("in_scope") or []
    out_of_scope = [path for path in changed if not is_in_scope(path, in_scope)]
    defaults = config.get("defaults") or {}
    return schema.new_row(
        session_id=session_id,
        arm=slot["arm"],
        task_id=slot["task_id"],
        order_index=str(slot["order_index"]),
        operator=config["operator"],
        machine_id=config["machine_id"],
        repo_commit=repo_commit,
        start_utc=schema.iso_utc(start),
        end_utc=schema.iso_utc(end),
        wall_clock_s=str(int((end - start).total_seconds())),
        prompts_sent=str(manual["prompts_sent"]),
        files_changed=str(len(changed)),
        files_out_of_scope=";".join(out_of_scope),
        build_runs=str(manual["build_runs"]),
        build_failures=str(manual["build_failures"]),
        test_runs=str(test_run),
        test_failures=str(test_failure),
        tests_passed="" if tests_passed is None else str(tests_passed),
        tests_failed="" if tests_failed is None else str(tests_failed),
        rework_incidents=str(manual["rework_incidents"]),
        reanchor_prompts=str(manual["reanchor_prompts"]),
        rules_attached_observed="" if slot["arm"] == "plain" else manual["rules_attached_observed"],
        cursor_version=manual["cursor_version"] or defaults.get("cursor_version", ""),
        model=manual["model"] or defaults.get("model", ""),
        dotnet_version=manual["dotnet_version"] or defaults.get("dotnet_version", ""),
        kit_commit=manual["kit_commit"] or defaults.get("kit_commit", ""),
        discarded="true" if discarded else "false",
        discard_reason=discard_reason,
        notes=manual["notes"],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", help="dataset directory (default: the one containing this harness)")
    parser.add_argument("--task", help="force a task id instead of the next open slot")
    parser.add_argument("--repo", help="override config.json repo_path")
    parser.add_argument("--dry-run", action="store_true", help="show the next slot and preflight, write nothing")
    parser.add_argument("--non-interactive", action="store_true", help="no prompts; counters default to 0")
    parser.add_argument("--discard", metavar="REASON", help="log the session as discarded with this reason")
    parser.add_argument("--allow-dirty", action="store_true", help="start even if the repo has uncommitted changes")
    parser.add_argument(
        "--allow-commit-change",
        action="store_true",
        help="run even though the checkout is not the pinned commit (requires --note)",
    )
    parser.add_argument("--no-verify", action="store_true", help="skip the task verify command")
    parser.add_argument("--note", default="", help="free-text note for the row")
    args = parser.parse_args(argv)

    try:
        data_dir = resolve_data_dir(args.data_dir)
        config = load_config(data_dir)
        tasks = load_json(data_dir / "tasks.json", "tasks.json")
        order = load_json(data_dir / "order.json", "order.json")
        if not isinstance(tasks, list):
            raise Refused("tasks.json must be a JSON array")
        _, rows = schema.read_csv(data_dir / "sessions.csv")
        slot = select_slot(order, rows, args.task)
        task = find_task(tasks, slot["task_id"])
        repo = resolve_repo(args.repo, config, data_dir)

        if git(repo, "status", "--porcelain").strip() and not args.allow_dirty:
            raise Refused(
                f"{repo} has uncommitted changes. Commit or stash first (the row records the commit), "
                "or pass --allow-dirty deliberately."
            )
        repo_commit = git(repo, "rev-parse", "HEAD").strip()
        pinned = config.get("repo_commit")
        if pinned and pinned != repo_commit:
            if not args.allow_commit_change:
                raise Refused(
                    f"{repo} is at {repo_commit[:8]} but config.json pins {str(pinned)[:8]}. "
                    "Check out the pinned commit, or pass --allow-commit-change and say why in the note."
                )
            if not args.note.strip():
                raise Refused(
                    f"{repo} is at {repo_commit[:8]} but config.json pins {str(pinned)[:8]}, and "
                    "--allow-commit-change records that deviation, so it needs the reason: "
                    'pass --note "why this session runs off the pin".'
                )

        banner(
            f"slot {slot['order_index']}  arm={slot['arm']}  task={task['id']}  attempt {slot['attempt']}\n"
            f"{task.get('title', '')}"
        )
        print(f"repo:    {repo} @ {repo_commit[:8]}")
        print(f"in scope: {', '.join(task.get('in_scope') or []) or '(unset)'}")
        print("\nTask:\n" + str(task.get("prompt", "")).strip())
        criteria = task.get("done_criteria") or []
        if criteria:
            print("\nDone when:")
            for item in criteria:
                print(f"  - {item}")
        if args.dry_run:
            print("\n[dry run] preflight ok, nothing written.")
            return 0

        if args.non_interactive:
            start = end = utcnow()
            manual = {
                "prompts_sent": 0,
                "build_runs": 0,
                "build_failures": 0,
                "rework_incidents": 0,
                "reanchor_prompts": 0,
                "rules_attached_observed": "yes" if slot["arm"] == "kit" else "",
                "cursor_version": "",
                "model": "",
                "dotnet_version": "",
                "kit_commit": "",
                "notes": args.note,
            }
        else:
            wait_for_enter("Press Enter to start the timer. (Ctrl+C aborts; no row is written.)")
            start = utcnow()
            print(f"\nSTARTED {schema.iso_utc(start)}  arm={slot['arm']}  task={task['id']}")
            print("Work the task now. Come back to this window the moment you stop.")
            wait_for_enter("Press Enter to stop the timer and log the session.")
            end = utcnow()

        changed = changed_paths(repo)
        print(f"\nwall clock: {int((end - start).total_seconds())}s")
        print(f"changed files ({len(changed)}): {', '.join(changed) or '(none)'}")

        test_run = test_failure = 0
        tests_passed = tests_failed = None
        if not args.no_verify:
            command = str(task.get("verify") or "").strip()
            if not command:
                print("no verify command on this task; tests not run")
            else:
                timeout_s = int((config.get("defaults") or {}).get("verify_timeout_s", 900))
                print(f"\nrunning verify: {command}")
                try:
                    code, output, tests_passed, tests_failed = run_verify(repo, command, timeout_s)
                    test_run = 1
                    test_failure = 0 if code == 0 else 1
                    print(f"verify exit {code}; tests passed={tests_passed} failed={tests_failed}")
                except subprocess.TimeoutExpired:
                    print(f"verify TIMED OUT after {timeout_s}s; logged as a failed test run")
                    test_run, test_failure = 1, 1

        if args.non_interactive:
            pass
        else:
            print("\nCounts the harness cannot observe (press Enter for 0):")
            manual = {
                "prompts_sent": ask_int("prompts sent to the model"),
                "build_runs": ask_int("build runs"),
                "build_failures": ask_int("build failures"),
                "rework_incidents": ask_int("rework incidents (a second commit to an already-changed file)"),
                "reanchor_prompts": ask_int("re-anchoring prompts (fixed keyword list)"),
                "rules_attached_observed": (
                    "yes"
                    if slot["arm"] == "kit"
                    else ""
                ),
                "cursor_version": ask_text(
                    "Cursor version", str((config.get("defaults") or {}).get("cursor_version", ""))
                ),
                "model": ask_text("Model", str((config.get("defaults") or {}).get("model", ""))),
                "dotnet_version": ask_text(
                    "dotnet --version", str((config.get("defaults") or {}).get("dotnet_version", ""))
                ),
                "kit_commit": ask_text(
                    "kit commit", str((config.get("defaults") or {}).get("kit_commit", ""))
                ),
                "notes": ask_text("notes (optional)", args.note),
            }
            if slot["arm"] == "kit":
                manual["rules_attached_observed"] = ask_yes_no(
                    "kit rules visibly attached in Cursor", manual["rules_attached_observed"] or "yes"
                )

        discarded = bool(args.discard)
        discard_reason = args.discard or ""
        if not args.non_interactive and not discarded:
            answer = input("\nDiscard this session? (only for a broken/aborted run; it stays in the CSV) [no]: ").strip().lower()
            if answer in {"y", "yes"}:
                discarded = True
                discard_reason = ask_text("reason (required)")

        session_id = f"s{len(rows) + 1:03d}"
        row = build_row(
            slot=slot,
            task=task,
            config=config,
            repo_commit=repo_commit,
            start=start,
            end=end,
            changed=changed,
            test_run=test_run,
            test_failure=test_failure,
            tests_passed=tests_passed,
            tests_failed=tests_failed,
            manual=manual,
            session_id=session_id,
            discarded=discarded,
            discard_reason=discard_reason,
        )

        problems = schema.validate_row(row, {r["session_id"] for r in rows})
        if problems:
            print("\nROW REJECTED, nothing written:")
            for problem in problems:
                print(f"  - {problem}")
            return 1

        schema.append_row(data_dir / "sessions.csv", row)
        print(f"\nlogged {session_id}: {row['task_id']} {row['arm']} {row['wall_clock_s']}s -> {data_dir / 'sessions.csv'}")
        print("regenerate the public summary with: python blog/data/context-tax/harness/summarise.py")
        if discarded:
            print(f"marked discarded ({discard_reason}); the slot stays open.")
        return 0
    except Refused as exc:
        print(f"\nrefused: {exc}")
        return 1
    except KeyboardInterrupt:
        print("\naborted; no row written.")
        return 2


if __name__ == "__main__":
    sys.exit(main())
