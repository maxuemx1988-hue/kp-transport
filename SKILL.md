---
name: kp-transport
description: 从论文的低能有效哈密顿量（k·p 多项式 / 紧束缚参数）推导可计算的紧束缚格点模型，再求解量子输运电导（透射、量子化台阶、无序系综 ⟨G⟩(W)）与电导涨落（UCF 振幅 δG、P(s)、平台与尺寸收敛），并以门禁保证每个数字可核验、可追溯。当任务涉及「把 k·p 参数映射成 TB 模型」「RGF/Kwant 求解电导与台阶」「无序系综与 UCF 涨落」「结果对不上要归因」时使用。入口 A（已有 tb 模型）与入口 B（只有 k·p 多项式）都覆盖；不适用于纯解析推导或实验数据处理。
version: 3.0.0
---

# kp-transport

把论文的**低能有效哈密顿量与参数**（k·p / 紧束缚）推导成**紧束缚格点模型**，
再解出一串**可核验**的**电导与电子涨落**数字：`spec/` 是唯一入口，
`scripts/` 是流水线，`reports/ledger.jsonl` 是不可篡改的历史，门禁是准入（计数见 `scripts/facts.py`）。

核心主张只有一句：**任何写进报告的物理数字，都必须能回答"谁算的、用哪份代码、在哪个
时刻、和哪个事前注册的期望比过"。** 回答不了的数字不写。

---

## 0 · 先看这三个文件

| 文件 | 作用 |
|---|---|
| `references/01-checklists.md` | **四张清单**：基矢 / H0(k) / 对称性破缺与外场 / 动量→格点与几何 |
| `references/13-principal-layer-geometry.md` | square/honeycomb/自定义晶格 → H00/H01 与 H1 检查 |
| `references/08-gates.md` | 门禁完整表（计数由 facts.py 输出），红了先查这里 |
| `VERSION` | 与本文 frontmatter 的 `version` 必须一致（`scripts/facts.py` 会报） |

## 新研究目标：形状优先的 UCF 方差平台（v2.9）

新的 `task.json.study.objective: ucf_platform` 将**模型来源**与**研究目标**分开。主要量为
`Var(G)`（单位 `(e²/h)²`）；`ΔG=√Var(G)`（`e²/h`）仍单独报告，且 `mean(Var(G))`
不等于 `mean(ΔG)^2`。用户无需给绝对基准尺寸或形状比例：可指定 shape family，或由 `auto` 选有限横截面 quasi-1D 形状；然后按模型维数、晶格各向异性、主层周期和资源预算设计并冻结具体尺寸。2D/3D `auto` 分别以物理比例约 `5:1` / `5:1:1` 作为研究设计起点。
程序设计的器件形状是记录明确的研究设计而不是论文输入；已有固定限域、真实边界和接触条件仍须遵守，自动选型不代表已证明通道或扩散区。true 1D chain 不是有限横截面 quasi-1D，不会混同。

新平台任务要求冻结方差平坦度、bootstrap 方差区间精度、`<G>`/洁净通道容量区间，且用
`Var(G)` 做内部固定形状尺寸收敛。真实输入约束仍须尊重；未提供的形状比例由程序作为研究设计明示选择并冻结，缺省为有限横截面的准一维器件，true 1D 不冒称准一维。有限物理厚度不可随比例缩放抹掉；非正交器件几何需显式投影。方形器件不再因准一维 `2/(15β)` 不适用而被挡住。多块/简并预测若未给
带推导与来源的方差协方差因子，必须 NA，不猜 `√g`。旧 CASE/无 `study` 契约保持原行为，
不得追溯改写。新窗口若未知，须先做探索并由独立样本确认；不能同样本选窗又确认。接口、真实支持范围和限制详见 `references/15-ucf-platform-objective.md`。

12 组结构化网页输入可用 `web_inputs.py --root CASE --snapshot inputs-only.json --entry-id ID` 生成
输入专用哈希回执，替代 OCR 的获取证明（但不绕过 model-1 source/design、注册或 D2）。
只读取白名单参数行与 Hamiltonian 文本，不开链接论文/PDF，不采纳网页验证标签；表达式保存为
不可信字符串，绝不 `eval/exec`。来源快照与回执变化须在注册前审核，禁止改写历史 CASE。

