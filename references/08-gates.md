# 08 · 门禁手册：每一道门在防什么

门禁按阶段分组，实际数量由 `scripts/facts.py` 输出。**门禁不抛异常**：它返回四态之一，由 `audit.py` 准入。

| 态 | 含义 | 准入效果 |
|---|---|---|
| `PASS` | 查了，成立 | 放行 |
| `FAIL` | 查了，不成立 | 阻断 |
| `INCOMPLETE` | **还没查**（缺文件/缺上游） | 阻断（等同未通过） |
| `NOT_APPLICABLE` | 此处不可查（物理上不适用） | 放行，但必须在报告里写明理由 |
| `BLOCKED_ENV` | 环境坏了（import 失败等） | 阻断，仅对 `OPTIONAL` 阶段放行 |

`ok=False` 一律视为撒谎：没有"大概通过"。

---

## v2.8 方差平台专属证据

新 `study.objective: ucf_platform` 保留模型/求解器/原始样本门禁，同时：T1 从原始样本重算 Var(G) 平坦度；T2 统一核验洁净容量、冻结电导上下界及 producer-sealed 固定横截面 Ohmic 长度诊断；T4 比较固定形状梯级的 Var(G) 及 bootstrap 等效区间；**U1** 独立重算方差/精度/扩散证据和窗口选择回执。窗口须事前指定并有 basis，或来自已封印探索样本并用不重叠种子确认。缺少证据是 INCOMPLETE，不能只凭 `G>1` 或平坦曲线签收。

R2/R3 默认是额外诊断；仅显式要求理论时纳入新平台完成条件。论文 A1–A4 由显式比较承诺决定。`audit --target report` 仍展示全部门禁，按目标验收用 `--complete-task`，不要删掉不适用门禁。完整规则与边界见 [15-ucf-platform-objective.md](15-ucf-platform-objective.md)。

## 阶段顺序

```
spec -> register -> build -> layers -> symmetry -> wire -> clean -> ensemble -> stats -> predict -> report
```

`audit.py --target <stage> --entry` 要求目标阶段之前的所有门 PASS 或 NA。
`--target report` 是最终验收，包括目标阶段所有门禁；F1/F2/F3/F4/F5/W1 均不能跳过。
`--complete-task` 按冻结的任务契约检查模式要求与交付文件，所有审计状态仍完整展示。

## 快速自检

```bash
python3 scripts/audit.py --root .                 # 全表 + 一票否决
python3 scripts/audit.py --root . --target stats   # 到 stats 为止是否准入
python3 scripts/audit.py --root . --json          # 机器可读
python3 scripts/next.py --root .                  # 只给下一条命令
```

---

## 规则类（P 系列）

| 门 | 阶段 | 规则 | 防的是什么 |
|---|---|---|---|
| **D1** | spec | R1 | spec/task.json 的模式、原请求、覆盖条件与当前输入一致，且注册后任务哈希未变；缺历史契约为 INCOMPLETE |
| **D2** | spec | R1 | 主流程各阶段的 model 1 决策、固定脚本执行和产物哈希关联；PDF 全页有配置 image ocr model 的图像/输出证据；自纠错记录独立模型提案和捕获命令。缺历史路由记录为 INCOMPLETE，不追认。 |
| **P1** | spec | R1 | 没有 `spec/` 就是没有 CASE：不许用命令行参数临时定义物理 |
| **P2** | spec | R5 | ledger 哈希链必须验证通过：历史被改写立即红 |
| **P3** | clean | R4 | 锚点注册必须在第一个产物数字之前；注册后的 anchors/plateau 文件字节不得变动，尚未生产时也检查（`pilot` 不算产物） |
| **P4** | register | R5 | `decisions.json` 注册后不可编辑（比对 sha；amend 会留一条 ledger 条目） |
| **P5** | ensemble | R6 | 预算必须在开跑前注册（`budget.json` 早于 `ensemble` 条目） |
| **P6** | clean | R7 | 物理代码 / `model.yaml` / `thresholds.json` 自上次登记后未变 |
| **P7** | register | R6 | `thresholds.json` 是注册时的字节（改过必须有 amend 记录） |
| **G1** | register | R5 | 器件几何就是 CASE 声称复现的论文几何：`extracted.json` 里的 width/length(nm) 必须对得上 `model.yaml` 的 `L/W`；对不上必须有 `decisions.json` 的豁免条目，否则 FAIL（宽度决定模式数，是答案的一部分） |
| **G2** | register | R5 | L 和 W 必须同比：要么都取论文值，要么用同一个因子缩放。只改一边就换了 `L/W`、换了物理区间，即使 G1 被豁免也 FAIL（豁免需决策里有 aspect/ratio/比例 字样） |
| **G3** | register | R5 | plateau.geometry（若声明）及器件标签必须匹配实际 L/W；所有 measuring task 另要求四档以上内部等比例尺寸 ladder、block period、W/窗口覆盖与完整预算预检。论文几何/曲线仅供 T5，不能替代内部梯级。 |

