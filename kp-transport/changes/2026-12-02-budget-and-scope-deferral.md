# Budget gate consistency and a structural deferral for model-only contracts

- id: CHG-20261202-budget-and-scope-deferral
- status: accepted (budget gate repair + new D1 rule; two frozen paper derivations now honestly FAIL)
- version: kp-transport 1.6.0
- target: `scripts/checks.py` (E3), `scripts/register.py` (freeze cap factor), `scripts/task_contract.py` (D1 `paper_scope_conflicts`), `templates/spec/task.json`, `SKILL.md`, `README.md`, `references/11`, `references/12`, `tests/test_task_contract.py`
- evidence: audit of kp-transport v1.5.0; `~/ucf/10.1007_s10825-014.0613-9/cases/armchair-derivation`; `~/ucf/10.1103_PhysRevB.111.214203/cases/fig3-feg`

## Cause

1. Budget semantics disagreed: `ensemble.budget_check` blocks when the pilot projects
   more than `total_cpuh * caps.factor`, but E3 accepted any measured wall up to a
   hardcoded `cap * 4`. With `caps.factor = 1` the run could pass E3 at four times the
   promised spend, so R6 was not actually enforced at completion.
2. The v1.5.0 fix only blocked a *registered* paper fluctuation anchor under a
   model-only mode. A contract could still avoid the anchor entirely and ship a
   `derivation` of a conductance/fluctuation paper with the headline result unmeasured.
3. Docs disagreed with the code: README still said "47 gates" (49), labelled the
   contract section "v1.3.0", described R7 as the old `(text, source, ledger_n)` form,
   and `references/11` called `iterate.py` "not a model runner" after `auto` was added.

## Repair

- `register._freeze` stores `budget_cap_factor`; E3 compares `wall <= cap * factor`
  (default 2.0 for legacy events), matching `ensemble.budget_check`.
- D1 gains `paper_scope_conflicts`: a `derivation`/`solver_validation` task whose
  source paper's `extracted.json` lists a transport-result claim (`plateau`, `delta_g`,
  `conductance`, `ucf`, `fluctuation`) must set a nonempty `task.deferred_to`. The
  template now ships the field; `references/12` documents it.
- Docs consolidated: gate count from `facts.py`; R7 is the schema-2 form;
  `references/11` describes `auto` as the single orchestration entrypoint that
  archives a proposal and never executes it; SKILL.md de-duplicated.

## Outcome / limits

- New D1 rule is structural (claim ids in `extracted.json`), not free-text matching.
- Two frozen model-only CASEs now FAIL D1 honestly and are **not** rewritten:
  `armchair-derivation` (Liu2014 plateau) and `fig3-feg` (paper `delta_G` anchor).
  The remedy is a fresh CASE with `deferred_to`, or a measuring CASE.
- Regression: `tests/test_task_contract.py` 10 passed; full suite 225 passed.
- Not addressed this round: mode split between `conductance_curve` and a dedicated
  fluctuation mode, `T3` vs a paper-plateau gate, and freezing lead/disorder/W-grid
  coverage explicitly (already hash-frozen via `model.yaml`, but not enumerated).
