# 03 · 动量 → 格点：映射、几何、块结构

这一步把 H(k) 或显式实空间晶格变成可放进 RGF 的矩阵。对直接给出 square/honeycomb 等晶格的论文，先由 `lattice.crystal` 声明平移矢量、基元坐标与键壳层，再运行 `principal_layer.py` 生成 H00/H01；禁止由晶格名称猜边界方向或键参数。完整输入约定见 `references/13-principal-layer-geometry.md`。

三个常见错误，全都不会报错：

1. 奇次幂写成 `cos`（丢掉 k → -k 的符号），
2. 偶次幂写成 `cos`（小 k 极限差一个常数，能带整体平移到错位置），
3. 块周期与跳跃程不匹配（远耦合被静默丢掉）。

---

## 1. 替換规则

`scripts/discretize.py` 对每个 `k_axis**e` 单项做替換，系数原样保留：

| e | 替換 | 小 k 展开 |
|---|---|---|
| 1 | `sin(k)/a` | `k - k^3/6` |
| 2 | `(2 - 2cos(k))/a^2` | `k^2 - k^4/12` |
| 3 | `sin(k)*(2-2cos(k))/a^3` | `k^3 + O(k^5)` |
| 4 | `(2-2cos(k))^2/a^4` | `k^4 + O(k^6)` |

为什么偶次不用 `cos(k)/a^2`：`k^2 → cos(k)/a^2` 在 Γ 点给出 `1/a^2` 的常数项，
需要额外减掉，而且会让对角元符号随 k 翻转。`2-2cos` 在 Γ 点为 0，
在 k=π 为 4，全程非负，是标准的"动能"替換。

替換后 `sin(k)`、`cos(k)` 展开成 ±1/(2a) 的跃迁，得到实空间表 `H[R]`，
`R` 是整数位移矢量，`|R| <= max_range`。

## 2. 两个必查的恒等式

**B2（Hermiticity）**：`T_R = T_-R†` 对每个 R。这是替換正确性的判据：
写错一个符号、或者只给了 `+R` 没给 `-R`，这里立刻炸出来，而且误差是 O(1) 不是 O(1e-9)。

**B3（连续极限）**：在 `k_max = 0.05 * π/a` 的小 k 网格上比较

```
|| H_lattice(k) - H_continuum(k) || / || H_continuum(k) || <= continuum_rel
```

小 k 极限正确不保证大 k 正确，但它抓得住量纲错、`a` 漏乘、阶数错这三类致命错误。

**B1（幂次断言）**：从编译出的模型反推每个方向最高幂次，与
`lattice.mapping.declared_powers` 比较。声明多了也算红。

## 3. 块结构与 RGF 约定

`principal_layer.py` 在进入 wire/clean 前导出 H00/H01，并通过独立的三层实空间枚举检查块三对角重建。约定 `H[n,n+1] = H01`、`H[n+1,n] = H01†`。若使用真实晶格输入，结果还保存基元/轨道的物理坐标和边缘配位；H1 未通过时输运入口会阻断。详见 `references/13-principal-layer-geometry.md`。

沿输运方向（x）把器件切成 L/p 个块，每块 p 层，横向 W 个格点，每个格点 dim 个轨道：

```
H_total = H0 ⊕ H0 ⊕ ... + V (相邻块) + V† (反向)
```

约定（必须与 `rgf.py`、`leads.py` 一致）：

- 块周期 `p = max(max|R_x|, lattice.crystal.principal_period_cells, 1)`，`L % p == 0`。
- `H[i, i+1] = V`（块 i 到块 i+1 的耦合矩阵）。
- 表面自能：`Sigma_L = V† g_L V`，`Sigma_R = V g_R V†`，`g` 是半无限链的表面格林函数。
- 电导：`T = Tr[Gamma_L G Gamma_R G†]`，`Gamma_{L,R} = i(Sigma - Sigma†)`。
- 器件格林函数用 `eta = 0`（QEP 给出的自能有精确虚部，不需要人为展宽）。

### 为什么块周期取 `max|R_x|` 而不是 1

`p = max|R_x|` 让块内包含所有跨块耦合，块间只留一层 `V`，
这样 RGF 的递推是一维的。若 `max|R_x| = 2`，取 p=1 会把 `R_x=2` 的跃迁丢掉，
`build_blocks` 会检查并报错。

## 4. 几何与横向边界

```yaml
geometry: {label: L40W32, L: 40, W: 32, transverse_bc: open}
```

- 横向 `open`：有限宽导线，通道数由横向子带在 EF 处的穿越数决定。
- 横向 `periodic`：横向动量守恒，退化为若干独立的一维链之和（便于对照）。
- `W` 可以是列表 `[Wy, Wz]`（三维器件的两个横向），`n_transverse = Wy*Wz`。
- 横向位移 `shift_transverse` 处理横向边界条件（open 时越界返回 None = 无跃迁）。

## 5. 块内与块间的叠加

同一 `R` 上可能有多个项的贡献（例如 `C1*kx^2` 与 `M1*kx^2*sz` 都产生 `R=(±1,0)`），
`discretize.contiguous` 会把相同 `R` 的矩阵**相加**，并按 `R` 排序输出。
`build/model.json` 里的 `hoppings` 就是这张合并后的表。

