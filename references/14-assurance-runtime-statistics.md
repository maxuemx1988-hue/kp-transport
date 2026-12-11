# Versioned diagnostics, runtime control, immutable records and uncertainty

The five Mira-inspired improvements use the existing CASE ledger and pipeline. New
task templates enable these fields in spec/task.json:

```json
{"assurance":{"schema":1,"diagnostics":true,"references":true,
              "runtime":true,"records":true,"statistics":true}}
```

These flags belong to the frozen task. Old CASEs are never edited or retroactively
given receipts. New physical producer changes invalidate stale outputs through the
existing physics hash; this is not permission to restamp old results.

## Diagnostic plans and assessments

RSI proposals retain problem/hypothesis/expected_effect/discriminator/scope/rollback/
evidence and add diagnostic with schema=1, symptom, affected_gate, experiment,
limitations, and at least two hypotheses. Each hypothesis has id, cause and
predicted_observation. Input files are copied to immutable, hash-pinned snapshots.

`iterate.py run --diagnostic --timeout SECONDS -- executable args...` executes
reviewed argv in runs/diagnostics/<id>, a CASE copy. Relative paths refer to that
copy. Original input changes after a proposal require a new diagnostic plan.
Diagnostic mode records changes to the original production tree; any such mutation
refuses the diagnostic as admissible supporting evidence. It is not an OS sandbox
and does not authorize arbitrary commands or protect external absolute paths.

An assessment note has schema=1, verdict (supports/rules_out/inconclusive),
hypothesis_id, command_events (ledger positions), observation, basis, limitations,
and next_action. Run `iterate.py assess --note FILE` before ending the round.
Failed/timed-out experiments can only be inconclusive. The runner stamps the input
snapshot into the assessment, and archive verification checks it against retained
snapshots, not today's possibly repaired source files.

Only after an assessment may the host run an explicitly reviewed post-diagnostic
repair/check using `iterate.py run --verification ...`. No model-generated command
is automatically executed. An assessment is interpretation-only, not a physical
measurement, production authorization or gate waiver. F4 verifies the archive.

## Reference provenance

reference_evidence.py supports analytic_limit, independent_solver,
independent_discretization, internal_identity, paper_numerical and qualitative_figure.
Records declare scope, assumptions, limitations, shared_components and a reference
self-validation method/residual/limit. Analytic records identify a derivation and
locator; paper references retain hashed source artifacts.

Q1/K1b on new enabled CASEs require independent executable reference evidence.
Primary and reference entrypoints and source hashes must differ, and both source
files must still match. The Kwant producer records its scattering-matrix unitarity
residual before the RGF comparison can serve as independent evidence. Both solvers
share the compiled model: this does not independently validate paper transcription.
Distinct identities are necessary metadata, not proof of algorithmic independence;
host review must check shared algorithms and assumptions. Internal identities and
qualitative figures cannot satisfy an independent solver gate or numerical paper
agreement. Source interpretation, T4 and T5 remain separate.

## Process supervision and transactional publication

Enabled runtime executes approved fixed pipeline commands in runs/staged/<id>.
The original CASE is held under an exclusive production lease. The child process
inherits the lease descriptor; if the supervisor dies, a live producer continues
holding the lease. stdout/stderr are files, not potentially unbounded pipes.

runs/executions/<id> retains argv, PID/process group and identities, timestamps,
timeout, exit status, log hashes and an immutable receipt. The supervisor kills
remaining group members after timeout or leader exit. Before retry, a missing
receipt triggers reconciliation: live groups block retry; a dead group is sealed
as supervisor_interrupted, with conservative elapsed-time accounting.

Crashed, timed-out or unsealed incomplete stages retain staged outputs and raw
checkpoints and publish only their execution failure receipt. A trusted script's
exit 1 is handled separately when a newly sealed complete scientific result (or a
complete source-linked report) explicitly refuses acceptance: it may be delivered
with disposition complete_refusal. Exit 1 alone is never sufficient; a traceback,
timeout or unsealed output prevents publication. This preserves a completed T4
FAIL as FAIL instead of hiding it as missing data. Model routing remains verifiable
while the physical gates and CLI keep their refusal; it is never promoted to PASS.

