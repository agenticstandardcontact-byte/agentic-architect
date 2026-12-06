"""Shared schema for the context-tax session dataset.

One row per timed session in sessions.csv. This module is the single source of
truth for the column order, types and validation rules; run_session.py,
summarise.py and the tests all import it so the CSV cannot drift from the
summary script.

Stdlib only. Python 3.9+.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
from pathlib import Path

SCHEMA_VERSION = 1

# Column order is frozen. Additive changes need SCHEMA_VERSION + a dated
# dataset changelog entry, per the pre-registration.
COLUMNS = [
    "session_id",
    "arm",
    "task_id",
    "order_index",
    "operator",
    "machine_id",
    "repo_commit",
    "start_utc",
    "end_utc",
    "wall_clock_s",
    "prompts_sent",
    "files_changed",
    "files_out_of_scope",
    "build_runs",
    "build_failures",
    "test_runs",
    "test_failures",
    "tests_passed",
    "tests_failed",
    "rework_incidents",
    "reanchor_prompts",
    "rules_attached_observed",
    "cursor_version",
    "model",
    "dotnet_version",
    "kit_commit",
    "discarded",
    "discard_reason",
    "notes",
]

INT_COLUMNS = [
    "order_index",
    "wall_clock_s",
    "prompts_sent",
    "files_changed",
    "build_runs",
    "build_failures",
    "test_runs",
    "test_failures",
    "rework_incidents",
    "reanchor_prompts",
]

# Blank means "not measured" (no verify command, or output that could not be
# parsed); when present it must be a non-negative integer.
OPTIONAL_INT_COLUMNS = ["tests_passed", "tests_failed"]

REQUIRED_TEXT = [
    "session_id",
    "arm",
    "task_id",
    "operator",
    "machine_id",
    "repo_commit",
    "start_utc",
    "end_utc",
]

ARMS = ("plain", "kit")

# wall_clock_s is derived from the two timestamps; allow rounding slack only.
WALL_CLOCK_TOLERANCE_S = 2

ISO_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class DatasetError(ValueError):
    """Raised when a CSV file does not match the frozen schema."""


def iso_utc(value: dt.datetime) -> str:
    """Format an aware datetime as UTC ISO-8601 with a trailing Z."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc).strftime(ISO_FORMAT)


def parse_iso(text: str) -> dt.datetime:
    """Parse the dataset's ISO-8601 form (strict, UTC, trailing Z)."""
    return dt.datetime.strptime(text, ISO_FORMAT).replace(tzinfo=dt.timezone.utc)


def parse_bool(text: str) -> bool:
    value = (text or "").strip().lower()
    if value in {"true", "yes", "1"}:
        return True
    if value in {"false", "no", "0", ""}:
        return False
    raise DatasetError(f"not a boolean: {text!r}")


def split_paths(text: str) -> list[str]:
    """files_out_of_scope is a semicolon-separated list of repo-relative paths."""
    return [part for part in (text or "").split(";") if part]


def sha256_file(path: Path) -> str:
    """SHA-256 of the file's logical content, with CRLF read as LF.

    Git stores these files with LF and checks them out with CRLF on Windows,
    so hashing the raw bytes makes every recorded hash depend on the
    operator's clone settings rather than on the content. That is what made
    ``summarise.py --check`` a false alarm on a Windows checkout.
    """
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def read_csv(path: Path) -> tuple[list[str], list[dict]]:
    """Read sessions.csv, refusing anything that does not match the schema."""
    if not path.exists():
        raise DatasetError(f"missing CSV: {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        if header != COLUMNS:
            missing = [c for c in COLUMNS if c not in header]
            extra = [c for c in header if c not in COLUMNS]
            raise DatasetError(
                f"header mismatch in {path.name}: missing={missing} extra={extra}. "
                "The column order is frozen; see schema.py."
            )
        return header, [dict(row) for row in reader]


def append_row(path: Path, row: dict) -> None:
    """Append exactly one row. Writes UTF-8 without BOM and a trailing newline."""
    if list(row) != COLUMNS:
        raise DatasetError("row keys are not in schema order; build rows with new_row()")
    with path.open("a", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerow([row[column] for column in COLUMNS])


def new_row(**values) -> dict:
    """Build a row in schema order, filling unset columns with empty strings."""
    unknown = [key for key in values if key not in COLUMNS]
    if unknown:
        raise DatasetError(f"unknown columns: {unknown}")
    return {column: values.get(column, "") for column in COLUMNS}


def validate_row(row: dict, seen_ids: set | None = None) -> list[str]:
    """Return a list of problems; empty list means the row is acceptable."""
    problems: list[str] = []

    for column in COLUMNS:
        if column not in row:
            problems.append(f"missing column {column}")

    for column in REQUIRED_TEXT:
        if not str(row.get(column, "")).strip():
            problems.append(f"{column} is required")

    if row.get("arm") not in ARMS:
        problems.append(f"arm must be one of {ARMS}, got {row.get('arm')!r}")

    for column in INT_COLUMNS:
        value = str(row.get(column, "")).strip()
        if value == "":
            problems.append(f"{column} is required (use 0, never blank)")
            continue
        try:
            if int(value) < 0:
                problems.append(f"{column} must be >= 0")
        except ValueError:
            problems.append(f"{column} must be an integer, got {value!r}")

    for column in OPTIONAL_INT_COLUMNS:
        value = str(row.get(column, "")).strip()
        if value == "":
            continue
        try:
            if int(value) < 0:
                problems.append(f"{column} must be >= 0")
        except ValueError:
            problems.append(f"{column} must be an integer when set, got {value!r}")

    start = end = None
    for column in ("start_utc", "end_utc"):
        value = str(row.get(column, "")).strip()
        try:
            parsed = parse_iso(value)
        except (ValueError, TypeError):
            problems.append(f"{column} must look like 2026-12-08T09:15:00Z, got {value!r}")
            continue
        if column == "start_utc":
            start = parsed
        else:
            end = parsed

    if start and end:
        if end < start:
            problems.append("end_utc is before start_utc")
        else:
            derived = int((end - start).total_seconds())
            try:
                claimed = int(row.get("wall_clock_s", ""))
            except ValueError:
                claimed = None
            if claimed is not None and abs(claimed - derived) > WALL_CLOCK_TOLERANCE_S:
                problems.append(
                    f"wall_clock_s={claimed} disagrees with start/end ({derived}s)"
                )

    try:
        discarded = parse_bool(str(row.get("discarded", "")))
    except DatasetError as exc:
        problems.append(str(exc))
        discarded = False

    reason = str(row.get("discard_reason", "")).strip()
    if discarded and not reason:
        problems.append("discarded rows must carry a discard_reason")
    if not discarded and reason:
        problems.append("discard_reason is set but discarded is false")

    observed = str(row.get("rules_attached_observed", "")).strip().lower()
    if observed not in {"", "yes", "no"}:
        problems.append("rules_attached_observed must be yes, no or empty")

    session_id = str(row.get("session_id", "")).strip()
    if seen_ids is not None:
        if session_id and session_id in seen_ids:
            problems.append(f"duplicate session_id {session_id}")
        seen_ids.add(session_id)

    return problems


def validate_csv(path: Path) -> list[str]:
    """Validate every row; report problems prefixed with the row number."""
    _, rows = read_csv(path)
    seen: set = set()
    problems: list[str] = []
    for index, row in enumerate(rows, start=2):  # row 1 is the header
        for problem in validate_row(row, seen):
            problems.append(f"line {index}: {problem}")
    return problems
