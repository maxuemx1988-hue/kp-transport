# Agent-driven automatic correction and iteration

## Who executes

The active agent follows this protocol automatically during a kp-transport task.
It sends task evidence/context to the default model `deepseek-v4.1-flash` through
`scripts/model_call.py`, then executes and verifies bounded proposed repairs.
`iterate.py auto` is the single orchestration entrypoint: it enters/resumes the
archive session and calls the model, but it only *archives* the returned proposal
(`begin`); it never executes a proposed command or patch. Model output is a
proposal, never automatically executed.

## Full-flow model decision entrypoint

For new CASEs, `assurance: {schema: 1, diagnostics: true, references: true}` enables the structured RSI and reference-provenance contracts. Diagnostic commands run in a CASE clone under `runs/diagnostics`; their results cannot be sealed as production evidence. New independent-backend gates require source-hashed implementation identities and reference self-validation. Legacy CASEs are not retroactively stamped.

The current fallback self-iteration uses an independent configured model state. All main phases use model 1 from the shared key file through pipeline.py. The numerical
scripts still perform the actual solves; the model interprets source evidence,
proposes modeling/spec/code choices, authorizes phases and interprets results.

```bash
S=~/.pi/agent/skills/kp-transport/scripts
python3 "$S/init.py" --into "$CASE"
# Copy the source PDF into CASE/sources; no key/config in CASE.
python3 "$S/pipeline.py" --root "$CASE" ocr --pdf sources/paper.pdf  # all pages
python3 "$S/pipeline.py" --root "$CASE" decide source
python3 "$S/pipeline.py" --root "$CASE" decide design --context sources/request.md
# Host implements/reviews the model's plan, fills the frozen task/spec, then:
python3 "$S/pipeline.py" --root "$CASE" decide register
python3 "$S/pipeline.py" --root "$CASE" run register --decision N
# For build/symmetry/wire/clean/backend/ensemble/stats/sizes/rmt/wd/anchors/report
# and enabled optional analyses: decide PHASE -> review -> run PHASE --decision N.
python3 "$S/pipeline.py" --root "$CASE" status
python3 "$S/audit.py" --root "$CASE" --complete-task
```

N is the actual decision ledger position, never a handwritten approval. Input/evidence
hashes expire an approval after changes. run executes only a fixed script allowlist,
not model-generated commands. Source/design decisions must precede computations.
D2 requires configured OCR page coverage, model-1 receipts and execution/output hashes;
old CASEs without them remain INCOMPLETE. The main pipeline never uses model 2;
iteration fallback state is separate. A model decision does not waive physical gates,
user scope, compute budgets or review of changes. This protocol does not reconfigure
the host Pi session model.

## Model routing and failover

Read configuration locally from `/public/home/maxue/RSI/kp-transport/key`. The file
accepts `Base URL: ...`, `API Key: ...`, `model 1: deepseek-v4.1-flash`, and
`model 2: gpt-6.1-sol` (ASCII or Chinese colons). Never put the key in messages,
CASE archives, command arguments or source control. `--check-config` validates
locally without exposing credentials or making a provider request. Missing keys
are a configuration block, not a connection failure.

For each iteration session, create a private working directory outside the CASE
and use one persistent state path for every model call in that session. Build a
JSON array of OpenAI-compatible messages containing the applicable skill rules,
current audit, concise evidence, past actions and verified results. Include the
conversation/iteration history on each request, including after failover: routing
state deliberately stores neither prompts nor responses. Ask for a concise
hypothesis, discriminator or patch proposal, not hidden deliberation.

```bash
S=~/.pi/agent/skills/kp-transport/scripts
python3 "$S/model_call.py" --check-config
# WORK is a private working directory for this iteration session, outside CASE.
python3 "$S/model_call.py" --messages "$WORK/messages.json" \
  --state "$WORK/model-state.json"
```

The client posts to `<Base URL>/chat/completions` with `stream: false` and an
explicit output cap (`max_tokens`, default 4096). Per-attempt socket timeout is
180 seconds by default: the gateway has been observed to delay even a short
request for more than 60 seconds. Optional config lines `Timeout: 180` and
`Max Tokens: 4096`, or CLI `--timeout` / `--max-tokens`, override these defaults.
The timeout is a socket inactivity timeout, not a total wall-clock budget; long
commands should run asynchronously with bounded monitoring by the host agent.
Truncated responses (`finish_reason=length`) are explicitly rejected; increase
the output cap or split the request rather than accepting a partial answer.
Connection diagnostics record sanitized timeout/DNS/read categories and elapsed
time, never raw server bodies or exception messages. Raw gateway fields such as
`modelKey` and hidden reasoning are not included in CLI output.

