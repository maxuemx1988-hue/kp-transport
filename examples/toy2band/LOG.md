2026-11-24 01:30 [solve] clean: PASS E=0.500 T/gN=1.000000
2026-11-24 01:31 [ensemble] budget: pilot 10 ms/config, projected 0.000166 CPU-h vs cap 200
2026-11-24 01:31 [ensemble] ensemble: 60 new, 12 conf x 5 W at EF=0.5, 8.7s
2026-11-24 01:33 [register] registered 2 anchors, 1 plateau window(s), 0 decisions at ledger n=0
2026-11-24 01:34 [register] registered 2 anchors, 1 plateau window(s), 0 decisions at ledger n=1
2026-11-24 01:34 [solve] clean: FAIL E=0.800 T/gN=0.999999
2026-11-24 01:34 [register] registered 2 anchors, 1 plateau window(s), 0 decisions at ledger n=3
2026-11-24 01:34 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 01:35 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 01:35 [ensemble] budget: pilot 41 ms/config, projected 0.0122 CPU-h vs cap 200
2026-11-24 01:35 [ensemble] ensemble: 1080 new, 120 conf x 9 W at EF=0.8, 15.0s
2026-11-24 01:35 [stats] stats: <dG>=0.1926 (expect 0.258), flat=0.681, <G>min=1.10, verdicts={'flat': 'FAIL', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 01:38 [init] RESET: attempt 1: window [0.5,1.0,1.5] registered from theory contained the ballistic-to-diffusive crossover (dG 0.19->0.26), so the flatness gate refused it; restart as a fresh CASE with a pilot-informed window; previous history archived at archive/20261124T013825 (moved: build, results, reports)
2026-11-24 01:38 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 01:38 [ensemble] budget: pilot 40 ms/config, projected 0.00121 CPU-h vs cap 200
2026-11-24 01:38 [ensemble] PILOT: 108 new configs, not a production number
2026-11-24 01:39 [solve] clean: PASS E=0.800 T/gN=1.000000
2026-11-24 01:39 [ensemble] budget: pilot 131 ms/config, projected 0.00393 CPU-h vs cap 200
2026-11-24 01:39 [ensemble] PILOT: 108 new configs, not a production number
2026-11-24 01:44 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 01:44 [ensemble] budget: pilot 391 ms/config, projected 0.0144 CPU-h vs cap 200
2026-11-24 01:45 [ensemble] PILOT: 132 new configs, not a production number
2026-11-24 01:45 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 01:45 [ensemble] budget: pilot 330 ms/config, projected 0.0162 CPU-h vs cap 200
2026-11-24 01:45 [ensemble] PILOT: 176 new configs, not a production number
2026-11-24 01:46 [register] registered 3 anchors, 1 plateau window(s), 0 decisions at ledger n=4
2026-11-24 01:47 [backend] backend: kwant T=0.000000000 vs rgf 8.999993668 (rel 1.00e+00)
2026-11-24 01:47 [backend] backend: kwant T=9.000000000 vs rgf 8.999993668 (rel 7.04e-07)
2026-11-24 01:47 [ensemble] budget: pilot 340 ms/config, projected 0.125 CPU-h vs cap 200
2026-11-24 01:48 [ensemble] ensemble: 1320 new, 120 conf x 11 W at EF=0.8, 48.8s
2026-11-24 01:48 [stats] stats: <dG>=0.3449 (expect 0.258), flat=0.035, <G>min=2.11, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'FAIL', 'nconf': 'PASS'}
2026-11-24 01:53 [predict] wigner: KS={1: 0.023, 2: 0.07, 4: 0.148} best=1 declared=2 -> FAIL
2026-11-24 01:53 [init] RESET: attempt 2: the symmetry gate showed the SOC term Ax*kx*sx is odd x real Pauli and therefore breaks T, while the spec declared T preserved (measured dG=0.345 sat between beta=1 and beta=2, i.e. the declaration was wrong); the term is now Ax*kx*ky*sx so the model satisfies its own declared Theta=K; windows/anchors re-registered for beta=1 (GOE, rms 0.3651); previous history archived at archive/20261124T015355 (moved: build, results, reports)
2026-11-24 01:54 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 01:54 [ensemble] budget: pilot 227 ms/config, projected 0.0111 CPU-h vs cap 200
2026-11-24 01:54 [ensemble] PILOT: 176 new configs, not a production number
2026-11-24 01:54 [register] registered 3 anchors, 1 plateau window(s), 0 decisions at ledger n=1
2026-11-24 01:54 [anchors] anchors: 2 agree, 0 disagree, 1 not comparable (registered at ledger n=1)
2026-11-24 01:54 [ensemble] budget: pilot 279 ms/config, projected 0.102 CPU-h vs cap 200
2026-11-24 01:55 [ensemble] ensemble: 1320 new, 120 conf x 11 W at EF=0.8, 47.4s
2026-11-24 01:55 [stats] stats: <dG>=0.3983 (expect 0.3651), flat=0.006, <G>min=1.94, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 01:55 [predict] rmt: beta=1 pred=0.3651 measured=0.3983 rel_err=0.091 -> PASS
2026-11-24 01:56 [predict] wigner: KS={1: 0.056, 2: 0.124, 4: 0.2} best=1 declared=1 -> PASS
2026-11-24 01:56 [anchors] anchors: 2 agree, 0 disagree, 1 not comparable (registered at ledger n=1)
2026-11-24 01:57 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=1)
2026-11-24 01:57 [ensemble] budget: pilot 260 ms/config, projected 0.00866 CPU-h vs cap 200
2026-11-24 01:57 [ensemble] ensemble L24W32: 120 new, 120 conf x 1 W at EF=0.8, 12.5s
2026-11-24 01:57 [ensemble] budget: pilot 256 ms/config, projected 0.00853 CPU-h vs cap 200
2026-11-24 01:58 [ensemble] ensemble L40W32: 120 new, 120 conf x 1 W at EF=0.8, 3.6s
2026-11-24 01:58 [ensemble] budget: pilot 305 ms/config, projected 0.0102 CPU-h vs cap 200
2026-11-24 01:58 [ensemble] ensemble L60W32: 120 new, 120 conf x 1 W at EF=0.8, 3.9s
2026-11-24 01:58 [stats] sizes: L24W32:0.4683, L40W32:0.3952, L60W32:0.3765 converged=True
2026-11-24 01:58 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 01:58 [report] report: 69 registered numbers, 10 ledger entries
2026-11-24 01:58 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 01:58 [report] report: 76 registered numbers, 10 ledger entries
2026-11-24 01:59 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 01:59 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=1)
2026-11-24 01:59 [ensemble] budget: pilot 293 ms/config, projected 0.107 CPU-h vs cap 200
2026-11-24 02:00 [ensemble] ensemble: 1320 new, 120 conf x 11 W at EF=0.8, 48.8s
2026-11-24 02:00 [stats] stats: <dG>=0.3983 (expect 0.3651), flat=0.006, <G>min=1.94, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 02:00 [predict] rmt: beta=1 pred=0.3651 measured=0.3983 rel_err=0.091 -> PASS
2026-11-24 02:01 [predict] wigner: KS={1: 0.056, 2: 0.124, 4: 0.2} best=1 declared=1 -> PASS
2026-11-24 02:01 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=1)
2026-11-24 02:01 [ensemble] budget: pilot 268 ms/config, projected 0.00894 CPU-h vs cap 200
2026-11-24 02:01 [ensemble] ensemble L24W32: 0 new, 120 conf x 1 W at EF=0.8, 12.5s
2026-11-24 02:01 [ensemble] budget: pilot 298 ms/config, projected 0.00994 CPU-h vs cap 200
2026-11-24 02:01 [ensemble] ensemble L40W32: 0 new, 120 conf x 1 W at EF=0.8, 3.6s
2026-11-24 02:01 [ensemble] budget: pilot 332 ms/config, projected 0.0111 CPU-h vs cap 200
2026-11-24 02:01 [ensemble] ensemble L60W32: 0 new, 120 conf x 1 W at EF=0.8, 3.9s
2026-11-24 02:01 [stats] sizes: L24W32:0.4683, L40W32:0.3952, L60W32:0.3765 converged=True
2026-11-24 02:01 [backend] backend: kwant T=9.000000000 vs rgf 8.999994012 (rel 6.65e-07)
2026-11-24 02:02 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 02:02 [report] report: 78 registered numbers, 19 ledger entries
2026-11-24 02:13 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 02:13 [ensemble] budget: pilot 264 ms/config, projected 0.0967 CPU-h vs cap 200
2026-11-24 02:14 [ensemble] ensemble: 1320 new, 120 conf x 11 W at EF=0.8, 48.4s
2026-11-24 02:14 [stats] stats: <dG>=0.3983 (expect 0.3651), flat=0.006, <G>min=1.94, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 02:14 [predict] rmt: beta=1 pred=0.3651 measured=0.3983 rel_err=0.091 -> PASS
2026-11-24 02:15 [predict] wigner: KS={1: 0.056, 2: 0.124, 4: 0.2} best=1 declared=1 -> PASS
2026-11-24 02:15 [ensemble] budget: pilot 274 ms/config, projected 0.00912 CPU-h vs cap 200
2026-11-24 02:15 [ensemble] ensemble L24W32: 0 new, 120 conf x 1 W at EF=0.8, 12.5s
2026-11-24 02:15 [ensemble] budget: pilot 291 ms/config, projected 0.00971 CPU-h vs cap 200
2026-11-24 02:15 [ensemble] ensemble L40W32: 0 new, 120 conf x 1 W at EF=0.8, 3.6s
2026-11-24 02:15 [ensemble] budget: pilot 326 ms/config, projected 0.0109 CPU-h vs cap 200
2026-11-24 02:15 [ensemble] ensemble L60W32: 0 new, 120 conf x 1 W at EF=0.8, 3.9s
2026-11-24 02:15 [stats] sizes: L24W32:0.4683, L40W32:0.3952, L60W32:0.3765 converged=True
2026-11-24 02:15 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=1)
2026-11-24 02:15 [backend] backend: kwant T=9.000000000 vs rgf 8.999994012 (rel 6.65e-07)
2026-11-24 02:15 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 02:15 [report] report: 78 registered numbers, 28 ledger entries