不得追溯改写。新窗口若未知，须先做探索并由独立样本确认；不能同样本选窗又确认。接口、形状族和限制见 `references/15-ucf-platform-objective.md`。

当原任务的完整系综/统计输出缺失且 task 明确结束时，model2 在干净 sibling CASE 从 source/design 重新决策并运行全流程，使用model2作为阶段决策模型，保留原失败记录与预算，不继承数值结果/审批/注册，不递归重跑。显式零涨落是数值结果，不因零值自动接管；有限数值已生成但平台验收FAIL时独立保留科学失败。详见 `references/16-model2-fullflow-takeover.md`。

## v3.0.0 正式版优化与可选网页验证

- **网页验证改为可选模块（无网页对照组直接跳过）**：新任务模板默认 `study.web_validation.enabled: false`。只有当任务显式启用 `study.web_validation: {schema: 1, enabled: true}` **且**提供了有效网页对照组快照/回执（`sources/web-inputs-only.json` 与 `sources/web-input-receipt.json`）时，才会在完成当前 sealed ensemble/stats 后运行 `web_validate` 阶段与 `W2` 门禁。若未启用、未提供网页对照组，或网页端无任何对照 case，系统直接跳过该模块（不排入流水线阶段，`W2` 记为 `NOT_APPLICABLE`），不影响主流程完成验收。启用且存在对照组时，执行完成、覆盖率、条件可比性和数值一致性分别报告；未知协议不猜参。W2 离线重算样本/残差，缺证据不联网补造。支持范围、预算和绑定协议见 [`references/17-web-validation-replay.md`](references/17-web-validation-replay.md)。
- **`solver_sha` 与 `physics_sha` 解耦**：新增仅覆盖 10 个核心求解器脚本的 `solver_sha()` 与 `compatible_physics_sha()`，调整统计/预筛/窗口脚本不再使已算好的 `ensemble` 构型样本变为 stale。
- **大截面通道预筛（`512 < N ≤ 4096`）**：`rgf.count_modes_sparse` 支持内存受控的分块批量本征计数，`feasibility.preview` 块维度上限从 `512` 提升至 `4096`。
- **尺寸收敛退出码与 `T4` 物理门禁解耦**：`stats.py sizes` 在完成预注册阶梯或到达有界停止（`converged` / `maximum_registered_size_reached` / `budget_exhausted`）后返回 `0`，保证后续 `anchors` 与 `report` 阶段正常生成报告；物理未收敛结论仍如实保留在 `T4` 门禁中。
- **审批快照隔离与增量证据追踪**：`pipeline.snapshot` 排除 `results/model_decision_*` 与 `model_execution_*` 元数据文件，并在 `source`/`design` 决策中记录和提示 `approval_dependencies` 更新状态。
- **完整版本说明**：见 [`releases/v3.0.0.md`](releases/v3.0.0.md)。

新任务默认每篇累计 500 CPUh，最多 4 个数值进程，每进程 BLAS 单线程。按所有分支共享账户扣除历史、预留和在途消耗。注册的 total_cpuh × factor 不能超过净额。并行系综以进程上限乘运行时间保守计费，旧 CASE 仍按其原版本核算。Route A 显式跃迁支持已声明算符表达式、方阵列表和 Matrix 方阵，位移按原始晶轴填写。

## 统一命令入口

对已经完成来源和 spec 整理的 CASE，优先使用 `kp-transport run --root CASE --context sources/review.md`。命令自动核对输入、申请配置模型的阶段审批、执行可信脚本、恢复已封印样本和生成最终报告。用 `--detach` 后台运行，用 `kp-transport status --root CASE --json` 查看状态。只有报告准入与冻结任务签收同时通过才返回 COMPLETE。

`kp-transport doctor --api` 验证当前解释器、依赖和主模型连接，不显示密钥。完整参数、退出码和恢复边界见 [references/19-command-runner.md](references/19-command-runner.md)。下面的逐阶段命令保留用于明确的排错与审核。

