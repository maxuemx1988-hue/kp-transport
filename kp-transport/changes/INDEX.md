# Change Index

Retrospective records from existing CASE work. These document past skill/workflow changes; they are not claims that a new RSI automation has been implemented.

| ID | Status | Case | Main lesson | Record |
|---|---|---|---|---|
| CHG-20261130-liu-v5 | accepted (historical) | `liu2014-agNR-v5` | Separate metric operations, promote reusable EF-sweep measurement into the skill, validate geometry and size-rung consistency; preserve unresolved gates | [liu2014-agNR-v5.md](2026-11-30-liu2014-agNR-v5.md) |
| CHG-20261130-prb111-leads | accepted (historical) | `prb111-separate-leads` | Model separate leads explicitly; replace invalid same-lead identity with contact bound + independent backend; pre-register scan and size protocol | [prb111-separate-leads.md](2026-11-30-prb111-separate-leads.md) |
| CHG-20261130-liu2014-g4 | accepted (method) / run REFUSE | `liu2014-agNR-g4` | Correct the degeneracy to g=4 from the paper's 4e2/h unit and Fig. 6(b); re-run under RSI; T1 FAIL and T4 blocked by budget | [2026-11-30-liu2014-agNR-g4.md](2026-11-30-liu2014-agNR-g4.md) |

Historical predictions are not reconstructed where no contemporaneous record proves they were made. Future change records should be opened before editing and should include a real diff/commit reference.

## Supervised workflow

| Item | Status | Evidence |
|---|---|---|
| Read-only CASE triage | Implemented | `rsi/review.py`; reads audit with `--no-write`, writes only under `reviews/` |
| Guardrail tests | 5 passed | `tests/test_review.py` |
| Skill regression suite | 108 passed | `python3 -m pytest -q tests` in the live skill repo |
| Liu2014 g=4 triage | T1 FAIL, T4 INCOMPLETE; no edit proposed | `reviews/liu2014-agNR-g4/2026-11-30.md` |

The optional `rsi/review.py` tool remains read-only. Live skill v1.1.0 now directs the active agent to perform bounded diagnosis/repair and archive each round with `scripts/iterate.py`; `report.py` automatically includes the archive. See [automatic iteration change](2026-11-30-skill-auto-iteration.md). Scientific commitments cannot be changed merely to obtain PASS.

## Registration consistency repair

- [2026-11-30-registration-consistency.md](2026-11-30-registration-consistency.md): skill v1.1.1, commit `ba05cf4`; shared pre-registration/runtime geometry-window checks, frozen plateau check, copied-CASE preflight. Full suite 125 passed. Historical CASE inputs preserved, mismatch now explicitly FAIL.

## Execution-evidence automation

- [2026-11-30-iteration-evidence-automation.md](2026-11-30-iteration-evidence-automation.md): v1.2.0 captures actual commands, source snapshots and auto-diffs; F4 enforces archive completion, duplicates are bounded, stopped sessions are preserved. Full suite 133 passed; historical physics failures retained.

## DOI 模型推导与报告兼容性修复

- [2026-12-01-prb96-derivation.md](2026-12-01-prb96-derivation.md)：DOI `10.1103/PhysRevB.96.134201` 的 RSI kp-transport 推导；两分支独立三维后端校验，台阶网格诊断，以及标量晶格常数/外来文献报告表述修复。19 项针对性回归通过，保留有限尺寸和服务失败限制。

## 标准图片交付修复

- [2026-12-01-figure-delivery.md](2026-12-01-figure-delivery.md)：134201 漏图的用户反馈驱动 RSI 续轮；每 CASE 七张图补齐、图片/来源/代码哈希核验、--no-figures 缺图阻断、零涨落点与 g 单位标注修复。25 项针对性回归通过，保留物理未完成项。

## 报告交付与实时图片审计

