# kp-transport 1.3.0: task contract -> final acceptance -> exact numeric provenance

User authorization: implement review priorities 1, 2, 3 in that order. Work changed the live skill, tests and docs; no 134201 historical CASE files were rewritten.

## 1. Task contract

- New spec/task.json draft from scaffold; ready contract states original request, objective, scope basis, mode, exact geometry/energy/parameter coverage, requested artifacts and exclusions.
- D1 validates ready status, condition consistency and registered hash. Registration refuses missing/draft contract, re-registration and task-hash amendment. Diagnostics can omit plateau/sizes rather than manufacture a UCF claim; UCF mode requires size ladder/window and successful applicable scientific checks.
- Four modes: derivation, solver_validation, conductance_curve, ucf. Mode minima cannot be removed by editing a gate list.
- Root project.json freezes requested branch set and CASE contract hashes before CASE registration; duplicate/escaped roots or later branch removal fail. project verifier checks each frozen task plus root report.
- Legacy missing task contract remains INCOMPLETE, not retrospectively authorized.

## 2. Final acceptance

- --entry explicitly checks preceding stages. --target report checks every stage including F1/F2/F3/F4/F5/W1.
- --complete-task enforces the frozen mode and requested output artifacts. Narrow diagnostics can finish without implying UCF or size acceptance; raw audit retains all unrelated statuses.
- F2 checks code set, rendered statuses against stored snapshot, and current independent gate statuses, not merely code presence.

## 3. Numeric provenance

- New schema-2 report per-occurrence spans bind exact JSON/YAML leaf paths, value/type/format, source hash, ledger event n/hash and producer-time seal.
- Registration seals spec input artifacts. Producer ledger append seals result files at production time; anchors comparison and optional result producers now append sealed output events.
- F1/F3 independently verify exact fields/bytes/events and occurrence markers; missing integer/float citations, duplicated spans, wrong sources/events, source edits, approximate-value matching and render-time legacy restamping fail.
- Report rewritten around explicit field access (no matching a numeric value to guess a source). Structured fields expand to leaves. Process prose is restricted to the archive and reconstructed from its exact cited event.
- Historical numbers.json schema 1 and unsealed historical results render/verify as legacy failures, not automatically green. No old events edited, no retrospective producer seals invented.

## Validation

- Complete final suite: **218 passed in 263.77s**. Subsequently tightened UCF-required anchor/spacing gate list; final contract/acceptance suite **29 passed**. Only documentation/docstring edits followed.
- A prior full suite passed 214 tests; an intermediate draft-contract/plot integration run failed two tests and was corrected before the 218-pass run. Failed logs remain in work directory.
- Fresh derivation-only smoke CASE registered, compiled, symmetry checked, strict report rendered and `audit.py --complete-task` returned COMPLETE task. A separate contract explicitly requesting clean.json correctly stayed incomplete when only derivation was done.
- Fresh analytic single-band chain: clean identity and anchors comparison PASS; both output files sealed in producer events; strict report F1/F2/F3 PASS.
- Additional very narrow template smoke produced clean T/N failure; preserved as separate evidence in smoke-solver, no tolerance/physics patch introduced to suppress it. It is an independent solver applicability investigation, not part of this output-contract change.
- 134201 ARTIFACTS.json recorded hashes all still match. No task/registry migration or old evidence rewriting.
- VERSION and SKILL.md now 1.3.0; facts reports 49 gates. git diff --check passes.

## Paths and limits

- Live skill: ~/.pi/agent/skills/kp-transport
- Detailed contract/schema/compatibility: references/12-task-acceptance-provenance.md
- Execution logs/smoke CASEs: ~/RSI/kp-transport/work/contract-acceptance-provenance/

Default DeepSeek review was invoked but exhausted the output token cap; incomplete output was rejected and not counted as reviewed. Local tests and adversarial checks supply the verification evidence.

This change intentionally tightens the evidence contract. Since ledger.py is part of the existing PHYSICS fingerprint set, historical current-code audits may also flag changed producer code. No solver formula was changed and no legacy result was restamped to avoid that warning. Fresh CASEs are the supported migration path. Model-service failure authorization, real cumulative CPU budgeting and a formal 3D backend were not included in the authorized 1/2/3 scope.
