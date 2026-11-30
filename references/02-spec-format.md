# 02 · spec 文件格式（一份完整参考）

一个 CASE 就是一个目录，`spec/` 是唯一入口，其余目录都是产物：

```
case/
  spec/      model.yaml thresholds.json anchors.json plateau.json sizes.json
             axes.json budget.json decisions.json extracted.json
  build/     model.json            （scripts/model.py 编译）
  results/   clean.json te.json symmetry.json backend.json ensemble.json pilot.json
             stats.json scaling.json predict.json wigner.json anchors.json
  reports/   REPORT.md gates.json numbers.json figures.json ledger.jsonl register.json
  figures/   *.png
  LOG.md                           （每个脚本追加一行，append-only）
  archive/                         （init.py --reset 留下的历史）
```

`scripts/init.py --into DIR` 从 `templates/spec/` 复制一份可运行的起点。

---

## spec/model.yaml

### meta

```yaml
meta:
  id: toy2band                  # CASE 名，报告标题
  title: "..."                  # 人读的模型描述
  units: {energy: eV, length: Angstrom, hbar: 1.0}
  source:
    kind: paper                 # paper | textbook | own
    doi: "10.1103/..."          # kind=paper 时必填
    locator: "Sec. II, Eq. (1)-(3), Table I"
    verified: false             # true 时必须有 extracted.json 的逐字引文 (R8)
```

`kind: own` 表示没有外部论文：此时 anchors 里不能有"paper 值"型锚点，
只能有算法锚点（Landauer 恒等式）与理论锚点（RMT）。

### basis

```yaml
basis:
  dim: 2
  order: ["|+,up>", "|+,down>"]
  tensor: [{name: s, dim: 2}]         # 单字母名字 s/t/m/n，或显式 operators
  operators:                          # 可选，覆盖张量积；也可追加自定义算符
    - {name: sz, expr: "[[1,0],[0,-1]]"}
  factors: {spin: true, orbital: false, valley: false, layer: false, nambu: false}
  spinor_meaning: "导带自旋双重态"
  degeneracy: {g: 1, meaning: none, kind: paper, basis: "..."}
```

`kind` 取 `paper | convention | textbook`。非 `paper` 时 `decisions.json` 需要一条
记录解释为什么（R5：决策不可事后回填）。

### hamiltonian

```yaml
hamiltonian:
  params:
    M0: {value: 0.20, unit: eV, source: "Table I"}
  terms:
    - {id: kinetic, class: kinetic, expr: "C0 + C1*(kx**2 + ky**2)", role: "..."}
    - {id: mass,    class: mass,    expr: "(M0 - M1*(kx**2+ky**2))*sz", role: "..."}
  hoppings: []          # 入口 A（已有 tb）：[{R: [1,0], expr: "..."}]
```

表达式语法：

- 变量：`kx ky kz`（轴名由 `lattice.dims` 和 `axes.json` 决定），张量算符名 `s0 sx sy sz`、
  `t0 tx ...`、`m*`、`n*`，参数名（`hamiltonian.params` 的键）。
- 数字可以写 `0.5`，可以写 `1j`；标量项可以省略算符（自动当 `I*expr`）。
- 参数名会被映射成 sympy 符号；小写开头（`C0` 可以，`c0` 也可以）。

### fields

```yaml
fields:
  zeeman:          {expr: "0.0*s0", params: [], note: "置零"}
  exchange:        {expr: "0.0*s0", note: "..."}
  orbital_B:       {value: 0.0, unit: T, note: "Peierls 相位"}
  sublattice_bias: {expr: "0.0*sz", note: "..."}
  strain:          {dM0: 0.0, dM1: 0.0, note: "..."}
```

`expr` 型字段在编译时并进 H0（`h_symbolic` 会把**任何**带 `expr` 的键加起来——所以
"未知字段"只要有 `expr` 也能用，这是刻意的开放口）；`value` 型字段（磁场）走 Peierls。

**没有第三条路**：一个字段既没有 `expr`、又不是 Peierls 形式，`h_symbolic` 不会碰它，
于是它"看起来声明了、其实什么也没做"。S9 因此直接判 FAIL。两个具体后果：

- `strain: {dM0: 0.05}` **不改变任何矩阵元**（没有通用的 `M0`/`M1` 可以平移），S9 拒绝。
  应变请写成显式 term + 自己的参数（`terms: {expr: "dM0*eye"}`、`params.dM0`），
  这样它既进 `H(k)`、又能被 `scan.py` 扫。