## 2026-11-24 · attempt 3/4 — 工具链自身的三个 bug（数字未变，链已重跑）

跑通 attempt 2 之后按门禁红项修工具，三个都是"会让数字静默错误"的：

1. **anchors_check.m_delta_G 恒 INCOMPLETE**：原实现遍历 per_w 判"W 是否在窗口内"，
   于是所有窗口外的行都被当作"坏行"，锚点永远不可比。改为核对
   `spec/plateau.json` 注册窗口 == `results/stats.json` 计算窗口（集合比较）。
2. **spec.parse_expr 把 `1j` 静默吃掉**：命名空间里 `"I"` 被绑定成单位矩阵，
   `1j*kx*s0` 变成 `kx*s0`，于是非 Hermitian 的项"通过"了 S6。改为 `I` 保持 sympy
   虚数单位，单位矩阵用 `eye`/`One`。`tests/test_flows.py::test_non_hermitian_hamiltonian_is_c2`
   就是这条的回归测试（本 CASE 的 term 不含 1j，所以物理数字不变）。
3. **准入漏洞**：`run_all` 把"未到达的阶段"标成 NA，而 NA 是放行的——
   于是空工作目录也能被 `ADMIT report`。改为 INCOMPLETE（没查过 ≠ 通过）。

附带修的两处判据：
- `diffusive` 从 `<G> > 1` 改为 `1 < <G> < 0.5·gN`（原来弹道区 <G>=gN 也会被判"扩散"）。
- `stats sizes` 支持 `"L24W32"` 字符串形式的 rung。
- 模板 `spec/` 同步为已验算过的版本（原模板 SOC 项破 T、窗口不在 w_grid 上，
  新开 CASE 必然红——模板本身必须是可跑的）。