- [2026-12-01-report-delivery.md](2026-12-01-report-delivery.md)：F5 每次 audit 重查图片/来源/嵌入链接，报告阶段准入阻断漏图；修复报告精度与非扩散区表述，新增 DOI 顶层 REPORT.md、自包含 HTML 和汇总数值出处核验。27 项针对性回归通过，F1–F5 PASS，科学未完成项保留。

## 任务契约、最终验收与数字出处 v1.3.0

- [2026-12-01-contract-acceptance-provenance.md](2026-12-01-contract-acceptance-provenance.md)：按用户指定顺序完成任务/项目覆盖契约、全报告阶段验收、schema-2 精确字段与生产时封存出处。完整回归 218 passed；最后契约/验收补充 29 passed。134201 历史文件哈希不变，旧证据不自动追认。

## 标准图一张一 PNG

- [2026-12-01-per-figure-png.md](2026-12-01-per-figure-png.md)：明确“每张标准图一个独立单图 PNG”，禁止 contact sheet/montage 充当交付或覆盖标准名；F5 新增未登记 PNG 检查。134201 根目录汇总图移除，改为 reports/figures-index/ 可选索引。219 passed。

## 汇报站点

- [2026-12-01-report-site.md](2026-12-01-report-site.md): 只读静态站点（总览/单任务/RSI），逐 CASE 现跑 audit，含历史与自动构建。产物 `~/RSI/site/out/`（生成物，gitignore）。

## 契约—预注册一致性（v1.5.0）

- [2026-12-02-contract-mode-coherence.md](2026-12-02-contract-mode-coherence.md)：D1 拒绝“预注册论文 ΔG 锚点却用 derivation 模式”；被测模式的完成验收强制要求 `A1–A4` 与 `T1`。冻结 CASE `fig3-feg` 如实 FAIL（不重写），新项目承担 `⟨ΔG⟩`/flatness。契约测试 8 passed，全套 223 passed。

## 预算一致性与 model-only 契约的显式延缓（v1.6.0）

- [2026-12-02-budget-and-scope-deferral.md](2026-12-02-budget-and-scope-deferral.md)：E3 改用注册时冻结的 `caps.factor`（与 ensemble 预检一致）；D1 新增 `paper_scope_conflicts`——论文含输运结论而模式为 model-only 时必须声明 `deferred_to`。两冻结推导 CASE 如实 FAIL，不改写。契约测试 10 passed，全套 225 passed。

## 测量输入声明与 auto 入口（v1.7.0）

- [2026-12-02-measuring-inputs-and-auto-entry.md](2026-12-02-measuring-inputs-and-auto-entry.md)：D1 `measuring_inputs` 要求测量模式显式声明 w_grid/nconf/seed/disorder/leads；`audit.py --auto` 成为唯一 opt-in 入口；`iterate.auto` 在任务已完成时直接返回 `task_complete`、不再开模型会话。定点修复误开的 `fig3-feg-ucf` 会话（F2/F4 恢复 PASS，CASE 仍 COMPLETE）。全套 228 passed。

## 用两行关闭涨落缺口，而非新增模式（v1.8.0）

- [2026-12-02-flatness-for-numeric-plateau.md](2026-12-02-flatness-for-numeric-plateau.md)：决定**不做**第 7 项（不新增 `fluctuation_curve` 模式，避免第三个查表键与迁移）；改为当测量模式的平台窗口带数值 `expect.delta_G` 时强制 `T1`（flatness），与是否有论文锚点无关。`mode` 非关联主键、未改任何 `task_sha`，`fig3-feg-ucf` 行为不变。全套 229 passed。

## 复核修复（v1.9.0）

- [2026-12-02-review-fixes-v19.md](2026-12-02-review-fixes-v19.md)：auto 单 JSON envelope/退出码/参数组合；ensemble 增量计时与累计预算；结构化论文 claim 与旧格式 quote/value 兼容；deferred_to 验证和报告；模型实际证据摘要。全套 244 passed。旧 CASE 保留原数据，生产代码指纹变化按 P6 显示 stale。