- 新增字段（如层间偏压）写成 `layer_bias: {expr: "Vb*mz"}` 即合法；写成
  `layer_bias: {value: 0.01, unit: eV}` 会被 S9 拒绝。

全部为零的字段也要写，理由见 `references/01-checklists.md`。

### symmetry

```yaml
symmetry:
  time_reversal: {broken: false, mechanism: "..."}
  inversion:     {broken: true,  mechanism: "..."}
  spin_rotation: {broken: true,  mechanism: "..."}
  predicted: {beta: 1, s: 1, k_channels: 1, basis: "...", source: "..."}
```

`beta` 由 `scripts/symmetry_check.py` 验算（门禁 C3b）。

### targets：器件轴

论文的坐标不必等于器件的坐标。`H(k)` 用论文的 `kx/ky/kz` 写，`targets` 只声明
哪一个是输运方向：

```yaml
targets:
  transport_axis: z      # 论文沿 z 输运
  transverse_axes: [y]   # dims-1 个，按顺序；dims=2 时必须显式写（S10 不猜）
```

`model.py` 据此把每个 `R` 与每个晶格常数按轴名重排，写进 `build/model.json` 的 `axes`
（进 `sha256`；门 B1 比对它与 spec）。沿**被丢弃方向**的跃迁会被 REFUSED 而不是静默丢弃。
详见 `references/03-lattice-mapping.md` §7。

### targets.leads：引线是不是另一种材料

默认（`mode: same`）引线就是**中心区第 0 块的延伸**：同一个 `H0`、同一个 `V`、同一个
费米能。这时 `T = g·N_modes` 是恒等式，门 K1 是硬门。

论文里的引线常常不是这样（"ideal contact"、"isotropic leads"、另一个掺杂/另一个
`E_F`）。那就要写第二份模型：

```yaml
targets:
  leads:
    mode: separate          # same（默认）| separate
    file: leads.yaml        # 相对 spec/ 的文件名
    EF: 0.60                # 引线费米能；不写 = 用中心区的 EF（S11 会提醒）
    coupling: device        # 界面 hopping Vc：device | lead | mean
```

`spec/leads.yaml` 只写**引线自己的**三段（`basis` / `hamiltonian` / `lattice`），
没有 `meta`/`fields`/`symmetry`/`targets`——对称性与外场属于整个器件。示例见
`templates/spec/leads.yaml.example`。门 S11 在 `model.py` 之前核对：

| 检查 | 为什么（不做会怎样） |
|---|---|
| `basis.dim/order/factors` 与 `model.yaml` 一致 | 不一致就没有块结构可耦合，只会在远处崩成 shape error |
| `lattice.dims/a` 一致 | 不共格界面是另一个器件（超胞/失配位错），不是换个文件 |
| 每个 param 有 `unit` + `source` | 与 C2 同规则，引线参数也是物理输入 |
| 不允许 `fields.orbital_B` | Peierls 规范绑定中心区的几何与规范选择 |
| 能编译（同一套算符解析、同一个 `k→R` 映射） | 沿被丢弃方向的跃迁必须被拒，不能静默丢项 |

三件事随之改变：

1. **K1 失效，K1b 接手。** 接触把 `T` 从整数变成 `min(N_lead, N_device)` 减去接触电阻，
   所以 K1 判 NA（写明理由），K1b 要求 `0 < T ≤ min(N_L,N_D)(1+tol)` **且** kwant
   独立复现（`backend_rel`）。kwant 那次比对里"引线在另一个费米能"是用**引线 onsite
   平移 `ΔE = EF_center − EF_lead`** 精确表达的（kwant 的 `smatrix` 只吃一个能量）。
2. **`thresholds`/锚点先说清楚。** 引线的 `EF` 与 `coupling` 进 `build/model.json` 的
   sha；改引线等于改模型（P6 hard stale），不是改个运行参数。
3. **锚点要 pin 住引线。** `anchors.json` 的 `conditions` 可以写 `leads: separate`；
   本 CASE 是 `same` 时该锚点判 NA，而不是"恰好落进 30% 就算 agree"。

### lattice / targets