## 1 · 十一阶段流水线

```bash
S=~/.pi/agent/skills/kp-transport/scripts
python3 $S/init.py --into <CASE>          # 复制 spec/ 模板
cd <CASE>
# 先填写 spec/task.json：原请求、任务模式、参数/EF/几何覆盖、交付物与排除项
python3 $S/register.py                    # register : 冻结任务/锚点/窗口/预算（在算之前！）
python3 $S/model.py                       # build    : spec -> build/model.json
python3 $S/principal_layer.py             # layers   : 由晶格/跃迁生成并核验 H00/H01
python3 $S/symmetry_check.py              # symmetry : 声明的对称类 == H(k) 真实对称类
python3 $S/wire.py                       # wire     : 准一维子能带 + 电导台阶（门 B4）
python3 $S/fermi.py                       # clean    : 可选：DOS/费米面预览（门 M1）
python3 $S/solve.py clean                 # clean    : T = g*N_modes 必须精确成立
python3 $S/andreev.py                     # clean    : 可选：BdG 分通道 Andreev（门 V1）
python3 $S/localization.py                # clean    : 可选：xi(W)（门 L1）
python3 $S/ensemble.py --pilot            # clean    : 只测速，不产生任何结果数字
python3 $S/ensemble.py --jobs 4           # ensemble : G(W, config)，可恢复
python3 $S/regime_run.py                  # 新 UCF platform：冻结的固定横截面 Ohmic 长度诊断
python3 $S/stats.py plateau               # stats    : ⟨G⟩, Var(G), ΔG；平台/区间/精度分别判断
python3 $S/stats.py sizes --jobs 4        # stats    : 强制内部固定长宽比尺寸收敛；论文数值曲线另做 T5 对照
python3 $S/predict.py rmt                 # predict  : UCF 预言 vs 实测
python3 $S/predict.py wd                  # predict  : P(s) 的 KS 分类
python3 $S/scan.py --jobs 4               # ensemble : 可选：spec/axes.json 的多轴扫描（门 X1）
python3 $S/anchors_check.py               # stats    : 注册锚点 vs 测量
python3 $S/report.py                      # report   : REPORT.md + numbers.json + 图
python3 $S/audit.py --target report       # 准入：全绿才算签收
python3 $S/review_html.py --root .        # 可选：给专家的自包含 HTML（图内嵌、原文对照）
```

论文直接给出 square/honeycomb 等实空间晶格时，在 `lattice.crystal` 声明超胞矢量、基元位置和跃迁壳层；`principal_layer.py` 先导出并重建校验 H00/H01，H1 通过后才能进入 wire/clean/ensemble。仅有 k·p 或显式 hoppings 的模型也会获得代数主层证书，但不标成已验证原子几何。输入示例与限制见 `references/13-principal-layer-geometry.md`。

`python3 $S/next.py` 永远只给一条下一步（有红门先修红门）。
`audit.py --json` 给机器可读状态。`--target clean --entry` 检查阶段入口；
`--target report` 是包括目标阶段全部门禁的最终流水线验收；
`--complete-task` 按冻结任务类型验收，不能把诊断通过冒称 UCF 结论。
新 CASE 必须填写 `spec/task.json`，草稿不能注册；D1 校验实际覆盖与冻结哈希。
任务类型：`derivation`、`solver_validation`、`conductance_curve`、`ucf`。
任务模式按**用户请求的研究目标**选择；模型来源是论文，不等于默认复现该论文全部输运结论。新默认是 `ucf_platform`。显式论文复现任务必须覆盖其承诺的电导/涨落结论，不能改成 model-only 来回避；已注册的论文涨落锚点也不能静默跳过。
新模板以 `ucf_platform` 为主：接受方形/非准一维器件的数值方差平台，仍要求独立尺寸和扩散区证据；RMT/WD/论文锚点只在明示比较时要求。形状比例可不提供，registration 按注册的 shape-family 策略自行选择有限横截面 quasi-1D/square/cube，并冻结设计记录。旧无 `study` CASE 原样继续旧合同。
注册后不能缩减任务，历史无契约 CASE 保持 INCOMPLETE，不事后补写为已授权范围。
多个 CASE 先在项目根 `project.json` 列出全部分支，填写各 CASE task 后，
用 `task_contract.py --project ROOT --register-project` 在 CASE 注册前冻结项目覆盖。
`task_contract.py --project ROOT` 逐 CASE 验收，删减项目分支不能变成完成。
先读 `references/12-task-acceptance-provenance.md` 和 `references/15-ucf-platform-objective.md` 的任务示例与兼容策略。

