# UCF 方差平台：研究契约、形状设计、探索与扩散区（v2.9）

## 研究目标与来源

`meta.source` 只说明 Hamiltonian 来自哪里。新任务 `task.study` 明确声明研究目标：

```json
{
  "schema": 1,
  "objective": "ucf_platform",
  "observable": "variance_G",
  "paper_comparison": false,
  "geometry": {
    "mode": "auto", "ratios": [2, 1], "transverse_bc": "open",
    "min_cells": 8, "max_base_sites": 20000
  },
  "window_selection": {
    "kind": "preregistered",
    "basis": "具体说明为什么在观察确认样本前选择该无序区间"
  },
  "regime": {
    "method": "ohmic_length", "ensembles": [],
    "resistance_residual_rel": 0.1, "max_ell_over_L": 0.2
  },
  "acceptance": {
    "min_mean_G": 5, "max_clean_fraction": 0.25,
    "variance_flat_rel": 0.25, "max_variance_ci_rel": 0.2,
    "size_variance_rel": 0.1, "size_variance_abs": 0.0001
  }
}
```

新模板中的阈值、网格和budget是新CASE的事前数值方案，依据预算核验且注册后冻结；不是论文常数或文献输入。`status:draft` 不注册。注册前由planner选择缺省几何族/基准尺寸，随后生成Ohmic诊断长度与固定形状尺寸候选并审核完整预算。旧无 `study` CASE 不迁移。

没有论文数值比较时不要保留 toy template 中 `expect.delta_G=0.3651` 等期望；D1 拒绝这种混入。`paper_comparison: false` 与论文 UCF anchor 同时出现也是矛盾。算法恒等式仍须注册核验；改变来源获取方式不删除 B1–B4/H1/K1/K1b/K2/Q1 等模型与求解器检查。

## 绝对尺寸由程序设计

`study.geometry.ratios` 顺序是 `[transport_axis, transverse_axes...]`。显式正有限比例被尊重；missing/null/[] 时由 `family` 选择数值研究形状，缺省 `auto` 选择准一维族，物理比 `[5,1]`/`[5,1,1]`。可选 `quasi_1d`、`square`、`cube`；family only 是模型外研究设计，不是 paper 形状结论。资源上限选择最小整数基准。权威选择回执位于 `spec/geometry-plan.json`，在注册时哈希冻结；报告绑定该证据。它同时记录请求族/比例、程序选择族/比例、各轴尺寸和物理长度、主层周期、整数化误差与预算。

必须明确边界条件。斜超胞目前拒绝自动物理长度/长宽比计算，需另建经过核验的正交边界映射；不能把向量模长当投影宽度。固定物理厚度、固定层数等是模型定义，不能随全部空间轴缩放；当前自动规划拒绝 `fixed_axes`，应先定义合适的有效维度分支再设计。自动基准只满足几何/资源条件，不保证 EF 处通道数足够，更不保证最终一定存在可签收平台。

内部固定形状梯级仍是独立 T4：先四档，未收敛按已冻结最多七档顺序扩展；新目标对每个 W 和窗口平均 **Var(G)** 做等效 bootstrap 比较，单位 `(e²/h)²`，使用 `size_variance_abs/rel`。旧合同仍比较 ΔG。固定横截面只改长度的 Ohmic 诊断不代替 T4。

## 无序窗口：事前指定或独立探索

如果在计算前能给出有依据的窗口，选 `window_selection.kind: preregistered`，填写 basis，冻结 `plateau.json.items[0].w`（至少三个强度）。获取输入时缺少无序网格不是自动改用 Anderson 全体无序的授权；仍须先明确无序分布、空间相关及作用轨道。

如果窗口未知，先在独立探索 CASE 运行已有的 ensemble 流程。探索 CASE 应明确标注只作探索，不能把探索结果当独立确认结论；它同样保存模型、种子和完整 producer ledger。准备一个规则 JSON，例如：

