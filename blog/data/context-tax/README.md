# Context tax: measured benchmark dataset

Raw data, task list and harness for the measured context-tax pilot described in
post 13, "The context tax, measured: method and harness".

**Status: harness published, pre-registration pending approval, no results yet.**
This directory is the public home of the dataset. Until
`preregistration.md` is published here, this directory carries no
pre-registered method and no number from a session may be published.

- Claim under test: post 01 says "every Cursor session costs you 15 minutes".
  That figure has never been measured. This pilot measures our own sessions,
  with and without the kit, and publishes what it finds either way.
- Scope: a pilot. Single operator, unblinded, small n. We publish medians and
  ranges, state n, and claim no significance.

## What is here

| Path | What it is |
|---|---|
| `preregistration.md` | Method frozen before session 1 (Marketing drafts, tech lead approves). Held privately pending the publication decision and not served on this page yet; the lab commit it pins is recorded in `config.example.json`. |
| `tasks.md` | The pre-registered task list, generated from `tasks.json`. |
| `tasks.json` | Machine-readable task list: prompt, done criteria, in-scope paths, verify command. |
| `order.json` | The pre-registered run order: one plain and one kit slot per task, randomised ABAB, seed recorded. |
| `sessions.csv` | One row per timed session. Raw. Discarded sessions stay in the file with a reason. |
| `summary.json` | Regenerated from `sessions.csv` only, by `harness/summarise.py`. |
| `harness/` | The scripts. Stdlib Python 3.9+, no install step. |

`tasks.md` and `summary.json` are generated. Do not hand-edit them; a check
fails if they drift from their source.

## Run one session (operator)

Prerequisites, once per machine:

1. Python 3.9+ and git on PATH.
2. The benchmark repo `agenticstandardcontact-byte/context-tax-lab` (public, MIT)
   cloned, at the commit pinned in `config.json`. The pin is the `repo_commit`
   value in `config.example.json`, and `run_session.py` refuses to start if the
   checkout is at any other commit, so a clone left on a newer `main` cannot be
   measured by accident.
3. `config.json` copied from `config.example.json` with `operator`, `machine_id`
   and `repo_path` filled in. That is the only setup step.

`operator` is recorded as a pseudonymous alias by policy (`op-1`, `op-2`), never a
real name: this directory is public and the dataset is published. `config.json` is
gitignored because it carries a machine path, and `run_session.py` refuses any
`operator` value that is not alias-shaped.

Then, for each session, one command:

```
python blog/data/context-tax/harness/run_session.py
```

It prints the next pre-registered slot and the task, waits for Enter to start
the clock, waits for Enter to stop it, captures `git status`, runs the task's
verify command, and asks for the counts it cannot observe (prompts sent, build
runs and failures, rework incidents, re-anchoring prompts). One row is
appended. Ctrl+C before the stop writes nothing.

- Timing boundary: the wall clock runs from the Enter that starts the session
  to the Enter that stops it. The verify command runs **after** the clock
  stops, so test time is not counted.
- `files_changed` and `files_out_of_scope` come from `git status --porcelain`
  compared against the task's `in_scope` prefixes. Out-of-scope paths are
  recorded as a semicolon-separated list.
- `tests_passed` / `tests_failed` are parsed from the verify output (dotnet
  test and pytest formats). Empty means not measured, never zero.
- The row records `repo_commit`, so "same repo state" is checkable.
- Discarded sessions: pass `--discard "reason"`, or answer yes at the prompt.
  They stay in the CSV, are excluded from the summary's statistics, and the
  slot is re-run.

Useful flags: `--dry-run` (preflight and next slot only), `--task T03`
(explicit slot), `--no-verify`, `--note "..."`.

## Regenerate the summary

```
python blog/data/context-tax/harness/summarise.py          # write summary.json
python blog/data/context-tax/harness/summarise.py --check  # verify it is current
```

The summary is deterministic: no timestamps, sorted keys, medians and ranges.
Anyone with the CSV gets the same bytes. Discarded rows are counted separately
and never enter a statistic.

## Before session 1

```
python blog/data/context-tax/harness/prepare.py order --seed 20261208
python blog/data/context-tax/harness/prepare.py tasks-md
python blog/data/context-tax/harness/prepare.py check
```

`prepare.py check` validates the task list, the order, every CSV row, the
summary and the config. It must pass before the first timed session.

Before every commit that touches this directory, run the name scan. It reads a
local deny-list from `AA_NAME_DENYLIST` (one name per line, never committed) and
fails if any tracked file matches:

```
python blog/data/context-tax/harness/check_names.py
```

Tests for the harness itself:

```
python blog/data/context-tax/harness/test_harness.py
```

## Schema (frozen, see `harness/schema.py`)

```
session_id, arm, task_id, order_index, operator, machine_id, repo_commit,
start_utc, end_utc, wall_clock_s, prompts_sent, files_changed,
files_out_of_scope, build_runs, build_failures, test_runs, test_failures,
tests_passed, tests_failed, rework_incidents, reanchor_prompts,
rules_attached_observed, cursor_version, model, dotnet_version, kit_commit,
discarded, discard_reason, notes
```

- `arm` is `plain` or `kit`.
- `files_out_of_scope`: semicolon-separated repo-relative paths.
- `discarded`: `true` requires a non-empty `discard_reason`.
- Changing a column needs a `SCHEMA_VERSION` bump and a dated dataset changelog
  entry. Rows are never edited or deleted; corrections are new rows or a
  changelog note.

## What is deliberately not measured

Token counts and cost per session. Cursor does not expose them to us, so any
figure would be invented. Both arms are reproducible by anyone: the plain arm
from the pinned lab repository, and the kit arm from the same nine `.mdc`
rules, which ship free with no email gate in
`downloads/agentic-architect-starter.zip`. The harness records the kit commit
hash and never the rule text.

## Licence and reuse

The CSV, JSON and task list in this directory are published under CC BY 4.0.
The harness scripts are MIT, matching the rest of the site's published tooling.
Cite this page and the commit hash of the data you used.