### 目录与命名（强制）

- **一篇论文一个项目根目录**，放在 `/public/home/maxue/ucf/` 下（用户在任务里另行指定根目录时从其指定）。
- 目录名**优先取论文 DOI**：把 `/` 转写为 `_`，例如 `10.1103/PhysRevB.96.134201`
  → `10.1103_PhysRevB.96.134201`。**没有 DOI 时用文献标题**（去空格/标点，可保留
  年份或第一作者短名；同一标题重复则加分支后缀）。
- 同一篇论文的多个分支放 `cases/<branch>/` 子目录；项目根放 `project.json` 与顶层
  `REPORT.md`。CASE 子目录名描述分支（如 `weyl-A2`、`nodal-B1.5`），不再重复 DOI。
- 目录已存在时**不覆盖、不改写历史**：新契约版本放进新的 CASE 子目录，旧 CASE 原样
  保留（历史无契约 CASE 记 INCOMPLETE，不追溯补写）。

### 新 CASE 运行约束（隔离试点）

新建任务若启用 model2 接管，在 model_routing 下设 schema=2，并将 model2_rerun.allowed_root 填成允许容纳父 CASE 和接管分支的绝对目录。KP_FULLFLOW_FORBID_NEW_CASE=1 在创建入口阻断该接管。历史任务沿用当时的执行版本，禁止改写已注册 task。私有模型状态支持 KP_PRIVATE_ROOT 或 KP_PIPELINE_WORK_ROOT 两种绝对目录设置，二者同时设置时应指向同一目录。

显式启用 study.screening 时，以独立来源裁决为依据核对 design_screen.canonical 的全部字段。预览仅检验必要条件。先按历史支出、在途任务和预留对账，用预算服务初始化净可用余额，不得将未知历史消耗当零。model_routing.budget_root 指向 CASE 外的共享绝对目录，screening.account_file 为该目录下的 budget-reservations.json，reservation_id 按分支唯一。注册获批并通过授权检查后才预留，正常成功提交，明确拒绝才释放。异常中断保留预留并人工对账。预算预留并不证明物理可行性。

### 默认模型与故障接管

**全流程决策必须使用配置中的 model 1，不能用宿主模型默默替代。** 路由配置唯一来源为
`/public/home/maxue/RSI/kp-transport/key`（Base URL、API Key、model 1、model 2、image ocr model 1、image ocr model 2）。
model 1 当前为 `deepseek-v4.1-flash`，由 `pipeline.py decide` 决定源文解释、建模/代码/spec 方案、
各计算阶段及最终报告结论。宿主 agent 负责传递证据、执行固定工具、审核并落实方案与检查事实；
不得把“宿主就是 GPT”说成 model 2 接管，也不能省略 model 1 调用。程序数值求解仍由 Python/Kwant/RGF 执行。

新任务模板 `model_routing.required=true`。纸本文档入口先 `pipeline.py ocr`，再依次 `decide source`、
`decide design`。结构化网页入口先运行 `web_inputs.py --root CASE --snapshot <input-only.json> --entry-id ID`；这只建立获取回执，必须在 source/design 决策之前完成。若 sources 里仍有 PDF，必须照常全页 OCR。
按 model 1 方案编写/核验输入后，对每个阶段 `decide PHASE`，取得 `n` 后
`pipeline.py run PHASE --decision N`。run 只运行固定白名单脚本，禁止直接执行生成的 shell/补丁。
输入/结果变化会使批准过期；决定不得重复使用。D2 检查 OCR、model 1 决策、执行及产物哈希。
旧 CASE 不补调用记录冒充全流程；D2 INCOMPLETE 是历史限制。完整入口见 references/11。

