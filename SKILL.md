---
name: kp-transport
description: 从论文的低能有效哈密顿量（k·p 多项式 / 紧束缚参数）推导可计算的紧束缚格点模型，再求解量子输运电导（透射、量子化台阶、无序系综 ⟨G⟩(W)）与电导涨落（UCF 振幅 δG、P(s)、平台与尺寸收敛），并以门禁保证每个数字可核验、可追溯。当任务涉及「把 k·p 参数映射成 TB 模型」「RGF/Kwant 求解电导与台阶」「无序系综与 UCF 涨落」「结果对不上要归因」时使用。入口 A（已有 tb 模型）与入口 B（只有 k·p 多项式）都覆盖；不适用于纯解析推导或实验数据处理。
version: 1.2.1
---

# kp-transport

把论文的**低能有效哈密顿量与参数**（k·p / 紧束缚）推导成**紧束缚格点模型**，
再解出一串**可核验**的**电导与电子涨落**数字：`spec/` 是唯一入口，
`scripts/` 是流水线，`reports/ledger.jsonl` 是不可篡改的历史，47 道门禁是准入。

核心主张只有一句：**任何写进报告的物理数字，都必须能回答"谁算的、用哪份代码、在哪个
时刻、和哪个事前注册的期望比过"。** 回答不了的数字不写。

---

## 0 · 先看这三个文件

| 文件 | 作用 |
|---|---|
| `references/01-checklists.md` | **四张清单**：基矢 / H0(k) / 对称性破缺与外场 / 动量→格点与几何 |
| `references/08-gates.md` | 47 道门禁的完整表，红了先查这里 |
| `VERSION` | 与本文 frontmatter 的 `version` 必须一致（`scripts/facts.py` 会报） |

## 1 · 九阶段流水线

```bash
S=~/.pi/agent/skills/kp-transport/scripts
python3 $S/init.py --into <CASE>          # 复制 spec/ 模板
cd <CASE>
python3 $S/register.py                    # register : 冻结锚点/窗口/预算（在算之前！）
python3 $S/model.py                       # build    : spec -> build/model.json
python3 $S/symmetry_check.py              # build    : 声明的对称类 == H(k) 真实对称类
python3 $S/wire.py                       # wire     : 准一维子能带 + 电导台阶（门 B4）
python3 $S/fermi.py                       # clean    : 可选：DOS/费米面预览（门 M1）
python3 $S/solve.py clean                 # clean    : T = g*N_modes 必须精确成立
python3 $S/andreev.py                     # clean    : 可选：BdG 分通道 Andreev（门 V1）
python3 $S/localization.py                # clean    : 可选：xi(W)（门 L1）
python3 $S/ensemble.py --pilot            # clean    : 只测速，不产生任何结果数字
python3 $S/ensemble.py --jobs 8           # ensemble : G(W, config)，可恢复
python3 $S/stats.py plateau               # stats    : ⟨G⟩, ΔG, 四个判定
python3 $S/stats.py sizes --jobs 8        # stats    : 3 档 L 的收敛
python3 $S/predict.py rmt                 # predict  : UCF 预言 vs 实测
python3 $S/predict.py wd                  # predict  : P(s) 的 KS 分类
python3 $S/scan.py --jobs 8               # ensemble : 可选：spec/axes.json 的多轴扫描（门 X1）
python3 $S/anchors_check.py               # stats    : 注册锚点 vs 测量
python3 $S/report.py                      # report   : REPORT.md + numbers.json + 图
python3 $S/audit.py --target report       # 准入：全绿才算签收
python3 $S/review_html.py --root .        # 可选：给专家的自包含 HTML（图内嵌、原文对照）
```

`python3 $S/next.py` 永远只给一条下一步（有红门先修红门）。
`audit.py --json` 给机器可读状态；`audit.py --target clean|ensemble|stats|report` 做阶段准入。

### 自动纠错与迭代（由当前 agent 执行）

**调用本 skill 即执行有界的自主诊断/修复循环，不要在第一次 FAIL 报告处直接结束。**
先读 `references/11-auto-iteration.md`，检索相关长期记忆；复制 CASE 后、注册前必须逐项核对
实际几何、plateau 元数据/操作定义、尺寸阶梯、引文单位及预算测量范围，不能只查红门或文件哈希。
再按当前 audit 的证据提出
单一可证伪假设，运行便宜判别实验，修复可逆的软件/工具/编排缺陷并验证。
普通实现修复在用户任务授权内自行继续，不逐步请求确认；涉及科学裁决、改动注册承诺
或超预算时才停止并解释。不要把每个物理 FAIL 都当作必须消除的 bug。

