# v2.9.0：自主研究形状与 model2 终止全流程接管

## 1. 适用范围

本协议适用于新 `task.study.objective=ucf_platform` 的二维/三维模型。`lattice.dims` 表示 Hamiltonian 的建模维度；准一维器件仍有一个或两个有限的横向维度，真一维 chain 不会伪称准一维输运。程序选型是新的**数值研究几何**，不是来源论文参数，不改变拓扑、基矢、维数、无序模型或已注册论文主张。

若 Provider 明确提供物理比例，程序原样优先使用；缺省比例时由 shape planner 在批准/注册前选有限横截面研究形状。所有选型来源、依据、比例和实际物理长度都记录到权威 `spec/geometry-plan.json`（注册冻结）和报告。程序不会默默给 Hamiltonian 添加横向 hopping；若给定 H 不能形成指定扩展方向，主层、通道与对称性门禁仍会失败。

## 2. 研究形状策略

`task.study.geometry`：

```json
{
  "mode": "auto",
  "family": "auto",
  "transverse_bc": "open",
  "min_cells": 8,
  "max_base_sites": 20000
}
```

或显式用户比例：

```json
{
  "mode": "auto",
  "family": "quasi_1d",
  "ratios": [5, 1, 1],
  "transverse_bc": "open"
}
```

选择逻辑：

- 比例 `null` / 缺省 / 空数组：按所选族决定。
- `family: auto`（默认）：选有有限横截面的准一维研究器件，二维 `[L,W]` 目标物理比约 `5:1`，三维 `[L,W_y,W_z]` 约 `5:1:1`。
- `family: quasi_1d`：显式重申上述族。
- `family: square`：仅二维，全轴等物理长度。
- `family: cube`：仅三维，全轴等物理长度。
- 非空 `ratios`：必须为正、有限、且个数与模型轴数一致，始终优先于自动族。族为 `auto`/`quasi_1d` 时表示有比例上限的 provider 细化形状；若不再是准一维，理论适用性单独 NA/要求显式指定，不会把原始比例名误报成已验证 quasi-1D。
- `family: explicit_ratio`：要求明确 `ratios`。

物理长度按 `[transport_axis, transverse_axes...]` 轴顺序，使用真实晶格常数/显式晶格矢量及整数晶胞数换算。用最小基准轴尺度搜索时还要求 principal-layer period、比例误差阈值、可生成内部七档 fixed-shape 梯级和基准站点资源上限全部满足。找不到可行整数解即拒绝，绝不回退模板 L/W。

选择记录至少包含 provider-requested 比例/family、program-selected family、实际比例和长度、shape origin、选择理由、晶格/主层信息、整数化误差、资源上限和候选族。程序不会回写 requested ratios，也不会声称这些值是 paper input。相同审批重放不得改写几何回执；注册之后不再重规划。

### 固定约束和显式拒绝

`fixed_axes`/固定厚度、层数、边界 termination、磁通等真实物理约束不能为了尺寸收敛而缩放掉。当前自动几何对声明的固定轴采取拒绝策略：需要先建立符合原 Hamiltonian 的有效维度/固定维度缩放协议，再做全新 CASE。不能默认为全部空间自由伸缩。

斜超胞的物理横向投影不能仅用向量模长取代，目前自动长度/形状比拒绝非正交晶胞，要求独立 boundary/projection mapping。轴数、输运轴、横向轴、晶格常数与 `lattice.dims` 必须一致。

维数为1的真正一维 Hamiltonian 不属于有有限宽度的准一维输运器件，planner 诚实拒绝本平台目标，而不是伪造 W=1。若需要真一维研究，应为其另定义理论/门禁和物理目标。

自动选择形状不证明模型具有对应方向的 hopping、EF 位于扩展态、通道充分、处于扩散区、变分稳健或收敛。C1–C4、B1–B4、H1、K1/K1b、K2/Q1、transport-regime、raw ensemble、statistics、T4 与报告门禁均保留。

## 3. “求到结果”与“通过平台”不同

原始 `conductance measurements available` 仅在下面条件都满足时为真：

1. 存在非空完整 ensemble 与 stats artifact；
2. producer event 的 artifact SHA / 完整标记、ledger chain、当前 Hamiltonian/physics fingerprint/EF/degeneracy/geometry 对得上；
3. 每个注册 disorder strength 都有正确的完整配置数、种子序列、有限 G 样本；
4. `stats.json` 的 `per_w` 均值、无偏 Var(G) 和 ΔG 从原始 G 重算一致；
5. stats producer seal 对应该 ensemble SHA 与 stats artifact SHA。

Var(G)=0 是一个测得数值，不等同缺失。达到上列条件时，即使其平台验收 FAIL、扩散证据 NA、bootstrap 精度不合格或 T4 未收敛，也不说“没求到”。报告数值和原 FAIL/INCOMPLETE；不强迫 model2 重算相同的物理失败。

非finite、样本不完整、旧几何/哈希、未封印的手填 stats、统计窗口与源样本不一致，都视为没有可签收的平均电导+涨落数字。仅某个 W 的 G 文件、`G_vs_W` 曲线、RMT 预测、或未绑定 producer 的统计数不算完整 UCF 观测。

## 4. model2 terminal takeover