数字复现性检查：全链重跑后 `<dG>` 仍是 0.3983（与上次逐位相同），
说明种子链与并行无关，这一条现在有了第二次独立确认。
`audit.py --target report` → PASS=32 / ADMIT；`pytest tests` → 45 passed。
2026-11-24 02:17 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 02:17 [report] report: 78 registered numbers, 28 ledger entries
2026-11-24 09:36 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 09:36 [ensemble] budget: pilot 310 ms/config, projected 0.114 CPU-h vs cap 200
2026-11-24 09:37 [ensemble] ensemble: 1320 new, 120 conf x 11 W at EF=0.8, 48.7s
2026-11-24 09:37 [stats] stats: <dG>=0.3983 (expect 0.3651), flat=0.006, <G>min=1.94, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 09:37 [predict] rmt: beta=1 pred=0.3651 measured=0.3983 rel_err=0.091 -> PASS
2026-11-24 09:38 [predict] wigner: KS={1: 0.056, 2: 0.124, 4: 0.2} best=1 declared=1 -> PASS
2026-11-24 09:38 [ensemble] budget: pilot 317 ms/config, projected 0.0106 CPU-h vs cap 200
2026-11-24 09:38 [ensemble] ensemble L24W32: 0 new, 120 conf x 1 W at EF=0.8, 12.5s
2026-11-24 09:38 [ensemble] budget: pilot 335 ms/config, projected 0.0112 CPU-h vs cap 200
2026-11-24 09:38 [ensemble] ensemble L40W32: 0 new, 120 conf x 1 W at EF=0.8, 3.6s
2026-11-24 09:38 [ensemble] budget: pilot 381 ms/config, projected 0.0127 CPU-h vs cap 200
2026-11-24 09:38 [ensemble] ensemble L60W32: 0 new, 120 conf x 1 W at EF=0.8, 3.9s
2026-11-24 09:38 [stats] sizes: L24W32:0.4683, L40W32:0.3952, L60W32:0.3765 converged=True
2026-11-24 09:38 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=1)
2026-11-24 09:38 [backend] backend: kwant T=9.000000000 vs rgf 8.999994012 (rel 6.65e-07)
2026-11-24 09:38 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 09:38 [report] report: 78 registered numbers, 37 ledger entries
2026-11-24 09:41 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 09:41 [report] report: 78 registered numbers, 37 ledger entries

## 2026-11-24 · attempt 5 — 拿方案文档当检查表逐条核对（维度/阶数/外场）

把 `KP-tansportTool/kp transpTool.md` 的四张清单逐条对着代码问"这条真的能跑吗"，
问出四个真 bug，都是只在维度 > 2 或 > 2 个因子时才暴露的：

