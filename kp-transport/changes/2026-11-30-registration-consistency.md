# Reject inherited cross-file geometry mismatches before registration

- status: accepted (validator repair; historical CASE remains refused)
- baseline: live skill 4f8fe43 (v1.1.0)
- target: shared spec-consistency helper, register.py, G3 audit, automatic iteration protocol/tests
- evidence: g4 CASE spec/model.yaml targets.geometry=L50W98; spec/plateau.json items[0].geometry=L50W62; original registration ledger plateau_sha pins the stale file.

## Cause (before repair)

The prior agent copied v5 input files and corrected selected fields but did not reconcile dependent geometry metadata. Registration checked window values and a nonempty basis, but not plateau.geometry. G1/G2 checked source-paper dimensions and G3 checked size rung widths only. Iteration fingerprints record byte changes, not semantic correctness at registration; later diagnostics examined only already-red gates. This is both a CASE preparation omission and a tooling coverage gap.

## Hypothesis and expected effect

Use one deterministic shared cross-file consistency validator at register and audit. Compare any declared plateau geometry to actual L/W, not only to a potentially stale human label; validate explicit geometry labels against declared dimensions. Preserve optional geometry metadata for backward compatibility. The current historical g4 input should fail G3 with an explicit plateau.geometry mismatch; a fresh corrected CASE should pass the check. Existing registered CASE files must not be rewritten.

## Verification plan

Regression: inherited L50W62 metadata against L50W98 rejected before ledger registration; consistent/missing optional labels supported; multi-dimensional widths and dict geometry handled; runtime detects a later metadata change; frozen plateau bytes independently checked after registration. Test current g4 audit without modifying spec, and run full skill suite. A diagnostic iteration records this repair and stop status in its report without rerunning physics.

## Observed outcome

- Added scripts/consistency.py, shared by register.py and runtime G3: declared plateau geometry and parseable device label must match actual L/W; window points must exist in targets.w_grid. Handles optional/custom geometry and vector widths.
- P3 now verifies frozen anchors and plateau bytes even before production, independently of semantic cross-file validation.
- Found and corrected the unregistered template plateau label L24W16 -> L40W32. Historical toy2band example also has stale metadata and was deliberately not rewritten; size-rung test fixture now explicitly isolates that unrelated known defect.
- SKILL.md and automatic-iteration preflight require reviewing dependent copied fields rather than only red gates and file hashes. Version 1.1.1.
- Targeted regression: 58 passed. Full skill suite: 125 passed (189.54 s).
- Historical g4 input unchanged. Current G3 FAIL explicitly reports L50W62 vs actual L50W98; P3 PASS confirms registered bytes are unchanged. Existing T1 FAIL and T4 INCOMPLETE remain.
- Proposal, diff, validation logs and conclusion archived via iterate.py in g4 reports/ledger.jsonl and reports/iterations/; regenerated REPORT.md includes this repair and remaining limitations. No production numbers recomputed.

## Boundaries

This validator cannot infer a paper's intended statistical operation, whether a copied window is scientifically appropriate, or the physical correctness of g. Those require source review and evidence. It does not select/modify windows, tolerances, anchors or CASE physics.
