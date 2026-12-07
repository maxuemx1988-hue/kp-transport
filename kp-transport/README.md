# kp-transport RSI Assets

Status: agent-driven correction/iteration is enabled in live skill v1.2.0. The active agent executes bounded diagnosis and repairs; `iterate.py` archives each round in the CASE and `report.py` includes the history. The optional local triage tool remains read-only.

- Operating policy and executable rollout: `../kp-transport-rsi-design.md`
- Method reference: `../kp-transport-rsi-reference.md`
- Memory index: `memory/INDEX.md`
- Change index: `changes/INDEX.md`
- Supervised triage tool: `rsi/review.py`
- Operating/approval rules: `policy.md`
- Example triage: `reviews/liu2014-agNR-g4/triage-after.md`
- Human-reviewed disposition: `reviews/liu2014-agNR-g4/2026-11-30.md`

## Baselines

Recorded 2026-11-30.

| Holder | Path | Commit / tag | Remote |
|---|---|---|---|
| kp-transport skill | `~/.pi/agent/skills/kp-transport` | `6e1568e` / `v1.0.0` | `origin` GitHub (`origin/main` at same commit) |
| RSI assets (this dir) | `~/RSI` | `d450d2b` / `baseline-2026-11-30` | none (local only) |

Both working trees were clean when recorded. The skill baseline is an in-place repo
at the live skill path, so there is a single worktree and no source/deploy divergence.
A baseline tag marks state only; it is not a re-review or a claim of correctness.

## Evidence base

- `/public/home/maxue/ucf/liu2014-agNR-v5`
- `/public/home/maxue/ucf/prb111-separate-leads`

These are distinct physics cases, but not a controlled benchmark of RSI utility. Entries below are scoped case lessons, not proof that a new memory/retrieval policy improves task success. The v5 report records unresolved gate/report states; the PRB111 report has a passing gate table but still marks diffusive-regime comparisons as not applicable. Always inspect the source CASE before using a lesson.

## Agent-driven correction loop

Read live `references/11-auto-iteration.md` and `policy.md`. The active agent retrieves memory, audits the CASE, archives a hypothesis before action, runs a cheap discriminator, repairs/verifies scoped implementation defects, and repeats within limits. Each round is recorded through live `scripts/iterate.py` (`start/begin/end/stop`) in CASE `reports/ledger.jsonl` and `reports/iterations/`; `report.py` automatically includes the records and stop conclusion. New sessions use `iterate.py enter` for entry and `run` for actual command capture; `end` computes source diff automatically. F4 blocks report admission on unfinished/damaged archives and duplicate attempts are rejected without new evidence. The host agent calls live `scripts/model_call.py` for reasoning (default `deepseek-v4.1-flash`) and executes/verifies proposals under SKILL.md. After two consecutive primary connection/service failures, model 2 (`gpt-6.1-sol`) takes over for the remainder of that iteration session. Reuse one `--state` path per session. The client reads Base URL, API Key and model names from local `key`; `--check-config` validates without exposing credentials. PDF/image OCR uses `kimi-k3`, read from `image ocr model` in the same config; invoke `model_call.py --task image-ocr` with rendered page images and a separate state path. OCR does not fail over to iteration models. No background model service is installed.

Routine reversible implementation repairs proceed within task authorization. Changes to registered scientific commitments cannot be made merely to get PASS. Stop with evidence on unresolved attribution, no progress, exhausted budget or a needed scientific decision. Existing tolerances determine acceptable differences. The old `rsi/review.py` remains an optional read-only triage helper, not a fixer.