In iteration mode, model 1 is retried once; after two consecutive failed attempts,
model 2 receives the same evidence/history and stays selected for the session.
Count DNS/connect/TLS/read failures, timeouts, HTTP 408/429/5xx, truncated outputs,
empty/malformed replies and schema-invalid proposals. A valid primary proposal resets
the counter. Authentication/configuration failures stop without substitution.
Physical gate FAIL and failed verification commands are diagnostic evidence, not
model-call failure. One invocation has at most two primary attempts and one fallback;
a failing fallback stops and remains selected. Main-flow mode allows no substitution. Image-OCR has its own configured fallback
route and never uses the iteration model. Never replace a failed configured model by
the host agent or reset state to evade the bound.

Stdout is JSON with the actual requested model, content, usage and fallback flag.
The state file records models, connection-failure counts and sanitized attempt
statuses, never credentials or prompt/response bodies. Keep context and response
artifacts private. Record the selected model, failover event and concise proposal
in existing iteration notes where relevant; all tool execution, gate decisions,
round limits and physical verification continue through the existing protocol.
Do not stop at a red report if a cheap, authorized discriminator or software fix
is available. Do not ask for permission for routine reversible implementation
repairs within the requested task. Scientific input/registration decisions remain
subject to the original CASE rules and the user's explicit authorization.

## PDF / image OCR

Use the independent OCR route for visual parsing of PDF page images, scans, formulas,
tables and figure captions. The shared local config accepts
`image ocr model 1: kimi-k3` and `image ocr model 2: gemini-3.8-flash`; the old
single `image ocr model` field remains compatible and defaults to `kimi-k3`, with
`gemini-3.8-flash` as fallback. OCR uses its own bounded primary/fallback state:
empty, malformed, truncated, connection, 408/429 and 5xx failures get two primary
attempts before switching to OCR model 2. Authentication and malformed-request
errors (401/403/400) do not fail over; a missing model route (404) may switch to
the configured OCR alternative. It never substitutes the iteration model. Use a distinct OCR state
path and record the actual model in every page receipt.

Render the selected PDF pages to PNG/JPEG with an available PDF renderer, retaining
page numbers and crop coordinates. If no renderer is installed, report that
dependency rather than pretending the PDF was inspected. Local text-layer
extraction is allowed; visual recognition uses the configured OCR model. Build
`ocr-messages.json` as an OpenAI-compatible multimodal message array, for example:

```json
[{"role":"user","content":[
  {"type":"text","text":"Transcribe this paper page faithfully. Preserve equations, subscripts, superscripts, units and table columns; mark illegible text instead of guessing."},
  {"type":"image_url","image_url":{"url":"data:image/png;base64,<base64 page image>"}}
]}]
```

```bash
python3 "$S/model_call.py" --task image-ocr \
  --messages "$WORK/ocr-messages.json" --state "$WORK/ocr-state.json" --max-tokens 4096
```

For Kimi OCR, the CLI sends `thinking: {type: disabled}` to reserve output for
the transcription; the Gemini fallback does not receive this Kimi-specific field.
Start with a single page or verified crop; split dense pages when needed and retain
the page/crop locator. Do not recover an empty final answer by exposing
`reasoning_content`.

The URL must contain real image data or an accessible image URL, not a local PDF
path. Keep page images, locators and original OCR output as source evidence.
Verify transcription against the image before promoting quotes/values to
`spec/extracted.json`; model output alone does not establish a verified citation.
Never put API keys in multimodal messages or OCR artifacts.

## Reference evidence and independence

