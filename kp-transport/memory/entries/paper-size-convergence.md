# Extract paper sizes and preserve shape during finite-size convergence

- id: MEM-20261203-paper-size-convergence
- status: active
- topics: finite-size, aspect-ratio, paper-curves, heavy-tails
- applies_when: Reproducing a paper's size dependence of conductance fluctuations or claiming convergence from several device geometries.
- supersedes: MEM-20261130-size-rungs (fixed-width guidance only; historical scan/evidence cautions remain useful)
- last_reviewed: 2026-12-03

## Required method

Search the source paper's text, captions and legends for the actual geometry series for this parameter/figure branch. Preserve quote/locator, axis names and units. Do not copy a toy/default ladder or invent sizes when the paper supplies none. At fixed lattice constants, scale longitudinal and every transverse dimension by the same factor; fixed W while varying L measures length/localization dependence and changes the UCF geometry coefficient.

Store named paper dimensions in extracted.json.items[].size_series. size_protocol.py generates the full solver ladder from transport_axis/transverse_axes before registration; dimensions expressed as physical lengths require a documented conversion to integer cells. Preserve source evidence and all paper sizes, including the largest; if unavailable or unaffordable, mark missing evidence/compute rather than claiming completion.

Each size uses the same model, EF, lead material/interface definition, disorder distribution and disorder grid. Separate the full curve grid from the frozen plateau/convergence window. T4 independently checks original ensemble hashes/geometries/sample count and both mean and per-W convergence. T5 independently compares the computed curves with the same-size paper numerical data or extracted numerical markers; theoretical dashed lines are not numerical paper targets.

## Demonstration evidence

PRB111.214203 Fig.3(a), new CASE: /public/home/maxue/ucf/10.1103_PhysRevB.111.214203-size-validation/cases/fig3a-paper-sizes. Paper square sizes 40,80,120,300 all calculated at fixed aspect ratio. T4 PASS; T5 FAIL at two localized-tail coordinates, retained. reports/SIZE_VALIDATION.md and reports/REPORT.md explain source extraction, vector-axis calibration, eta convergence and independent RGF/sparse/MUMPS checks. Full regression 254 passed; this supports implementation, not complete numerical paper reproduction.

## Limits

A window-averaged coincidence is not pointwise convergence. A finite-sample delta_G mismatch is not automatically a solver bug: localized tails can be dominated by rare resonances. Use same-realization independent backends, bootstrap with its limitations and independent increased sampling. Bootstrap can miss unseen rare events. Preserve the preregistered failure and do not replace production samples with a favorable diagnostic ensemble or relax tolerance after seeing data.
