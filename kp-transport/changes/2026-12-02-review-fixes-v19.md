# Review fixes: machine-readable auto output, cumulative budget, claims and deferrals

- id: CHG-20261202-review-fixes-v19
- status: accepted (software regression checks; no physics rerun or legacy re-admission)
- version: kp-transport 1.9.0
- target: scripts/audit.py, iterate.py, task_contract.py, report.py, ledger.py, checks.py, ensemble.py; templates and references/08,11,12; regression tests
- validation: /public/home/maxue/RSI/kp-transport/work/review-fixes-v19/pytest.log

## Problems verified

- audit --auto --json printed two separate JSON objects; json.loads raised Extra data. Auto returned success even for model errors and could skip --complete-task validation when combined.
- E3 checked only the last ensemble event. Earlier ensemble wall_s fields are cumulative per artifact; naively summing checkpoints double counts resumed work.
- Model-only deferrals accepted arbitrary nonempty text. Claim detection inspected only human claim identifiers, and report.py did not render deferred_to.
- Model prompts contained evidence paths, not the contents needed by a model without filesystem tools.

## Changes

- Auto JSON is one envelope with audit/auto members. Plain --json retains its schema. Auto errors/limits/stopped sessions return nonzero; task_complete/continue_pipeline/proposal_archived/finish_round return zero. Reject --auto combined with --target, --complete-task or --next. iterate auto uses the same exit mapping.
- New ensemble events carry incremental run_wall_s. E3 and preflight share ledger.ensemble_wall_s, summing invocation costs across artifacts. Legacy cumulative checkpoints contribute only their increase; decreasing counters or changed code/model/lead generation begin a new run. Preflight includes existing consumption.
- Structured extracted claim kind/metric/operation is preferred. Legacy entries without kind scan claim/quote/value, including Greek delta notation. Explicit method/input kinds avoid keyword false positives. Source extraction review remains required; no gate can discover a source claim never extracted.
- deferred_to resolves relative to the containing project root (or standalone CASE). Reject absolute/traversal/self/missing/draft/model-only targets; require a ready schema-1 measuring target. Reports render deferred_to via Num provenance. A valid reference assigns work, not completion of that work.
- Auto prompts include bounded structured summaries + hashes from allowlisted spec/result files and recent ledger entries. Large arrays and strings mark truncation. Config/key paths are excluded. Existing proposal/command separation stays intact.

## Validation

- Full suite: 244 passed in 301.56 s (log above).
- Targeted contract/automation/report regression: 42 passed before final full run.
- git diff --check and py_compile passed; facts.py reports VERSION/SKILL.md both 1.9.0, 49 gates.
- Actual audit --auto --json --no-write on fig3-feg-ucf parsed as a single object before producer changes; action task_complete and model_called=false. Subsequent checks used mocks, no network requests.
- Existing PRB111 ledgers verify. E3 counts all ensemble artifacts; current code fingerprint differs after ensemble.py instrumentation, so P6 honestly marks old results stale. Do not restamp old results or rewrite historical ledgers.

## Limits

The historical total_cpuh field and pilot projection currently measure elapsed wall hours, not process CPU time under joblib parallelism. This is now explicit in the gate reference. Legacy fresh restarts whose counter exactly matches the prior elapsed time cannot be distinguished reliably; new incremental events resolve this prospectively. No new CASE, physical calculation, model failover, commit or deployment was performed in this review-fix round.
