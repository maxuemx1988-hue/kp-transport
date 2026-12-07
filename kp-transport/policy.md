# Agent-driven RSI policy (skill v1.3.0)

The live skill now instructs the active agent to continue bounded diagnosis and correction automatically. It uses live `scripts/model_call.py` to call default `deepseek-v4.1-flash`; after two consecutive connection/service failures, model 2 (currently `gpt-6.1-sol`) takes over and stays selected for the iteration session. Reuse a single state path per session and pass the full relevant context on each call. Base URL, API Key and model names come from local `key` (never archive credentials). Missing keys/authentication errors are configuration blocks, not failover triggers. `scripts/iterate.py` archives evidence and limits rounds; it does not itself invoke a language model or execute commands from JSON. Model output is a proposal the host agent executes and verifies. PDF page image/OCR parsing uses `kimi-k3` (`image ocr model` config, `model_call.py --task image-ocr`) with separate state and no iteration-model substitution. Verify page transcription and locators before treating OCR as paper evidence. No background daemon is installed.

## Contract and acceptance

New CASEs require ready spec/task.json before registration; mode, original request, explicit coverage and deliverables are frozen. Multi-CASE project coverage is sealed before CASE registration. Stage entry, final full-report acceptance and task-scoped completion are distinct operations. Reports use schema-2 exact field/source/hash/producer-event bindings; historical unsealed evidence is not retroactively made valid. Read live references/12-task-acceptance-provenance.md.

## Execution loop

1. Retrieve relevant memory and inspect its scope and original evidence.
2. Read current audit JSON, results, spec, decisions, ledger and source paper. Classify issues before changing anything.
3. Run `iterate.py enter`: it starts on reached failures, preserves normal pipeline progress and never silently reopens a stopped session. Before action archive one falsifiable hypothesis, expected effect, discriminator, affected scope, rollback and evidence pointers with `begin`.
4. Run the cheapest decisive experiment through `iterate.py run --timeout SECONDS -- executable args...`; the runner captures argv, output, timeout, exit status and source fingerprint. If supported, repair a scoped software/procedure defect within task authorization in an isolated branch/CASE.
5. Capture targeted tests, appropriate regressions and independent physical checks. `end` requires captured execution, automatically records a diff from source snapshots and links command events. An improved outcome requires a successful post-edit check matching current sources. Historical supplied logs remain labelled as self-reported.
6. Repeat within limits, then `stop` and generate REPORT.md. `report.py` automatically includes all archived sessions, rejected/reverted attempts and stopping conclusions. Re-audit the generated report.
7. Update long-term memory with verified, scoped lessons, keeping ambiguous observations as candidates.

## Limits and stops

Default: at most three proposed rounds and two consecutive no-progress/reverted rounds; exact attempts with unchanged hypothesis/evidence/source are refused even across sessions. Eight commands per round and one hour captured wall time per session; registered compute budget still applies. F4 blocks report admission for an open/damaged archive and verifies source diff plus command references. Stop for expected agreement, preregistered tolerance, inability to attribute, no progress, exhausted budget, or required scientific decision. The stop reason never changes gate verdicts or grants CASE admission. Successful-stop claims require no unresolved gates, including report-stage gates; a tolerance stop also requires a passing paper-anchor comparison.

Never change g, model/geometry/symmetry, anchor expectations, window, thresholds, registered budget or gate semantics just to obtain PASS. Resolve source ambiguities by independent evidence; if a scientific decision is needed and not already authorized, report it. Changes to registered commitments require a fresh CASE under the existing skill rules. Never restamp stale results or overwrite previous evidence.

Archive concise hypotheses, tests and conclusions, not hidden internal deliberation. Scientific numbers still require original result/spec sources; archived process notes are explicitly labelled as agent-reported process evidence.

## 汇报站点

每次任务收尾（或每次 RSI 提交）重建只读汇报页：

```bash
python3 ~/RSI/site/build.py      # 更新 ~/RSI/site/out/（生成物）
```

`~/RSI/.git/hooks/post-commit` 已自动重建（只重建不提交，带递归守卫）。新任务出现在
`~/RSI/cases/<id>` 会被自动纳入；历史工作区在 `~/RSI/site/tasks.yaml` 里登记。
页面是视图，不参与签收；同时展示“当前重审”与“当时快照”，历史协议漂移会标注。

## Tools

- Live skill protocol: `~/.pi/agent/skills/kp-transport/references/11-auto-iteration.md`
- Archive interface: `python3 ~/.pi/agent/skills/kp-transport/scripts/iterate.py --root CASE ...`
- Existing read-only triage: `rsi/review.py` remains an optional helper; it is not the loop controller.
- CASE archive: `reports/ledger.jsonl` plus sha256-pinned files under `reports/iterations/`.