任务入口/失败后先执行 `scripts/iterate.py --root <CASE> enter`；按当前状态自动开启或恢复诊断，
已停止的会话不会静默重开。修改前用 `begin --note proposal.json` 登记假设，执行判别/测试用
`run --timeout 60 -- executable args...` 捕获实际输出和退出码；修改后用 `end` 自动生成 diff、
关联命令日志并登记归因与新 audit。禁止用改前测试为改后代码背书；默认至多三轮，
连续两轮无进展即停止。以 `expected / within_tolerance / cannot_attribute / no_progress /
budget_exhausted / needs_scientific_decision` 之一结束并归档结论。
`report.py` 自动附上纠错档案（包含失败/回滚和未完成轮次），再运行 report 审计。
F4 会阻断未关闭会话、证据丢失/改写及自动 diff/命令引用不一致。重复假设没有新证据则拒绝重试；
每轮最多八个捕获命令、会话最多一小时捕获墙钟，计算仍受 CASE 注册预算约束。

**停止 ≠ 签收。** “可容忍偏差”只按事前注册容差或已有明确用户裁决判断，保留 FAIL/NA/
INCOMPLETE；不能移动锚点、窗口、g 或阈值去消红。无法归因/纠错无果时报告已验证结果、
已排除假设、剩余不确定性、停止原因和最便宜的后续实验。归档简明的假设、实验依据和结论，
不记录冗长的内部思维过程。

## 2 · 三条铁律（红线）

**R1 spec 是唯一入口。** 命令行不能临时定义物理：`--root` 之外没有物理参数。
一份 CASE 目录 = 一个 `spec/`。

**R2 reference 只做教练。** 论文公式可以抄，论文*数字*只能进 `anchors.json`
（事前注册），不能进代码；官方代码可以读，不能直接当我们的求解器（否则测的是它）。

**R3 三道门，缺一不可。**

| 门 | 问的问题 | 门禁 |
|---|---|---|
| 模型门 | 我算的是我写的那个模型吗？ | C1–C4, B1–B4, C3b |
| 求解器门 | 求解器算的是那个模型吗？ | K1/K1b–K2, Q1, E1–E2 |
| 结论门 | 数字支持我写的那句话吗？ | T1–T4, R2–R3, A1–A2, F1–F3, W1 |
| 可选分析 | 这个数字在这个器件里成立吗？ | M1（EF 在带内）、L1（L/xi）、X1（扫描点够数）、V1（幺正 + 2 倍） |

**R4 锚点先注册，后比对。** `anchors.json` / `plateau.json` / `budget.json` 在第一个
产物数字之前冻结（`register.py` 记下 ledger `n` 与三份文件的 sha）。注册之后想改 →
`init.py --reset` 开新 CASE（旧历史进 `archive/`，永不删除、永不编辑）。

**R5 决策不可事后回填。** `decisions.json` 的每一条 `chosen` 必须在 `options` 里、
`why` 不能空；注册后编辑 → P4 红。要推翻旧决策：追加一条 ledger `decision`。

**R6 预算先写死。** `budget.json` 的 `total_cpuh` + `caps.factor`；`ensemble.py` 先跑
2 个 pilot 构型实测速率再外推，超支不开跑，实测值记入 ledger（E3）。

**R7 数字不许手写。** `report.py` 的每个数字都经 `Num` 登记
`(text, source, ledger_n)` 到 `reports/numbers.json`；门禁 F1 反查 REPORT.md 里的每个
数字，凑不上就红。代码 / `model.yaml` / `thresholds.json` 的 sha 随每条 ledger 记录冻结
（P6），改了物理代码旧数字立刻 stale——改报告模板则不失效（这是刻意的）。

**R8 不可核验的引文不是证据。** `meta.source.verified: true` 必须配
`spec/extracted.json` 的逐字引文；没有 DOI / 页码的表值只能当"约定"（要有 `decisions.json`）。

## 3 · 门禁是四态，不是布尔

`PASS` / `FAIL` / `INCOMPLETE`（还没查）/ `NOT_APPLICABLE`（此处不可查）/ `BLOCKED_ENV`（环境坏了）。

- **INCOMPLETE 阻断准入**：没查过 ≠ 通过。
- **NA 必须写理由**，报告照抄；不许把"没查到"写成"符合"。
- **gate 不抛异常**：崩溃的 gate 记为 FAIL，不会静默放行。
- 只有 `OPTIONAL = {Q1, K1b}` 允许 `BLOCKED_ENV` 放行（kwant 装不上不是物理证据）。
  `K1b` 只在"引线是另一种材料"时才需要，见 §4。

