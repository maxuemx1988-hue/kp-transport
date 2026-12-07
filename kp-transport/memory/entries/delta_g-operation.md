# Select the fluctuation operation from its full definition

- id: MEM-20261130-delta-g-operation
- status: active
- topics: metric-definition, statistics, paper-reproduction, anchors
- applies_when: A paper uses terms such as fluctuation, rms, plateau, or single-mode scale and multiple reference/sampling operations could implement them; especially when comparing fixed-disorder energy sweeps with fixed-energy disorder ensembles.
- last_reviewed: 2026-11-30

## Experience

Do not select a fluctuation estimator from one desirable property alone (for example, being zero at zero disorder). Write the sampled variable, ensemble, sweep variable, reference/subtraction, and normalization explicitly; then check all paper-stated limiting and scaling behavior. A candidate may satisfy the clean-limit condition yet measure another quantity, such as a mode-count scale, rather than the paper's fluctuation.

## How to use

Before choosing an estimator, list plausible operations and compare each with the paper's operational definition and at least two independent consequences where available (for example, zero-disorder behavior and width/mode scaling). Register the selected operation and its definition before production. Keep distinct operations as distinct metrics and anchors; do not rename one to make it match another.

## Evidence

- `/public/home/maxue/ucf/liu2014-agNR-v5/FINDINGS.md`: issue 1 explains why clean-reference D is not the paper plateau; compares D and disorder-ensemble-over-energy E at W=62 and W=98.
- `/public/home/maxue/ucf/liu2014-agNR-v5/spec/decisions.json#D3_dG_definition` and `#D9_plateau_operation`: separately register disorder-ensemble fixed-EF and disorder-ensemble-over-sweep operations; D9 states the two-sided selection rationale.
- `/public/home/maxue/ucf/liu2014-agNR-v5/results/ef_sweep.json` and `/reports/ledger.jsonl` (result event n=2): machine-produced sweep evidence. Pilot and final sample sizes differ; use the result artifact and its fingerprint for quantitative claims.
- `/public/home/maxue/ucf/liu2014-agNR-v5/reports/REPORT.md` section 7c: operation table and paper anchor. The report also contains FAIL/INCOMPLETE gates; its anchor agreement alone is not full CASE acceptance.

## Limits and counterexamples

- This is strongly supported within the Liu2014 graphene-ribbon CASE, including width probes, but those probes share one model family and paper. It is not yet an independently replicated universal criterion for every use of “fluctuation”.
- The exact two-sided tests depend on the paper's definition. Width-independence is appropriate here because the cited claim is a single-mode plateau; do not impose it on unrelated observables without justification.
- A paper's verbal claim may not uniquely determine an estimator. If ambiguity remains, record alternatives and run a discriminator rather than deciding from whichever metric happens to agree.

## Revision history

- 2026-11-30: created from v5 findings, decisions, result artifacts, and report; scoped as a metric-definition lesson rather than a generic physical law.
