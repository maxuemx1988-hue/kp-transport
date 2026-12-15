# 01 · 四张清单：把一篇输运论文变成可算的东西

任何 k·p / 紧束缚输运复现，错误只可能落在四个地方。这个 skill 的骨架就是这四张清单：
漏掉其中任何一张，后面的数字都可能是"算对了但是算的是别的模型"。

四个清单分别对应 `spec/model.yaml` 的四块，以及门禁 C1–C4。
四块的顺序不是审美问题：**基矢决定一切**，基矢错了，g 错、通道数错、电导差一个因子，
而所有检查仍然"通过"，因为它们都是自洽的。

---

## 清单 1 · 基矢空间（门禁 C1）

要写下来的东西，一个都不能省：

| 项 | 例子 | 漏了会怎样 |
|---|---|---|
| `basis.dim` | 2, 4, 6, 8；BdG 是 2×(轨道×自旋) | 矩阵维数与物理自由度不符，h 的单位错 |
| `basis.order` | `["|+,up>", "|+,down>"]` | σ_x / τ_x 作用在谁身上全靠猜；自旋-轨道耦合符号翻转 |
| `basis.tensor` | `[{name: s, dim: 2}, {name: t, dim: 2}]` | 张量积顺序（s⊗t 还是 t⊗s）决定 s1t2 与 s2t1 不是同一个矩阵 |
| 算符写法 | `sx`, `tz`, `sx_tz`, `nz`；身份是 `eye`/`s0` | 写错的算符名不会报错，会**变成一个符号从矩阵里消失**（见 S4） |
| `basis.factors` | `{spin: true, orbital: true, ...}` | 见下面的 g |
| `basis.spinor_meaning` | "导带自旋双重态" | 读者不知道 σ 是自旋还是赝自旋 |
| `basis.degeneracy.g` | 1 | 电导整体差 1 倍，所有绝对电导都错 |

### g 的唯一正确含义

**g 只数"基矢里没有"的简并。**

- 2×2 基矢已经是 `|↑>,|↓>`：自旋在基矢里，`g=1, meaning=none`。
- 1×1 无自旋模型描述同一物理：自旋不在基矢里，`g=2, meaning=spin`。
- 谷：如果基矢是 `|K,↑>,|K,↓>` 而结论要包含 K' 谷，`g=2, meaning=valley`。
- BdG：粒子-空穴已经双计，`g=1`，并且 `factors.nambu=true` 会强制 g=1。

门禁 S3 会拒绝 `factors.spin=true` 同时 `meaning=spin` 的写法（双计），
门禁 S3 也会拒绝 Nambu 基矢配 g≠1。

**g 的用法**：报告的电导是 `G = g·T`（`solve.py`/`ensemble.py` 里乘的），
而门 K1 比对的是 `T = N_modes`——`g` 在两边抵消，所以弹道恒等式**校验不了 g**。
对于同一随机透射 T，G=gT 导致 ⟨G⟩ 和 ΔG 均乘以 g，Var(G) 乘以 g²。仅当 g 个独立等分布的随机块相加时，ΔG 才乘以 √g。有相关性时须计入协方差。

**为什么这条要单独成门禁**：g 是唯一一个"错 2 倍也算物理"的参数。
它乘进 T、G、ΔG 的每一个数，却没有任何自洽性检查能发现它——矩阵不会告诉你
它是否已经含自旋。只能靠人写下来、然后由机器核对是否与基矢声明一致。

---

## 清单 2 · 干净零场 H0(k)（门禁 C2）

每一项都要有 `id / class / expr / role`，每个参数都要有 `value / unit / source`。

允许的 `class`（与 `references/02-spec-format.md` 一致）：