P7 防的是最便宜的对齐方式：把 `ucf_rel` 从 0.30 放到 0.99，任何结果都能"通过"。
所以判据文件和锚点一起冻结。合法的调整走 `register.py --amend --reason '...'`
（R5b：不能改写，只能留痕）；`anchors`/`plateau`/`budget` 连 amend 都不许，只能重开 CASE。
`thresholds.json` 的变化在 P6 里降级为 soft（数字仍有效，判决要重算），amendment 之前是 hard。

P6 只冻结**物理生产者**（`common/P HYSICS` 列表：spec、model、discretize、device、
leads、rgf、solve、ensemble、stats、predict）。改 `report.py` 或门禁本身**不**使物理结果失效，
否则会训练人忽略 stale 警告；改求解器必须失效。

## 四张清单（C 系列）

| 门 | 阶段 | 查什么 |
|---|---|---|
| **C1** | spec | 清单 1：`dim` 与张量积维数一致、`operators` 覆盖全部基（含 `sx_tz` 这类部分张量积简写）、`g` 与基矢不双计 |
| **C2** | spec | 清单 2：每个 term 有 class/role、每个参数有 unit/source、H 逐元 Hermitian，且 H(k) 里**没有来历不明的符号**（拼错的算符会安静地消失，必须由 S4 抓） |
| **C3** | spec | 清单 3：T/P/spin 三个声明齐全（含 mechanism）、零场也写出、RMT `predicted` 完整 |
| **C4** | spec | 清单 4：`a > 0`、`declared_powers` 与 `dims` 一致、几何与能量在带内 |
| **C3b** | symmetry | 声明的对称类 == H(k) 验算出的对称类（`symmetry_check.py`） |

C3b 是唯一"验算而非相信"的门禁。示例 CASE 就是被它抓住的（声明 T 保留，实际被 SOC 破坏）。

## 编译（B 系列）

| 门 | 查什么 |
|---|---|
| **B1** | `build/model.json` 的 `spec_sha256` == 当前 spec 的语义哈希；`max_range` 与声明一致 |
| **B2** | 每个 `R` 都有 `T_R = T_-R†`（误差 < `model_herm`） |
| **B3** | 小 k 极限 `H_lattice → H_continuum`（< `continuum_rel`） |
| **H1** | layers | `principal_layer.json` 绑定当前 spec/model/代码/阈值；H00 Hermitian，三层直接模型可由 H00/H01 重建，声明的二维 open-edge 配位匹配，左右 QEP 表面自能在引线能量可构造；H01 秩作为诊断量记录 | H00/H01 定义错、层周期不适用、边界切错或求解器无法构造 lead 模态；需修正有论文依据的超胞/主层后重跑 |
| **B4** | 准一维子能带与电导台阶一致（`scripts/wire.py`）：平台是 `g` 的整数倍、每个上升沿落在子能带底、`count_modes` == 实测通道数、`G(E)` 在窗口内不降、最低子能带曲率 > 0；`leads.mode: separate` 时验中心材料匹配引线的明确标注辅助器件，同时保存实际接触曲线（不强求整数）；仅 BdG 的正常态台阶判 NA。生成 `results/wire.json`，图见 `figures/subbands.png` / `figures/quantized_conductance.png` |
| **K3** | 电导台阶按 `g`（模式量子）量子化：`results/wire.json` 的每个台阶都是 `g` (e²/h) 的整数倍（`wire_step_rel`）。把论文的 4e²/h 单位与工具的 e²/h 之间的换算变成一个被检验的数字，而不是一句话 |

