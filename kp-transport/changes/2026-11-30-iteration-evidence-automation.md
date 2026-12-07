# Automate iteration evidence capture and completion checks

- status: accepted (mechanical evidence automation; no scientific repair claimed)
- baseline: skill ba05cf4 (1.1.1)
- implementation: skill 00e686d (1.2.0), local commit, not pushed
- authorization: user accepted prioritizing archive/report validation, failure entry and repeat detection.

## Before-edit hypothesis

The current archive pins supplied files but does not prove supplied logs came from executed commands, validate diff completeness, or block incomplete sessions at report admission. next.py may keep returning status after a session stopped. A machine-run command entry, source snapshots/automatic diffs, bounded sessions, duplicate-attempt checks and a report archive gate can close these deterministic gaps while the active agent retains scientific reasoning responsibility.

## Planned checks

Use isolated small CASEs: capture command stdout/stderr/return code and timeout; enforce run-before-end; automatically capture source edits even with an empty supplied diff; reject duplicate attempts with identical evidence; verify failed commands are not claimed as improved; detect open archives and missing/tampered output; route stopped sessions without an infinite retry. Preserve schema-1 historical records and label their logs as supplied, not machine verified. Full live suite and real historical CASE report audit, no expensive physics reruns.

## Implemented and verified

- Skill v1.2.0: enter/run/end archive execution; explicit argv with captured stdout/stderr, return code, elapsed time, timeout/process-group termination, source fingerprint and immutable ledger-pinned output. No implicit shell or note-extracted execution.
- New rounds require machine-captured execution; improved requires a successful captured check for current source. Source snapshots cover CASE spec plus skill scripts/tests/docs/templates; automatic diff is checked against stored snapshots and verification references must point to actual command events within that round.
- Duplicate attempts compare hypothesis/discriminator/evidence/source fingerprints across sessions. At most eight captured commands per round and one hour captured wall time per session; existing round/no-progress/physical compute limits remain.
- F4 archive gate blocks report admission on open or damaged archives. A successful stop can close the current session's F4 INCOMPLETE but cannot ignore other gates. Historical logs remain readable and explicitly labelled as supplied/unverified execution.
- enter distinguishes pipeline progress from reached failure and preserves explicit stops. next/audit output no longer says done or silently reopens stopped sessions.
- Full suite: 133 passed (201.72 s); final command-automation tests: eight passed after the final entry verification check. git diff --check clean.
- Isolated CLI smoke CASE: /tmp/kp-rsi-machine-smoke-u15iffgc/case, start/begin/run/end/stop/report through actual subprocesses. P2/F1/F2/F3/F4 PASS. No physics production was run.
- Historical g4 report regeneration: P2/F1/F2/F3/F4 PASS; G3 FAIL, T1 FAIL and T4 INCOMPLETE retained. No registered inputs or scientific results changed.

## Limits

Command capture proves a process ran and what it returned, not that its scientific interpretation is correct. It is not a sandbox or an independent model runner; only authorized commands chosen by the active agent are executed. No automatic budget/tolerance/science edits or background daemon.
