# RSI derivation: PRB 96, 134201

- DOI: 10.1103/PhysRevB.96.134201
- scope: user requested RSI kp-transport derivation, explicitly excluded paper-repro.
- task: `/public/home/maxue/ucf/10.1103_PhysRevB.96.134201`
- result: derived single H_up block, explicit nearest-neighbor TB matrices, recorded Fourier/reflection signs, g=1 and W_tool=2W_paper; independently checked two 4x4x24 branches.

## Verified evidence

- `cases/*/results/independent_validation.json`: explicit matrix/Fourier error <=8.9e-16; independent 3D Kwant vs RGF on clean and same disorder sample, max relative difference <=2.3e-12.
- `cases/*/results/symmetry.json`: Weyl beta=2; nodal-line beta=1.
- `cases/*/results/clean.json`, `wire.json`: ballistic identity and staircase PASS after documented grid refinement.
- `reports/VALIDATION.md`: generated values and retained gate limitations.

## Two archived repair rounds

1. Coarse 51-point energy grid sampled no plateau interiors. Captured WIRE_NE=401 with all physics/tolerances unchanged; B4 then passed in both branches. No source patch required.
2. `scripts/report.py` crashed with a valid scalar `lattice.a`; generic report also contained unrelated Liu2014 assertions. Patched scalar/vector handling and neutral, CASE-sourced prose. Added `tests/test_report_portability.py`. Final captured regression: 19 passed including iteration evidence tests; actual CASE reports rendered successfully. `report.py` is not a physics producer, so results were not restamped or recomputed unnecessarily.

Each CASE has contemporaneous proposal, captured command artifacts, source snapshots/diff, end and stop. Ledger and iteration archive verification both pass. No automatic scientific signoff: Weyl T1 FAIL retained, T4 INCOMPLETE (no size ladder), built-in Q1 BLOCKED_ENV (2D-only helper). Separate independent 3D check is explicitly identified rather than presented as Q1 admission.

## Service limitations

Real primary requests failed twice and selected model 2, which also failed. OCR requests to kimi-k3 produced no usable page transcription. Sanitized call state is preserved in task `sources/model_calls`; no model output is claimed where none was received. Source extraction used local PDF text, and host-derived conclusions were verified with local computation.

## Reusable bounded lesson

A report renderer must accept every documented lattice-spacing representation and must not infer the current paper's claims from a previously used CASE. Test scalar and vector inputs and foreign-source text leakage. This is a presentation/interface lesson, not a new physics oracle.