B1 用**语义哈希**（排除 `_root`）：移动 CASE 目录不需要重编译。H1 在 model build 后、wire/clean 前执行；晶格几何输入格式见 `references/13-principal-layer-geometry.md`。

## 清洁极限（K / Q）

| 门 | 查什么 | 红了意味着 |
|---|---|---|
| **K1** | `T = g*N_modes`，`|T/(gN)-1| <= modecount_rel`；`leads.mode: separate` 时判 **NA** | 求解器错（自能/Γ/通道/块约定），不是精度问题 |
| **K1b** | 有独立引线时：`0 < T <= min(N_lead,N_device)(1+tol)`，且 kwant 复现 < `backend_rel` | 自能没装配对（`Vc`/`EF_lead`/块形状），或通道数错；缺 `results/backend.json` 直接 FAIL |
| **K2** | 双网格通道计数一致 + EF 离带边 > `margin_floor` | 通道计数不稳定，或 EF 落在带边 |
| **Q1**（可选） | Kwant 独立后端与 RGF 一致（< `backend_rel`）；新 CASE 还要带 reference class、两个实现的独立代码身份、共享部分/适用范围、自验证方法及 residual | 某个后端的模式分解错；reference 自身未验证或代码身份重合也 FAIL |

**K1 与 K1b 是互斥的两条路，不是"松紧两档"。** `leads.mode: same` 时引线就是第 0 块，
`T = N_modes` 是精确恒等式，K1 硬查（`separate` 时它的前提不存在，判 NA 并写明理由）。
`mode: separate` 时器件里真的串了个接触，`T` 只能被上界约束：K1b 查上界 + 一个独立
后端的证词。**上界越了**说明装配错了（不是"接触很特别"）；**后端不一致**说明我们和对
方案之间对"引线费米能/界面键"的理解不同。K1b 可以 BLOCKED_ENV（kwant 装不上），
但文件缺失是 FAIL——"没查"不算"通过"。

新增 assurance diagnostics 的 CASE：RSI proposal 必须包含至少两个竞争假设及其可区分预测；实验命令在 CASE 副本中执行，输入/输出哈希和结论写入 ledger。Supports/rules_out 必须引用成功且隔离的命令；失败/超时只能记 inconclusive。结论不是物理测量、不能改 gate、不能解锁 production。新增 assurance references 的 CASE：Q1/K1b 必须验证两个 executable implementation 身份不同，并验证 reference 自身 residual/适用范围。legacy CASE 不回填这类 receipt。

## 预览与诊断（M / L / X / V）

这四道门对应"可以不做，但做了就必须能查"的分析。**默认 NA**：只有 spec 里显式打开才查，
打开之后缺文件就是 FAIL（不许"打开了但没跑"）。