## 理论控制与论文锚点分离（v2.0.0）

- [2026-12-02-theory-controls-separation.md](2026-12-02-theory-controls-separation.md)：纯解析/RMT 期望不再允许放进 `spec/anchors.json`；新增 `spec/theory_controls.json` 与 `theory_controls_sha` 冻结。`sqrt(2/15)=0.3651` 被定义为独立控制，不是论文 CASE 注册期望。冻结历史 CASE 不改写。全套 245 passed。

## 论文尺寸提取、固定长宽比与数值曲线验证（v2.1.0）

- [2026-12-03-paper-size-convergence.md](2026-12-03-paper-size-convergence.md)：删除 agent 预填尺寸阶梯和固定宽度规则；从论文坐标提取完整尺寸，保持全部物理长宽比。T4 回查原始 ensemble 的窗口均值及逐 W 收敛，T5 对照同尺寸论文数值曲线；理论虚线不作为数值期望。PRB111 Fig.3(a) 四档计算完成，T4 PASS、T5 FAIL，原始尾部失败点及独立增样/后端诊断保留。完整回归 254 passed，F1–F5 PASS，任务不冒称签收。

## 独立引线的匹配量子线辅助验证（v2.2.0）

- [2026-12-03-matched-wire-auxiliary.md](2026-12-03-matched-wire-auxiliary.md)：独立接触不再导致漏掉“测试电导量子化图”。B4/K3 验匹配引线的明确标注辅助器件，同时记录实际接触洁净扫描，K1b 语义不变。F5/完成契约强制正常态 wire 的两张图和台阶验证，旧空数组记 MISSING_DATA。实算补图完成、257 回归通过，原 T5 FAIL 保留。

## 全流程配置模型路由（v2.3.0）

- [2026-12-03-full-flow-model-routing.md](2026-12-03-full-flow-model-routing.md)：新增 pipeline.py 的 OCR/source/design/decide/run；D2 强制 model 1 阶段决策与执行产物记录，PDF 全页由 image ocr model 识别。自纠错连接/截断/空响应/无效提案连续失败后 model 2 有界接管。旧 CASE 不追认；274 全套回归通过，真实合成探测验证 Kimi OCR 与 DeepSeek source 调用。

## Baselines (2026-11-30)

| Holder | Path | Commit | Tag | Remote |
|---|---|---|---|---|
| kp-transport skill | `~/.pi/agent/skills/kp-transport` | `6e1568eb0673c594bf4d9ac3ac4bb0351bc3a709` | `v1.0.0` | `origin` GitHub; `origin/main` at the same commit |
| RSI assets | `~/RSI` | `d450d2b` | `baseline-2026-11-30` | none (local only) |

Pi's skill loader resolves `kp-transport` to `~/.pi/agent/skills/kp-transport/SKILL.md`
with zero name collisions. Skill `VERSION` and `SKILL.md` frontmatter both read `1.0.0`.
The skill working tree was clean when the baseline was recorded.

Caveats:

- The local remote-tracking ref `origin/main` points at the baseline commit, so the
  commit was fetched or pushed at some point; this record does not assert a fresh push.
- The skill repo was created in place at the live skill path rather than via the
  RSI-side symlink suggested in the plan. Single worktree means no source/deploy split.
- A baseline tag identifies state; it does not mean the code was re-reviewed for
  scientific correctness.

## hyypaper2 批量与条件性第二意见（2026-12-07）

- [2026-12-07-hyypaper2-batch-and-second-opinion.md](2026-12-07-hyypaper2-batch-and-second-opinion.md)：五篇批量；Paper 2 新 CASE COMPLETE、Paper 4/5 COMPLETE、Paper 1/3 有记录的限制；失败即 `iterate.auto` 的驱动、model-2 条件性第二意见（F1/F2/F3/F5/D2、cap=1）、站点重建。skill 提交 `b64a418`，289 tests passed。
