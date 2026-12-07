# User-identified standard figure omission: PRB 96, 134201

Scope: explicit user request to reflect and iterate after incomplete figure delivery. Both previously stopped CASEs opened a new bounded session, preserving old records and pre-repair reports/images under runs/figure-completion-before. Proposals preceded edits and successful checks matched final sources.

## Root cause and correction

The host delivered with --no-figures despite source data for standard images. Report exit/number provenance was mistaken for delivery completeness. Existing plotting code also omitted zero-delta points and hardcoded a 2e²/h channel annotation for this g=1 CASE.

Changed live scripts/plots.py and scripts/report.py plus tests/test_figure_delivery.py, SKILL.md and auto-iteration reference:

- Source-backed figure inventory and image/data/spec/plot-code hashes, readable nonblank PNG validation, explicit optional/missing-data reasons.
- Default report renders and embeds standard figures. Reuse via --no-figures rejects missing/corrupt/stale images. plots.py --check provides a standalone verifier.
- Retain zero-disorder point; g-dependent channel annotation and correct e²/h vertical unit; label registered W_tool conversion.
- New tests reject deleted or changed-image/source reuse and verify real default report output routing and g=1/g=2, zero-point behavior.

## Concrete result

Each CASE now contains te_clean.png, G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, subbands.png, quantized_conductance.png. Seven each, fourteen total. Added a same-spec clean energy scan; prior spec/build/results hashes unchanged. reports/FIGURES.html is a single browsing gallery, reports/FIGURE_COMPLETION.md gives root cause, itemized checks and absent analyses.

## Validation and honest limits

Captured 25 regression tests passed (figure/report/iteration suites). Captured real sweep, report generation and plots.py --check returned zero. Figure checks PASS in both CASEs; F1/F2/F3/F4 PASS after session closure. Ledger and archived evidence retained. Physical failures were not altered: no size ladder/scaling.png, Weyl T1 FAIL, both T4 INCOMPLETE; builtin Q1 only supports 2D and remains BLOCKED_ENV despite separately archived 3D numerical comparison.

DeepSeek review succeeded and is archived in task sources/figure-completion. Kimi contact-sheet requests returned empty final answers; no model visual PASS was claimed. Programmatic image/provenance checks and targeted data-to-plot tests passed. Reusable scoped lesson recorded in memory/entries/figure-delivery.md.