| 门 | 阶段 | 查什么 | 红了意味着 |
|---|---|---|---|
| **M1** | clean | `fermi.py` 的 DOS/费米面预览与 `model.json` 一致、`EF` 在带内、离带边 > `band_edge_margin`（1D/2D/3D 均适用；3D 额外给 `A_FS/4π`） | `EF` 落在带隙或带边，"通道数"没有意义 |
| **L1** | clean | `L/xi <= localization_safe`（默认 0.5） | 这个"平台"其实是局域态的尾巴，UCF 那套统计不适用 |
| **X1** | predict | `axes.json` 每个组合都测完，且每个点 `nconf >= nconf_min` | 把 nconf=10 的点当作曲线，误差棒是假的 |
| **V1** | clean | BdG：S 矩阵幺正（`R+T=N`、`Tr(t†t)` == Γ 迹公式）、通道可判粒子/空穴、`G(0)/N_particle = 2` | 反射矩阵写错（常见：用了左连 GF 而不是两边闭合的 `G_11`） |

三条设计要点：

1. **M1 的"EF 在带内"是可执行断言**，不是提醒。带外就是 FAIL，因为没有通道。
2. **L1 用"平均指数"而不是"平均 ξ"**：ξ 服从指数分布，单个共振构型就能把 `mean(ξ)` 拖到 1e11。
   正确做法是 `ξ = 1/mean(1/ξ_i)`（自平均量是 γ），`xi_median` 一并写进 json 备查。
3. **V1 的通道基矢是 Γ = i(Σ−Σ†) 的本征基**，不是 QEP 原始本征矢：
   QEP 本征矢在普通内积下不正交（`|Φ†Φ−I| ~ 1`），直接拿来写 t 会让 `T = N_modes` 差 4 倍。

## 系综（E）

| 门 | 查什么 |
|---|---|
| **E1** | `nconf >= nconf_min`（默认 50）；`ensemble.json` 是 production 来源 |
| **E2** | 每个构型有记录种子，且按 `(seed_base, w_index, i)` 可重算 |
| **E3** | 累计 ensemble 墙钟小时不超过注册预算 × `caps.factor`（预检计入已用额度）。新事件用 `run_wall_s` 增量；旧 checkpoint 按文件/代码版本求增量避免重复计费。字段历史命名 CPU·h，当前并行计数实际为墙钟而非进程 CPU 用量；旧重算若计数恰与上次相同无法可靠区分。 |

## 统计（T / R）

| 门 | 查什么 | NA 的条件 |
|---|---|---|
| **T1** | 窗口内 `spread/mean <= plateau_flat` | 无窗口 |
| **T2** | 窗口内 `min <G> > 1`（扩散区） | 无窗口 |
| **T3** | `|mean ΔG - expect|/expect <= tolerance_rel` | 未注册期望 |
| **T4** | **必做内部尺寸收敛**：至少 4 个注册几何，各轴同比缩放且满足 block period；最大三档的两组相邻尺寸窗口均值、逐 W 的 ΔG 及独立-bootstrap 95% 差值区间都落在事前注册的 `size_rel + size_abs` 等效界限内 | 不允许 NA（measuring task）；无产物为 INCOMPLETE，观测不收敛为 FAIL |
| **T5** | 可选论文数值曲线对照：相同几何/W/操作/单位和已封存曲线 artifact；与内部 T4 分开 | 未注册论文曲线时 NA；声明论文尺寸但缺数值曲线为 INCOMPLETE |
| **R2** | `ΔG` 与 `sqrt(2/(15β))` 一致，或按区间判 NA | 弹道/局域化区 |
| **R3** | `P(s)` 的 KS 最近类 == 注册 β | 能谱不足 |
| **S1** | 若某锚点用 EF 扫描操作（metric 以 `delta_G_ef_sweep` 开头），它必须由 skill 的 `scripts/ef_sweep.py` 产出：`results/ef_sweep.json` 存在且带 `ef_sweep_code_sha`/`model_sha`，且 `targets.ef_sweep.enabled=true`。不允许用 CASE 本地脚本算完后冒充门禁内的数字 | 论文头号数字不在门禁覆盖内 |

NA 必须写理由：`anchors_check` 与 `stats` 都把理由写进 json，报告照抄。

## 锚点（A）

