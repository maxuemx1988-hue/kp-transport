# Task contracts, final acceptance and exact numeric provenance

## v2.8 objective policy: UCF platform first, paper comparison optional

For a new contract with `study.objective: ucf_platform`, source origin (paper/web/textbook/own)
does not choose the task objective. `study.paper_comparison` is an independent explicit switch.
The primary observable is the mean of per-disorder `Var(G)` in `(e²/h)²`; `ΔG` remains a distinct
reported quantity in `e²/h`. Window plateau flatness and size convergence are tested on variance,
with separate preregistered tolerances and raw-sample bootstrap intervals. No conversion by squaring
the average `ΔG` is allowed.

Absolute starting L/W/H values are optional. Auto planning requires a declared physical
`[transport, transverse...]` ratio, transport and transverse axis mapping, lattice constants, boundary
condition and any truly fixed dimensions. Before registration approval, `study.plan` integerizes
a 2D/3D baseline under the resource cap and principal-layer period, records the geometry and ratio error,
then the already-frozen internal ladder scales every modeled spatial dimension. Fixed physical layers,
contacts and boundary constraints must not be scaled away. Explicit geometry remains valid. Missing
shape ratios or unresolved solver geometry is a preflight block, not a reason to reuse template sizes.

Platform completion additionally requires independent U1 evidence: variance flatness, finite positive
bootstrap confidence interval within the frozen relative-width bound, and registered conductance between
the minimum metallic threshold and fraction of clean channel capacity. The same regime evaluator also
requires a source-sealed fixed-width Ohmic length diagnostic with a positive bootstrap slope interval and
a bounded Drude scale proxy. It is a finite-length operational check, not a microscopic diffusion theorem.
T4 remains a distinct fixed-shape variance convergence study. The scalar quasi-1D `2/(15 beta)` theory and Wigner-Dyson
checks are optional unless `study.theory.required`; square/non-quasi-1D output can be a numerical platform
without claiming universal theory. Multi-block or channel degeneracy predictions remain NA unless a
positive variance covariance factor, derivation and source are explicitly registered. Never infer a blanket
`sqrt(g)` law. Paper anchors require paper comparison and same-operation evidence; disabling comparison
while retaining a paper UCF anchor is a contract conflict.

When the disorder plateau is unknown, `window_selection.py` selects from an independent producer-sealed
exploration CASE, snapshots its raw samples and ledger, and freezes the deterministic selection receipt
before collecting confirmation samples. U1 rechecks the rule and requires disjoint exploration/confirmation
seeds. An a priori window instead needs explicit `window_selection.kind: preregistered` and a basis.
Neither route searches the confirmation data. Full interfaces and limitations are in [the v2.8 objective protocol](15-ucf-platform-objective.md).

Structured web intake (`scripts/web_inputs.py`) is a separate acquisition path for the validation endpoint.
It stores only a hash-pinned snapshot of whitelisted webpage input-parameter rows and Hamiltonian text; it
never follows source links, opens papers, or imports review/quality/expected-output fields. Hamiltonian text
is untrusted archived data and is never evaluated. The receipt substitutes for OCR acquisition only; model
source/design decisions, registration, and D2 remain mandatory. Existing registered CASE inputs and ledgers
are immutable.

## 1. Task contract, before registration

Every new CASE has `spec/task.json`, schema 1. `init.py` creates a **draft** that
cannot register. Reconcile the original user request before setting status ready;
a reversible initial diagnostic is not permission to redefine the final goal.

Modes: `derivation`, `solver_validation`, `conductance_curve`, `ucf`. Each mode has
non-removable minimum scientific checks and output artifacts in task_contract.py.
Additional files are added in deliverables; a mode cannot disable its own checks.
`scope_basis` explains the scope interpretation and exclusions to the user.

### Choose the mode from the requested objective; preserve explicit paper promises

The skill computes **conductance and conductance fluctuations**. A paper model's origin does not force
paper reproduction: a new explicit `study` may choose a platform or model-validation objective. A contract
that explicitly promises a paper transport result must measure it or name the responsible CASE; it cannot
silently narrow that promise to a derivation.

