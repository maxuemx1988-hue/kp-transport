# Webpage validation: local replays, held-out comparison and W2

This stage is **optional** (default `enabled: false` in `templates/spec/task.json`).
It applies only to measuring tasks (`ucf` or `conductance_curve`) that explicitly opt in
with `study.web_validation: {schema: 1, enabled: true}` **and** provide a valid webpage
reference group (`model_routing.acquisition.mode: structured_web` with verified
`sources/web-inputs-only.json` and `sources/web-input-receipt.json`). If no webpage
reference group is provided, if `enabled` is `false`, or if the webpage contains zero
validation cases (`SKIPPED_NO_WEB_CASES`), the module is skipped directly (`web_validate`
is omitted from the pipeline plan and `W2` evaluates to `NOT_APPLICABLE`). Pure derivation,
solver validation, disabled policies and historical policies without this child schema do
not require W2 or its result file. No historical task is rewritten to opt in.

## Timing and execution

Registration freezes the enabled policy, sample count (explicit `nconf`, otherwise
the current ensemble count), tolerances, caps and any reviewed protocol bindings.
It does **not** open reference curves. Once the current CASE has complete sealed
ensemble/statistics, `pipeline.py decide web_validate` captures the selected detail
page and a whitelist of its API protocol, generates and seals
`results/web-validation-plan.json`, and presents only the protocol plan to the
configured decision model. The stage approval hashes include the plan and snapshot.
`pipeline.py run web_validate --decision N` invokes the trusted local ensemble
producer independently for each executable case; it does not merely compare the
base CASE's existing W points. The Hamiltonian, physical fields, leads, g and
original measurements stay fixed. Each case has its own label, geometry, EF, grid,
immutable realization records and disjoint base/replay seeds. Geometry and controls
are an explicitly separate validation protocol, never rewritten into the main spec.

A case is one enclosing HTML card and its own h3, notes, primary table and nested
size/variance card. Neighboring EF, flux and beta branches cannot supply context.
Nested derived-variance tables are duplicate evidence, not new independent curves.
Page expressions and links are never executed or followed. Only the fixed detail
endpoint and fixed index API are fetched; redirects and linked papers are refused.
The captured dataset version must equal the input-only snapshot's version; a changed
dataset requires a fresh CASE.

## Actual supported adapter

The first adapter supports explicit W axes, scalar uniform disorder with the
solver's `[-W/2,W/2]` convention, explicit energy units/EF, exactly representable
orthogonal lattice extents and known open/periodic transverse boundaries. A page
using `[-W,W]` maps to twice the solver width (also converting energy units).
Fixed extents are retained; unknown layer mappings, nonorthogonal projections,
magnetic/symmetry branch controls, U/K0/v axes and missing protocols are recorded as
`NOT_COMPARABLE`, never replaced by full-site Anderson disorder or guessed inputs.

An independently reviewed input-side binding can certify branch, contact, basis and
physical equivalence for a particular case. `bindings[case_id]` contains `basis`,
`descriptor_sha256` (hash of `web_validation_source.domain(case)`) and
`physics_identity_sha256` (hash of params, basis, leads, disorder, transport_axis and
fields). The source/design decision must review this declaration; a hash is workflow
evidence, not a theorem or an external signature. Without a binding an executable
protocol still produces a local diagnostic replay, but agreement is
`NOT_COMPARABLE`. Bindings never override page values or change model parameters.

The policy's max_cases, max_replay_sites and max_samples bounds are mandatory;
replays must fit the original CASE's **remaining** budget. Cost scales as
`L * cross_section**3` both in the outer estimate and the ensemble pilot baseline.
Verified complete caches require no second solver run or full-cost reservation.
Stage overhead and unsuccessful staged invocation costs are accounted separately
from promoted ensemble time. Budget exhaustion preserves its explicit incomplete
outcome; it never adds a new allowance.

## Comparison and interpretation

Only after local samples are sealed does the comparator read expected ordinates.
It computes mean G, sample Var(G), DeltaG, deterministic IID bootstrap intervals,
absolute/relative residuals, units and explicit coverage of every listed case.
Zero references use `abs_tol + rel_tol*abs(reference)` without division by zero.
Declared but missing/nonfinite metrics, missing units and conflicting duplicate
tables are noncomparable. The variance unit is `(e²/h)²`; the amplitude and mean
unit is `e²/h`. Reference sampling and digitization errors may be unreported.
`AGREE` describes point estimates within registered margins, not a statistical
equivalence proof or admission of an entire material's UCF platform.

Execution (`COMPLETED`, `BUDGET_EXHAUSTED`), coverage and numeric agreement
(`AGREE`, `DISAGREE`, `NOT_COMPARABLE`) are separate. No executable case makes W2
INCOMPLETE. Partial coverage is printed and cannot be described as all cases
validated. `agreement_required:true` requires agreement of every case and declared
metric; otherwise missing reference protocol does not turn a diagnostic into a
scientific agreement claim. A required disagreement remains FAIL.

A verified `DISAGREE` automatically enters existing bounded RSI diagnosis even when
agreement is optional. The proposal receives the mismatch identity and allowed
independent discriminators, not reference ordinate values. A pending proposal stops
model2 fullflow for reviewed diagnostic commands and captured tests; generated code
and commands are never executed automatically. Existing limits remain three rounds,
two no-progress rounds, eight captured commands per round and one session hour.
W2 remains incomplete until an explicit diagnosis stop reason is archived. An
optional mismatch may then retain DISAGREE while workflow W2 passes; this does not
convert the scientific comparison to AGREE. Only independently demonstrated parser,
software or numerical defects may be corrected. No fitting of Hamiltonians,
windows, thresholds, seed selection or unsupported field branches is allowed.
Software changes that invalidate main numerical evidence require fresh production
calculations under the existing new-CASE/rerun rules.

## Evidence and offline audit

`results/web_validation/detail.html` and `protocol.json`, the sealed plan, each local
ensemble/immutable records and `results/web-validation.json` bind the selected
entry/version, base model/spec/task/statistics, validation code, sample schedule,
raw references and residual calculations. W2 checks producer seals and recomputes
every comparison from raw samples and the captured source. A missing plan, changed
sample or altered summary is a refusal; audit never fetches or recreates missing
evidence. The report renders the actual execution, agreement, coverage, cases,
intervals, tolerances and limitations from this result schema.

The website exposes readable protocols/tables but no discovered official run API.
These are **trusted local replays**, not official remote execution receipts.
The twelve-entry inventory fixture covers 33 series: W, U, K0 and v. It establishes
parser coverage, not twelve successful material calculations or scientific admission.