**model2 terminal fullflow fallback：**terminal report 结束或由 `pipeline.py --root CASE finish` 明确结束任务时，若 producer-sealed 原始 G 样本尚不能重算完整平均电导与 Var(G)，model2 会在 sibling fresh CASE 从 source/design 开始直接全流程重跑一次。程序记录父失败原因和已耗预算，但不复用原 CASE 的数值/注册/批准；model2 自己重新审批求解。计算阶段的科学 refusal 与程序崩溃区别处理；数值已存在而平台验收 FAIL 时不通过重复抽样隐藏失败。一个原始 CASE 只允许一次接管。实现与恢复证据见 `references/16-model2-fullflow-takeover.md`。
鉴权/配置错误明确阻塞；物理 FAIL、子进程报错本身不算模型调用失败，先由配置模型诊断。
主流程不会因为自迭代切换而改用 model 2；主流程/OCR/每个迭代会话状态独立，同一会话不得重置失败计数。
密钥不进入 prompt、CASE 或日志；配置缺失不得声称已调用。

### PDF 解析与图像 OCR

PDF 页面图像、扫描页、公式、表格和图注的视觉识别使用独立的双模型 OCR 路由。
配置文件中的 `image ocr model 1: kimi-k3` 是主模型，`image ocr model 2: gemini-3.8-flash`
是 OCR fallback；兼容旧的单字段 `image ocr model`，fallback 默认使用 `gemini-3.8-flash`。
先调用 OCR model 1；空/非法/截断响应、连接错误和 HTTP 408/429/5xx 按 bounded failover
重试两次后切换 OCR model 2。认证/配置错误不切换，两个 OCR 模型均失败时整页阻断。
调用 `scripts/model_call.py --task image-ocr`；将 PDF 目标页渲染为图像，以多模态
`image_url` 消息提交，不能把 PDF 文件路径当作图像传给接口。
OCR 使用独立状态文件，不与自迭代共用；fallback 只属于 OCR 路由，不接管主流程 model 1
或 iteration model 2。receipt 记录实际使用的 OCR 模型及两个 OCR 路由模型。
Kimi OCR 默认关闭 thinking，显式限制输出为 4096 tokens；单次 socket 超时默认
180 秒。可用 `--max-tokens` / `--timeout` 调整，截断输出不得当成完整转录。
保留原始页图、页码/裁剪位置及 OCR 输出，人工或 agent 对照核验后再写入
`spec/extracted.json`，特别核对公式符号、上下标、单位与表格列。
PDF 文本层可作为辅助本地抽取，但全流程 source 解释前须经 `pipeline.py ocr --pdf sources/PAPER.pdf`
将待解析 PDF 的全部页面交配置中的 image ocr model，逐页保存图像、哈希、原文输出与 ledger 记录。
缺页/失败不能跳过或用宿主视觉替代。图像识别必须走上述模型。调用示例见
`references/11-auto-iteration.md` 的 PDF/OCR 部分。

### 自动纠错与迭代（自动提出、agent 审核执行）

**调用本 skill 即执行有界的自主诊断/修复循环，不要在第一次 FAIL 报告处直接结束。** CASE 入口及每次失败 audit 后运行 `python3 $S/audit.py --root <CASE> --auto`（等价 `iterate.py --root <CASE> auto`）：它自动 enter/resume；任务已满足冻结契约时直接返回 `task_complete`、不调模型；只有遇到已到达的 FAIL/BLOCKED（或 report 阶段缺证据）且任务未完成、会话有额度时，才调用 model 1/2 路由并生成 RSI proposal，proposal 自动进入 `iterate.py begin` 归档。配置缺失时返回 `BLOCKED_ENV` 信息并继续诚实报告，不假称调用成功。无阻塞、已停止、已有待处理轮次或预算耗尽时不再调用模型。

