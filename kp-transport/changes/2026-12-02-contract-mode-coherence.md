# A contract cannot preregister the paper's UCF claim and then refuse to measure it

- id: CHG-20261202-contract-mode-coherence
- status: accepted (gate + completion repair; frozen historical CASE now honestly FAILs D1)
- version: kp-transport 1.5.0
- target: `scripts/task_contract.py` (`validate`/D1, `completion`), `SKILL.md`, `references/12-task-acceptance-provenance.md`, `tests/test_task_contract.py`
- evidence: `~/ucf/10.1103_PhysRevB.111.214203/cases/fig3-feg/spec/{task.json,anchors.json,plateau.json}`; site tasks.yaml; new `~/ucf/10.1103_PhysRevB.111.214203-ucf`

## Cause

A CASE could be frozen in `derivation` mode with `excluded: ["No UCF plateau or
Delta_G value is claimed"]` while the same CASE preregistered a `kind=paper`
`delta_G = 0.390` anchor and a plateau window (`nconf=1200`). Nothing checked the
two against each other, so the paper's headline fluctuation result was never
measured and the CASE still reported COMPLETE. A second loophole: `conductance_curve`
completion did not require the anchor comparison (`A1-A4`) or flatness (`T1`), so a
measuring CASE could also finish without testing the paper's claim.

## Repair

- D1 (`task_contract.validate`, `_preregistration_conflicts`): a `kind=paper` anchor
  on a fluctuation metric (`delta_G`, `G_mean_min`, `best_beta`, `delta_G_ef_sweep_*`)
  requires mode `conductance_curve`/`ucf`; an `excluded` sentence that *denies* UCF
  next to a registered paper anchor is contradictory (regex negation, so
  "…the claim is the paper's plateau" is not a denial).
- `completion`: a registered paper fluctuation anchor forces `A1-A4` into the
  required set as **PASS** gates, and forces `T1` when the window carries a numeric
  `expect.delta_G`. A vacuous NA no longer counts.
- Documents mode selection from the paper's claim, and why a square `L/W≈1` device
  should use `conductance_curve` (RMT/`T2`/`R2` honestly NA) rather than a
  `derivation` contract that drops the paper's result.

## Outcome / limits

- Frozen `fig3-feg` now FAILs D1 with an explicit reason; it is **not** rewritten.
  The measured result is a fresh project `10.1103_PhysRevB.111.214203-ucf`
  (`⟨ΔG⟩=0.3619 e²/h`, flatness `0.208` PASS, anchor rel 7.2%).
- Regression: `tests/test_task_contract.py` 8 passed; full suite 223 passed.
- The check is a contract-coherence gate, not a physics judge; it cannot decide
  whether a chosen window or tolerance is scientifically appropriate.
