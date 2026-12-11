# 02 · spec 文件格式（一份完整参考）

一个 CASE 就是一个目录，`spec/` 是唯一入口，其余目录都是产物：

```
case/
  spec/      model.yaml task.json thresholds.json anchors.json plateau.json sizes.json
             axes.json budget.json decisions.json extracted.json leads.yaml (optional)
  build/     model.json            （scripts/model.py 编译）
  results/   clean.json te.json wire.json symmetry.json backend.json ensemble.json pilot.json
             principal_layer.json stats.json scaling.json predict.json wigner.json anchors.json
             fermi.json localization.json scan.json andreev.json ef_sweep.json
             independent_validation.json
  reports/   REPORT.md gates.json numbers.json figures.json figure_check.json
             ledger.jsonl register.json iterations/（RSI 档案）
  figures/   每张标准图一个 *.png（标准文件名固定，禁止合并图/contact sheet）
  runs/                            （外部日志/长任务的原始输出）
  LOG.md                           （每个脚本追加一行，append-only）
  archive/                         （init.py --reset 留下的历史）
```

`scripts/init.py --into DIR` 从 `templates/spec/` 复制一份可运行的起点。

### 项目根目录命名

一篇论文 = 一个项目根目录。根目录名**优先取论文 DOI**（`/` 写成 `_`，如
`10.1103/PhysRevB.96.134201` → `10.1103_PhysRevB.96.134201`）；**没有 DOI 时用文献标题**
（去空格/标点，可保留年份或第一作者短名）。默认放在 `/public/home/maxue/ucf/` 下，
用户另行指定时从其指定。同一论文的多个分支放 `cases/<branch>/` 子目录，项目根放
`project.json` 与顶层 `REPORT.md`；CASE 子目录名描述分支，不再重复 DOI。目录已存在时
不覆盖、不改写历史：新契约版本放进新的 CASE 子目录，旧 CASE 原样保留（历史无契约
CASE 记 INCOMPLETE，不追溯补写）。

---

## spec/task.json（v1.3.0 起必需）

`init.py` 创建 draft，必须先填写原请求、任务模式、参数/EF/几何覆盖条件、交付物及
排除项，设为 ready 后才能注册。注册冻结哈希，任务缩减需要新 CASE；旧 CASE 不
回填新范围。多 CASE 项目先注册根目录 project.json 的完整分支集合。
完整字段、任务验收和历史兼容见 `12-task-acceptance-provenance.md`。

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

### lattice.crystal：实空间晶格与跃迁

当论文直接给出方格、蜂窝等实空间格点模型时，在 lattice 下声明 vectors、sites 与 shells；该配置生成 TB hoppings，并在后续 layers 阶段形成 H00/H01。不能仅靠晶格名称推测键长、取向或边缘。完整坐标约定、preset 与门 H1 见 `references/13-principal-layer-geometry.md`。

```yaml
lattice:
  dims: 2
  a: [1.0, 1.0]                   # resolver 会用晶格矢量长度覆盖
  mapping: {rule: explicit-crystal, declared_powers: {x: 0, y: 0}}
  crystal:
    preset: honeycomb_zigzag      # square | honeycomb_zigzag | honeycomb_armchair
    bond_length: 1.42
    hopping: -t
    basis_order: [s0, s1, s2, s3]
    source: {kind: paper, quote: "论文中晶格/跃迁的逐字描述", locator: "Sec. II, Fig. 1", from_claim: "lattice_nn"}
    principal_period_cells: 1     # QEP 不兼容时，依据冻结物理选择更宽主层
```

也可用自定义几何：`vectors` 是行向量；`sites` 提供超胞内 Cartesian 坐标；`basis_order` 必须逐项匹配 `basis.order`，采用 site-major 再按轨道编号的顺序；`shells` 提供实际键长、局域 hopping 矩阵及可选的每位点 coordination。晶格入口与手写 `hamiltonian.hoppings` 互斥。每个晶格源要声明 `source.kind`、逐字 quote 和 locator；`kind: paper` 还必须用 `from_claim` 指向 `spec/extracted.json` 中 quote/locator 完全相同的断言。原文解释仍须经 model-1/OCR 流程。

```yaml
crystal:
  vectors: [[2.0, 0.0], [0.0, 1.0]]
  sites: [{id: A, position: [0.0, 0.0]}, {id: B, position: [1.0, 0.0]}]
  orbitals_per_site: 1
  shells: [{distance: 1.0, expr: -t, coordination: 4}]
  source: {kind: paper, quote: "逐字引文", locator: "Fig. 1", from_claim: "lattice_nn"}
```

主层证书 `results/principal_layer.json` 封存 H00、H01、site 行映射、三层矩阵重建误差及哈希。H1 在 wire/clean/ensemble 前强制通过。旧 k·p 输入也会做代数 H00/H01 重建，但没有 `lattice.crystal` 时不能声称已核验原子几何。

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
| `size_rel` | 0.10 | T4：内部固定长宽比尺寸 ladder 的相对等效界限 |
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

`spec/anchors.json` 每个锚点必填 `kind`（R9），但只允许论文数值或方法恒等式：

- `paper`：论文的断言。必须有 verbatim `quote`（不许含省略号/拼接）、`locator`、
  `from_claim`（指向 `spec/extracted.json` 里的一条 `claim`），或明确的图/表读数证据。
- `algorithmic`：方法恒等式（如 `T=gN`），不是论文数。
- **解析/RMT 理论值不能放进 `anchors.json`**。例如 `sqrt(2/(15 beta))=0.3651`
  不是 Liu2014 的单 CASE 论文数值；应放进 `spec/theory_controls.json`，字段包括
  `kind: theory`、`source`、`derivation`、`definition`，只作为独立控制，不参与论文锚点的
  AGREE/DISAGREE，也不能单独使 CASE 完成。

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
# sizes.json —— measuring task 的内部固定长宽比 ladder 必须先生成并冻结；论文证据独立。
{"schema":3, "protocol":"internal_fixed_aspect", "scale_factors":[1,1.25,1.5,2],
 "rungs":[{"label":"L40W32","L":40,"W":32,"scale_factor":1.0,"role":"internal"}],
 "w":[], "window":[], "bootstrap":2000, "bootstrap_seed":8142026,
 "paper_source_claim":null, "paper_rungs":[], "paper_curves":[]}
# 生成内部梯级（注册前）：python3 scripts/size_protocol.py --root CASE --generate-internal
# 可选论文尺寸证据：python3 scripts/size_protocol.py --root CASE --claim paper-size-series
# paper_curves 每档含 label/definition/unit/source{kind,locator,artifacts[{path,sha256}]}/
# points[{W,delta_G}]/tolerance{abs,rel,basis}。理论横线不能作为 numerical paper_curves。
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
