# Report completion requires source-backed figure delivery

- id: MEM-20261201-figure-delivery
- status: active
- applies_when: Delivering a kp-transport CASE report from existing numerical results, especially after diagnostic use of --no-figures or custom summary plots.
- topics: figures, reporting, completion, units
- last_reviewed: 2026-12-01

## Verified lesson

A report file and green number-provenance checks do not prove that the expected images were delivered. In DOI 10.1103/PhysRevB.96.134201, the host used --no-figures at final delivery although wire/ensemble/stats/wigner data existed, leaving only two standard PNGs per CASE. User identified the omission. Custom aggregate figures did not replace the per-CASE standard set.

## Required practice

Run report.py with default plots before delivery. Inspect reports/figures.json and figure_check.json, including source/image/plot-code hashes, readable nonblank PNGs, and every missing-data or optional-analysis reason. --no-figures is only for reusing an already verified set. It now returns nonzero on missing, corrupt, changed-source or changed-code images. Embed/list standard per-CASE images and provide direct browsing links.

Preserve zero-delta points; do not filter numeric zero as missing. Plot conductance units and channel quantum using the CASE g, not a hardcoded spin factor. Label W_tool vs W_paper from the registered conversion. Do not invent size/DOS/localization/scan plots when the corresponding computation is absent; disclose scientific incompleteness independently of the available-source delivery result.

## Report follow-up

A later user check found that figure checks were called by report.py but not standalone audit. Output-only F5 now recomputes image/source/code hashes and report embeds during audit; report-stage admission rejects its FAIL/INCOMPLETE. Multi-CASE projects need a top-level REPORT.md with generated source/ledger-indexed summary values and links to complete CASE reports. Correct precision labels numerically and do not call a flat non-diffusive window an established UCF plateau.

## One plot per PNG

Standard figures are delivered as individual single-plot PNGs with the exact
listed names, one file per figure. Contact sheets, montages, subplot grids and
composites are not deliverables and must not be placed in CASE `figures/` or use
a standard filename; an unregistered PNG there fails F5. Project-level index
images are optional extras under project `reports/` with non-standard names, and
never substitute for per-CASE files. Confirmed on 134201, where aggregates were
removed and 7 individual PNGs per CASE remain.

## Evidence and bounds

- `/public/home/maxue/ucf/10.1103_PhysRevB.96.134201/reports/FIGURE_COMPLETION.md`
- `cases/*/reports/figure_check.json`: seven PASS images per CASE.
- `cases/*/runs/figure-input-hashes.json`: prior numerical inputs/results unchanged.
- `tests/test_figure_delivery.py`, captured regression: 25 passed including report/iteration tests.
- Cases retain T4 INCOMPLETE, builtin Q1 limitation, and Weyl T1 FAIL. This lesson is about reliable delivery, not UCF scientific acceptance.