## 6. 磁场：Peierls 相位（`fields.orbital_B`）

垂直于器件平面的轨道场不走 `expr`（它不是 H0(k) 的多项式项），而是**改跃迁的相位**：

```yaml
fields:
  orbital_B: {value: 0.1, unit: T, note: "垂直于二维平面；S9 要求 dims>=2 且轴=x"}
```

实现（`device.Geometry.peierls`）用 Landau gauge `A = (-B·y, 0)`：

```
t_{r,r+ax} -> t * exp(-i * 2π * flux * y * R_x),   flux = B * a_x * a_y / φ0
```

- 相位取**跃迁中点** `y + R_y/2`：起点和终点的规范相位只差一个纯规范变换，
  Hermiticity 因此精确成立（用起点或终点会破坏 `H = H†`）。
- `flux` 以**每个原胞的磁通量子数**记（`flux = 1` 表示一个原胞一个 `φ0`），
  这样器件尺寸与磁场强度的换算不会藏在脚本里。`spec.flux_per_plaquette()` 负责
  `T -> flux`（`φ0 = 4.135667696e-15 T·m²`）。
- S9 在编译前拒绝 `orbital_B != 0` 而 `dims < 2` 或 `transport_axis != x`：
  Peierls 相位写死了 `A = (-B·y, 0)`，把输运方向换成 `z` 就必须同时换 gauge，
  否则相位在输运方向上不再平移不变（会静默算出错的 `T`）。换轴要做的事见 §8。

**怎么验证它是对的**：磁场把能谱切成 Hofstadter 子带，所以 `N_modes(E)` 必须随 flux 跳变。
实测（toy2band 的 toy 参数）：`flux = 0.1` 与 `1.1` 在 `E in [0.9,1.2]` 处 `N=1, T=1`
（`T = N` 仍精确成立），而 `flux in [0.3,2.5]` 在 `E=0.3` 处落进 gap，`N=0`。
`T = N` 在**任何** flux 下都成立——这正是判据：Peierls 相位只改 `H(k)` 的细节，
不能破坏 RGF 的恒等式。

## 7. 轴的顺序：`transport_axis` 与 `transverse_axes`

器件永远是**块三对角**的，所以"设备坐标"只有一个顺序：`[输运, 横向...]`。
spec 里用论文自己的坐标写 `H(k)`（`kx/ky/kz`），再由 `targets` 声明怎么对上：

```yaml
targets:
  transport_axis: z        # 论文沿 z 输运
  transverse_axes: [y]     # dims=2 时必须写满 dims-1 个（S10：不猜）
```

`model.py` 按这两个字段把每个 `R` 分量与每个晶格常数**按轴名重排**到设备顺序，
并把结果写进 `build/model.json` 的 `axes`（同时进 `sha256`，所以报告里的 "transport axis z"
与求解器用的轴不可能不一致——门 B1 直接比对 `axes` 与 spec）：

```
论文项 kz^2  ->  R=(0,0,1)  ->  axes=['z','y']  ->  设备 R=(1,0)   （沿输运的跃迁）
论文项 ky^2  ->  R=(0,1,0)  ->                   ->  设备 R=(0,1)
```

三条必须知道的后果：

- **沿被丢弃方向的跃迁会被拒绝**：`transport_axis: z, transverse_axes: [y]` 而 `H(k)` 里有
  `kx^2` 项 → `model.py` 报 `dead axis` 并 REFUSED。静默把它扔掉，等于算一个别人没写的模型
  （PRB 111, 214203 的 CASE 就是这么发现 `monomial_terms` 在用 `exponents[:dims]` 截断指数的）。
- **指数在写盘前就被重排**：`monomials[].e` 存的是设备顺序（补零到 3 位）。运行期
  `Model.terms()` 用同一份 `a` 重建跃迁，若指数不重排、`a` 却重排了，`k_z` 的跃迁会
  落到分量 0 上、权重为 0——模型"编译成功"但没有沿输运方向的跃迁（`V=0`，`leads.py` 立刻除零）。
- **`declared_powers` 也按设备轴名核对**：门 B1 用 `axes` 顺序读 `k_powers`，
  S7 用同一套名字，所以 `{z: 2, y: 2}` 不会被误当成 `{x: 2, y: 2}`。

## 8. 自检清单（照抄即可）

```bash
python3 scripts/model.py --root .        # B1 B2 B3
python3 scripts/solve.py info --root .   # 打印 n_blocks / dim / max_range / 能带范围
python3 scripts/solve.py clean --root .  # K1 K2：T = g*N_modes 必须精确成立
```

`G = g·T = g·N_modes` 是恒等式：弹道区没有任何散射，Landauer 公式给出精确的整数倍。
门 K1 实际比对的是 `T = N_modes`（`g` 在两边抵消，见 `04-solver-rgf-qep.md`）。
任何 1e-3 以上的偏离都不是精度问题，是求解器错了（自能、Γ、通道计数、块约定之一）。