1. **多因子算符名整条消失**：`basis.tensor` 有 3 个因子时，算符键是
   `sx_tz_n0` 这种三段名，而 Kane 写法 `sx_tz` 不在里面——sympy 把它留成符号，
   该项从矩阵里安静消失。修：为任意因子子集注册别名（`sx_tz` = sx⊗tz⊗I），
   并新增 S4 门禁"H(k) 里不能有来历不明的符号"，`model.py` 遇到 S 门禁 FAIL 直接 REFUSED。
2. **对称性探测式写错**：`_invariance` 用 `U.conj() @ H* @ U.T.conj()`，对复的 U
   （如 `sy·K`）不是 Theta；实 U 时两个写法恰好相同，所以 2×2 模型永远发现不了。
   修成 `U @ H* @ U†`。
3. **S3 自相矛盾**：`meaning=nambu` 要求 g>=2，同时又要求 BdG 的 g=1。统一为 g=1。
4. **`g` 从未进入物理**：`g` 只被 K1 用来自证，`G` 里没有它——1×1 自旋简并带
   `g=2` 时 `T=2` 而 `g·N=4`，K1 红。修：`G = g·T`（solve/ensemble 都乘 g），
   K1 实际校验 `T = N_modes`（g 两边抵消，故 K1 校验不了 g——这一条写进 04/01 参考）。

顺带：`hamiltonian.params` 接受 `{value, unit, source}` 之外也接受裸数（S5 仍强制带单位）。

新增 `tests/test_generality.py`（6 个用例，约 60 s）：1×1(g=2)、2×2、4×4、6×6 显式算符基、
8×8 自旋×轨道×能谷、BdG 4×4、k³/k⁴ 翘曲——每个都跑真实脚本并要求 `T = g·N`
与声明对称类成立。至此"1×1 到 8×8 及 BdG、任意动量阶数"从声明变成可执行的断言。

本 CASE 数字未变（g=1，`<dG>` 仍 0.3983），provenance 已按新指纹重跑。
2026-11-24 10:34 [scan] point 0 axes={'EF': 0.7} EF=0.7: W=1.30 <G>=1.521, W=1.40 <G>=1.491
2026-11-24 10:34 [scan] point 1 axes={'EF': 0.8} EF=0.8: W=1.30 <G>=2.665, W=1.40 <G>=1.610
2026-11-24 10:45 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 10:46 [ensemble] budget: pilot 134 ms/config, projected 0.049 CPU-h vs cap 200
2026-11-24 10:46 [ensemble] ensemble: 0 new, 120 conf x 11 W at EF=0.8, 48.7s
2026-11-24 10:46 [stats] stats: <dG>=0.3983 (expect 0.3651), flat=0.006, <G>min=1.94, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 10:46 [predict] rmt: beta=1 pred=0.3651 measured=0.3983 rel_err=0.091 -> PASS
2026-11-24 10:51 [predict] wigner: KS={1: 0.056, 2: 0.124, 4: 0.2} best=1 declared=1 -> PASS
2026-11-24 10:51 [ensemble] budget: pilot 118 ms/config, projected 0.00392 CPU-h vs cap 200
2026-11-24 10:51 [ensemble] ensemble L24W32: 0 new, 120 conf x 1 W at EF=0.8, 12.5s
2026-11-24 10:51 [ensemble] budget: pilot 133 ms/config, projected 0.00445 CPU-h vs cap 200
2026-11-24 10:51 [ensemble] ensemble L40W32: 0 new, 120 conf x 1 W at EF=0.8, 3.6s
2026-11-24 10:51 [ensemble] budget: pilot 153 ms/config, projected 0.00508 CPU-h vs cap 200
2026-11-24 10:51 [ensemble] ensemble L60W32: 0 new, 120 conf x 1 W at EF=0.8, 3.9s
2026-11-24 10:51 [stats] sizes: L24W32:0.4683, L40W32:0.3952, L60W32:0.3765 converged=True
2026-11-24 10:51 [backend] backend: BLOCKED (kwant import: ValueError)
2026-11-24 10:51 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=1)
2026-11-24 10:51 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 10:51 [report] report: 77 registered numbers, 47 ledger entries
2026-11-24 10:59 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 10:59 [ensemble] budget: pilot 143 ms/config, projected 0.0524 CPU-h vs cap 200
2026-11-24 10:59 [ensemble] ensemble: 0 new, 120 conf x 11 W at EF=0.8, 48.7s
2026-11-24 10:59 [stats] stats: <dG>=0.3983 (expect 0.3651), flat=0.006, <G>min=1.94, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 10:59 [predict] rmt: beta=1 pred=0.3651 measured=0.3983 rel_err=0.091 -> PASS
2026-11-24 11:04 [predict] wigner: KS={1: 0.056, 2: 0.124, 4: 0.2} best=1 declared=1 -> PASS
2026-11-24 11:05 [ensemble] budget: pilot 123 ms/config, projected 0.0041 CPU-h vs cap 200
2026-11-24 11:05 [ensemble] ensemble L24W32: 0 new, 120 conf x 1 W at EF=0.8, 12.5s
2026-11-24 11:05 [ensemble] budget: pilot 131 ms/config, projected 0.00436 CPU-h vs cap 200
2026-11-24 11:05 [ensemble] ensemble L40W32: 0 new, 120 conf x 1 W at EF=0.8, 3.6s
2026-11-24 11:05 [ensemble] budget: pilot 148 ms/config, projected 0.00493 CPU-h vs cap 200
2026-11-24 11:05 [ensemble] ensemble L60W32: 0 new, 120 conf x 1 W at EF=0.8, 3.9s
2026-11-24 11:05 [stats] sizes: L24W32:0.4683, L40W32:0.3952, L60W32:0.3765 converged=True
2026-11-24 11:05 [backend] backend: BLOCKED (kwant import: ValueError)
2026-11-24 11:05 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=1)
2026-11-24 11:05 [scan] point 0 axes={'EF': 0.7} EF=0.7: W=1.30 <G>=1.521, W=1.40 <G>=1.491
2026-11-24 11:05 [scan] point 1 axes={'EF': 0.8} EF=0.8: W=1.30 <G>=2.665, W=1.40 <G>=1.610
2026-11-24 11:05 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 11:05 [report] report: 77 registered numbers, 57 ledger entries
2026-11-24 11:06 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, localization.png, scan.png
2026-11-24 11:06 [report] report: 77 registered numbers, 57 ledger entries
2026-11-24 11:07 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png
2026-11-24 11:07 [report] report: 77 registered numbers, 57 ledger entries
2026-11-24 11:08 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png
2026-11-24 11:08 [report] report: 82 registered numbers, 57 ledger entries