Reference records are assurance evidence, not a second truth source. New tasks may enable the versioned `assurance.references` contract. Record class, scope, assumptions, limitations, shared components, source/code hashes, and self-validation method/residual. Supported classes are analytic limits, independently implemented solvers/discretizations, internal identities, source-backed numerical paper data, and qualitative figure evidence. Only two executable implementations with distinct entrypoints and source hashes can satisfy an independent-solver gate. Internal identities and qualitative plots do not satisfy independent backend validation or quantitative paper agreement. Validate the reference itself before using it as an oracle; failed, missing or out-of-domain reference evidence cannot condemn the primary solver. Historical CASEs remain unchanged and are not retroactively stamped. Implementation details live in `scripts/reference_evidence.py` and its tests.
Use `python3 scripts/audit.py --root CASE --auto` (equivalently `iterate.py --root
CASE auto`) at CASE entry and after each failed audit. This command runs `enter`,
starts/resumes only an eligible session, and when reached blockers exist requests
one concise JSON proposal from the configured iteration model via the same
persistent model state in a private working directory outside the CASE. It
archives the proposal through `begin` and returns; it **never executes
model-suggested commands or patches**. If `task_contract.completion()` already
holds for the frozen task, it returns `task_complete` and calls no model -- report
stage INCOMPLETE gates that the task mode does not require must not open a session.
The active agent must review the proposal, execute a cheap authorized discriminator
through `iterate.py run`, then apply/verify any permitted repair and close the
round. Missing configuration, stopped sessions, pending rounds, and exhausted
budgets are explicit non-call outcomes. Do not create a new model state path during
a session. The agent still owns scientific judgment and final audit/report checks.

`audit --auto --json` emits one object `{\"audit\": ..., \"auto\": ...}`; regular
`audit --json` keeps its existing schema. Do not combine `--auto` with `--target`,
`--complete-task`, or `--next`. Exit zero means progression (`continue_pipeline`,
`task_complete`, `finish_round`, `proposal_archived`); model/config errors, invalid
proposals, stopped sessions and exhausted limits return nonzero. A proposal is not
scientific acceptance. Prompts include bounded JSON/YAML summaries and source hashes
from the allowlisted CASE evidence files (recent ledger events, anchors, window,
extracted quotes and relevant results); truncation is explicit. Never add keys/config
files to that allowlist.

## Task loop

1. Retrieve relevant long-term memory (default `~/RSI/kp-transport/memory/INDEX.md`,
   if available). Verify applicability and paper evidence; memory is not authority.
2. Run current `audit.py --json --no-write`; read relevant results/spec/ledger and
   original paper. Before freezing copied inputs, reconcile all dependent fields:
   actual device L/W and label, plateau.geometry/window/basis/operation, size rungs,
   source citations/units/g, and budget measurement geometry. A correct hash only
   proves unchanged bytes, not correct initial metadata. `register.py` and G3 share
   deterministic geometry/window checks, but source/operation/budget applicability
   still require agent review. Do not inspect only the already-red gates.
   Classify each issue: software defect, configuration mismatch, environment,
   missing evidence/budget, or possible physical disagreement.
3. Run `iterate.py --root CASE auto` at task entry and after a failed audit.
   It automatically starts/resumes an eligible session and asks the configured
   model for one proposal only when reached FAIL/BLOCKED gates exist (or a report
   has missing evidence). The proposal is archived automatically; no proposed
   command or patch is executed. Routine pipeline progress is left alone and a
   stopped session is never silently reopened. Default limits: three proposed
   rounds, two consecutive no-progress/reverted rounds. Also obey the CASE budget.
4. Review the archived proposal, then before changing anything run the cheapest
   decisive discriminator and preserve a falsifiable hypothesis, expected effect,
   affected scope and rollback. Root cause remains hypothetical until supported.
5. Run the cheapest decisive experiment through `iterate.py run --timeout SECONDS
   -- executable args...`. Commands are direct argv (no implicit shell), chosen by
   the agent within task authorization, not read from a note. It captures stdout,
   stderr, elapsed time, timeout and exit code in a ledger-pinned JSON artifact.
   If supported, make the smallest coherent repair in an isolated CASE/worktree/
   branch. Related implementation and test files may change together. The archive
   snapshots CASE spec and skill source/tests/docs/templates and automatically
   computes the complete before/after diff for that declared capture scope.
6. Run targeted tests and relevant regression; physical producer/statistics/gate
   changes also need independent analytic/backend checks and handling of stale
   results. Record changed numerical values with sources; scientific outputs
   must still be generated through the pipeline, never edited by hand.
7. End the round with the observed effect, attribution confidence, verification,
   remaining limitations, retained/reverted action and fresh audit snapshot.
   New sessions require machine-captured execution before end; `improved` also
   requires a successful check for the current source snapshot, not a pre-edit
   test. This records execution, not scientific truth or test adequacy. Exact
   duplicate hypothesis/discriminator/evidence/source attempts are refused across
   sessions; present genuinely new evidence rather than replaying the same round.
   If the hypothesis fails, revert only your own change and record the rejection.