- `kinetic` 整体色散：`C0 + C1*(kx**2+ky**2)`
- `mass` 质量/能隙：`(M0 - M1*k2)*sz`
- `soc` 自旋轨道：`Ax*kx*sy`、`alpha*(ky*sx - kx*sy)`
- `tilt` 倾斜（Type-I/II）：`vt*kx*s0`
- `warping` 翘曲（六角）：`lambda*(kx**3 - 3*kx*ky**2)*sz`
- `pairing` BdG 配对：`Delta0*spair`（**必须** `factors.nambu: true`；否则 S12 拒绝——
  配对势在粒子-空穴空间是反对角的，没有 Nambu doubling 时要么是普通态杂化、要么整个消失）

### 三个必查的数值事实

1. **Hermiticity 逐矩阵元**：`H[i,j] - conj(H[j,i]) = 0`。
   注意不要逐单项判 Hermitian——`k_y*σ_y` 单项不正，但整块矩阵是 Hermitian 的
   （σ_y 是虚的，配上实系数 k_y 才对，这一项单独看是反 Hermitian）。
   这个 skill 早期就是逐单项判，误杀了正确的模型。
2. **单位**：`eV`、`eV A`、`eV A^2` 与格点常数 `a` 必须自洽。`C1` 与 `M1` 是
   `eV A^2`，`Ax` 是 `eV A`，`vt` 是 `eV A`。写错量纲不会报错，只会让能量尺度错。
3. **来源**：每个参数一行 source（"Table I"、"Eq. (2)"、"置零：本算例无倾斜"）。
   `meta.source.verified: true` 时必须有 `spec/extracted.json` 的逐字引文（R8）。

---

## 清单 3 · 对称性破缺 / 外场（门禁 C3, C3b）

**即使为 0 也要写出来**：零是一个断言，不是省略。
`fields.zeeman.expr: "0.0*s0"` 比不写强得多，因为它说明"我考虑过塞曼并置零"。

字段清单：`zeeman`、`exchange`、`orbital_B`（Peierls 相位，见 `03` 第 6 节）、
`sublattice_bias`、`strain`。`orbital_B != 0` 时 S9 要求 `dims >= 2` 且轴为 `x`。

然后是三个对称性声明 + 一个 RMT 预期：

```yaml
symmetry:
  time_reversal: {broken: false, mechanism: "..."}
  inversion:     {broken: true,  mechanism: "..."}
  spin_rotation: {broken: true,  mechanism: "..."}
  predicted:     {beta: 1, s: 1, k_channels: 1, basis: "...", source: "..."}
```

### C3b：声明必须由 H(k) 验算

`scripts/symmetry_check.py` 对编译出的 H(k) 做两个反幺正/幺正检验：

```
Theta H*(k) Theta^-1 = H(-k)        Theta = U K,  U in {I, s0, sx, sy, sz, ...}
P     H(k)  P^-1     = H(-k)        P     = U
```

- 找到 `U U* = +1` 的 Theta → `T^2 = +1` → β=1（GOE）
- 找到 `U U* = -1` 的 Theta → `T^2 = -1` → β=4（GSE），但此时**能谱必须二重简并**，
  否则基矢不是 Kramers 对，β=4 不成立（check 会红）
- 找不到 Theta → β=2（GUE）

为什么非要做这个检查：一个形如 `Ax*kx*sx` 的项（奇函数 × 实 Pauli）**破坏** T，
而 spec 里完全可以写着"T 保留"。症状只有一个：涨落是 0.34 而不是 0.26，
然后这个症状会被写成"有限尺寸修正"。这个 skill 的示例 CASE 第一轮就踩了这个坑，
见 `examples/toy2band/LOG.md` 的 attempt 2。

三条经验：

- 实 Pauli（sx, sz）配**偶**函数才保 T；虚 Pauli（sy）配**奇**函数才保 T。
- `i*` 出现的地方就是 T 破缺的候选；σ_y 的虚性不是破缺。
- P 对称被 `ky*sy` 这类奇项破坏，被 `kx*ky*sx` 这类偶项保留。

### 三重分类与 UCF 常数

| 类 | 条件 | β | 单通道 UCF `sqrt(2/(15β))` |
|---|---|---|---|
| 正交 GOE | T²=+1 | 1 | 0.3651 |
| 酉 GUE | 无 T | 2 | 0.2582 |
| 辛 GSE | T²=−1（Kramers） | 4 | 0.1826 |