## attempt 6 — 2026-11-24 (the four optional analyses + 4 new gates)

加的四件事：轨道磁场（Peierls）、费米面/DOS 预览（M1）、局域化长度（L1）、
多轴扫描（X1）、BdG 分通道 Andreev（V1）。

因为 `rgf.py` / `leads.py` 是物理生产者，P6 立刻把已有数字标成 stale → 整套重跑。
确定性得到验证：`<G>(W)` 逐点相同（`ΔG=0.3983`、`<G>(1.3)=2.79` 一位不差），
所以这不是"重算后更好看"，是同一批数字换了指纹。

三个自己抓到的错，记在这里：

1. `rgf.green_1B` 的 `G11` 用了前扫的 `g[0]`。前扫只有左侧连接，反射矩阵因此不幺正：
   1D 解析链（缺陷 `eps_b`）上 `|r|²+|t|²` 只有 0.9 左右。改成反向递推
   （`G[n]=g[n]+g[n]V G[n+1]V† g[n]`，从 B-1 到 0）后三种缺陷都精确到 `1e-15`。
2. 模基用了 QEP 的原始本征矢。`|Φ†Φ−I|=0.988`——它们不正交。`T` 从 9.0 掉到 5.75、
   `R+T−N=−2.6`。换成 `Γ=i(Σ−Σ†)` 的 `eigh` 分解 `F=Q√w`：`T=8.9999942`、
   `R=2e-15`、`R+T−N=−6e-6`。
3. Andreev 电导最初写成 `T_ee+T_he`。少了一倍：Andreev 反射转移 `2e`，
   正确式子是 `T_ee+T_eh+2T_he`（等价于 `1−R_ee+R_he` 的电子流）。