原始任务必须 `model_routing.required=true`、`decision_role=model1`，测量模式之一，且未禁用 `model2_rerun.enabled`。触发条件全部同时成立：

- 有显式终止证据：task-end event、报告阶段执行结束，或 iteration stop；普通计算中途非零返回、API 失败、solver FAIL 本身**不等同用户结束任务**；
- 原 CASE 不在执行/发布中，无 pending staged publication、unsealed invocation 或活的 worker；先正常 recover，否则阻塞；
- 上述 producer-verified measurement readiness 为 false；
- 尚无有效同源 takeover receipt。

支持入口：`python3 scripts/pipeline.py --root CASE finish` 会显式 append task-end event；审计发现 iteration 已明确停止且结果缺失时交由 `iterate.py auto` 提醒调用；终端 report execution 结束后由已授权编排器触发同一检查。正在运行的 ensemble/stats/sizes/regime 不触发。

### 干净 sibling CASE 与来源

仅创建 `<parent>-model2-rerun`（若已存在必须找到相匹配 creation journal 与 receipt）。拷贝：

- 原始 `spec/` inputs、PDF/OCR pages 或 input-only webpage snapshot；
- sources 中 producer/A1-A4/错误诊断所需的失败摘要和父账本哈希；
- 受保护的物理输入/研究目标/anchors/thresholds/budget 摘要及父已耗计算预算。

不拷贝 `build/`、`results/` 的生产数字、`reports/` ledger、`figures/`、旧 pipeline approvals、旧注册哈希与旧统计。新 CASE 有全新 ledger。网页模式重新生成 acquisition receipt；PDF 按原 whitelist OCR 路由重新执行。

父 scientific inputs 的规范化副本写入 `spec/rerun-origin.json`；核对时允许程序原本负责的 geometry plan 与 Ohmic schedule 由其预先注册规划流程生成（origin 对这些规划字段使用显式 allowlist），其余 Hamiltonian 参数、维数/基矢、分支、物理单位、固定约束、EF、disorder physics、接触、研究目标、anchors、阈值、预算与研究声明若有改变即拒绝静默注册。需要改这些物理 promise 时应另开经用户审阅的新研究，而不是把 model2 的拟议修改悄悄应用到受限接管路径。

model2 CASE 设 `decision_role:model2`、`model2_rerun.enabled:false` 和 `assurance.runtime:true`。不把 model1 作为此次全流程决策的“fallback”记录，也不继承上一轮决定。作为不同角色，实际 `reply.model == configured model2`，source 与 design 都重新判断新 receipt 和物理输入，且审批依赖被哈希保护。每个 phase 使用原有 allowlisted pipelines 的 trusted commands 和 staged publication。

### 完整 phases、失败和恢复

全流程依新 task 依赖：source → design → register → build → layers → symmetry → (wire) → clean → backend → ensemble → (regime) → stats → (sizes) → (optional theory) → anchors → report。每一步都由 model2 决策；执行的是 `pipeline.py` 固定白名单脚本，不执行其生成的 shell/python/patch。模型建议的 Hamiltonian/spec 修改需要宿主审阅，不允许因“全流程重跑”授权模型自由改变目标/论文承诺/物理输入。

- Exit 0：核验输出摘要 SHA 后继续；已 seal 的完成 phase 恢复时校验 outputs，跳过重算。
- producer seal 完整、产出 scientific FAIL 的 exit 1：归档 refusal，继续 stats/report，以数字和 gates 诚实报告完整物理拒绝。
- crash/timeout/traceback/unsealed/active child：不发布半成品，不重试该阶段，明确 FAILED/BLOCKED 并保留 diagnostics。
- 用户修复 FAIL 后，要有规范 iteration command provenance 引用同一 output/hash；恢复器只在 D2 审计认可时接受，不能在改源后因“之前曾成功”直接跳过。
- revise/stop/missing input/预算、环境阻塞：停止，输出待审提案/缺项；不自动放宽阈值，不创建第二个 rerun CASE。
- 一次 takeover 永不递归；model2 失败仍是终态，原 CASE 和 model2 CASE 的账本均保留。
- 中断创建的新 CASE 用 `.fullflow-creation.json` journal 恢复；将残留文件移入 `_creation_archive/`，不能覆盖已有完整结果。

model2 completion 与 parent 原研究 acceptance 分开：只在新 CASE 满足原有目标门禁后 COMPLETE；model2 恢复不自动令 parent green。算力预算把 parent 已消耗 ensemble 时长与 child 预算共享累计。没有完成/任意退出时，report 明确写最终未求得哪些数字和卡点，不能合成占位数值。

## 5. 测试与分开发布

`tests/test_shape_selection.py`：维数2/3缺比例选有限宽准一维、各向异性晶格物理长度、family、显式比率优先、预算/固定约束拒绝。

`tests/test_fullflow.py`：从头 source/design 以 model2角色决策、完整 phase调用、旧输出/审批不继承、seed/封印判断、真实零涨落、pending publication recover、父预算继承、PDF pages 参数、模型修改复审、upstream science inputs 不变、model2 correction/refusal/report、crash不跳过、creation 中断和无递归。没有模拟真实材料物理求解的测试能替代实际 CASE 数值。