8. Before delivery, run report.py with its default figure generation. Inspect
   reports/figures.json and reports/figure_check.json: every available result
   needs its standard images, with readable PNGs and matching image/data/code
   hashes. --no-figures may only reuse a verified complete set; it must not
   bypass missing images. MISSING_DATA and NOT_REQUESTED explain absent analyses
   as one plot per PNG with the exact listed names; a montage, contact sheet or
   other composite is not a deliverable, and an unregistered PNG in the CASE
   figures directory fails F5. Project-level index images stay under reports/ and
   never reuse a standard figure name. F5 recomputes
   this check during audit, including report image links; saved PASS is not
   sufficient. Custom summary images do not replace the per-CASE standard set.
   Deliver per-CASE REPORT.md, number registry, gates and iteration archive;
   multi-CASE DOI projects also need a top-level REPORT.md linking the complete
   reports, derivation and figures with source/ledger mappings for summary values.
9. Repeat on new evidence, within limits. Stop on one of the conditions below,
   archive the conclusion, generate REPORT.md, then audit the generated report.
   If that audit exposes a new software/report defect, open a bounded continuation
   session rather than claiming completion. Update memory after verified lessons.

## Stops and what they mean

| reason | Use when | Required final explanation |
|---|---|---|
| `expected` | Required evidence and gates PASS/NA | What expectations were checked, where evidence is stored |
| `within_tolerance` | Same plus comparison lies within previously registered tolerances | Exact anchor/operation, uncertainty and registered tolerance; never invent a new tolerance |
| `cannot_attribute` | Plausible causes remain, available cheap discriminators exhausted | Tested/rejected hypotheses, remaining alternatives, cheapest next experiment |
| `no_progress` | Repeated rounds produce no useful evidence or repair | What was attempted, reverted and why another identical run would not help |
| `budget_exhausted` | Iteration/compute/time budget is reached or gate refuses more compute | Missing evidence and cost/conditions of a future run |
| `needs_scientific_decision` | Resolving it requires a change to scientific commitments or source interpretation | Proposed options, source conflict and exact decision needed |

Stopping is not admission. FAIL/INCOMPLETE remain visible. An acceptable discrepancy
can be described only under a preregistered tolerance or an explicit user decision;
it cannot be implemented by silently changing the acceptance criterion. A theory
outside its domain is NA with reasons, not evidence of agreement or falsification.
The CLI refuses `expected/within_tolerance` with any unresolved gate, including
report-stage gates. A narrower deliverable can still be described as partially
supported in the conclusion while the overall CASE remains refused.

## Forbidden shortcuts

- Do not tune `g`, geometry, Hamiltonian, symmetry, anchors, window, thresholds or
  budgets to chase PASS. Establish changes from paper/independent evidence;
  registered inputs requiring change go into a fresh CASE, preserving old history.
- A source ambiguity needing scientific judgment is a stopping reason unless
  already resolved by the user's authorization or decisive independent evidence.
- Do not modify gate semantics or the sole test oracle to validate the same patch.
  Add an independent regression/discriminator and document the contract change.
- Do not overwrite production artifacts with pilot/local script data, restamp
  stale results, edit ledger history, or rewrite a rejected hypothesis as a prediction.
- No indiscriminate rollback (`git reset --hard`, deletion of user work). Preserve
  failed attempts and their evidence. No infinite retries or background waits.

## Archival commands

`iterate.py` stores events in the existing CASE `reports/ledger.jsonl`; evidence
copies go into `reports/iterations/` with sha256 links. No second ledger or gate
registry is introduced. The caller runs experiments separately and captures logs;
the archive CLI never executes commands from a JSON note. New schema sessions use
`run` to capture explicit commands. Maximum eight commands per round and one hour
of captured wall time per session (each command at most one hour); these caps are
independent of and do not replace registered physical compute limits. Interrupted
commands leave the round open, so F4 remains INCOMPLETE; diagnose and capture a
retry or failure before closing. The runner is not a sandbox and cannot authorize
commands or police external side effects.

