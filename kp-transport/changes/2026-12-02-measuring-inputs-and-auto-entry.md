# Measuring-input declaration, `audit --auto`, and no session for a complete task

- id: CHG-20261202-measuring-inputs-and-auto-entry
- status: accepted
- version: kp-transport 1.7.0
- target: `scripts/task_contract.py` (D1 `measuring_inputs`), `scripts/audit.py` (`--auto`), `scripts/iterate.py` (`auto` short-circuit), `SKILL.md`, `README.md`, `references/11`, `tests/`
- evidence: audit of kp-transport v1.6.0; accidental `audit.py --auto` model call on the already-complete `fig3-feg-ucf` CASE (ledger n=9 begin, closed at n=12)

## Cause

1. The earlier gap "the contract does not enumerate the physics inputs" was addressed
   only by hash freezing. A measuring CASE could still omit the disorder sweep, the
   ensemble size/seed, the disorder distribution or the lead treatment from its model.
2. `iterate.py auto` had no single in-pipeline entrypoint; it relied on the agent
   remembering to call it.
3. Worst, `enter`/`auto` treated **any** reached report-stage INCOMPLETE gate as a
   blocker, so an already-COMPLETE `conductance_curve` CASE (whose `T4`/`R3` are
   outside its mode) opened a model session. Running `audit.py --auto` during this
   audit made exactly that call.

## Repair

- D1 `measuring_inputs`: `conductance_curve`/`ucf` require `targets.w_grid`,
  `targets.ensemble.nconf`, `targets.ensemble.seed`, `targets.disorder.kind` and
  `targets.leads.mode` in `model.yaml`. Structural, no prose; the template already
  declares all five, so no frozen CASE regressed.
- `audit.py --auto` gives one opt-in entrypoint; the site build (`--json --no-write`)
  never triggers it.
- `iterate.auto` now returns `task_complete` (no model call, no session) when
  `task_contract.completion()` already holds, fixing issue 3.
- The stray `fig3-feg-ucf` session was closed with a captured command, an `end`
  (no_progress, diagnosis only) and a `stop` (cannot_attribute); `F2`/`F4` are PASS
  again and the CASE is COMPLETE. No physics value changed.

## Outcome / limits

- Regression: `tests/test_task_contract.py` 11 passed, `tests/test_iteration_automation.py`
  11 passed; full suite 228 passed.
- Still open: splitting `conductance_curve` from a dedicated fluctuation mode, and
  enumerating coverage paths in `task.json` itself (the model-declaration check covers
  the substance; hash freezing covers silent edits).