Hard rule (gate D1, `_preregistration_conflicts`): if `spec/anchors.json` contains a
`kind: paper` anchor on a fluctuation metric (`delta_G`, `G_mean_min`, `best_beta`,
`delta_G_ef_sweep_*`), the task mode must be `conductance_curve` or `ucf`. A
`derivation`/`solver_validation` contract that preregisters the paper's `Delta_G` (or whose
`excluded` text denies UCF/`Delta_G`/plateau) fails validation. Fix it by choosing the
measuring mode or by moving the paper anchor to a fresh CASE -- never by deleting the anchor.

Second rule (`completion`): in a measuring mode, a plateau window with a numeric
`expect.delta_G` forces `T1` (flatness) into the completion gate set as a **PASS** gate
(whatever the mode and whether or not the source is a paper), because registering a
numeric plateau expectation *is* a fluctuation claim. A registered `kind: paper`
fluctuation anchor additionally forces `A1-A4` (the anchor was actually compared). So a
`conductance_curve` CASE cannot report COMPLETE while silently skipping the fluctuation
it registered.

A new `ucf_platform` task does not require quasi-1D R2 or paper A1-A4 by default; it requires T1 variance-flatness, T2 explicit transport-range evidence, T4 variance convergence and U1 variance/precision acceptance. The older unqualified `ucf` contract remains in effect when `study` is absent (historical compatibility), and paper reproduction continues to require source-backed anchors/comparisons when explicitly requested.

When a model-only (`derivation`/`solver_validation`) CASE extracts a transport claim,
D1 requires `deferred_to` to reference an existing, schema-1 ready measuring CASE.
The reference is relative to the containing project root (or standalone CASE);
absolute paths, `..`, self references and model-only/draft targets are rejected.
For example `cases/measurement` may name a sibling branch. REPORT.md renders this
reference through the same provenance mechanism as other task fields. A deferral
names responsible work; it does not prove that the referenced measurement is complete.

New `spec/extracted.json.items` should classify each claim explicitly:

```json
{"claim":"Fig 3 theory line (a)", "kind":"transport_fluctuation",
 "metric":"delta_G", "operation":"delta_G.disorder_ensemble_fixed_EF",
 "quote":"verbatim source text", "locator":"Fig. 3", "value":0.390}
```

Recognized transport kinds are `transport`, `transport_fluctuation`, `conductance`,
`fluctuation`, and `ucf`; known fluctuation metrics/operations also identify a result.
Explicit input/method claims can use `kind: input` or `kind: method`. Legacy items
without kind retain a best-effort fallback scanning claim, quote and value (including
Greek delta notation). This cannot detect results omitted from the paper extraction;
source review must still ensure all requested claims were extracted.

```json
{
  "schema": 1,
  "status": "ready",
  "mode": "solver_validation",
  "request": "The original user request, without rewriting its scope",
  "objective": "Specific measurable checks and intended claim",
  "scope_basis": "Why this scope satisfies the request; diagnostic restrictions explicit",
  "deferred_to": "cases/<branch-that-measures-it>",
  "coverage": [{
    "id": "main",
    "conditions": [
      {"path": ["targets", "geometry"], "equals": {"label":"L24W4x4","L":24,"W":[4,4],"transverse_bc":"open"}},
      {"path": ["targets", "energies"], "equals": {"EF":0.5,"unit":"model","role":"declared"}},
      {"path": ["hamiltonian", "params"], "equals": {"M0":{"value":-0.4,"unit":"model","source":"paper"}}}
    ]
  }],
  "deliverables": ["results/clean.json"],
  "excluded": ["No UCF amplitude from a diagnostic geometry"]
}
```

The example conditions must be replaced with exact full dictionaries from the
CASE's model.yaml. They freeze parameter/EF/geometry coverage. For a parameter
sweep, create named CASE contracts or explicitly requested scan artifacts; one
representative point cannot silently count for a whole requested parameter set.
Multi-CASE projects must enumerate all requested branches in root `project.json`,
schema/status/request/objective/scope_basis plus `cases: [{id, root}]`. Prepare
each ready CASE task first, then run `task_contract.py --project ROOT
--register-project` **before** CASE registration. It seals project.json and all
CASE task hashes in the project ledger. `task_contract.py --project ROOT` checks
that the CASE set was not reduced, each CASE task is complete, and root REPORT.md
exists. Changing the project/CASE set requires a new project; legacy work is not
retroactively registered. CASE completion alone is not proof of project coverage.