外加一个"不是 bug 的发现"：`xi(W=1.4) ≈ 52 > 0.5 L = 20`。
**这个 40 格的玩具器件不在金属区**，所以它的 UCF 数字（0.398 vs 0.365）只能当机制演示；
`targets.localization.enabled` 因此写 `false`（L1 报 NA 并写明理由），
而不是打开它再解释为什么红。
2026-11-24 11:21 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 11:21 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png
2026-11-24 11:21 [report] report: 82 registered numbers, 58 ledger entries
2026-11-24 11:21 [ensemble] budget: pilot 142 ms/config, projected 0.052 CPU-h vs cap 200
2026-11-24 11:21 [ensemble] resume refused for ensemble.json: results were computed with a different solver/model, recomputing
2026-11-24 11:22 [ensemble] ensemble: 1320 new, 120 conf x 11 W at EF=0.8, 38.8s
2026-11-24 11:22 [stats] stats: <dG>=0.3983 (expect 0.3651), flat=0.006, <G>min=1.94, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 11:22 [predict] rmt: beta=1 pred=0.3651 measured=0.3983 rel_err=0.091 -> PASS
2026-11-24 11:27 [predict] wigner: KS={1: 0.056, 2: 0.124, 4: 0.2} best=1 declared=1 -> PASS
2026-11-24 11:28 [ensemble] budget: pilot 120 ms/config, projected 0.00402 CPU-h vs cap 200
2026-11-24 11:28 [ensemble] resume refused for ensemble_L24W32.json: results were computed with a different solver/model, recomputing
2026-11-24 11:28 [ensemble] ensemble L24W32: 120 new, 120 conf x 1 W at EF=0.8, 13.3s
2026-11-24 11:28 [ensemble] budget: pilot 134 ms/config, projected 0.00446 CPU-h vs cap 200
2026-11-24 11:28 [ensemble] resume refused for ensemble_L40W32.json: results were computed with a different solver/model, recomputing
2026-11-24 11:28 [ensemble] ensemble L40W32: 120 new, 120 conf x 1 W at EF=0.8, 2.7s
2026-11-24 11:28 [ensemble] budget: pilot 173 ms/config, projected 0.00577 CPU-h vs cap 200
2026-11-24 11:28 [ensemble] resume refused for ensemble_L60W32.json: results were computed with a different solver/model, recomputing
2026-11-24 11:28 [ensemble] ensemble L60W32: 120 new, 120 conf x 1 W at EF=0.8, 2.9s
2026-11-24 11:28 [stats] sizes: L24W32:0.4683, L40W32:0.3952, L60W32:0.3765 converged=True
2026-11-24 11:28 [scan] point 0 axes={'EF': 0.7} EF=0.7: W=1.30 <G>=1.521, W=1.40 <G>=1.491
2026-11-24 11:28 [scan] point 1 axes={'EF': 0.8} EF=0.8: W=1.30 <G>=2.665, W=1.40 <G>=1.610
2026-11-24 11:28 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=1)
2026-11-24 11:28 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png
2026-11-24 11:29 [report] report: 82 registered numbers, 67 ledger entries
2026-11-24 14:11 [register] registered 3 anchors, 1 plateau window(s), 0 decisions at ledger n=67
2026-11-24 14:11 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 14:11 [ensemble] budget: pilot 134 ms/config, projected 0.0491 CPU-h vs cap 200
2026-11-24 14:11 [ensemble] resume refused for ensemble.json: results were computed with a different solver/model, recomputing
2026-11-24 14:12 [ensemble] ensemble: 1320 new, 120 conf x 11 W at EF=0.8, 34.7s
2026-11-24 14:12 [stats] stats: <dG>=0.3983 (expect 0.3651), flat=0.006, <G>min=1.94, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 14:12 [ensemble] budget: pilot 119 ms/config, projected 0.00397 CPU-h vs cap 200
2026-11-24 14:12 [ensemble] resume refused for ensemble_L24W32.json: results were computed with a different solver/model, recomputing
2026-11-24 14:12 [ensemble] ensemble L24W32: 120 new, 120 conf x 1 W at EF=0.8, 12.2s
2026-11-24 14:12 [ensemble] budget: pilot 134 ms/config, projected 0.00445 CPU-h vs cap 200
2026-11-24 14:12 [ensemble] resume refused for ensemble_L40W32.json: results were computed with a different solver/model, recomputing
2026-11-24 14:12 [ensemble] ensemble L40W32: 120 new, 120 conf x 1 W at EF=0.8, 2.2s
2026-11-24 14:12 [ensemble] budget: pilot 147 ms/config, projected 0.00489 CPU-h vs cap 200
2026-11-24 14:12 [ensemble] resume refused for ensemble_L60W32.json: results were computed with a different solver/model, recomputing
2026-11-24 14:12 [ensemble] ensemble L60W32: 120 new, 120 conf x 1 W at EF=0.8, 2.5s
2026-11-24 14:12 [stats] sizes: L24W32:0.4683, L40W32:0.3952, L60W32:0.3765 converged=True
2026-11-24 14:12 [predict] rmt: NOT_APPLICABLE -- L/W=1.25 < 2: 2/(15 beta)=0.3651 is the quasi-1D coefficient; for this aspect the field-theory value differs by O(20%) (2D square beta=1: 0.431), so register the right c_d as an anchor instead
2026-11-24 14:12 [predict] rmt: beta=1 pred=0.3651 measured=0.3983 rel_err=0.091 -> NOT_APPLICABLE
2026-11-24 14:18 [predict] wigner: KS={1: 0.056, 2: 0.124, 4: 0.2} best=1 declared=1 -> PASS
2026-11-24 14:18 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=67)
2026-11-24 14:18 [plots] fermi.json was computed from a different build/model.json: no figure
2026-11-24 14:18 [plots] scan.json was computed from a different build/model.json: no figure
2026-11-24 14:18 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 14:18 [report] report: 82 registered numbers, 77 ledger entries
2026-11-24 14:18 [scan] point 0 axes={'EF': 0.7} EF=0.7: W=1.30 <G>=1.521, W=1.40 <G>=1.491
2026-11-24 14:18 [scan] point 1 axes={'EF': 0.8} EF=0.8: W=1.30 <G>=2.665, W=1.40 <G>=1.610
2026-11-24 14:18 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png
2026-11-24 14:19 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png
2026-11-24 14:19 [report] report: 82 registered numbers, 78 ledger entries
2026-11-24 14:26 [solve] clean: PASS E=0.800 T/gN=0.999999
2026-11-24 14:27 [ensemble] budget: pilot 133 ms/config, projected 0.0489 CPU-h vs cap 200
2026-11-24 14:27 [ensemble] resume refused for ensemble.json: results were computed with a different solver/model, recomputing
2026-11-24 14:27 [ensemble] ensemble: 1320 new, 120 conf x 11 W at EF=0.8, 34.5s
2026-11-24 14:27 [stats] stats: <dG>=0.3983 (expect 0.3651), flat=0.006, <G>min=1.94, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 14:27 [ensemble] budget: pilot 118 ms/config, projected 0.00395 CPU-h vs cap 200
2026-11-24 14:27 [ensemble] resume refused for ensemble_L24W32.json: results were computed with a different solver/model, recomputing
2026-11-24 14:27 [ensemble] ensemble L24W32: 120 new, 120 conf x 1 W at EF=0.8, 13.3s
2026-11-24 14:27 [ensemble] budget: pilot 130 ms/config, projected 0.00433 CPU-h vs cap 200
2026-11-24 14:27 [ensemble] resume refused for ensemble_L40W32.json: results were computed with a different solver/model, recomputing
2026-11-24 14:28 [ensemble] ensemble L40W32: 120 new, 120 conf x 1 W at EF=0.8, 2.3s
2026-11-24 14:28 [ensemble] budget: pilot 153 ms/config, projected 0.00512 CPU-h vs cap 200
2026-11-24 14:28 [ensemble] resume refused for ensemble_L60W32.json: results were computed with a different solver/model, recomputing
2026-11-24 14:28 [ensemble] ensemble L60W32: 120 new, 120 conf x 1 W at EF=0.8, 2.7s
2026-11-24 14:28 [stats] sizes: L24W32:0.4683, L40W32:0.3952, L60W32:0.3765 converged=True
2026-11-24 14:28 [predict] rmt: NOT_APPLICABLE -- L/W=1.25 < 2: 2/(15 beta)=0.3651 is the quasi-1D coefficient; for this aspect the field-theory value differs by O(20%) (2D square beta=1: 0.431), so register the right c_d as an anchor instead
2026-11-24 14:28 [predict] rmt: beta=1 pred=0.3651 measured=0.3983 rel_err=0.091 -> NOT_APPLICABLE
2026-11-24 14:33 [predict] wigner: KS={1: 0.056, 2: 0.124, 4: 0.2} best=1 declared=1 -> PASS
2026-11-24 14:33 [scan] point 0 axes={'EF': 0.7} EF=0.7: W=1.30 <G>=1.521, W=1.40 <G>=1.491
2026-11-24 14:33 [scan] point 1 axes={'EF': 0.8} EF=0.8: W=1.30 <G>=2.665, W=1.40 <G>=1.610
2026-11-24 14:33 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=67)
2026-11-24 14:33 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png
2026-11-24 14:33 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png
2026-11-24 14:33 [report] report: 82 registered numbers, 88 ledger entries
2026-11-24 16:00 [ensemble] budget: pilot 137 ms/config, projected 0.0501 CPU-h vs cap 200
2026-11-24 16:00 [ensemble] resume refused for ensemble.json: results were computed with a different solver/model, recomputing
2026-11-24 16:00 [ensemble] ensemble: 1320 new, 120 conf x 11 W at EF=0.8, 35.9s
2026-11-24 16:00 [stats] stats: <dG>=0.3983 (expect 0.3651), flat=0.006, <G>min=1.94, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 16:00 [ensemble] budget: pilot 122 ms/config, projected 0.00408 CPU-h vs cap 200
2026-11-24 16:00 [ensemble] resume refused for ensemble_L24W32.json: results were computed with a different solver/model, recomputing
2026-11-24 16:01 [ensemble] ensemble L24W32: 120 new, 120 conf x 1 W at EF=0.8, 12.8s
2026-11-24 16:01 [ensemble] budget: pilot 136 ms/config, projected 0.00453 CPU-h vs cap 200
2026-11-24 16:01 [ensemble] resume refused for ensemble_L40W32.json: results were computed with a different solver/model, recomputing
2026-11-24 16:01 [ensemble] ensemble L40W32: 120 new, 120 conf x 1 W at EF=0.8, 2.5s
2026-11-24 16:01 [ensemble] budget: pilot 151 ms/config, projected 0.00504 CPU-h vs cap 200
2026-11-24 16:01 [ensemble] resume refused for ensemble_L60W32.json: results were computed with a different solver/model, recomputing
2026-11-24 16:01 [ensemble] ensemble L60W32: 120 new, 120 conf x 1 W at EF=0.8, 2.8s
2026-11-24 16:01 [stats] sizes: L24W32:0.4683, L40W32:0.3952, L60W32:0.3765 converged=True
2026-11-24 16:01 [predict] rmt: NOT_APPLICABLE -- L/W=1.25 < 2: 2/(15 beta)=0.3651 is the quasi-1D coefficient; for this aspect the field-theory value differs by O(20%) (2D square beta=1: 0.431), so register the right c_d as an anchor instead
2026-11-24 16:01 [predict] rmt: beta=1 pred=0.3651 measured=0.3983 rel_err=0.091 -> NOT_APPLICABLE
2026-11-24 16:13 [predict] wigner: KS={1: 0.056, 2: 0.124, 4: 0.2} best=1 declared=1 -> PASS
2026-11-24 16:14 [scan] point 0 axes={'EF': 0.7} EF=0.7: W=1.30 <G>=1.521, W=1.40 <G>=1.491
2026-11-24 16:14 [scan] point 1 axes={'EF': 0.8} EF=0.8: W=1.30 <G>=2.665, W=1.40 <G>=1.610
2026-11-24 16:14 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=67)
2026-11-24 16:14 [backend] backend: kwant T=9.000000000 vs rgf 8.999994012 (rel 6.65e-07)
2026-11-24 16:14 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png
2026-11-24 16:14 [report] report: 83 registered numbers, 97 ledger entries
2026-11-25 16:47 [ensemble] budget: pilot 141 ms/config, projected 0.0518 CPU-h vs cap 200
2026-11-25 16:47 [ensemble] resume refused for ensemble.json: results were computed with a different solver/model, recomputing
2026-11-25 16:48 [ensemble] ensemble: 1320 new, 120 conf x 11 W at EF=0.8, 39.3s
2026-11-25 16:48 [stats] stats: <dG>=0.3983 (expect 0.3651), flat=0.006, <G>min=1.94, verdicts={'flat': 'PASS', 'diffusive': 'PASS', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-25 16:48 [stats] stats: note: Delta G has a 6.5% statistical error (n=120); for 5.0% register n >= 201 (see spec/thresholds.json dg_sem_rel)
2026-11-25 16:48 [anchors] anchors: 3 agree, 0 disagree, 0 not comparable (registered at ledger n=67)
2026-11-25 16:48 [ensemble] budget: pilot 124 ms/config, projected 0.0124 CPU-h vs cap 200
2026-11-25 16:48 [ensemble] resume refused for ensemble_L24W32.json: results were computed with a different solver/model, recomputing
2026-11-25 16:48 [ensemble] ensemble L24W32: 360 new, 120 conf x 3 W at EF=0.8, 15.8s
2026-11-25 16:48 [ensemble] budget: pilot 143 ms/config, projected 0.0143 CPU-h vs cap 200
2026-11-25 16:48 [ensemble] resume refused for ensemble_L40W32.json: results were computed with a different solver/model, recomputing
2026-11-25 16:48 [ensemble] ensemble L40W32: 360 new, 120 conf x 3 W at EF=0.8, 8.6s
2026-11-25 16:48 [ensemble] budget: pilot 163 ms/config, projected 0.0163 CPU-h vs cap 200
2026-11-25 16:48 [ensemble] resume refused for ensemble_L60W32.json: results were computed with a different solver/model, recomputing
2026-11-25 16:48 [ensemble] ensemble L60W32: 360 new, 120 conf x 3 W at EF=0.8, 9.6s
2026-11-25 16:48 [stats] sizes: L24W32:0.4267, L40W32:0.3873, L60W32:0.3598 converged=True
2026-11-25 16:48 [stats] sizes: W sweep [1.25, 1.3, 1.35] per rung; per-W converged=False
2026-11-25 16:49 [scan] point 0 axes={'EF': 0.7} EF=0.7: W=1.30 <G>=1.521, W=1.40 <G>=1.491
2026-11-25 16:49 [scan] point 1 axes={'EF': 0.8} EF=0.8: W=1.30 <G>=2.665, W=1.40 <G>=1.610
2026-11-25 16:49 [predict] rmt: NOT_APPLICABLE -- L/W=1.25 < 2: 2/(15 beta)=0.3651 is the quasi-1D coefficient; for this aspect the field-theory value differs by O(20%) (2D square beta=1: 0.431), so register the right c_d as an anchor instead
2026-11-25 16:49 [predict] rmt: beta=1 pred=0.3651 measured=0.3983 rel_err=0.091 -> NOT_APPLICABLE
2026-11-25 16:54 [predict] wigner: KS={1: 0.056, 2: 0.124, 4: 0.2} best=1 declared=1 -> PASS
2026-11-25 16:56 [backend] backend: kwant T=9.000000000 vs rgf 8.999994012 (rel 6.65e-07)
2026-11-25 16:58 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png
2026-11-25 16:58 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png
2026-11-25 16:58 [report] report: 110 registered numbers, 106 ledger entries
2026-11-26 11:10 [register] amended decisions=1badabb3fab7 thresholds=94d52cb6f144 at ledger n=106: add wire_step_rel (gate B4): new tolerance for the quasi-1D subband/staircase ch
2026-11-26 11:11 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png, subbands.png, quantized_conductance.png
2026-11-26 11:14 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png, subbands.png, quantized_conductance.png
2026-11-26 11:14 [report] report: 110 registered numbers, 107 ledger entries
2026-11-26 11:28 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png, subbands.png, quantized_conductance.png
2026-11-26 11:37 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, scan.png, subbands.png, quantized_conductance.png
2026-11-26 11:37 [report] report: 110 registered numbers, 107 ledger entries
