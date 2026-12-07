# Separate-contact CASEs must deliver a labelled matched-wire quantisation validation

- id: CHG-20261203-matched-wire-auxiliary
- status: accepted (validation/figure-delivery repair; original T5 FAIL retained)
- version: kp-transport 2.2.0
- target: scripts/wire.py, plots.py, checks.py K3, task_contract.py completion, report.py; docs/tests; read-only site auxiliary label
- CASE: /public/home/maxue/ucf/10.1103_PhysRevB.111.214203-size-validation/cases/fig3a-paper-sizes
- evidence: CASE results/wire.json, figures/quantized_conductance.png, reports/REPORT.md, reports/iterations; work/matched-wire-auxiliary/

## Problem

wire.py treated leads.mode=separate as global NOT_APPLICABLE, created empty energies/T/G arrays, and plots marked quantized_conductance.png NOT_REQUESTED. This confused the correct fact that an actual mismatched contact need not have integer conductance with permission to omit normal-state quantisation validation. Task deliverables also omitted the file, so final acceptance did not notice.

## Repair

- For normal-state separate leads, wire.py shallow-copies the device blocks, preserves central H0/V, geometry, boundary and g, and sets only the copy's lead to the central material's continuation. All regions in the matched auxiliary are aligned to swept E. Actual blocks and all frozen input files remain unchanged.
- Standard wire.json energies/T/G now describe that auxiliary; validation metadata explicitly labels it and lists the changed contacts. contact_curve separately records the actual clean device with the paper's fixed lead EF while central energy is swept. Actual contact conductance is not required to be integer and remains subject to K1b; K1 stays NA.
- quantized_conductance.png plots the matched auxiliary, independent strip mode count gN(E), and the actual contact sweep with distinct scope/legend text. The standard title remains 测试电导量子化. Report and site repeat the scope label.
- B4/K3 certify the auxiliary. Legacy separate-contact NA/empty arrays now require recomputation. Normal wire-enabled task completion requires B4/K3 PASS. F5 requires both normal wire figures even if the task file list forgot them; empty staircase arrays are MISSING_DATA rather than exempted. BdG normal staircase remains inapplicable (V1).

## Verification

- New independent potential-step fixture has matched integer auxiliary transmission and noninteger actual contact transmission. Confirms unchanged model.yaml/leads.yaml bytes, both curves, B4/K3 and quantized PNG delivery; old empty NA artifacts cannot hide missing computation, and auxiliary cannot replace actual K1 logic.
- Targeted wire/contact/figure/report tests: 22 passed. Full captured regression: 257 passed in 308.35 s, exit0 (CASE iteration command; work/matched-wire-auxiliary/full-tests-captured.json).
- Real CASE auxiliary: 17 steps aligned with subband bottoms; EF=.4 opens 7 modes; max plateau integer residual 2.82336e-5. Actual paper-contact clean T remains about 6.395, K1 NA/K1b PASS.
- New standard PNG generated and inspected; plots inventory and report F1-F5 PASS. Registered spec input hashes unchanged, original scaling source sealed, P6 PASS, ledger chain verifies and RSI session closed. Final task still refuses T5 FAIL; T4 PASS retained.
- Predecessor wire/report evidence archived under work/matched-wire-auxiliary/before-* before regeneration. Old ledger events preserved, no old source seal is fabricated. New wire result has its own producer event.

## Limits

Matched auxiliary validates the central-material transport implementation under ideal contacts; it is not the paper contact conductance, is not a UCF result, and does not resolve original paper-curve residuals. BdG requires its separate Andreev validation. Legacy CASEs may now require auxiliary computation/figure delivery under current validation; do not change their scientific inputs to obtain integer steps.