## 4 · 两个物理判据（最容易搞错的地方）

**弹道极限是恒等式，不是精度问题。** 零散射时 `T = g·N_modes(E)` 精确成立。
1e-3 以上的偏离意味着：传播模分类错 / `Γ` 符号错 / 通道计数错 / 块约定错。
不是"再调调 `nk`"。

**`G = g·T`，而 K1 校验的是 `T = N_modes`。** `g` 在两边抵消，所以弹道恒等式抓不到
错误的 `g`；`g` 错了会是 `<G>` 差因子、`ΔG` 差 `√g`，由 R2/T3 抓。

**引线是中心区时恒等式成立；引线是另一种材料时它失效。** `targets.leads.mode: same`
（默认）下引线就是中心区第 0 块，`T = N_modes` 是恒等式，K1 是硬门。
`mode: separate`（`spec/leads.yaml`：另一条色散、另一个 `EF`）下器件串了个接触，
`T ≤ min(N_lead, N_device)` 减去接触电阻，**恒等式的前提没了**——这时 K1 判 NA，
由 **K1b** 签收：上界不许越（越了就是自能/通道数错），且 kwant 必须独立复现到
`backend_rel`。这不是"放宽了"，是"把恒等式换成了一个上界 + 一个证词"。

**`g` 只数基矢里没有的简并。** 2×2 基矢已含 `|↑⟩,|↓⟩` → `g=1`；
无自旋 1×1 描述同一物理 → `g=2`；BdG → 强制 `g=1`。g 错 2 倍没有任何自洽性检查能发现，
所以 S3 专门查"spin 声明 + meaning=spin"的双计。

**编译出来的是不是一根量子线，要单独查（门 B4，新加的 `wire` 阶段）。** 模型能编译、
`T = g·N_modes` 能成立，只说求解器没写错；它没说这个器件是准一维的。B4 用两个**独立**
对象回答：条带布洛赫哈密顿量的本征值（`count_modes(..., return_bands=True)`）给出
`E_n(k_∥)`，`rgf.transmission` 给出整器件的 `G(E_F)`。零温、W=0、弹道、两端费米能对齐时，
每跨过一个子能带底就开一条通道、台阶高一个 `G0`。于是：每个平台必须是 `g` 的整数倍、
每个上升沿必须落在子能带底上（不在 = 输运轴反了 / 引线倒置 / 两侧 `k_⊥` 量子化不一致）、
`count_modes` 的通道数必须等于实测平台、`G(E)` 在窗口内不许下降、最低子能带曲率必须为正。
窗口取"E_F 附近最长的一段单调区间"：一整条带里可能有带隙（另一个带段），只有 E_F 所在
那段支持单调台阶，段内的下降才是错、标出带隙的下降不是。`leads.mode: separate`（接触）
与 BdG 判 NA，理由写进 `results/wire.json`。图只从 `results/wire.json` 画：
`figures/subbands.png` 与 `figures/quantized_conductance.png`（标题固定为**测试电导量子化**）。

## 5 · 示例（`examples/toy2band`，可直接跑）

各向异性两带 k·p + 保 T 的 SOC，L40W32，EF=0.80，`g·N = 9`，nconf=120：

| 检查 | 结果 |
|---|---|
| 清洁极限 K1 | `T/(gN) = 0.9999996` |
| 子能带/台阶 B4 | 30 个台阶都落在子能带底，E_F 开 9 条通道（`T=8.99999`），最低子能带曲率 `3.5e-05 > 0` |
| 对称类 C3b | `T²=+1` 且破自旋旋转 → β=1（GOE），与声明一致 |
| UCF 幅度 | `ΔG = 0.3983` vs `0.3651`，相对误差 9.1%（R2 判 **NA**：L/W=1.25 不是准一维，见 §5.1） |
| P(s) R3 | KS：β=1 `0.056` / β=2 `0.124` / β=4 `0.200` → 选 β=1 = 声明 |
| 尺寸 T4 | `0.468 (L24) → 0.395 (L40) → 0.377 (L60)`，收敛 |
| 独立后端 Q1 | kwant 与 RGF 相对差 `6.7e-7` |
| 全部门禁 | 35 PASS + 4 NA（kwant 可用）→ ADMIT report |

维度覆盖不是声明而是测试：`tests/test_generality.py` 用同一套脚本跑通
1×1（g=2）、2×2、4×4、6×6（显式算符基）、8×8（自旋×轨道×能谷）、
BdG 4×4（Nambu）以及 k³/k⁴ 翘曲，每种都要求 `T = g·N` 与声明对称类成立。