自动化边界：模型只能提供假设与判别建议；**不得自动执行模型生成的命令、代码补丁或科学承诺变更**。agent 审核 proposal 后，先 `iterate.py run` 捕获便宜判别命令，确定修改在用户授权范围内，才实施最小可逆修复、运行改后测试、`end` 归档结果；科学裁决仍须升级。沿用每会话最多三轮、连续两轮无进展停止、每轮最多八个捕获命令/会话一小时/F4 完整性与原计算预算限制。`auto` 工作目录在 CASE 外私有存放 messages/model state；key 不进入 prompt、CASE 或 ledger。
先读 `references/11-auto-iteration.md`，检索相关长期记忆；复制 CASE 后、注册前必须逐项核对
实际几何、plateau 元数据/操作定义、尺寸阶梯、引文单位及预算测量范围，不能只查红门或文件哈希。
再按当前 audit 的证据提出
单一可证伪假设，运行便宜判别实验，修复可逆的软件/工具/编排缺陷并验证。
普通实现修复在用户任务授权内自行继续，不逐步请求确认；涉及科学裁决、改动注册承诺
或超预算时才停止并解释。不要把每个物理 FAIL 都当作必须消除的 bug。

修改前确认 proposal，用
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

### 图片交付核对（收尾必做）

收尾必须运行 `report.py` 默认绘图入口并检查 `reports/figure_check.json`，
不能用自定义汇总图替代标准图。根据已有结果生成：wire → `subbands.png`、
`quantized_conductance.png`；ensemble → `G_vs_W.png`；stats → `dG_vs_W.png`、`dG_vs_G.png`；新平台另交 `varG_vs_W.png`；wigner → `wigner_ps.png`；scaling → `scaling.png`；
clean sweep → `te_clean.png`。DOS/localization/scan 由已启用分析和结果决定。
**每张标准图必须是一个独立 PNG 文件，放在该 CASE 的 `figures/`，文件名与上表逐一对应。**
一个 PNG 只放一张图；禁止用 contact sheet、montage、九宫格或双面板合并图充当交付，
也禁止用汇总文件名覆盖某个标准图名。CASE `figures/` 里出现未登记 PNG 即 F5 FAIL。
项目级总览/索引图是可选附加物：只能放在项目 `reports/`（如 `reports/figures-index/`），
使用不与标准图重名的文件名，并注明“辅助索引”，绝不替代上面任何一张逐 CASE PNG。
源数据有多张面板时，就产出多张单图；`subbands.png`、`quantized_conductance.png` 等
名称只属于各自那张单图。
`reports/figures.json` 固定图片、数据和绘图代码哈希；报告内嵌通过核验的图。
`--no-figures` 只复用已有图片，缺图、损坏、来源或绘图代码变更时返回失败。
缺计算记 `MISSING_DATA`，未请求分析记 `NOT_REQUESTED`，不得制造空图或声称全部完成。
涨落图必须保留零点，通道量子与电导单位由本 CASE 的 g 决定。
最终答复逐项说明已交图片与缺项原因，并保留原有物理门禁的 FAIL/NA/INCOMPLETE。
F5 在每次 `audit.py` 中独立复核图片存在、哈希、报告嵌入链接和请求计算缺项，
不依赖上次 `figure_check.json` 的 PASS；删图或删报告链接即 FAIL。

### 模型内部固定形状尺寸收敛（强制）

不得固定 W 只改变 L 冒称有限尺寸收敛。所有 `conductance_curve`/`ucf` 任务，无论论文是否给尺寸序列，都必须做**模型自身内部尺寸收敛**。registration 在请求 model 1 审批前自动生成并预注册最多七档候选几何：尺度因子 `[1,1.25,1.5,2,2.5,3,4]`，先计算前四档；所有空间方向同比放大，记录整数化与长宽比误差，并满足 block period。前四档未收敛时，按已冻结顺序逐档扩展；不会在看过结果后临时改梯级。尺寸、无序网格、收敛窗口、bootstrap 判据和完整候选梯级预算均在 registration 时冻结。每档须计算同一组 ΔG(W)；T4 检查最大三档的两组相邻尺寸，窗口均值及每个 W 的差均在 `size_rel` + `size_abs` 等效界限内，且 95% 独立构型 bootstrap 区间也落在界限内。收敛即停止；未收敛则自动扩展已注册下一档，直到收敛、预算耗尽或达到最大倍率。后两种情况保留 FAIL/INCOMPLETE 并记录停止原因，不得删档或调门槛。

