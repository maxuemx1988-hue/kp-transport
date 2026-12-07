# Keep finite-size rungs consistent with the registered scan

- id: MEM-20261130-size-rungs
- status: superseded (protocol correction; see paper-size-convergence.md)
- topics: finite-size, size-scaling, spec-consistency, preregistration
- applies_when: A CASE declares multiple size rungs and claims convergence or finite-size scaling over a disorder/parameter window.
- last_reviewed: 2026-11-30

## Correction (2026-12-03)

The fixed-width recommendation below is historical and must not be used for finite-size convergence. Fixed W with changing L changes aspect ratio and is a length/localization experiment. The current paper-reproduction protocol extracts the actual paper sizes, preserves all physical aspect ratios and compares same-size numerical curves. See [paper-size-convergence.md](paper-size-convergence.md), skill references/06 and size_protocol.py. Historical CASE evidence remains unchanged.

## Historical experience

A size-convergence claim needs comparable measurements at each rung, on the registered scan/window, with each rung's actual geometry matching its declared device. A single-point rung or stale width can make the nominal scaling comparison measure different conditions. Validate rung geometry and scan points before expensive production, then inspect both window-averaged and per-point convergence.

## How to use

Before launching size jobs, compare every `spec/sizes.json` rung against the active device width/geometry and registered `spec/plateau.json` window. Use the same declared scan points for each rung unless a documented method requires otherwise. If only the window average converges while per-W values do not, report both; do not silently claim pointwise convergence.

## Evidence

- `/public/home/maxue/ucf/liu2014-agNR-v5/LOG.md` line tagged `[issue1]` / `[gates]`: G3 caught sizes rungs still configured at W62 while active device was W98; the rungs were corrected.
- `/public/home/maxue/ucf/liu2014-agNR-v5/FINDINGS.md`: after correction, L50/L75/L100 at W98 gave window-averaged values 0.654/0.620/0.652 and average convergence PASS, while per-W convergence remained false.
- `/public/home/maxue/ucf/prb111-separate-leads/spec/decisions.json#D9-sizes-W-sweep`: documents changing from a single-W size point to a full registered window scan.
- `/public/home/maxue/ucf/prb111-separate-leads/reports/REPORT.md` section 7 and `results/scaling.json`: with nconf=1200, full seven-point scans on L40/L80/L120 converge both by window average and per W.

## Limits and counterexamples

- The two cases support the configuration-consistency and reporting rule, not a universal physical requirement that every finite-size study use a full window. The scan must match the quantity and claim being tested.
- PRB111's L/W rungs intentionally vary both dimensions; Liu's final v5 rungs hold W fixed. Those are different scaling protocols. Apply the protocol registered for the scientific question; do not copy the geometric scaling choice from one CASE to another.
- Convergence at a particular set of sizes and disorder points does not itself establish entry into a universal regime.

## Revision history

- 2026-11-30: created by combining the stale-W rung bug in Liu2014 v5 with the pre-registered full-window size scan in PRB111; retained the distinction between their scaling protocols.
