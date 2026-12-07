# Choose the task mode from the paper's claim, not from what completes fastest

- id: MEM-20261202-contract-mode-coherence
- status: active
- topics: task-contract, mode-selection, UCF, pre-registration
- applies_when: Freezing a `spec/task.json` for a source paper that makes a quantitative conductance or conductance-fluctuation claim (Delta_G, plateau, G(W)).
- last_reviewed: 2026-12-02

## Experience

The skill's job is conductance **and** its fluctuations. A `derivation` contract is
legitimate only for a source with no transport claim, or as an explicitly labelled
first step whose UCF part lives in another CASE. When a `kind=paper` fluctuation
anchor (or a plateau window with `expect.delta_G`) is preregistered, preregistration
itself is a promise to measure it.

An earlier CASE (`10.1103_PhysRevB.111.214203/cases/fig3-feg`, PRB 111, 214203
Fig. 3(a)) preregistered `ΔG = 0.390`, a window `W∈[1,2.5]` and `nconf=1200`, then
froze a `derivation` contract with `excluded: ["No UCF plateau or Delta_G value is
claimed."]`. Nothing cross-checked the two, so the paper's headline result was never
measured and the CASE reported COMPLETE. `conductance_curve` had the same loophole:
its completion did not require the anchor comparison or flatness.

## How to use

1. Read the paper's quantitative claims first. If it prints a `ΔG`/plateau/G(W),
   the contract must be `conductance_curve` (paper-anchored plateau, square or
   non-quasi-1D device) or `ucf` (adds quasi-1D RMT gates `T2`/`R2`).
2. Never keep a paper fluctuation anchor in a model-only CASE. If the scope
   genuinely is model-only, the paper anchor belongs to a fresh CASE — do not delete it.
3. Trust the machine checks (kp-transport ≥ v1.5.0): D1 rejects a paper `delta_G`
   anchor under `derivation`/`solver_validation`; completion forces `A1–A4` (+`T1`
   when the window has `expect.delta_G`) as PASS gates.
4. `ucf` requires `T2`/`R2` PASS; a square `L/W≈1` device gives them NA, so use
   `conductance_curve` and claim only the paper-anchored value, not RMT universality.

## Limits

The check enforces coherence, not physics: it cannot decide whether the chosen
window, tolerance or estimator is scientifically appropriate. A frozen
non-coherent CASE is surfaced (D1 FAIL) and is not rewritten; the remedy is a fresh
CASE, exactly as R4 requires.
