# The configured model must decide every main-flow phase, not only RSI proposals

- id: MEM-20261203-full-flow-model-routing
- status: active
- applies_when: Starting a new kp-transport task or checking compliance with /public/home/maxue/RSI/kp-transport/key model 1/model 2/image ocr model routing.
- version: kp-transport 2.3.0

The host Pi session model is not the configured primary. All new full-flow tasks use pipeline.py: configured image OCR first (all source PDF pages, archived images/text/hash), then model-1 source and design decisions, then decide/run for every trusted numerical/analysis/report phase. Host reviews/applies model proposals and executes tools; numerical solvers still compute results. Never claim a host GPT is the model-2 takeover.

New templates require model_routing. D2 checks source/design decisions precede production, OCR coverage, model-1 stage receipts and output hashes. Approvals expire on input/evidence changes and cannot be reused. run accepts a phase from a fixed script allowlist, not generated shell. Model decisions do not waive physical gates, compute budgets or frozen scientific inputs.

Main flow only uses model 1. Its errors block; do not silently substitute. Iteration has independent persistent state: after two consecutive primary connection/service failures OR truncated/empty/malformed/schema-invalid responses, configured model 2 takes over and stays for that iteration session. Auth/config errors block; physical gate FAIL or failed test is evidence to diagnose, not a model-call failure. OCR uses image ocr model only, no substitution, and text-layer extraction alone is not full PDF recognition evidence.

Evidence: tests/test_pipeline.py (mocked routing and real trusted stage execution); isolated live-routing-smoke under work/full-flow-model-routing records actual kimi-k3 OCR and deepseek-v4.1-flash source decision. These are synthetic routing checks, not paper reproduction. No real provider outage was forced; fallback is tested via mocked connection/response failures. Old CASEs without model-routing history stay D2 INCOMPLETE; never insert retrospective receipts or change their frozen contracts to imply historical model-1 execution.
