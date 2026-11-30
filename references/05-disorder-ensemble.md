# 05 · 无序系综：种子、预算、pilot

单条 `T` 曲线不是结果：`G` 的**分布**才是。这个文件说明系综怎么跑、钱怎么花、
以及为什么"先跑一下看看"要有明确的身份（pilot）。

---

## 1. 无序怎么加

`device.make_disorder(kind, W, rng, ops)` 返回 `disorder(x, tsite) -> 数值或矩阵`：

| kind | 形式 | 物理 |
|---|---|---|
| `scalar` | `eps * I` | 非磁杂质（最常用） |
| `magnetic` | `eps * (n·σ)`，n 随机方向 | 磁性杂质，破坏 T |
| `orbital-<name>` | `eps * <name>` | 子晶格/轨道选择性无序 |
| `axial` | 沿某轴的 δ 势 | 界面/台阶型散射 |

`eps` 在 `[-W/2, W/2]` 上均匀分布（`distribution` 写在 spec 里便于对照论文）。
缓存键是 `(x, tsite)`，因此同一构型重复求值时一致。

**重要**：`W` 的定义（半宽/全宽、均匀/高斯）必须与论文一致，并在
`spec/model.yaml` 的 `targets.disorder.distribution` 里原样写出。
W 差一个因子 2 会让整条 `G(W)` 曲线平移。

## 2. 种子链

```
seed_base (spec/targets/ensemble.seed)
  -> seeds_for(seed_base, w_index, nconf) -> [seed_0, ..., seed_{n-1}]
  -> np.random.default_rng(seed_i)
```

- 每个 `(W, i)` 有确定种子，写在 `results/ensemble.json` 的 `seeds` 里（E2 门禁检查）。
- 可恢复：中断后重跑只补 `None` 的位置（`ensemble.py` 默认 resume）。
- 同一个 seed 在 `W` 之间**不共用**（否则不同 W 的构型相关，误差棒会偏小）。

## 3. 预算（R6）

`ensemble.py` 的流程：

1. 先跑 2 个 pilot 构型，测 `per_config` 秒数；
2. 外推 `projected_cpuh = per_config * n_tasks / 3600`；
3. 与 `spec/budget.json` 的 `total_cpuh` 比；超过 `caps.factor` 倍就拒绝开跑；
4. 跑完把 `wall_s`、`pilot_s_per_config`、`projected_cpuh` 写进 ledger（E3/P5 检查）。

预算写在 spec 里而不是命令行参数的原因：预算是**事前承诺**，
放在命令行里就会变成"跑完再改"。

## 4. pilot 与生产的分界（R4）

这是全套规则里最容易作弊的一处，所以要用机制而不是自觉来保证：

| | pilot | 生产 |
|---|---|---|
| 命令 | `ensemble.py --pilot` | `ensemble.py` |
| 文件 | `results/pilot.json` | `results/ensemble.json` |
| ledger kind | `pilot` | `ensemble` |
| 能否影响窗口 | 可以（只影响 `⟨G⟩` 的区间判断） | 不可以 |
| 能否被引用为结果 | 不可以（报告里必须写 "pilot"） | 可以 |

`register.py` 允许在 pilot 之后注册（窗口需要 pilot 来定位扩散区），
但**在生产数字之后**会拒绝。门禁 P3 取"第一个生产数字之前的最后一次注册"，
所以 pilot → 注册 → 生产这条链是合法的，而生产 → 注册 → 比对不合法。

`report.py` 把 pilot 单独放在 §11 并标注 "not a result"；门禁 W1 检查：
如果报告里用了 pilot 来源的数字却没出现 "pilot" 字样，红。

## 5. 统计量

对每个 W：

```
G_i = T_i (e^2/h)                       # 单构型
<G>(W)   = mean_i G_i
var(G)(W) = 1/(n-1) sum_i (G_i - <G>)^2
Delta G(W) = sqrt(var(G))               # 涨落幅度，与 RMT 比
sem(W)   = sqrt(var/n)                  # 平均值的不确定度
```

注意两个不同的误差：
- `sem` 是 `<G>` 的误差（画 `G(W)` 用）；
- `sqrt(var)` 本身是**物理量**（画 `ΔG(W)` 用），它的统计误差约 `sqrt(2/(n-1)) * sqrt(var)`。

n=120 时 `sqrt(2/119) = 13%`：这就是为什么 `nconf_min=50`（≈20%），
以及为什么 ΔG 的比较容差不可能比 10% 更紧。

## 6. 并行与可复现

- 用 `joblib` 并行，每个任务只拿 `(W, seed)`，不共享随机状态 → 并行与否结果逐位相同。
- `wall_s` 记录的是墙钟时间，E3 用它检查预算。
- 结果写盘是"原子写 + 边跑边存"（`jdump` 写临时文件再 rename），
  中断不会留下半个 JSON。

