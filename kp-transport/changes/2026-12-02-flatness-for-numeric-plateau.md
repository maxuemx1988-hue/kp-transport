# Close the fluctuation gap in `conductance_curve` without a new mode

- id: CHG-20261202-flatness-for-numeric-plateau
- status: accepted
- version: kp-transport 1.8.0
- target: `scripts/task_contract.py` (`completion`), `references/12`, `tests/test_task_contract.py`
- evidence: audit of v1.7.0; `fig3-feg-ucf` completion unchanged

## Decision

The audit proposed a seventh item: split `conductance_curve` from a dedicated
fluctuation mode. That is **not necessary** and would add a third mode key, more
docs and more CASE migration for no gain in coverage. The only residual gap was:

- `completion` forced `T1` (flatness) only when a **paper** fluctuation anchor was
  registered, so a measuring CASE with a numeric plateau expectation but no paper
  anchor could finish without checking flatness.

## Repair

`completion` now adds `T1` to the required gates (as a PASS gate) whenever the mode
is a measuring mode and the plateau window carries a numeric `expect.delta_G`,
independent of the source and of a paper anchor. A `kind: paper` fluctuation anchor
still additionally forces `A1-A4`.

This is additive to the gate set of already-registered measuring CASEs and touches
no key: `mode` is not a join key, the change does not edit any `spec/task.json`, and
`task_sha` is untouched. `fig3-feg-ucf` (which already required `T1` via its paper
anchor) is unchanged and still COMPLETE.

## Outcome / limits

- Regression: `tests/test_task_contract.py` 12 passed; full suite 229 passed.
- `conductance_curve` keeps its honest meaning ("a G(W) claim"); a fluctuation claim
  is expressed by registering a plateau expectation or a paper anchor, which now
  forces the flatness/anchor gates. `ucf` remains the strict quasi-1D + size mode.
