"""Regenerate summary.json from sessions.csv. Reads the CSV only.

    python blog/data/context-tax/harness/summarise.py            # write summary.json
    python blog/data/context-tax/harness/summarise.py --check    # fail if it is stale
    python blog/data/context-tax/harness/summarise.py --stdout   # print, write nothing

Deterministic: no timestamps, sorted keys, no floating point noise, so anyone
can regenerate the committed file byte for byte. Discarded rows are counted
but excluded from every statistic; they are never deleted.

This is a pilot: the summary reports counts, medians and ranges. It computes
no p-values and makes no significance claim.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

import schema

LIMITATIONS = [
    "Single operator, who is also the author of the claim being measured.",
    "Unblinded: the operator knows which arm is running.",
    "One codebase, one machine, one Cursor version per session as recorded.",
    "Both arms are reproducible by anyone: the plain arm from the pinned lab repository, the kit arm from the same nine .mdc rules, which ship free with no email gate in downloads/agentic-architect-starter.zip.",
    "Small n by design (pilot). Medians and ranges only; no p-values and no significance claim.",
    "Token counts and cost per session are not measured: Cursor does not expose them to us.",
]


def median(values: list[float]) -> float | None:
    return round(statistics.median(values), 1) if values else None


def summarise(csv_path: Path) -> dict:
    _, rows = schema.read_csv(csv_path)

    problems = []
    seen: set = set()
    for index, row in enumerate(rows, start=2):
        for problem in schema.validate_row(row, seen):
            problems.append(f"line {index}: {problem}")
    if problems:
        raise schema.DatasetError("; ".join(problems))

    accepted = [row for row in rows if not schema.parse_bool(str(row["discarded"]))]
    discarded = [row for row in rows if schema.parse_bool(str(row["discarded"]))]

    def numeric(row: dict, column: str) -> float | None:
        raw = str(row.get(column, "")).strip()
        return float(raw) if raw else None

    arms: dict[str, dict] = {}
    for arm in schema.ARMS:
        arm_rows = [row for row in accepted if row["arm"] == arm]
        wall = [float(row["wall_clock_s"]) for row in arm_rows]
        out_of_scope = [len(schema.split_paths(row["files_out_of_scope"])) for row in arm_rows]
        arms[arm] = {
            "n_sessions": len(arm_rows),
            "n_discarded": sum(1 for row in discarded if row["arm"] == arm),
            "wall_clock_s": {
                "median": median(wall),
                "min": min(wall) if wall else None,
                "max": max(wall) if wall else None,
                "values": [int(value) for value in wall],
            },
            "out_of_scope_files": {
                "total": sum(out_of_scope),
                "median": median([float(v) for v in out_of_scope]),
            },
            "files_changed_total": sum(int(row["files_changed"]) for row in arm_rows),
            "tests_passed_total": sum(int(row["tests_passed"]) for row in arm_rows if str(row["tests_passed"]).strip()),
            "tests_failed_total": sum(int(row["tests_failed"]) for row in arm_rows if str(row["tests_failed"]).strip()),
            "build_failures_total": sum(int(row["build_failures"]) for row in arm_rows),
            "test_failure_runs_total": sum(int(row["test_failures"]) for row in arm_rows),
            "rework_incidents_total": sum(int(row["rework_incidents"]) for row in arm_rows),
            "prompts_sent_total": sum(int(row["prompts_sent"]) for row in arm_rows),
            "reanchor_prompts_total": sum(int(row["reanchor_prompts"]) for row in arm_rows),
        }

    tasks: dict[str, dict] = {}
    for task_id in sorted({row["task_id"] for row in accepted}):
        per_arm: dict[str, dict] = {}
        for arm in schema.ARMS:
            match = next(
                (row for row in accepted if row["task_id"] == task_id and row["arm"] == arm),
                None,
            )
            per_arm[arm] = (
                None
                if match is None
                else {
                    "n_sessions": sum(
                        1 for row in accepted if row["task_id"] == task_id and row["arm"] == arm
                    ),
                    "wall_clock_s": int(match["wall_clock_s"]),
                    "out_of_scope_files": len(schema.split_paths(match["files_out_of_scope"])),
                }
            )
        tasks[task_id] = per_arm

    delta = None
    plain_median = arms["plain"]["wall_clock_s"]["median"]
    kit_median = arms["kit"]["wall_clock_s"]["median"]
    if plain_median is not None and kit_median is not None:
        delta = {
            "wall_clock_s_median": {
                "plain": plain_median,
                "kit": kit_median,
                "kit_minus_plain_s": round(kit_median - plain_median, 1),
                "kit_pct_of_plain": round(100.0 * kit_median / plain_median, 1) if plain_median else None,
                "descriptive_only": True,
            }
        }

    counts: dict[tuple[str, str], int] = {}
    for row in accepted:
        key = (row["task_id"], row["arm"])
        counts[key] = counts.get(key, 0) + 1
    expected_pairs = len({row["task_id"] for row in rows}) * len(schema.ARMS)
    completed_pairs = len(counts)
    missing = [
        {"task_id": task_id, "arm": arm}
        for task_id in sorted({row["task_id"] for row in rows})
        for arm in schema.ARMS
        if (task_id, arm) not in counts
    ]

    return {
        "generated_by": "blog/data/context-tax/harness/summarise.py",
        "schema_version": schema.SCHEMA_VERSION,
        "source_csv": csv_path.name,
        "source_rows": len(rows),
        "csv_sha256": schema.sha256_file(csv_path),
        "pilot": True,
        "significance_claimed": False,
        "arms": arms,
        "tasks": tasks,
        "deltas": delta,
        "coverage": {
            "expected_pairs": expected_pairs,
            "completed_pairs": completed_pairs,
            "missing": missing,
        },
        "discarded_rows": [
            {
                "session_id": row["session_id"],
                "task_id": row["task_id"],
                "arm": row["arm"],
                "discard_reason": row["discard_reason"],
            }
            for row in discarded
        ],
        "limitations": LIMITATIONS,
    }


def render(payload: dict) -> str:
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv", help="sessions.csv path (default: alongside this harness)")
    parser.add_argument("--out", help="summary.json path (default: alongside this harness)")
    parser.add_argument("--check", action="store_true", help="exit 1 if the committed summary is stale")
    parser.add_argument("--stdout", action="store_true", help="print the summary, write nothing")
    args = parser.parse_args(argv)

    data_dir = Path(__file__).resolve().parent.parent
    csv_path = Path(args.csv).resolve() if args.csv else data_dir / "sessions.csv"
    out_path = Path(args.out).resolve() if args.out else data_dir / "summary.json"

    try:
        payload = summarise(csv_path)
    except schema.DatasetError as exc:
        print(f"sessions.csv is invalid: {exc}")
        return 1

    text = render(payload)
    if args.stdout:
        sys.stdout.write(text)
        return 0

    if args.check:
        if not out_path.exists():
            print(f"{out_path.name} is missing; run summarise.py")
            return 1
        # git may check the file out with CRLF on Windows; compare logical lines
        current = out_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        if current != text:
            print(
                f"{out_path.name} is stale or hand-edited: regenerate with summarise.py "
                f"(rows={payload['source_rows']}, csv sha256={payload['csv_sha256'][:12]})"
            )
            return 1
        print(f"{out_path.name} matches sessions.csv ({payload['source_rows']} rows).")
        return 0

    out_path.write_text(text, encoding="utf-8", newline="\n")
    print(
        f"wrote {out_path} from {payload['source_rows']} rows "
        f"(plain n={payload['arms']['plain']['n_sessions']}, kit n={payload['arms']['kit']['n_sessions']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
