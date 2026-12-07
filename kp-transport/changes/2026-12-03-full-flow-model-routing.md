# Enforce configured model-one decisions throughout the transport workflow

- id: CHG-20261203-full-flow-model-routing
- status: accepted (software routing and bounded live probes; historical papers not rerun)
- version: kp-transport 2.3.0
- target: scripts/pipeline.py, model_call.py, iterate.py, ledger.py, checks.py D2, next.py, register.py, task_contract.py, report.py, model/symmetry CLI guards; templates/spec/task.json; references/11,12,08 and routing tests
- validation: /public/home/maxue/RSI/kp-transport/work/full-flow-model-routing/
- config source: /public/home/maxue/RSI/kp-transport/key (never copied or printed)

## User requirement and verified previous gap

The configured model 1 must decide the full workflow, not merely supply occasional RSI proposals. Model 2 must take over failed model-1 self-correction/iteration, while PDF image parsing uses image ocr model. Prior code only called the configured primary inside iterate.auto; the host Pi model performed modeling, planning and report decisions. Failover covered transport/service faults but rejected truncated/empty/schema-invalid replies without takeover. PDF text-layer extraction alone could bypass image OCR. It was therefore inaccurate to claim historical full-flow model-one execution.

## Implementation

- New pipeline.py provides ocr, decide, run and status. Configured model 1 generates structured proceed/revise/stop decisions with reason/plan/checks for source, design and each numerical/report phase. Host reviews/applies its modeling/spec/code proposals and executes/verifies trusted tools. This does not reconfigure the host Pi model or execute arbitrary model-generated shell/patches.
- Source PDFs are copied into CASE sources. OCR renders every page, sends real images to the configured image_ocr model with isolated persistent state and no substitution, and stores page image/hash, original OCR output, PDF hash and ledger event. Partial page coverage cannot satisfy source interpretation; local text extraction is auxiliary, not replacement. Synthetic no-PDF tests may explicitly opt out, but a present PDF still requires OCR.
- Model-one decisions are sealed artifacts/ledger events. Source/design precede registration and production. Per-phase approvals expire on input/evidence changes and cannot be reused. run accepts a fixed phase-to-script allowlist (including optional analyses) and seals execution stdout/stderr/exit, producer events and output hashes.
- New ready task templates require model_routing. D2 is mandatory at completion and verifies source/design model receipts, OCR page coverage, registration/execution evidence, phase association and output hashes. Missing or retroactively added decisions do not certify full flow. Main CLI guards and producer ledger stamping reject unapproved routed execution; unwrapped build/report outputs cannot pass D2.
- Model-call CLI defaults to pipeline mode (model 1 only); explicit iteration mode allows model 2 after two primary failures. Count connection/timeouts/HTTP408/429/5xx, truncated outputs, malformed/empty responses and schema-invalid proposals. Valid primary replies reset the count. One invocation has at most two primary plus one fallback attempt; fallback selection persists within that iteration session. Auth/config errors block; physical gate FAIL or failed subprocess checks are diagnostic evidence, not themselves model-call failures.
- iterate.auto validates proposals within the same routing client, so schema rejection participates in bounded takeover. Model identity, fallback flag and sanitized attempt trace are attached to proposals. Captured iteration command outputs can certify corrective results with their configured-model proposal association. Main pipeline and OCR state files never inherit iteration fallback state.
- next.py routes new tasks through OCR, source/design and decide/run rather than direct numerical scripts. Report displays model/OCR/execution receipts and does not claim model-one flow for legacy evidence.

## Verification

- Final complete regression: 274 passed in 324.69 s (full-tests-release.log). Earlier full suite 268 passed; final dedicated pipeline module 17 passed; combined targeted suite 108 passed. Syntax and git diff --check pass. VERSION/SKILL.md both 2.3.0, gate count 51.
- Mocked failure tests prove bounded and persistent takeover on network failure, truncated/empty replies and invalid proposal schemas; main flow/OCR do not substitute. Auth failures do not change models. No real provider outage was forced.
- Integration test uses mocked model replies but real register/model/symmetry/report scripts; D2 and report F1/F2 close correctly. Covers expiring/reused approvals, missing source/design, unwrapped output, output hash changes, revise blocking, PDF partial page coverage and default next routing.
- Isolated live-routing-smoke is explicitly synthetic, not a paper reproduction. Actual configured kimi-k3 produced the source page OCR; actual deepseek-v4.1-flash produced a source decision. First source reply failed strict schema validation and was correctly blocked; after explicit JSON instructions/single-block and structured-checklist normalization, retry succeeded. No GPT substitution occurred. Receipts and source images verify, ledger intact.

## Compatibility and limits

Existing frozen CASE inputs/ledgers/results were not rewritten and no retrospective model records were created. They lack full-flow model evidence, so D2 is INCOMPLETE. The model.py CLI instrumentation changes the existing broad physics fingerprint: old results are honestly stale under P6 and are not restamped. This is a conservative artifact rule, not evidence that the underlying solver values changed.

D2 proves linkage of recorded model decisions/tool execution/OCR artifacts, not correctness of model reasoning or scientific agreement; physical gates, compute budgets and user authorization remain independent. Live validation covered OCR and source routing, not every stage of a new paper. Full numerical/report sequencing was exercised in integration tests. No commit/push or physical paper recomputation was performed. Actual model-two takeover was tested deterministically with mocked faults rather than manufactured provider failures.