```bash
S=~/.pi/agent/skills/kp-transport/scripts
python3 "$S/iterate.py" --root "$CASE" start --max-rounds 3 --no-progress-limit 2
python3 "$S/iterate.py" --root "$CASE" begin --note proposal.json
# Run discriminator, then scoped repair; capture post-edit checks:
python3 "$S/iterate.py" --root "$CASE" run --timeout 60 -- python3 -m pytest /path/to/tests -q
python3 "$S/iterate.py" --root "$CASE" end --note outcome.json --outcome improved
python3 "$S/report.py" --root "$CASE"
python3 "$S/audit.py" --root "$CASE" --target report
python3 "$S/iterate.py" --root "$CASE" stop --reason cannot_attribute --note conclusion.json
python3 "$S/report.py" --root "$CASE"
python3 "$S/audit.py" --root "$CASE" --target report
```

Proposal JSON required fields (nonempty strings except `evidence` list):

```json
{"problem":"blocker and scope", "hypothesis":"one falsifiable cause",
 "expected_effect":"observable change", "discriminator":"cheap command/experiment",
 "scope":"files/behavior affected", "rollback":"how to undo only this patch",
 "evidence":["results/stats.json#...", "paper page/equation"]}
```

Outcome JSON required text fields: `action`, `observation`, `verification`,
`attribution`, `limitations`. Include commands/exit codes and evidence pointers;
`improved` means a useful repair/discriminator result, not necessarily more green
lights. Auto-diff may be empty for a diagnosis-only round, with reason in action.
Legacy sessions remain readable with supplied diff/log files, explicitly labelled
as self-reported execution; new sessions cannot substitute a handmade log.

Conclusion JSON required text fields: `conclusion`, `basis`, `remaining`,
`next_action`. State the verified result, uncertainty, scope and why iteration
stops. Do not paste hidden internal deliberation: archive concise, auditable
hypotheses, experiments and conclusions.

`report.py` automatically appends the iteration history (including rejected and
unfinished attempts). Process text is registered as ledger-derived text in
`numbers.json`; it is explicitly separated from measured physics. References to
physical numbers must still identify their result artifacts. Editing an archived
evidence file causes report rendering/status verification to fail. F4 checks archive
hashes, command references, auto-diff against snapshots and session completion;
report admission requires F4 PASS/NA. Reports remain generatable with open-session
warnings for diagnosis, but are not accepted. F4's INCOMPLETE caused only by the
current open session can be closed by `stop`; all other successful-stop conditions
are still checked. Re-audit the final report after closing.

## Optional model-2 second opinion (opt-in, not default)

Default routing is unchanged: model 1 diagnoses physical FAILs and model 2 only takes
over after two consecutive model-1 *call* failures. A physical FAIL alone never moves
the session to model 2.

For a narrow class of blockers an explicit second opinion is allowed. It is opt-in and
bounded; it is not a replacement for model 1 and it never changes a scientific
commitment:

- **Eligible blockers**: software/report/provenance gates only (`F1`, `F2`, `F3`, `F5`,
  `D2`, stale-code diagnostics). Scientific/scope blockers (empty pre-registered
  `plateau.json`, task-contract mode/`deferred_to`, anchors, geometry, budget) are not
  eligible: a second language model cannot decide them, and routing them would invite
  model shopping.
- **Eligibility**: a prior iteration round must have ended `no_progress` or `reverted`
  (model 1 stalled) and the CASE must not already have used its second opinion.
- **Cap**: at most one model-2 proposal per CASE, counted from `iteration_begin`
  events whose `note.model` is the configured model 2.
- **Mechanics**: start a NEW iteration session (never silently reopen a stopped one)
  whose configured primary is model 2; archive exactly one proposal; return to the
  host. The session's `primary` is recorded as model 2 in the ledger, so reports and
  reviews must label it as a second opinion, not the main-flow decision model.
- **Arbitration**: the host must run a deterministic discriminator through
  `iterate.py run`, then `end`/`stop`. Model output is a hypothesis; the captured
  command is the arbiter. Do not apply a model-2 proposal without a captured
  verification, and do not let it touch anchors, the plateau window, thresholds,
  budget, geometry or `g`.
- **Evidence from the hyypaper2 batch**: one second opinion correctly diagnosed stale
  report/figures and regenerating fixed `F2`/`F5` (real improvement); another produced
  a plausible but falsified hypothesis (iteration-history numbers) that a read-only
  check rejected. Net: useful for report/provenance work, not for scientific or
  compute-limited blockers. Treat it as a candidate tool, not a default.

A batch-level helper may implement this gate (`second_opinion.py <CASE> --dry-run`
prints eligibility); it must derive the model-2 config from the shared key at runtime
and remove it afterwards, never storing a second key copy.
