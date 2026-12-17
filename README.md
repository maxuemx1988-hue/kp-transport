# kp-transport

> **Derive a tight-binding model from a paper's low-energy effective Hamiltonian,
> then solve conductance and its fluctuations.** Turn k·p parameters into a lattice
> model, compute transmission / conductance / quantized steps / disorder ensembles /
> UCF amplitude — every number auditable against code, ledger entry and pre-registered
> expectation.
>
> 从论文的**低能有效哈密顿量（k·p）与参数**推导**紧束缚格点模型**，
> 再求解**电导**与**电子涨落（UCF）**，并以门禁（gates）保证"这个数字是真的"。

`kp-transport` 是一个面向 [pi](https://github.com/) 的 skill（也可当独立 CLI 工具链用）：
它把「读论文的 k·p 参数 → 映射到格点得到 TB 模型 → 解电导/台阶/无序系综/涨落」
这件事，从一次性脚本变成一条**有准入、有账本、可复核**的流水线。

---

## 直接使用

准备好真实论文 CASE 后，使用统一入口。

```bash
kp-transport doctor --api
kp-transport run --root /path/to/CASE --context sources/review.md --detach
kp-transport status --root /path/to/CASE --json
```

再次运行同一条 run 命令会核验已有产物并续跑。它保留每篇共享预算、注册承诺和封印样本，最多四个数值进程。只有报告准入与冻结任务签收都接受，才返回 COMPLETE。模型要求修订、程序错误、任务只完成前缀分别有独立状态和退出码。

安装路径、部分阶段运行、断点恢复与完整退出码见 [命令入口](references/19-command-runner.md)。

## 它解决什么问题

把论文的低能模型落到格点上再算输运，最常见的失败不是"算不动"，而是**悄悄对齐**：

- 阈值是看到数字之后才定的；
- 窗口是在结果出来之后才改的；
- 论文的公式抄了，论文的**数字**混进了拟合；
- 官方代码当了求解器，于是测的是它、不是自己的模型；
- 求解器能跑通，但器件根本不是一根量子线。

`kp-transport` 的做法是把这些"事后自由"全部**在第一个结果数字之前冻结**（pre-registration），
然后做阶段准入；门禁数量由 `python3 scripts/facts.py` 输出（不在此手写）。红了不许往下走，`INCOMPLETE`（没查过）不等于通过。

## v3.0.0 正式版：可选网页验证、求解器指纹解耦、大截面预筛与统一命令入口

- **网页验证可选化（无网页对照组直接跳过）**：模板默认 `study.web_validation.enabled: false`；仅在显式开启 `enabled: true` **且**提供有效网页对照组（`sources/web-inputs-only.json` + `sources/web-input-receipt.json`）时执行 `web_validate` 与 `W2`。若未启用、未提供网页对照组或页面无对照曲线，直接跳过该模块（`W2` 判 `NOT_APPLICABLE`）。
- **`solver_sha` 与 `physics_sha` 解耦**：新增仅覆盖 10 个核心求解脚本的 `solver_sha()` 与 `compatible_physics_sha()`，修改外围统计、预筛、窗口或研究计划代码不再作废已算好的 `ensemble` 构型样本。
- **大截面通道预筛（`512 < N ≤ 4096`）**：`rgf.count_modes_sparse` 支持内存受控的分块批量本征计数，`feasibility.preview` 块维度上限从 `512` 提升至 `4096`。
- **尺寸阶梯退出码与 `T4` 物理门禁解耦**：`stats.py sizes` 在完成预注册阶梯或到达有界停止（`converged` / `maximum_registered_size_reached` / `budget_exhausted`）后返回 `0`，保证后续 `anchors` 与 `report` 阶段正常出报告，物理未收敛结论原样保留在 `T4` 门禁中。
- **审批快照隔离与增量证据追踪**：`pipeline.snapshot` 排除 `results/model_decision_*` 与 `model_execution_*` 元数据文件，并在 `source`/`design` 决策中记录和提示 `approval_dependencies` 更新状态。
- **研究预筛、原子高斯无序与共享预算**：支持可选洁净通道可行性预筛、显式候选器件设计、每篇 500 CPUh 共享预算预约（最多 4 数值进程、BLAS 单线程）、model2 接管范围保护、Kwant 二维/三维有限子集及二维原子级高斯 $K_0$ 无序。老 CASE/阈值与封印历史保持只读不迁移。完整版本说明见 [v3.0.0 release 说明](releases/v3.0.0.md)（历史 RC 说明见 [v3.0.0-rc1](releases/v3.0.0-rc1.md)）。

## 核心主张

> 任何写进报告的物理数字，都必须能回答"谁算的、用哪份代码、在哪个时刻、
> 和哪个事前注册的期望比过"。**回答不了的数字不写。**

## 全流程模型路由（必需）

配置唯一来源为 `/public/home/maxue/RSI/kp-transport/key`。新 CASE 的全部阶段决策由 model 1
产出，宿主 agent 负责执行工具与核验，不替代模型决策。PDF 先运行 `pipeline.py ocr`，
使用 image ocr model 1，失败后按配置切换 image ocr model 2，完整逐页识别。主流程采用 `pipeline.py decide PHASE` 后
`pipeline.py run PHASE --decision N`；source/design 阶段先由 model 1 解释和给出建模方案。
自纠错调用 model 1，连续两次连接或响应/提案失败后 model 2 接管；状态与主流程/OCR 隔离。
D2 检查调用、执行和产物证据。运行方式的唯一规范是 `references/11-auto-iteration.md`。

## 十一阶段数值脚本（由 pipeline.py 白名单执行）

```bash
S=<skill-dir>/scripts
python3 $S/init.py --into <CASE>          # 从 templates/ 复制 spec/
cd <CASE>

python3 $S/register.py                    # register : 冻结锚点/窗口/预算（在算之前！）
python3 $S/model.py                       # build    : spec -> build/model.json
python3 $S/principal_layer.py             # layers   : derive and certify H00/H01
python3 $S/symmetry_check.py              # symmetry : 声明的对称类 == H(k) 真实对称类
python3 $S/wire.py                        # wire     : 准一维子能带 + 电导台阶
python3 $S/solve.py clean                 # clean    : T = g·N_modes 必须精确成立
python3 $S/ensemble.py --pilot            # clean    : 只测速，不产生任何结果数字
python3 $S/ensemble.py --jobs 4           # ensemble : G(W, config)，可恢复
python3 $S/regime_run.py                  # ensemble : 可选/平台：固定横截面 Ohmic 长度诊断
python3 $S/stats.py plateau               # stats    : ⟨G⟩, Var(G), ΔG 与平台/精度判定
python3 $S/stats.py sizes --jobs 4        # stats    : 必做内部固定长宽比尺寸收敛；论文曲线另做 T5
python3 $S/predict.py rmt                 # predict  : UCF 预言 vs 实测
python3 $S/predict.py wd                  # predict  : P(s) 的 KS 分类
python3 $S/anchors_check.py               # stats    : 注册锚点 vs 测量
python3 $S/web_validation.py              # report   : 可选：提供网页对照组时执行本地重放与 W2 对照
python3 $S/report.py                      # report   : REPORT.md + numbers.json + 图
python3 $S/audit.py --target report       # 准入    : 全绿才算签收
python3 $S/review_html.py --root .        # 可选    : 给专家的自包含 HTML（图内嵌、原文对照）
```

`python3 $S/next.py` 永远只给一条下一步（有红门先修红门）。
`audit.py --json` 给机器可读状态；`audit.py --target clean|ensemble|stats|report` 做阶段准入。

> 每个 CASE 入口和每次失败 audit 后，agent 还应运行 `python3 $S/audit.py --root <CASE> --auto`
> （或等价的 `iterate.py --root <CASE> auto`）：有已到达阻塞且任务尚未完成时，自动调用配置模型并归档
> 一个 proposal（模型输出绝不自动执行）；任务已满足冻结契约时直接返回 `task_complete`，不调用模型。

## 任务契约与最终验收（v1.3.0 引入；现行规范见 references/12）

新 CASE 的 `spec/task.json` 必须先写清原始请求、任务模式、参数/几何/EF 覆盖、
交付物和明确排除项；init 创建的 draft 不能直接注册。D1 冻结并校验契约，
注册后缩减任务须新 CASE，旧 CASE 不自动补契约。支持 derivation / solver_validation /
conductance_curve / ucf，诊断阶段不能替代整体任务。

`audit.py --target clean --entry` 检查阶段入口；`--target report` 检查所有阶段（含
全部报告门禁）；`--complete-task` 按冻结任务验收。schema-2 报告使用精确 JSON/YAML
字段、生产时来源哈希和 ledger 事件绑定每次数值出现，拒绝旧结果事后补封存。
细则和迁移边界见 `references/12-task-acceptance-provenance.md`。

正常态 wire 启用时必须交 `subbands.png` 与 `quantized_conductance.png`。独立引线
只使实际接触器件的整数恒等式不适用，不取消辅助量子化验证：B4/K3 测试中心材料匹配引线的
辅助器件，图上标注用途并保留实际接触曲线；实际器件仍由 K1b 校验，BdG 由 V1 校验。

新增 task 模板启用 `assurance: {schema: 1, diagnostics: true, references: true}`：RSI proposal 必须有竞争假设与预测，诊断命令在隔离 CASE 副本执行并需人工评估；诊断不构成生产数据或门禁 PASS。独立后端记录两个实现身份/hash、共享组件、适用范围、自验证 residual。历史 CASE 不回填。细则见 `references/11-auto-iteration.md` 和 `scripts/reference_evidence.py`。

新模板默认开启 `assurance`。RSI 诊断需提出至少两个竞争假设，在 CASE 副本 `runs/diagnostics/` 中捕获执行并审查结论；诊断不等于物理 PASS，不能解锁生产。独立 reference 需记录实现身份/hash、共享部件、适用范围和自验证残差；仅“另一个函数名”不算独立。旧 CASE 不追溯补 receipt。

v2.9.0 支持不提供 shape ratios：程序默认选择有限横截面的准一维研究形状（二维约5:1、三维约5:1:1），也可显式选择 square/cube 或自定义比例；实际形状来源与物理长度比例会归档，绝不假称论文参数。真 1D 链不混称准一维。任务明确结束、而严格来源封印与原始样本校验仍无完整平均电导/涨落时，model2 在全新 sibling CASE 直接从 source/design 全流程重跑一次；既不继承结果/批准/注册/账本，也不无限递归，父预算和失败原因保留。Var(G)=0 或单纯平台 FAIL 不算缺数据，也不会靠第二次抽样隐藏结果。细则见 [UCF 平台目标](references/15-ucf-platform-objective.md) 与 [model2 全流程接管](references/16-model2-fullflow-takeover.md)。

v2.8.0 将模型来源与目标分开，Var(G) 为 UCF 平台主量；采样精度、扩散区和固定形状尺寸收敛分开验收。结构化网页 input-only receipt 仅替代 OCR 获取证明，保留 source/design 与 D2。

v2.7.0 新 CASE 还默认启用 runtime/records/statistics：生产在暂存 CASE 执行，成功退出再按可恢复清单发布；进程组超时清理、运行锁、不可变样本与严格恢复，防止孤儿 producer 污染。统计输出加入 bootstrap 区间、偏度/峰度和离散峰位不确定性；T1 从原始 ensemble 重算校验，报告区分采样与系统误差。详见 [五项改进接口与边界](references/14-assurance-runtime-statistics.md)。

## 自动纠错与报告档案

运行 skill 的 agent 会按 `references/11-auto-iteration.md` 执行有界诊断/修复循环：
先登记单一假设与判别实验，验证后保留或回滚，再决定继续或停止。
`scripts/iterate.py` 将每轮前后 audit、动作、结果、diff 和日志追加到 CASE ledger，
`report.py` 自动把这些档案和停止结论写入 REPORT.md。
默认最多三轮，连续两轮无进展即止；还有注册的计算预算约束。
使用 `iterate.py auto` 作为 CASE 入口/失败审计后的自动入口：有已到达阻塞时调用配置模型并自动归档 proposal；模型给出的命令/补丁绝不自动执行，仍由 agent 审核后通过 `run --timeout SECONDS -- executable args...` 捕获判别和测试，`end` 自动生成前后源码 diff。F4 检查档案完整和会话关闭，阻止不完整报告准入。历史手工日志明确标注为自报证据，不能冒充机器执行结果。

符合预期或事前容差、无法归因、无进展、预算耗尽或需要科学裁决时汇报。
停止不是放行：红门仍保持原状态。默认推理模型为 `deepseek-v4.1-flash`，由活动 agent
通过 `scripts/model_call.py` 调用并执行、核验动作；`iterate.py` 负责取证和限界。
自迭代主模型连续两次连接/服务或输出/提案失败后，文件中的 model 2（当前 `gpt-6.1-sol`）接手，
同一迭代会话保持备用模型。URL、API Key 和模型名读取
`/public/home/maxue/RSI/kp-transport/key`；用 `model_call.py --check-config` 本地校验。`iterate.py auto` 在模型配置缺失时明确返回 BLOCKED_ENV，不会假称完成调用。
每个会话复用同一 `--state` 文件；完整调用与错误分类见 `references/11-auto-iteration.md`。
PDF 图像/OCR 解析读取 `image ocr model 1` 和 `image ocr model 2` 配置字段：先用主 OCR，
对空/非法/截断、连接错误和 408/429/5xx 有界重试后切换 OCR fallback；两者均失败才阻断。
通过 `model_call.py --task image-ocr` 提交页面图像，使用独立状态文件，且 OCR fallback 不接管主流程或自迭代模型。
普通可逆实现修复自主继续；不能修改科学承诺去消红。

所有 conductance_curve/ucf 任务都必须做**模型自身内部有限尺寸收敛**，不因论文没有尺寸数据而跳过。`pipeline.py decide register` 在请求 model 1 注册审批前自动登记七档固定长宽比候选梯级（比例 1、1.25、1.5、2、2.5、3、4），并预检整梯级预算；先计算四档，未收敛则按已注册顺序追加，收敛、预算耗尽或到达最大倍率时停止。不会根据结果临时改尺寸。T4 检查最大三档的两组相邻几何，窗口平均与逐 W 的 ΔG 并结合 bootstrap 95% 区间判定。论文曲线是独立 T5。详见 references/06。

## 八条红线

| | 规则 |
|---|---|
| **R1** | `spec/` 是唯一入口。命令行不能临时定义物理：`--root` 之外没有物理参数。 |
| **R2** | reference 只做**教练**。论文公式可以抄，论文*数字*只能进 `anchors.json`（事前注册），不能进代码；官方代码可以读，不能直接当求解器。 |
| **R3** | 三道门缺一不可：**模型门**（C1–C4, B1–B4, C3b）、**求解器门**（K1/K1b–K2, Q1, E1–E2）、**结论门**（T1–T4, R2–R3, A1–A2, F1–F3, W1）。 |
| **R4** | 锚点**先注册、后比对**。想改已注册的锚点 → `init.py --reset` 开新 CASE，旧历史进 `archive/`，永不删除、永不编辑。 |
| **R5** | 决策不可事后回填（`decisions.json` 的 `chosen ∈ options`，`why` 非空）。 |
| **R6** | 预算先写死（`budget.json`），pilot 实测速率后外推，超支不开跑。 |
| **R7** | 数字不许手写。报告里每个数字都经 `Num` 登记 `(text, value, json_path, source_sha256, ledger_n, event_sha256)`（schema-2），门禁 F1/F3 按位置反查。 |
| **R8** | 不可核验的引文不是证据（`verified: true` 必须配逐字引文 + 定位）。 |

## 门禁是四态，不是布尔

`PASS` / `FAIL` / `INCOMPLETE`（还没查） / `NOT_APPLICABLE`（此处不可查） / `BLOCKED_ENV`（环境坏了）。

- `INCOMPLETE` **阻断准入**：没查过 ≠ 通过。
- `NA` 必须写理由；不许把"没查到"写成"符合"。
- gate 不抛异常：崩溃的 gate 记为 `FAIL`。
- 只有 `OPTIONAL = {Q1, K1b}` 允许 `BLOCKED_ENV` 放行。

## 示例

| 目录 | 是什么 |
|---|---|
| `examples/toy2band` | 各向异性两带 k·p + 保 T 的 SOC 的机制演示：清洁极限 `T/(gN)=0.9999996`、30 个台阶全落在子能带底、UCF `ΔG=0.398` vs `0.365`、kwant 独立后端差 `6.7e-7`。 |
| `examples/prb111-214203` | **外部论文验收**：PRB 111, 214203 (2025) Fig. 3(a) 的 `ΔG ≈ 0.390`。论文引线是另一种材料（`separate`），复现得 `0.3607`（rel 7.5%），并**归因**而不是对齐。 |
| `examples/prb111-214203-lead-same` | 同一篇论文的默认引线对照（`ΔG=0.3571`，rel 8.4%）。 |

每个 CASE 都带完整证据链：`spec/`（事前注册）、`results/`（测量）、
`reports/ledger.jsonl`（哈希链账本）、`reports/REPORT.md`、`reports/EXPERT_REVIEW.html`（给专家看）。

`examples/prb111-214203` 是一个**不是为这个工具写出来的** CASE；它反过来抓到并修掉了
六个真问题（`transport_axis` 记录但未使用、`monomial_terms` 静默丢项、准一维 UCF 系数
用在方形截面、阈值文件无人冻结、引线恒等于中心区、换引线后锚点语义失效）。

## 目录

```
scripts/     事实：spec→模型→求解→系综→统计→报告→门禁（+ 可选分析）
references/  知识：四张清单、映射、求解器、平台、RMT、门禁、ledger、排错
templates/   可运行的 spec 起点（model.yaml + JSON 模板 + leads.yaml.example）
examples/    三个完整 CASE（见上）
tests/       机制测试：python3 -m pytest tests -q
VERSION      与 SKILL.md frontmatter 的 version 一致（scripts/facts.py 会校验）
```

`python3 scripts/facts.py` 打印真实计数（门禁数、脚本行数、references 与 tests 数量、物理指纹），
文档里不给手写计数。

## 安装

作为 pi skill（推荐）：

```bash
git clone <this-repo> ~/.pi/agent/skills/kp-transport
# 或
pi install git:github.com/<owner>/kp-transport
```

作为独立工具链：把 `scripts/` 放到任意路径，直接 `python3 scripts/<stage>.py`。
脚本只依赖标准库 + `numpy` / `scipy` / `pyyaml`。

## 环境要求

- Python ≥ 3.10
- `numpy`, `scipy`, `pyyaml`（核心）
- `pytest`（测试）
- `kwant`（**可选**：作为独立第二求解器做交叉验证，门 Q1 / K1b；装不上时记为 `BLOCKED_ENV` 放行）

## 测试

```bash
python3 -m pytest tests -q        # 机制测试，约 3 分钟
```

维度覆盖不是声明而是测试：同一套脚本跑通 1×1（g=2）、2×2、4×4、6×6、8×8
以及 BdG 4×4（Nambu）和 k³/k⁴ 翘曲，每种都要求 `T = g·N` 与声明对称类成立。

## 不做的三件事

明确**不声称**，写在这里是为了不让别人以为它能做：

| 不做 | 真要做需要什么 |
|---|---|
| 有限温度（费米窗平均） | 对 `T(E)` 做 `-∂f/∂E` 卷积，并且 `ΔG` 的 RMT 期望要重算 |
| 自能 / 多体 / 声子 / 电声 | 换掉的是整条方程链（NEGF + 自能迭代），不是加个开关 |
| 非线性 I–V（非平衡） | 需要非平衡分布 / 散射态，另一个求解器 |
| 与中心区**不共格**的引线 | 共格超胞 + 界面散射矩阵 |

## 版本

`v2.4.0` — 增加论文晶格几何到 H00/H01 主层构造与 H1 门禁。见 `VERSION` 与 `SKILL.md` frontmatter（两者必须一致）。

## License

Apache-2.0，见 [LICENSE](LICENSE)。
