# Agent-driven automatic correction and CASE report archive

- status: accepted (implementation and archival integration; no claim of resolved physics)
- target: live skill SKILL.md, scripts/iterate.py, scripts/report.py, references and tests
- baseline: skill commit 6e1568eb0673c594bf4d9ac3ac4bb0351bc3a709
- implementation commit: skill 4f8fe43 (v1.1.0); local commit, not pushed
- authorization: user requested automatic correction/iteration inside the skill, with stop reasoning and iteration records included in REPORT.md.

## Hypothesis and expected effect (before edit)

An explicit agent execution protocol plus a ledger-backed iteration state machine can make the running agent continue bounded diagnosis/repair rather than stopping at triage. Reporting from these events should preserve hypotheses, evidence, diffs, verification logs, outcomes and stopping reasons without letting a reasoning note masquerade as a measured physical number.

## Planned validation

State-machine tests: paired begin/end, max rounds, no-progress limit, immutable evidence copies, report rendering and provenance/tamper checks, expected/tolerance stop refusing unresolved gates. Integration with report.py and existing F1/F2; full skill tests. Use a small isolated CASE to exercise archival and reporting; avoid rerunning expensive physical production for this non-physics change.

## Observed implementation and validation

- Live skill upgraded from 1.0.0 to 1.1.0; automatic agent workflow in SKILL.md and references/11-auto-iteration.md. The active agent performs reasoning/experiments/repairs, not an independent background CLI model service.
- scripts/iterate.py provides start/begin/end/stop/status, maximum-round and consecutive-no-progress checks, ledger-backed proposals/outcomes/stops, immutable evidence copies with hashes, before/after spec+script fingerprints, and observed changed-file lists.
- scripts/report.py renders all iteration sessions and open-round warnings as process evidence, with source/ledger_n entries in numbers.json. No new physical gate or weaker threshold was introduced.
- scripts/next.py routes a report with blockers to the iteration archive instead of treating it as done.
- Added nine tests; full live skill suite: 117 passed (195.94 s). git diff --check passed; VERSION and SKILL.md match at 1.1.0.
- Real CASE integration: /public/home/maxue/RSI/cases/liu2014-agNR-g4. Diagnostic archive events n=7..10; archival integration replay n=11..14 (same source inspection, not a new physical experiment). Both stopped needs_scientific_decision. No spec or physics production changed. Prior generated report artifacts retained in runs/rsi-integration/.
- Final current audit: 36 PASS / 1 FAIL / 1 INCOMPLETE / 8 NA. P2/P6/F1/F2/F3 PASS; T1 FAIL and T4 INCOMPLETE preserved. REPORT.md contains both diagnostic sessions and conclusions. Empty diff is explicitly explained as diagnosis-only.

## Limits

The state machine and tests establish bounded evidence handling, not general scientific reasoning accuracy. The real-case exercise demonstrates archival/report integration, not successful autonomous repair of T1/T4. In particular, historical g/observable interpretations in this CASE remain source-level scientific decisions: neither internal clean-limit agreement nor a derived upper-bound anchor alone proves them.

## Boundaries

Agent autonomously makes scoped software/procedure repairs in an isolated branch/CASE. Registered science inputs, degeneracy, model assumptions and adjudication semantics cannot be changed to obtain PASS. Unresolved physical disagreement remains reported. No background model runner is implied: autonomy is performed by the active agent reading the skill.