论文尺寸与同尺寸数值曲线另属 T5；可用 `size_protocol.py --claim CLAIM` 登记源证据。论文没有尺寸或数值曲线不阻止内部 T4；T5 保留 NA/INCOMPLETE，不能把内部收敛冒充论文曲线复现。完整规则见 `references/06-plateau-scaling.md`。

### 报告交付核对（收尾必做）

每个 CASE 必须交付 `reports/REPORT.md`、`numbers.json`、`gates.json`、
`figures.json`、`figure_check.json` 和 RSI ledger/档案；先生成后重跑报告阶段审计。
报告必须说明计算范围与单位/无序约定、模型与求解器证据、统计误差和适用条件、
注册锚点、所有门禁及缺项、标准图片、RSI 失败/修复/停止原因和后续最便宜实验。
数值平坦而非扩散区不能称已建立 UCF 平台；精度超标必须写明，零值不能当缺失。
多个 CASE 的 DOI 项目必须另交顶层 `REPORT.md` 作为统一入口，链接推导、
各 CASE 完整报告与图片，并将汇总数字映射到原 JSON 字段和 ledger 条目；
不得只交 VALIDATION.md 或图片画廊冒充完整报告。自包含 HTML 为可选展示，
不替代 Markdown 报告、数值出处或审计。

### 汇报站点同步（收尾必做，只重建不写回）

每个 CASE 交付后重建 `/public/home/maxue/RSI/site` 的只读汇报页，让结果立刻可查：

```bash
[ -d ~/RSI/site ] && python3 ~/RSI/site/build.py --check   # 重建 out/ 并跑站点门禁 S1-S4
```

- 生成器只写 `~/RSI/site/out/`，**绝不**写回 CASE、skill、`results/` 或 `spec/`。
- 站点门禁失败**不影响**本任务签收（签收只认 `audit.py --target report`），修好再重建即可；
  失败通常意味着 `tasks.yaml` 指向的目录被改名/删除，或渲染数字失去来源。
- 新 CASE 出现在 `~/RSI/cases/**` 或带 `spec/task.json` 的 `~/ucf/<doi>/cases/**` 会自动入站，
  同一 DOI 项目下的分支自动并进同一张卡（只展开 `role: current` 那版，其余折叠）。
- 首页“文献一览”的正式文献名来自 `~/RSI/site/tasks.yaml` 的 `paper:` 字段（只写元数据、不写数字）；
  没写时页面会用 CASE 标题代替，并在首页挂“待补文献名”的提示。
- 首页“完成情况”按物理目标判：G / ΔG 是否求到、E_F 的子能带与量化台阶两项验证是否过；
  `results/wire.json` 若缺 `T_at_EF` / `n_modes_at_EF` 会标成“未判”并提示改读法，别让它冒充“未过”。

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
| 结论门 | 数字支持我写的那句话吗？ | D1, T1–T4, R2–R3, A1–A2, F1–F5, W1 |
| 可选分析 | 这个数字在这个器件里成立吗？ | M1（EF 在带内）、L1（L/xi）、X1（扫描点够数）、V1（幺正 + 2 倍） |

**R4 锚点先注册，后比对。** `anchors.json` / `plateau.json` / `budget.json` 在第一个
产物数字之前冻结（`register.py` 记下 ledger `n` 与三份文件的 sha）。注册之后想改 →
`init.py --reset` 开新 CASE（旧历史进 `archive/`，永不删除、永不编辑）。

**R5 决策不可事后回填。** `decisions.json` 的每一条 `chosen` 必须在 `options` 里、
`why` 不能空；注册后编辑 → P4 红。要推翻旧决策：追加一条 ledger `decision`。

**R6 预算先写死。** `budget.json` 的 `total_cpuh` + `caps.factor`；`ensemble.py` 先跑
2 个 pilot 构型实测速率再外推，超支不开跑，实测值记入 ledger（E3）。