这张表是 R2 锚点的理论来源，也是 `predict.py rmt` 的预言。**β 不能由数据选**：
β 由对称性定，数据只能证伪它（见 `references/07-rmt-ucf.md`）。

---

## 清单 4 · 动量 → 格点映射与几何（门禁 C4）

```yaml
lattice:
  dims: 2
  a: 1.0
  mapping: {rule: sine-cosine, declared_powers: {x: 2, y: 2}}
```

### 映射规则

本 skill 用保 Hermiticity 的替換（不是简单的 k → sin(k)/a）：

| k 的幂 | 格点替換 | 说明 |
|---|---|---|
| `k^1` | `sin(k)/a` | 奇次 |
| `k^2` | `(2 - 2cos(k))/a^2` | 偶次，`= 4 sin^2(k/2)/a^2` |
| `k^3` | `sin(k)(2-2cos(k))/a^3` | 奇次 |
| `k^4` | `(2-2cos(k))^2/a^4` | 偶次 |

偶次用 `2-2cos` 而不是 `cos` 的好处：小 k 极限逐阶正确，且对角元非负，
不会在 Γ 点引入额外的符号翻转。映射后每个项变成 `H[R]` 的实空间表，
门禁 **B2** 查 `T_R = T_-R†`（这是替換正确性的判据），
**B3** 查小 k 极限 H_lattice(k) → H_continuum(k)（相对误差 < `continuum_rel`）。

`declared_powers` 是断言：门禁 **B1** 从编译出的模型反推每个方向的最高幂次，
与声明不符就红。多声明一项也算红——映射是断言，不是注释。

### 几何

```yaml
targets:
  transport_axis: x
  geometry: {label: L40W32, L: 40, W: 32, transverse_bc: open}
  energies: {EF: 0.80, unit: eV, role: "带中，9 个横向通道"}
  ensemble: {nconf: 120, seed: 20240101, nk_modes: 401}
  w_grid: [0.0, 0.30, ...]
  disorder: {kind: scalar, distribution: "uniform[-W/2,W/2]"}
```

- `L` 是沿输运方向的格点数，`W` 是横向格点数（二维器件时 `W` 可以是 `[Wy, Wz]`）。
- 块周期 `p = max|R_x|`；`L % p == 0` 由 `build_blocks` 检查。
- `transverse_bc: open` 是一般情形；`periodic` 时横向求和，`n_transverse` 不变。
- `EF` 必须落在带内且离带边有 `margin_floor`（硬底）以上的距离；
  `band_edge_margin` 只是警告级别，因为横向子带间距 ~ 1/(m*W²)，
  用绝对的 1e-3 会禁掉所有宽器件。

`nk_modes` 决定通道计数的横向 k 网格（401 点足够，`count_modes` 还会用 2× 网格复算一次，
两次计数不同即 K2 红）。

### 接触（`targets.leads`）

清单 4 里的"几何"也包含**两端半无限引线**，因为它是映射的一部分，不是求解器的自由参数：

| 问题 | 写在哪里 | 不写会怎样 |
|---|---|---|
| 引线就是这个器件的延伸？ | 不写（`mode: same`，默认） | 论文用"isotropic leads / another E_F"时器件是错的，`ΔG` 系统性偏低 |
| 引线是另一种材料？ | `targets.leads.mode: separate` + `spec/leads.yaml` | S11 拒绝（基矢/晶格不一致、无 `unit`/`source`、沿死轴的项） |
| 界面键是谁的？ | `targets.leads.coupling: device|lead|mean` | 默认 `device`，但"没写"和"写了 device"在报告里必须能区分 |
| 引线费米能？ | `targets.leads.EF` | 回落中心区 `EF`，S11 给 INC（"没有接触势阶"要说出来） |

`mode: separate` 之后清单 4 的映射必须在**两份 spec 上同时成立**（同一套 `k→R` 替換、
同一个 `p`）；门 K1 让位给 K1b。