见 `references/03-lattice-mapping.md`。`targets` 里除几何与 `w_grid` 外，还有三个
**默认关闭**的可选分析开关（`scripts/fermi.py` / `localization.py` / `andreev.py`，
对应门 M1 / L1 / V1）：

```yaml
targets:
  fermi:        {enabled: false}                     # true -> DOS/费米面预览（1D/2D/3D）
  localization: {enabled: false, nconf: 12, length_factor: 4}   # true -> xi(W)
  andreev:      {enabled: false, gap_param: Delta, ideal_interface: true, E: [0.0]}
```

注意 V1：只要 `hamiltonian.terms` 里有 `class: pairing` 的项（必然要求 `factors.nambu: true`；
否则 S12 拒绝），`andreev.enabled: false` 就是 **FAIL** 而不是 NA——正常态 T 不是超导电导，
超导结论必须有这个数。

`enabled: false` → 门报 NA 并写明理由（这是合法状态）；`enabled: true` 但没跑 →
门报 FAIL（"打开了却没查"不是 NA）。

---

## spec/thresholds.json

所有数值判据集中在这里。它和 `anchors.json` 一起在 `register.py` 时被冻结（门 P7）：
**看到数字之后再放松阈值**是最便宜的对齐方式，所以改它必须走
`register.py --amend --reason '...'`，在 ledger 里留下可见的一条（R5b/R7）。
`anchors`/`plateau`/`budget` 不可 amend——只能重开 CASE。

| 键 | 默认 | 作用 |
|---|---|---|
| `model_herm` | 1e-9 | B2：`max|T_R - T_-R†|` 上限 |
| `continuum_rel` | 2e-2 | B3：小 k 极限相对误差上限 |
| `modecount_rel` | 2e-3 | K1：`T/(gN)` 偏离 1 的上限 |
| `margin_floor` | 1e-6 | K2：EF 离带边的硬下限 |
| `band_edge_margin` | 1e-3 | K2：警告阈值（不阻断） |
| `backend_rel` | 1e-5 | Q1：两后端相对差上限（1e-6 在 40 层器件上低于双精度舍入底噪） |
| `nconf_min` | 50 | E1：构型数下限 |
| `plateau_flat` | 0.25 | T1：窗口内 `ΔG` 的 `spread/mean` 上限 |
| `size_rel` | 0.10 | T4：最大两档的**窗口平均** `ΔG` 的相对差上限 |
| `ucf_rel` | 0.30 | R2：UCF 幅度的相对误差上限 |
| `localization_safe` | 0.5 | L1：`L/xi` 上限（超过 = 不是金属） |
| `andreev_double_rel` | 0.10 | V1：`G(0)/N_particle` 偏离 2 的上限 |

阈值是**判据**，不是拟合参数：先写下来，再看数字。要改阈值 → 新 CASE（`init.py --reset`）。

---

## spec/anchors.json

```json
{"items": [
  {"id": "ucf_goe", "metric": "delta_G", "kind": "theory", "role": "falsifier",
   "definition": "delta_G.disorder_ensemble_fixed_EF",
   "conditions": {"W": "window", "EF": 0.80},
   "expect": 0.3651, "tolerance": {"rel": 0.25},
   "source": "GOE UCF: var(G)=2/(15 beta), beta=1 (theory control, NOT a paper value)"},
  {"id": "paper_plateau", "metric": "delta_G_ef_sweep_clean", "kind": "paper",
   "definition": "delta_G.ef_sweep_clean_reference",
   "quote": "The value of this plateau is a single mode.",
   "locator": "p.958, Sect. 4, Fig. 12", "from_claim": "plateau",
   "conditions": {"W": "window"}, "expect": 1.0, "tolerance": {"rel": 0.5},
   "source": "Liu2014 Fig. 12; value in modes"}
]}
```

每个锚点必填 `kind`（R9）：

- `paper`：论文的断言。必须有 verbatim `quote`（不许含省略号/拼接）、`locator`、
  `from_claim`（指向 `spec/extracted.json` 里的一条 `claim`）。
- `theory`：RMT/GOE 等独立理论预言，是**对照**，不是论文值。`role: falsifier` 表示
  作者预期它不成立（"证伪了才正常"）。
- `algorithmic`：方法恒等式（如 `T=gN`），不是论文数。

每个锚点还应带 `definition`（R10）——它比较的那个**操作**。若与 metric 实际测的操作
不符，`anchors_check` 判 NA（绝不许写成 AGREE/DISAGREE）。