```json
{"min_points":3,"variance_flat_rel":0.25,"min_mean_G":5,"max_mean_G":20}
```

在尚未注册的**新确认 CASE**运行：

```bash
python3 scripts/window_selection.py --root CONFIRM_CASE \
  --exploration EXPLORE_CASE/results/ensemble.json --rule selection-rule.json
```

该命令只读取探索样本，按最长连续窗口、较小方差相对跨度、较小起始强度的顺序确定候选；没有满足规则的窗口就拒绝，不利用确认数据改规则。规则应先写入探索研究方案；本工具的哈希证明选择与冻结过程，不能证明输入作者未提前观察过别的数据。命令把原始探索样本、producer ledger 快照、选择回执复制进确认 CASE；注册时冻结回执。确认 CASE 必须使用与全部探索种子无交集的样本。Hamiltonian、EF、几何、无序约定和求解器必须一致；仅 ensemble seed/nconf 等数值设计不同不要求 Hamiltonian 不同。`hamiltonian_sha` 区分物理编译对象与包含任务参数的完整 model 文件哈希。

窗口确认时从原始探索数据重选，核对 producer 封印、回执、注册哈希和种子无交集。不接受只有手填 G 值、没有 producer event 的 JSON。哈希链是流程出处证明，不是外部作者身份的数字签名。

## 扩散适用性：统一证据与限度

T2、U1 和新平台的可选 RMT 使用同一 `regime.evaluate`；缺少洁净 EF 通道容量时 INCOMPLETE，不能将上界视为无穷。先要求每个窗口点满足冻结的 `<G>` 下界及相对洁净容量上界；分离接触用两端可用模式的实际上界。

然后运行固定横截面的长度诊断。默认在注册前设计基准长度的 `0.5,0.75,1` 三档，取主层周期的整数倍；资源投影包含这些额外 ensembles。正式顺序：

```bash
python3 scripts/pipeline.py --root CASE decide ensemble
python3 scripts/pipeline.py --root CASE run ensemble --decision N
python3 scripts/pipeline.py --root CASE decide regime
python3 scripts/pipeline.py --root CASE run regime --decision N
python3 scripts/pipeline.py --root CASE decide stats
python3 scripts/pipeline.py --root CASE run stats --decision N
```

所有实际长度在批准前冻结。相同无序网格、模型、求解器、横截面及种子；每档完整不可变样本和 producer 哈希均核验。拟合 `⟨R(L)⟩=⟨1/G(L)⟩=intercept+slope*L`（逐构型先取倒数，再平均，不能用 `1/⟨G⟩` 替代），要求正斜率、非负截距、冻结的电阻相对残差，以及由 `1/(gN*slope)` 定义的 **Drude 代理长度**上界远小于基准 L。bootstrap 对固定截面不同长度使用相同 realization indices 联合重采样，保存正斜率区间与代理长度上界，不能把相关长度样本当独立数据。

这是有限长度的操作性扩散证据，不能把代理长度宣称为已精确测得的微观平均自由程，也不是对任意复杂拓扑/接触/各向异性模型的完备扩散证明。体系若处于弹道、局域化或交叉区，可能不满足诊断；保留 FAIL/INCOMPLETE，不用放宽阈值换结论。对有效维度、相干、对称性、尺度交叉的解释仍需报告。T4 检查方差随尺寸稳定，不把基准扩散证据默认为每个扩展尺寸的独立微观认证。

## 统计与理论

每个 W 保存 `<G>`、无偏样本方差 `Var(G)`、`ΔG=sqrt(Var(G))` 和采样区间。主窗口量是 `mean_W Var(G)`，不是 `mean_W ΔG` 的平方。U1 从样本重新计算方差、平坦度、bootstrap 区间精度、扩散区和窗口选择证据；修改 JSON 的 PASS 字段不能通过。T1 也独立重算方差平坦度。精度不够、零方差、缺扩散证据不能签收。