同一个 CASE 上还挂着三份可选分析：M1（`dos=0.088`、1 张费米面、`N~9.6`）、
X1（2 个 EF × 2 个 W × 50 构型）、L1 默认关闭——因为 `xi ~ 52 > 0.5 L`，
这个 40 格的玩具器件本来就不在金属区，打开 L1 会诚实地红。

这个 CASE 的 `LOG.md` 记了两次失败（窗口选到弹道区、SOC 项破坏 T 但声明保留），
两次都是**门禁先发现**的，不是人先发现的。

### 5.1 · 外部论文验收：PRB 111, 214203 (2025), Fig. 3(a)

`examples/prb111-214203`（原始运行目录 `/public/home/maxue/ucf/prb111-separate-leads`，
**这一节的数字只以它为准**）是一个**不是为这个工具写出来的** CASE：
各向异性自由电子气 `M0 + Mz k_z² + My k_y²`（`Mz=0.5, My=1.25, M0=Mx=0`），
方形中心区 `Ly=Lz=L`、`Lx=1`，`EF=0.4`，无序 `[-W/2,W/2]`，输运沿论文的 **z**。
论文的答案是 Appendix A 的 `ΔG = 0.390`（k=s=β=1），Fig. 3(a) 的横线。

论文的引线**不是**中心区的延伸：Sec. III B 明写 *"we fix the infinite left and right leads
to have isotropic dispersion to avoid the influence of lead anisotropy"*，且
`E_lead_F = 0.6` 而中心区 `E_F = 0.4`。所以这个 CASE 用 `targets.leads: separate` +
`spec/leads.yaml`（`Miso = 0.5` 各向同性，`EF = 0.6`）——接触是模型的一部分，写进
`model.json` 的 sha。

| 论文的断言 | 本工具的结果 | 结论 |
|---|---|---|
| 平台 `ΔG ≈ 0.390`（`W∈[1,2.5]`） | `0.3607`（L=40，1200 构型，rel **7.5%**） | 落在 30% 带内 |
| `ΔG(L)` 到 L=80 收敛 | 每档扫注册窗口 `W=[1.0,2.5]`（7 点）后取窗口平均：`0.3619 (40) → 0.3533 (80) → 0.3533 (120)`，从下方逼近 0.390；L80 与 L120 已停在同一点，逐 W 也收敛（`per_w_converged=True`） | 趋势与论文一致 |
| 清洁极限 | `T = 6.3952`，`n_modes`：引线 15 / 中心 7，`T ≤ min = 7`，接触代价 8.6% | K1 判 **NA**（有接触），K1b PASS |
| 独立求解器 | kwant 复现 `T = 6.39525`，rel `1.8e-6`（引线费米能靠"引线 onsite 平移 `ΔE`"精确表达） | 自能装配与 `EF_lead` 都对 |
| 正交类 β=1 | P(s) KS：β=1 `0.0096` < β=2 `0.074` < β=4 `0.151` | 选 β=1 |
| 门禁全链 | 32 PASS + 7 NA → **ADMIT report** | — |

**给专家看的版本**：`reports/EXPERT_REVIEW.html`（由 `scripts/review_html.py` 从
`results/` 与 `spec/extracted.json` 生成，单文件、图内嵌）。它把上面这张表的左栏换成
论文的**逐字原文**（带 `locator`），右栏换成落地位置与数字，再附门禁表、事前决策、
与论文的差异清单、五个待裁定问题、论文原文节选。数字仍只有 `results/` 一个来源；
页面本身不参与签收（签收只认 `audit.py --target report`）。

**同参数引线会差多少**：孪生 CASE `examples/prb111-214203-lead-same`
（`/public/home/maxue/ucf/prb111-214203-lead-same`，除引线外逐项相同、同样 `ADMIT report`）
在同样 1200 构型下给出 `ΔG = 0.3571`，rel **8.4%**，窗口平均 `ΔG(L) = 0.3571/0.3496/0.3494`（逐 W 也收敛），K1 精确成立而 K1b 判 NA。
换成论文式引线后 8.4% → 7.5%：差 ~1%，已在 1200 构型的统计误差（~2%）之内
（200 构型时看到的是 12.9% vs 9.8%，那个“引线效应”大半是噪声）；剩下的残差由有限尺寸承担
（`L = 40/80/120` 都还在 0.390 下方，且论文自己的 40×40 也在理论线下方）。
**这 7.5% 不能靠调参消掉**——这正是 R2 要的“归因”，而不是“对齐”。