Project/CASE directory naming (SKILL.md §1, `references/02-spec-format.md`): one
paper = one project root, placed under `/public/home/maxue/ucf/` unless the task
gives another root. The root directory name uses the paper **DOI** first (`/` ->
`_`, e.g. `10.1103/PhysRevB.96.134201` -> `10.1103_PhysRevB.96.134201`), or the
**literature title** when the paper has no DOI. Branch CASEs live under
`cases/<branch>/` and do not repeat the DOI. An existing directory is never
overwritten or rewritten: a new contract version goes into a new CASE subdirectory
and the old CASE stays as INCOMPLETE history.

D1 verifies schema, ready status, condition consistency and registered task hash.
Registration freezes task.json. Scope changes require a fresh CASE; --force and
--amend cannot replace the frozen task. Legacy CASEs without a contract are
INCOMPLETE, not silently migrated. Do not edit historical scientific inputs.

A diagnostic solver task can have empty plateau/sizes lists. Every measuring task
(`conductance_curve` and `ucf`) must preregister at least four model-derived internal
fixed-aspect geometries; paper size evidence is not a prerequisite. `size_protocol.py
--generate-internal` generates the default ladder before registration. G3 validates
that ladder; T4 is mandatory and tests internal convergence. T5 is a separate paper
curve comparison, NA only when no paper curve is claimed and INCOMPLETE when a paper
comparison is declared but lacks numerical evidence. Paper data never substitutes
for internal convergence. See references/06. T1/T2/R2 remain required by ucf mode.

For new CASEs, templates enable `assurance: {schema: 1, diagnostics: true, references: true}`. The RSI proposal then carries competing hypotheses and predicted observations; captured diagnostic commands run only in an isolated CASE clone and receive an explicit reviewed assessment. Diagnostic evidence is interpretation-only and cannot satisfy production gates. Independent backend evidence records executable identities, hashes, shared components, scope, assumptions, limitations and a self-validation residual. Legacy CASEs remain unchanged and are not retroactively restamped.

New task templates set `model_routing: {required: true, pdf_required: true}`. Use
pipeline.py OCR/source/design/decide/run, as specified in references/11. Source/design
model-1 decisions precede registration; every numerical phase execution and output
hash is linked to a model-1 approval. PDF pages must have configured image-OCR receipts.
D2 is mandatory at task completion. Old CASEs without model-routing history stay
INCOMPLETE; do not insert retrospective receipts or edit their frozen contract. Synthetic
non-PDF tests may explicitly set pdf_required=false; that is not permission to bypass
OCR for a paper. Setting routing off cannot complete a full-flow task because D2 fails.

For a structured validation webpage, `model_routing.acquisition.mode: structured_web` plus a
receipt revalidated against the archived `sources/web-inputs-only.json` snapshot substitutes only
for PDF OCR acquisition when no PDF exists. A present PDF retains full OCR coverage. It does not
bypass model-1 source/design decisions, spec registration, or D2.

## 2. Entry versus completion

- `audit.py --target clean --entry`: checks stages strictly before clean.
- `audit.py --target report`: final full-pipeline acceptance, including **every**
  report-stage gate F1/F2/F3/F4/F5/W1 (not merely the earlier stages).
- `audit.py --complete-task`: acceptance against the frozen task mode, mandatory
  process/output checks and requested files. Diagnostics may finish their own
  scope without claiming a UCF plateau or hiding unrelated failing diagnostic
  data. A solver-validation contract requires a successful independent backend;
  BLOCKED_ENV is not successful solver validation.

