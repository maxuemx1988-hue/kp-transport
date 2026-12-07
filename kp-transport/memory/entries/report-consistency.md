# Regenerate and re-audit reports after gate registry changes

- id: MEM-20261130-report-consistency
- status: candidate
- topics: reporting, gate-registry, audit
- applies_when: A gate was added, renamed, or its reporting behavior changed, and a report is regenerated from existing CASE artifacts.
- last_reviewed: 2026-11-30

## Experience

After changing the gate registry, regenerate the report and check that its embedded gate table contains every current gate with statuses matching the current audit. A CASE report may retain valid scientific result artifacts while its report/gate snapshot is stale or inconsistent.

## How to use

Run the current audit, regenerate the report using the supported report command, then rerun the report-stage audit. Compare the gate-code set and status counts between `reports/gates.json`, the report's generated table, and the current gate registry. Do not change physical results to fix a presentation/snapshot mismatch.

## Evidence

- `/public/home/maxue/ucf/liu2014-agNR-v5/reports/REPORT.md`: the gate table omits G3; F2 is FAIL and Q1 is INCOMPLETE. The same report records the updated gate count. This is consistent with a report snapshot generated before or without the latest gate-table update, but the exact cause should be checked against the report-generation sequence before turning it into a general rule.

## Limits and counterexamples

- `/public/home/maxue/ucf/prb111-separate-leads/reports/REPORT.md` has a passing F2 gate and a consistent gate table; report inconsistency is not universal.
- This single observed mismatch does not yet establish that the registry change caused the omission. Keep this entry as candidate until the cause is reproduced or confirmed from the code/change sequence.
- Recheck current files: generated reports can be regenerated, and their state may change without altering the underlying physics results.

## Revision history

- 2026-11-30: created as candidate; retain candidate status until a reproducible report-table mismatch is demonstrated from a single CASE snapshot and fixed by regeneration.
