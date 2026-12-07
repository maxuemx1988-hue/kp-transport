# Report delivery and live image audit: PRB 96, 134201

User follow-up identified incomplete report packaging after figure completion. Existing CASE reports existed, but no DOI-level REPORT.md, imprecise/non-diffusive template wording remained, and standalone audit did not recompute image checks.

New explicit bounded sessions in both CASEs captured proposals, source snapshots, commands, outcomes and stop. Pre-edit reports and immutable scientific input/result hashes preserved under runs/report-delivery-before.

Changes: output-only F5 gate rechecks plots.check_figures plus report image embeds; report-stage admission enforces F5. Reports retain zero rows, precision above/below correctly, avoid plateau acceptance outside diffusive regime, preserve small-value precision, escape gate-table pipes, add clear conclusion/remaining-work section and known-source numerical ledger refs. Revised skill/report requirements and removed --no-figures from default archival examples.

DOI-level generated REPORT.md links derivation, CASE reports, figures, limits and all RSI summaries. project_report.py registers 14 summary values with JSON paths, file hashes and original CASE ledger event hashes; verifies links and live F5; also generates self-contained reports/REPORT.html. Delivery check PASS. Historical sessions/data not rewritten.

Validation: final captured targeted suite 27 passed in both CASEs; captured default report and project bundle validation pass. A broader test selection timed out at 55 seconds and remains archived as incomplete, not counted as passed. Final F1/F2/F3/F4/F5 all PASS; original scientific input/result hashes and all preexisting non-report gate statuses unchanged. Original Weyl T1 FAIL, both T4 INCOMPLETE and Q1 2D limitation retained. Overall scientific signoff not established.

Model review: deepseek-v4.1-flash succeeded; output archived in sources/report-delivery. Review suggestions were evaluated, not treated as an oracle. F5 applies to per-CASE reports; project-level packaging has a separate explicit delivery validator.