Never describe an entry check as final acceptance. The full audit table retains
all statuses even where the task's explicitly narrower mode does not request a
scientific claim. Reports can be rendered while incomplete, but output failures
return a nonzero exit code. F2 compares rendered gate statuses with the stored
snapshot and fresh independent gate evaluations; code presence alone is not PASS.

When normal-state wire analysis is enabled, completion additionally requires B4/K3
PASS and F5 requires both subbands.png and quantized_conductance.png, even if a task's
file list omits the staircase. Separate leads change the validation scope, not the
figure requirement: validate an explicitly labelled matched-lead auxiliary and record
the actual clean contact sweep separately in wire.json. Never change the frozen spec
or present auxiliary G(E) as the paper contact's conductance. K1/K1b keep their actual
device meaning. Legacy contact wire.json with empty staircase arrays must be recomputed,
not silently exempted. BdG normal-state staircase remains inapplicable (V1 applies).

## 2b. One standard figure per PNG

Standard figures are delivered as **one plot per PNG file** under the CASE
`figures/` directory, named exactly as listed in SKILL.md and FIGURE_SOURCES
(`subbands.png`, `quantized_conductance.png`, `G_vs_W.png`, `dG_vs_W.png`,
`dG_vs_G.png`, `wigner_ps.png`, `scaling.png`, `dos.png`, `localization.png`,
`scan.png`, `te_clean.png`). A plot with two panels produces two files.

Forbidden as delivery: contact sheets, montages, grids of subplots, composites,
and any aggregate saved under a standard figure name. F5 fails when a standard
file is missing, changed, unembedded, or when `figures/` contains a PNG that is
not in the registry (an unregistered/montage file).

A project-level overview or index image is an optional extra, never a delivery
substitute: put it under the project `reports/` (for example
`reports/figures-index/`), give it a name that no standard figure uses, and label
it as an auxiliary index. Never write an aggregate to a CASE `figures/` path and
never reuse a standard figure filename for it. Reports must embed the individual
per-CASE PNGs; an index image does not satisfy F5.

## 3. Exact per-occurrence provenance

New registration events contain input_artifacts (path -> sha256). Producer ledger
append seals result bytes using artifact_file/artifact_sha256 at production time.
Report rendering never adds missing producer seals to historical files.

Use `provenance.Num.at(source, json_path, format)` in templates, for example:

```python
n.at('results/clean.json', ['rows', 0, 'T_model'], '.6g')
```

Every rendered field records exact JSON/YAML path, value/type, format, source
hash, ledger event number/hash and source seal. Structured objects expand to
individual leaf occurrences. The report uses invisible HTML comments to bind
each visible numeric/text occurrence to its registry item; this prevents a
registered value elsewhere in the report from excusing an uncited repeated value.

F1/F3 independently verify these bindings, numeric formatting, report bytes and
ledger chain. Missing/duplicated spans, changed integers/floats/fields/files,
wrong events and late restamping fail. Identical values do not infer a source.
Raw process metadata is restricted to the iteration archive and reconstructed
from the cited immutable event; it cannot bypass physical field provenance.
Headings, paths/code identifiers and units are structural, not measured numbers.

Schema-1 numbers.json and unsealed historical results **do not pass** schema-2
verification merely because their displayed values match. Regenerate in a fresh
CASE or keep the legacy limitation explicit. No history rewriting or retrospective
producer-event invention is an allowed migration.

The stricter output rules can turn historical green F gates red: that means the
old evidence does not meet the new contract, not that the physical value changed.

### Theory controls versus registered expectations

A pure analytic/RMT prediction is not a paper-side numerical result. It must not be
registered in `spec/anchors.json` as a `theory` expectation. New CASE registration
rejects `kind: theory` there. Put it in `spec/theory_controls.json` with `kind: theory`,
`source`, `derivation`, `definition`, and an explicit role such as `falsifier`. The
control may be rendered and compared diagnostically, but it cannot make a paper anchor
agree, cannot be counted as a paper claim, and cannot by itself satisfy task completion.
For Liu2014, `sqrt(2/(15*beta))=0.3651` belongs in this control file, not in the
registered paper expectations. Existing frozen CASEs are not rewritten; they remain
historical and are marked for migration/stale review under the new rule.