## 6b. 多轴扫描（`scan.py`，门 X1）

想在两个控制轴上一起看（例如 `EF` × `W`），写 `spec/axes.json`：

```json
{"axes": [{"name": "EF", "kind": "energy", "values": [0.70, 0.80]},
          {"name": "w",  "kind": "param",  "values": [1.30, 1.40]}],
 "nconf": 50, "w": [0.0, 0.3], "seeds": "by_point"}
```

- `kind: energy` 改 `EF`；`kind: param` 只能覆盖 `hamiltonian.params` 里**已声明**的参数；
  `kind: field` 覆盖**数值型**字段（目前只有 `fields.orbital_B`，即 Peierls 磁通）——
  每点重建几何、重算通量，模型函数形式不变。写成 `{expr: ...}` 的场（zeeman/exchange/
  子晶格势/应变）通过它的**参数**扫描（`kind: param`），把它写成 `field` 会被 `scan.py` 拒绝，
  因为那是个 no-op。
  `scan.py` 不重建模型、不改函数形式——那等于换 CASE（R1）。
- 每条轴的 `values` 进入 `scan.json` 的 resume key：改了轴值/轴种类，旧结果作废重算，
  不会拿旧点冒充新点（门 X1 也逐字比对 `axes.json` 与 `scan.json`）。
- 每个点的种子由 `(seed_base, point, w_index, config_index)` 决定，逐位可重算（E2 同理）。
- 门 X1 的判据是**每个点的构型数**，不是总构型数：`nconf=10` 的点画在曲线上就是假误差棒。
  实测（toy2band，2 点 × 2 个 W × 50 构型 = 18.8 s）：
  `EF=0.7, W=1.3: <G>=1.521 ΔG=0.357`；`EF=0.8, W=1.3: <G>=2.665 ΔG=0.388`
  （与主系综的 `<G>(W=1.3)=2.79` 自洽，差异来自 `ΔG` 的 13% 统计误差）。
- 中断可续：`results/scan.json` 里每个点带 `complete` 标志，重跑只补缺点。

**采样量是下限，不是样本量。** 门 X1（和 `thresholds.nconf_min`，默认 50）只保证
“够上场”，不保证统计误差小：ΔG 自身的相对统计误差 ≈ `1/sqrt(2(n-1))`，
n=50 时约 10%，n=1000 时约 2%。`stats.py` 会把窗口内这个误差写进
`stats.json.plateau.statistical`（`dg_sem_rel` / `nconf_recommended`）并在日志与
`REPORT.md` 里标出；口径由 `thresholds.dg_sem_rel`（默认 0.05）控制。默认只提示
不改判——要硬约束就把该阈值调小（例如 0.02），这时不足以支撑结论的 n 会直接红。

## 6c. 局域化长度（`localization.py`，门 L1）

`L/xi` 是"这个器件还算不算金属"的唯一判据，比 `<G>` 的绝对大小更可靠（`<G>` 在
局域化区也可能 > 1）。

转移矩阵（真实空间，块形式）：

```
T_b = [[V^-1 (E - H_b), -V^-1 V†], [I, 0]]
xi  = 1 / gamma_min,   gamma_min = 最小 Lyapunov 指数
```

**必须对 `gamma` 做系综平均，不能对 `xi` 平均**：`xi` 服从指数分布，
`E[xi] = ∞` 的发散由单个共振构型主导。实测（toy2band，W=1.4，10 构型）：
对 `xi` 直接平均 `mean=74.6 / median=76.2`，对 `gamma` 平均再取倒数 `xi=52.2`
——差 40%，而且前者随构型数不收敛。json 里三者都记（`xi_median_cells`、
`xi_min_cells`、`gamma_sem`），报告只引用 `1/mean(gamma)`。

1D 交叉验证（同一模型、同一无序、两种独立方法）：

| W | `xi_cond = -2/slope(lnT)` | `xi_transfer = 1/mean(gamma)` |
|---|---|---|
| 1.0 | 23.2 | 26.4 |
| 2.0 | 6.45 | 6.63 |
| 4.0 | 1.93 | 1.93 |

`xi ~ W^-2`（1D Anderson 定标）在弱无序端成立，强无序端是 `ln xi ~ -W` 的
另一支；两者在 W=4 处仍吻合到 1%。

## 7. 常见错误

| 现象 | 原因 |
|---|---|
| `G(0)` 不等于 `g*N` | 无序为 0 时走了不同代码路径，或 `W=0` 时 rng 仍被调用 |
| `G(W)` 曲线随 nconf 漂移 | 构型数太少（nconf < 50），或种子在 W 之间复用 |
| 误差棒比理论 UCF 还大 | 种子相关 / 同一构型被计两次 |
| `G(W)` 单调下降到 0 但 `ΔG` 很大 | 已进入局域化区，UCF 不适用（看 `references/06`） |
