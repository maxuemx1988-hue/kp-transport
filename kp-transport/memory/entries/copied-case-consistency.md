# Reconcile copied CASE metadata before freezing inputs

- id: MEM-20261130-copied-case-consistency
- status: active
- topics: registration, G3, P3, plateau, copied-spec, iteration
- applies_when: Starting from another CASE/template or changing geometry, sampling operation or budget calibration before registration.
- last_reviewed: 2026-11-30

## Experience

A hash proves that a file is unchanged after freezing; it cannot prove it was correct at registration. A green audit also says nothing about fields that the validator never checks. When copying a CASE, reconcile dependent metadata before registration, including device dimensions/label, plateau geometry/window/operation, size rungs, source quotations/units and budget measurement geometry.

## How to use

Use current register.py before production and current audit afterwards. In skill v1.1.1, both share plateau geometry/window checks; G3 rejects wrong inherited geometry even with no size rungs and P3 detects post-registration plateau edits. Independently review statistical/source assumptions: deterministic label checks cannot validate those. Keep a mismatched registered CASE unchanged and report it; future corrected input belongs in a separate CASE with explicit prior-data exposure.

## Evidence

- `/public/home/maxue/RSI/cases/liu2014-agNR-g4/spec/plateau.json`: inherited `L50W62`; actual model geometry is L50W98. Original registration froze those stale bytes.
- `/public/home/maxue/RSI/cases/liu2014-agNR-g4/runs/consistency-review/audit.json`: G3 FAIL for geometry mismatch, P3 PASS for unchanged registered bytes.
- Live tests `tests/test_consistency.py`: stale geometry rejected before registration, false device labels, optional/structured geometry compatibility, runtime mismatch, and frozen plateau mutation checks.
- `changes/2026-11-30-registration-consistency.md`: pre-edit cause, hypothesis and validation record.

## Limits and counterexamples

Matching geometry labels does not establish the validity of a plateau assumption or the physical cause of a nonflat curve. Missing optional geometry metadata is permitted for compatibility. No historical evidence files were rewritten by this repair.

## Revision history

- 2026-11-30: created after detecting a real pre-registration omission in g4 and the default template; applies to task preparation and iteration preflight, not only already-red gates.