它反过来抓到六个真问题，都已修：
1. `targets.transport_axis` 只被记录、不被使用（器件恒沿 `kx`）——报告会写 z 而算的是 x；
2. `monomial_terms` 把指数截到 `exponents[:dims]`，沿被丢弃方向的 `k_z²` 项**静默消失**；
3. `predict.py` 的 `2/(15β)` 是**准一维**系数，方形截面上二维值大 ~20%（论文 Fig. 3(b) 的 0.431），
   原来会拿错的系数给一个 PASS；现在 `L/W < 2` 判 NA 并指名要注册正确的 `c_d`；
4. 容差文件 `thresholds.json` 没人冻结过——看到数字后放松阈值是免费的对齐方式，现在 P7 冻结它；
5. **引线恒等于中心区第 0 块**：论文的器件根本不能用它描述（`T` 不再是整数，恒等式失效），
   而且这个偏差的量级只能靠实测量级才知道（1200 构型下 8.4% → 7.5%，~1%）；
6. 换引线之后，注册过的 `T/(gN)=1` 锚点语义失效 —— 它不是论文的数，而是自检。
   自检属于门禁（K1b），锚点只放论文印出来的数；于是重开 CASE 而不是 amend 锚点。
   开发目录 `/public/home/maxue/ucf/prb111-214203` 因此**保持 REFUSE**（历史跨了两个模型），
   根目录 `NOTE.md` 写明它不出数。

## 6 · 目录

```
scripts/    事实：30 个脚本，spec→模型→求解→系综→统计→报告→门禁（+ 4 个可选分析）
references/ 知识：四张清单、映射、求解器、平台、RMT、门禁、ledger、排错
templates/  可运行的 spec 起点（model.yaml + 9 份 JSON + leads.yaml.example）
examples/   三个完整 CASE：toy2band（机制演示）、prb111-214203（论文验收，
            独立引线）、prb111-214203-lead-same（同一论文的默认引线对照）
tests/      89 个机制测试：python3 -m pytest tests -q（约 3 min）
VERSION     与本文 frontmatter 一致
```

`review_html.py` 只做呈现：它把 `results/` 与 `reports/gates.json` 读成一张给专家的页面，
左栏是 `spec/extracted.json` 里的论文原文（逐字 + 定位），右栏是同一件事在本工具里的
落地位置与数字，再附 `spec/paper_excerpt.txt` 的段落节选。它不计算、也不新增数字；
它**不是**签收依据——签收只认 `audit.py --target report`。

`python3 scripts/facts.py` 打印真实计数（门禁数、脚本行数、references 与 tests 数量、
物理指纹），文档里不给手写计数。

## 7 · 作用域：明确不做的三件事 + 两个能力边界

不是"以后再说"，是**这一版不声称**。写在这里是为了不让别人以为它能做：

| 不做 | 为什么 | 真要做需要什么 |
|---|---|---|
| 有限温度（费米窗平均） | 方案文档的口径就是"零温 Landauer"；温度会压低 `ΔG`，改动的是统计量而非求解器 | 对 `T(E)` 做 `-∂f/∂E` 卷积（约 20 行），但 `ΔG` 的 RMT 期望要重算 |
| 自能 / 多体 / 声子 / 电声 | 零温弹道+弹性杂质，没有相互作用通道 | 换掉的是整条方程链（NEGF + 自能迭代），不是加个开关 |
| 非线性 I–V（非平衡） | 线性格林函数只给线性响应 | 需要非平衡分布/散射态，另一个求解器 |
| 与中心区**不共格**的引线 | 引线可以是另一种材料、另一个 `EF`（`targets.leads.mode: separate`），但必须同一套基矢与同一个 `lattice.a`：不共格界面是另一个器件（超胞/失配位错），不是换个文件 | 共格超胞 + 界面散射矩阵；届时 `T ≤ min(N_L,N_D)` 也要换成界面模匹配 |

另有两个能力边界：`fermi.py` 在 3D 给出 DOS 与费米面**面积**（`A_FS/4π`，coarea 公式），
但不画 3D 曲面/切面图（`nk³` 网格，默认降到 `nk=41`）；二维 `fermi_surface.png` 也还没有。
独立引线不支持 `fields.orbital_B`（Peierls 规范绑定中心区几何，S11 会拒），也不支持
BdG 中心区配独立引线（`andreev.py` 仍用中心区自己的引线）。

## 8 · 不要做的事

- 不要用 `--fresh` 去"消红"：它只清结果文件，红门的原因还在。
- 不要为了过门禁改 `thresholds.json`：阈值是承诺，改它等于换 CASE。
- 不要用数据反推 β 或 UCF 常数：β 由对称性定，数据只能证伪。
- 不要把 pilot 的数字写进结论（W1 会抓）。
- 不要在 `--pilot` 之后、生产之前忘记注册窗口（P3 会抓）。
