"""Prepare and check the pre-registration artefacts from tasks.json.

    python prepare.py order --seed 20261208   # write order.json (do this once, then commit it)
    python prepare.py tasks-md                # write tasks.md from tasks.json
    python prepare.py check                   # validate everything before session 1

tasks.json is the source of truth for the task list; tasks.md is generated so
the public page cannot drift from what the harness runs. The order is a
randomised ABAB: within each task the two arms run back to back, and which arm
goes first alternates down the task sequence, so neither arm systematically
goes first. The seed is recorded in order.json and in the pre-registration.

Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import schema
import summarise

DATA_DIR = Path(__file__).resolve().parent.parent

TASK_FIELDS = ("id", "title", "prompt", "done_criteria", "in_scope", "verify")


def load_tasks(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(
            f"missing {path.name}. It is the pre-registered task list: 10 tasks with a prompt, "
            "done criteria, in-scope paths and a verify command."
        )
    tasks = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks.json must be a non-empty JSON array")
    problems: list[str] = []
    seen: set[str] = set()
    for index, task in enumerate(tasks, start=1):
        for field in TASK_FIELDS:
            value = task.get(field)
            if value in (None, "", []) or (field == "prompt" and not str(value).strip()):
                problems.append(f"task {index}: {field} is required")
        task_id = str(task.get("id", ""))
        if task_id in seen:
            problems.append(f"duplicate task id {task_id}")
        seen.add(task_id)
        in_scope = task.get("in_scope")
        if isinstance(in_scope, list):
            for path in in_scope:
                if not str(path).strip() or str(path).startswith(("/", "\\")):
                    problems.append(f"task {task_id}: in_scope entries must be repo-relative prefixes")
    if problems:
        raise ValueError("; ".join(problems))
    return tasks


def build_order(tasks: list[dict], seed: int) -> dict:
    task_ids = [str(task["id"]) for task in tasks]
    random.Random(seed).shuffle(task_ids)
    slots = []
    index = 0
    for position, task_id in enumerate(task_ids):
        arms = ("plain", "kit") if position % 2 == 0 else ("kit", "plain")
        for arm in arms:
            index += 1
            slots.append({"order_index": index, "task_id": task_id, "arm": arm})
    return {
        "method": "randomised task order, ABAB within task (seed as recorded)",
        "seed": seed,
        "task_count": len(task_ids),
        "slot_count": len(slots),
        "slots": slots,
    }


def render_tasks_md(tasks: list[dict], tasks_sha: str) -> str:
    lines = [
        "# Context tax: pre-registered task list",
        "",
        "Generated from `tasks.json` by `harness/prepare.py tasks-md`. Do not edit by hand;",
        "edit `tasks.json` and regenerate. Frozen when post 13 ships.",
        "",
        f"`tasks.json` sha256: `{tasks_sha}`",
        "",
    ]
    for task in tasks:
        lines += [
            f"## {task['id']} - {task['title']}",
            "",
            str(task["prompt"]).strip(),
            "",
            "In scope:",
            "",
        ]
        lines += [f"- `{path}`" for path in task["in_scope"]]
        lines += ["", "Done when:", ""]
        lines += [f"- {item}" for item in task["done_criteria"]]
        lines += ["", f"Verify: `{task['verify']}`", ""]
    return "\n".join(lines).rstrip() + "\n"


def check(data_dir: Path) -> list[str]:
    problems: list[str] = []
    tasks = load_tasks(data_dir / "tasks.json")
    order_path = data_dir / "order.json"
    if not order_path.exists():
        problems.append("order.json is missing; run: python prepare.py order --seed <seed>")
        return problems
    order = json.loads(order_path.read_text(encoding="utf-8"))
    task_ids = {str(task["id"]) for task in tasks}
    slots = order.get("slots") or []
    if len(slots) != len(task_ids) * len(schema.ARMS):
        problems.append(
            f"order.json has {len(slots)} slots, expected {len(task_ids) * len(schema.ARMS)} "
            f"({len(task_ids)} tasks x {len(schema.ARMS)} arms)"
        )
    indexes = [slot.get("order_index") for slot in slots]
    if indexes != list(range(1, len(slots) + 1)):
        problems.append("order.json order_index values must run 1..n without gaps")
    covered = {(slot.get("task_id"), slot.get("arm")) for slot in slots}
    expected = {(task_id, arm) for task_id in task_ids for arm in schema.ARMS}
    if covered != expected:
        problems.append(f"order.json does not cover exactly the task/arm pairs: missing {sorted(expected - covered)}")
    tasks_md = data_dir / "tasks.md"
    if not tasks_md.exists():
        problems.append("tasks.md is missing; run: python prepare.py tasks-md")
    else:
        current_tasks = tasks_md.read_text(encoding="utf-8").replace("\r\n", "\n")
        if current_tasks != render_tasks_md(tasks, schema.sha256_file(data_dir / "tasks.json")):
            problems.append("tasks.md is stale; run: python prepare.py tasks-md")
    csv_problems = schema.validate_csv(data_dir / "sessions.csv")
    problems.extend(csv_problems)
    if not csv_problems:
        payload = summarise.summarise(data_dir / "sessions.csv")
        summary_path = data_dir / "summary.json"
        current_summary = (
            summary_path.read_text(encoding="utf-8").replace("\r\n", "\n")
            if summary_path.exists()
            else None
        )
        if current_summary != summarise.render(payload):
            problems.append("summary.json is stale; run: python summarise.py")
    config_path = data_dir / "config.json"
    if not config_path.exists():
        problems.append("config.json is missing; copy config.example.json and fill operator, machine_id, repo_path")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["order", "tasks-md", "check"])
    parser.add_argument("--seed", type=int, default=20261208, help="order seed (default 20261208)")
    parser.add_argument("--data-dir", default=str(DATA_DIR))
    args = parser.parse_args(argv)
    data_dir = Path(args.data_dir).resolve()

    try:
        if args.command == "order":
            tasks = load_tasks(data_dir / "tasks.json")
            order = build_order(tasks, args.seed)
            (data_dir / "order.json").write_text(
                json.dumps(order, indent=2) + "\n", encoding="utf-8", newline="\n"
            )
            print(f"wrote order.json: {order['slot_count']} slots, seed {args.seed}. Commit it before session 1.")
            return 0
        if args.command == "tasks-md":
            tasks = load_tasks(data_dir / "tasks.json")
            text = render_tasks_md(tasks, schema.sha256_file(data_dir / "tasks.json"))
            (data_dir / "tasks.md").write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote tasks.md for {len(tasks)} tasks.")
            return 0
        problems = check(data_dir)
        if problems:
            print("pre-registration check failed:")
            for problem in problems:
                print(f"  - {problem}")
            return 1
        print("pre-registration check passed: tasks, order, CSV, summary and config are consistent.")
        return 0
    except (FileNotFoundError, ValueError, json.JSONDecodeError, schema.DatasetError) as exc:
        print(f"refused: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
