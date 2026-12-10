# Pre-registration template (NOT the pre-registration)

This is a skeleton, not an approved method. Marketing drafts the content, the
tech lead approves it, and the approved version is committed as
`preregistration.md` **before session 1**. Post 13 quotes the commit hash of the
approved file. Until then, `prepare.py check` passes on an empty dataset and no
session may be published.

Rules for the approved file:

- No post-hoc changes. Any amendment after session 1 is a dated "Amendment"
  section that says what changed, why, and which rows it affects.
- State n up front, and what happens if n is smaller.
- No p-values, no "proves", no single-number headline.
- Both arms are reproducible from public artefacts, and the method names them: the pinned lab repository for the plain arm, the free starter ZIP for the kit arm. A limitation that has stopped being true is corrected, not carried.

## 1. Claim and question

What claim is being tested (link post 01), and the exact question this pilot
answers. One paragraph, no adjectives.

## 2. Arms

`plain` (no kit rules attached) and `kit` (kit rules attached and visibly
indicated in Cursor). What differs between them, and what is held constant:
same machine, same model, same repo commit, same task list.

## 3. Task list

Ten tasks, each with a defined done state, in `tasks.md` (generated from
`tasks.json`). State that the list is frozen when post 13 ships.

## 4. Run order

Randomised ABAB: within each task the two arms run back to back, and which arm
goes first alternates down the task sequence. The seed is recorded in
`order.json`. State the seed and the commit that froze the order.

## 5. Timing boundary

State exactly what the clock covers. Current implementation: from the Enter
that starts the session to the Enter that stops it; the verify command runs
after the stop and is not counted. State whether setup, reading the prompt and
committing count.

## 6. Metrics

Definitions for every column in `sessions.csv`, and which are scripted versus
operator-reported. Scripted: wall clock, changed and out-of-scope files, test
counts. Operator-reported: prompts sent, build runs and failures, rework
incidents, re-anchoring prompts. State the fixed re-anchoring keyword list.

## 7. Not measured

Token counts and cost per session. Say so plainly, with the reason.

## 8. Analysis

Descriptive only: per-arm n, median, min/max, per-task comparison. No
significance testing. State how discarded rows are handled (counted, excluded
from statistics, slot re-run).

## 9. Pass/fail tolerance and what would falsify the claim

What result would make us change post 01's wording, and what result would leave
the claim unsupported. Include the margin that counts as "materially
different" for the 15-minute figure.

## 10. Publication commitments

Publish regardless of outcome, with limitations and ranges. Raw CSV including
discarded rows. Summary regenerable from the CSV. Dataset changelog for any
later change.