**R7 数字不许手写。** `report.py` 的每个数字都经 `Num` 登记
`(text, value, json_path, source_sha256, ledger_n, event_sha256)` 到 schema-2
`reports/numbers.json`。数字按具体出现位置绑定来源字段和生产时封存事件；
F1/F3 验证值/类型、格式、文件与事件哈希，不以同值匹配猜来源。
旧 schema 或未封存历史结果不自动升级为通过，报告渲染不得事后补生产事件。代码 / `model.yaml` / `thresholds.json` 的 sha 随每条 ledger 记录冻结
（P6），改了物理代码旧数字立刻 stale——改报告模板则不失效（这是刻意的）。

**R8 不可核验的引文不是证据。** `meta.source.verified: true` 必须配
`spec/extracted.json` 的逐字引文；没有 DOI / 页码的表值只能当"约定"（要有 `decisions.json`）。

### 新 CASE 的 assurance 合约

v2.9.0 的新模板即使无 shape ratio 也可以按已记录的家族选择研究器件；缺少完整均值电导/涨落统计时，task terminal 的 model2 takeover 在 sibling CASE 从 source/design 重新决策并全流程求解一次。必须保留失败历史、预算、求解器门禁和平台科学 FAIL；不递归调用、不覆盖旧 CASE。

v2.8.0 将 study objective 与模型来源分开，Var(G) 是 UCF 新目标；基准尺寸由显式形状比例和晶格参数设计，fixed-shape 方差收敛、扩散适用性、理论及论文对照分开验收。网页输入快照可代替 OCR 获取路径。

v2.7.0 的新模板启用 diagnostics/references/runtime/records/statistics。正式阶段使用独占 CASE lease、独立暂存目录、进程组超时清理与可恢复的发布清单；失败阶段只保留运行证据，不能把半成品当 production。每个 realization 以模型/求解器/几何/EF/无序网格/seed 身份不可变落盘，恢复只补缺失键，禁止 keep-last 混样。新统计策略在 thresholds.json 冻结：给出 mean/variance/delta 的 bootstrap 区间、分布诊断及离散峰位支持，不把网格最大点当连续精确峰位，也不把采样误差当有限尺寸等系统误差。完整接口、兼容边界和测试见 references/14-assurance-runtime-statistics.md。

新模板启用 `task.json.assurance`。诊断提案必须列至少两个竞争假设及其可区分预测；命令只在 `runs/diagnostics/` 的 CASE 副本执行。执行前后比较原 CASE 的 spec/build/results/reports/figures 树；任何变动都会使诊断结论不具支持效力。Supports/rules_out 需引用成功且未超时的捕获命令；结论只说明证据如何支持假设，不是物理 PASS，也不解锁 production。然后仍需独立的主流程决定、修复后验证和原 gate。

新 CASE 的 Q1/K1b reference receipt 标明类型、scope、assumptions、limitations、shared components、primary/reference 的实现入口与源码哈希、self-validation 方法和 residual。仅不同文件名不够：实现入口或源哈希相同会被拒绝。定性图、内部恒等式可作诊断/物理证据，但不能满足 independent solver gate。历史 CASE 不补发 assurance receipt。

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
错误的 `g`。同一随机透射 T 乘以 g 时，平均电导和 ΔG 都乘以 g，Var(G) 乘以 g²。独立等分布块相加时 ΔG 才按 √g 缩放，相关块必须计入协方差。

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
不能作为漏掉量子化验证图的理由：B4/K3 改验中心材料匹配引线的辅助器件，原中心 Hamiltonian、
L/W 和边界均不改；`wire.json.validation` 必须显式标注 auxiliary、匹配引线与费米能对齐，
另存 `contact_curve` 表示论文实际接触器件的洁净扫描，后者不要求整数台阶。实际接触仍由
K1b 验收，不能用辅助台阶冒充论文电导。BdG 只跳过正常态台阶、由 V1 校验。
正常态 wire 启用时必须交两张标准图，即使 task 的文件列表漏列也不能跳过；F5 对空台阶数组
记 MISSING_DATA，完成验收强制 B4/K3。图只从 `results/wire.json` 画：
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