Promotion uses runs/publications/<id>/manifest.json with expected old/new hashes.
Files are replaced individually, the ledger last. This is a recoverable publication,
not a filesystem-wide atomic rename. D2 refuses prepared/publishing manifests.
After interruption use `pipeline.py --root CASE recover --run-id ID`; it verifies
the sealed successful receipt, stopped process group, source hashes and exact
ledger prefix before replay. Do not repair a partial publication by deleting files
or editing the ledger. Runtime defaults to a bounded one-hour child timeout;
`pipeline.py run PHASE --decision N --timeout SECONDS` sets an execution limit
within the registered scientific budget.

## Immutable realizations and restart

Enabled records write runs/ensembles/<generation>/manifest.json and one sealed JSON
per (disorder index, configuration). The generation binds model/physics hash,
geometry, EF, g, solver/eta, disorder specification, grid, sample count and seed.
Writes use exclusive atomic linking; partial temporary files never appear as samples.
A different generation never consumes old G values.

Ensemble solves save batches of at most 32 records. Restart loads only compatible
immutable records and solves missing keys. Failed staged runs' raw records may be
reused after exact-key/hash validation; they are not production evidence until a
successful phase aggregates and ledger-seals them. Duplicate/misplaced, corrupt or
conflicting records refuse aggregation and retain the offending path for review;
the code does not silently drop or keep the last row.

Final ensemble.json contains a record receipt binding the manifest, count, record
digest, seed sequence and exact G arrays. E1, T4 and plateau production independently
verify the aggregate against those records. The CASE ledger seals the final
aggregate; records are raw inputs, not a second mutable ledger. Failed
ensemble/sizes invocation time is included conservatively in the existing budget.

## Distribution-aware sampling uncertainty

Statistics policy lives in frozen thresholds.json under statistics:
schema=1, method=iid_percentile_bootstrap, resamples (1000–100000), seed (uint32),
and confidence (0.8–0.99). New defaults use 2000 resamples and 0.95 confidence.

stats.py plateau adds source-backed mean, variance and delta intervals; delta
bootstrap SEM; skewness/excess kurtosis; and ratios to a fixed registered expectation.
Resampling streams are independent per disorder strength, matching seed generation.
The window mean delta is bootstrapped jointly from those per-strength draws.
Bootstrap batching limits temporary memory. Gaussian sample-size recommendations
are not silently applied to heavy-tailed observations.

Peak output states the sampled argmax, ties, actual grid, neighboring sampled
bracket, boundary flag and bootstrap discrete argmax support. The support describes
resampled grid maximizers; it is not a continuous peak-position confidence interval
and cannot exclude an unobserved between-grid peak. A constant sample cannot prove
absence of rare events. Finite fourth moments or reliable tail coverage are not
guaranteed just because a bootstrap ran.

T1 recomputes uncertainty from the raw ensemble and frozen policy/window/expectation.
Reports label sampling intervals and unquantified systematics separately; dG_vs_W
shows percentile endpoints without changing the registered physical tolerances.
The older window delta_sem fallback was corrected to approximate error of delta,
rather than SEM of mean conductance. T4 retains its independent-geometry,
raw-ensemble bootstrap equivalence criterion and stays separate from T5.

Insufficient sampling precision does not trigger unregistered sample/grid/window
changes. It is reported with limitations; any future adaptive sampling policy
requires explicit preregistration. No new universal physics gate was invented.

## Validation

test_assurance.py covers falsifiable plans, archived input snapshots, isolated
commands, assessment integrity and independent reference provenance.
test_run_control.py covers timeout/descendant cleanup, leases, abandoned supervisors,
failed staging, recoverable publication, keyed records and real ensemble restart.
test_uncertainty.py covers fixed-stream reproducibility, heavy tails, repeated
Gaussian variance coverage, discrete/tied/boundary peaks, delta SEM and raw-source
recomputation. test_pipeline.py runs real routed derivation/report scripts both with
and without staged runtime.