R2/WD 默认是可选诊断。显式 `study.theory.required: true` 时要求 R2/R3 PASS；准一维理论还须填写 `regime: quasi_1d`、`applicability_basis` 和可选 `min_aspect`（默认 5），物理长度比按实际轴与各晶格常数计算。各向异性介质不能仅用原始 L/W 宣称准一维扩散度量。其他形状不会被 `2/(15 beta)` 拦截，也不能宣称已证明该常数。

单相干块公式只处理 `(s,k)=(1,1)`。多块模型需 `symmetry.predicted.block_covariance` 的正 `variance_factor`、source、derivation；否则 R2 NA。这个因子处理显式块的方差与协方差，不由 s/k 隐含推断。ensemble 使用确定性的 `G=g*T`，所以理论 Var 额外乘 `g²`、ΔG 乘 g；独立随机块的方差另按和/协方差处理。不能默认 `sqrt(g)`。

## 7. 网页 validation case 的独立重放与事后比较

新 `schema:1` measuring policy 才要求 W2；纯推导、solver_validation、disabled及无子schema的旧任务不增加数值义务。当前 CASE 完成 producer-sealed ensemble/stats 后，独立执行网页支持的几何/EF/W 网格，再读取期望值计算残差、bootstrap区间和覆盖率；不是只拿主 CASE 的重叠W点比较。模型、主样本、窗口和阈值保持冻结。未知接触/分支/单位明确标不可比，参考曲线不能反向进入模型推导或参数拟合。

执行、覆盖、可比性、一致性分开记录。无可执行case为 INCOMPLETE。可比差异会自动打开既有有界RSI审核诊断，须归档停止原因；若事前注册 agreement_required=true，不一致仍为 FAIL。W2只离线读取已有封印证据，不联网补造。支持范围及完整协议见 [`17-web-validation-replay.md`](17-web-validation-replay.md)。

## 8. 终止任务的 model2 全流程接管

终止条件、producer-sealed 数值判定、父失败摘要、预算继承、幂等 sibling CASE、中断恢复、model2 phase routing、source/design 哈希审批及失败分类详见 [`references/16-model2-fullflow-takeover.md`](16-model2-fullflow-takeover.md)。重要区分：完整 Var(G)=0 是已经求得的涨落数字；方差窗口平坦/扩散/有限尺寸收敛/理论判定失败仍报告 FAIL，不能因“不满意”随机抽样直到通过。没有可封印完整统计数时才触发一次 fresh-flow takeover。

## 9. 网页输入获取回执

```bash
python3 scripts/web_inputs.py --root CASE --snapshot inputs-only.json --entry-id 'tex:2503.18091'
```

回执必须先于 source/design 决策与注册。多数据集快照必须用 `--entry-id` 选一个条目，每个 CASE 只把这一条的输入交给决策模型，避免跨数据集补参。归档原始白名单快照 `sources/web-inputs-only.json`，输入行只有参数五列进入模型上下文，第六列页面状态不作推导输入。Hamiltonian 按不可信文字保存，不用 eval/exec；分离的可解析表达式只支持小型 arithmetic AST，禁止属性访问及任意函数。此适配器不从整个网页自动推断模型、不修正符号冲突、不打开论文链接。

`page_sha256`/`inputs_sha256` 只验证格式，明确标为上游提供的**未独立验证获取断言**；本适配器独立核验的只是归档快照字节，不冒称已重验原网页 HTML。D2 每次重新验证回执与快照。网页回执替代 OCR 获取证明，不替代 source/design 判断、D2 或科学门禁。存在 PDF 时仍必须完整 OCR。

独立标准图新增 `varG_vs_W.png`，T4 `scaling.png` 亦显示方差。原有 ΔG 图保留。报告分别给平台、采样误差、扩散证据、窗口选择、尺寸收敛、理论适用性及论文比较。软件回归通过仅表明实现按这些合同运行，不代表某材料必有 UCF 平台。