可测的 metric：`T_over_gN`、`gap_at_gamma`、`delta_G`（无序系综、固定 EF）、
`G_mean_min`、`best_beta`，以及扫 EF 的三个操作 `delta_G_ef_sweep_clean` /
`delta_G_ef_sweep_mean` / `delta_G_ef_sweep_ptp`（读 `results/ef_sweep.json`）。

判定三态：`AGREE` / `DISAGREE` / `NOT_APPLICABLE`（条件不满足，或**操作不符**时，
不许说"符合"）。只有 `kind=paper` 的锚点被违反才叫"与论文不符"；对照失败单列。

注册时机：`register.py` 在**第一个产物数字之前**冻结
（`reports/register.json` 记下 ledger n 与三份文件的 sha）。
生产数字已经存在还想改锚点 → `init.py --reset` 开新 CASE，旧历史进 `archive/`。

---

## spec/plateau.json / sizes.json / axes.json

```yaml
# plateau.json
{"items": [{"id": "plateau_main", "w": [1.25, 1.30, 1.35],
            "basis": "为什么是这三个 W",
            "tolerance_rel": 0.30, "source": "..."}]}
```

- `w` 必须是 `w_grid` 的子集（门禁检查），窗口必须先注册后生产。
- 窗口的依据要写清：`⟨G⟩ ∈ [1.5, 0.5N]`（扩散区）而不是"看起来平"。
- pilot（`ensemble.py --pilot`）可以用于选窗口，生产数字不行。
  pilot 只写 `results/pilot.json`，ledger 里是 `kind=pilot`，报告里标 "not a result"。

```yaml
# sizes.json —— 至少三档，只改 L；每档跑同一组 W（默认取 spec/plateau.json 窗口，
# 可用 "w" 显式覆盖），跨档种子一一对应。输出逐 (L, W) 的 ⟨G⟩/ΔG + 窗口平均。
{"rungs": ["L24W32", "L40W32", "L60W32"], "_comment": "只改 L；W 扫平台窗口"}
```

```yaml
# axes.json —— 控制轴（各向异性/SOC/Zeeman/应变），用于 sweep 与相图
{"axes": [{"name": "EF", "kind": "energy", "values": [0.70, 0.80]},
          {"name": "Ax", "kind": "param", "values": [0.4, 0.6]}],
 "nconf": 50, "w": [0.0, 0.3]}
```

- `kind`: `energy`（改 `EF`）/ `param`（改 `hamiltonian.params` 已声明项）/ `field`
  （目前只有 `fields.orbital_B`，数值型字段；expr 型场通过其参数扫）。
- 轴值与轴种类进 `scan.json` 的 resume key，门 X1 逐字比对 `axes.json`：改了不会复用旧点。

---

## spec/budget.json

```json
{"cpuh_per_config": 0.02, "total_cpuh": 200, "caps": {"factor": 2.0},
 "_comment": "cpuh_per_config 由 pilot 实测覆盖；caps.factor 是超支阻断倍数"}
```

`ensemble.py` 先跑 2 个 pilot 构型测速，再用实测速率外推；超过 `caps.factor`
就不开跑（R6：预算先写死）。

---

## spec/decisions.json

```json
{"items": [{"id": "g_convention", "question": "自旋是否显式在基矢里",
            "chosen": "显式，g=1", "options": ["显式 g=1", "无自旋 1x1 + g=2"],
            "why": "...", "source": "convention"}]}
```

`chosen` 必须是 `options` 之一，`why` 不能空。注册后不可编辑
（改了 → 门禁 P4 红；要改必须 `init.py --reset` 或追加一条 ledger `decision`）。

---

## spec/extracted.json

只在 `meta.source.verified: true` 时需要：每个数值锚点带论文原文逐字引用。
R8：引文不可核验（没有 DOI、没有逐字引文）就不算证据。

## spec/paper_excerpt.txt（可选）

给专家评议页（`scripts/review_html.py`）用的**原文节选**：把模型用到的段落逐字抄下来，
用 `#` 行标小节定位。纪律与 `extracted.json` 相同——只合并断行、只修排版连字
（`ﬁ→fi`），不改字词；不在这里写任何评论或数字。缺这个文件不影响任何门禁，
`review_html.py` 会跳过附录。