每个锚点必须带 `kind`（R9）：`paper`（论文原话，须有 verbatim `quote` + `locator` + `from_claim`，
且该 claim 存在于 `spec/extracted.json`）、`theory`（RMT/GOE 等独立理论预言，是**对照**）、
`algorithmic`（方法恒等式）。只有 `kind=paper` 的锚点被违反才叫“与论文不符”；对照失败不算。
锚点还必须带 `definition`（R10）——它比较的那个**操作**；若与 metric 实际测的操作不符
（例如把“固定 EF 的无序系综 δG”当成“扫 EF 的 δG”），`anchors_check` 直接判 NA，绝不许写成
AGREE/DISAGREE。

| 门 | 查什么 |
|---|---|
| **A1** | 每个注册锚点都被比过一次（没有“注册了但忘了比”） |
| **A2** | 没有 `kind=paper` 锚点被违反；`theory`/`algorithmic` 对照单独列出，绝不冒充论文不符 |
| **A3** | 锚点带可机器检验的出处：kind 合法；`paper` 有 verbatim quote（不含省略号/拼接）+ locator + from_claim 在 extracted.json 里（R9） |
| **A4** | 每个锚点声明的 `definition` 就是它那个 metric 实际测的操作（R10）；不符即 NA |

三态：`AGREE / DISAGREE / NOT_APPLICABLE`。条件不满足时必须是 NA，
不许把“没查到”写成“符合”。

## 报告（F / W）

| 门 | 查什么 | 防的是什么 |
|---|---|---|
| **F1** | schema-2 每次数值出现的字段路径、值/类型/格式、文件哈希及封存事件精确匹配；旧 schema 不通过 | 同值猜出处或事后补封存 |
| **F2** | 报告门禁代码/状态与快照及 fresh audit 一致；只出现代码名不够 | 过期快照或篡改状态 |
| **F3** | 数字引用的原始事件实际封存对应文件哈希，事件与链均有效；不仅检查 ledger 字样 | 无效引用或报告自签来源 |
| **F5** | 每次 audit 重新检查来源对应图片、图片/数据/代码哈希及报告嵌入链接；每个标准图必须是独立单图 PNG，`figures/` 中未登记 PNG（含 montage/contact sheet）判 FAIL；measuring task 的内部尺寸研究要求独立 `scaling.png`，缺计算为 INCOMPLETE | 旧 PASS、删图、漏嵌入或用合并图冒充逐图交付 |
| **F4** | 迭代会话关闭、证据哈希/命令引用/快照 diff 一致；未完成为 INCOMPLETE，损坏为 FAIL | 自报日志冒充执行证据、缺失档案或未停止却宣称完成 |
| **W1** | pilot 数字没有被当作 production 引用（出现 `pilot` 标签才允许） | 用 pilot 冒充结果 |

F1 使用 schema-2 出现位置标记，每个字段有 JSON 路径、原值/类型、格式、来源哈希及
原始 ledger 封存事件。门禁表由 F2 独立检查状态快照；普通整数、浮点数不能靠相同数值
在别处出现而获得出处。详见 `12-task-acceptance-provenance.md`。

---

## 准入逻辑（audit.admit）

```
target = 目标阶段
前面每个阶段的非可选门:
    PASS 或 NA      -> 继续
    FAIL            -> 阻断
    INCOMPLETE      -> 阻断（还没查 != 通过）
    BLOCKED_ENV     -> 阻断（仅 OPTIONAL 阶段放行：Q1）
目标阶段的门有红 -> 阻断（目标阶段本身必须干净）
```

`--next` 输出**一条**命令：有红门先修红门，全绿才给下一步。

## 三道门的说法

对外只有三句话，对应三个阶段：

1. **"模型算的是你写的那个模型"** — C1–C4、B1–B4、C3b
2. **"求解器算的是那个模型"** — K1/K1b–K2、Q1、E1–E2
3. **"数字支持你写的那句话"** — T1–T4、R2–R3、A1–A4、G1–G3、K3、S1、F1–F3、W1

任何一句没有机器证据，就不许说。
