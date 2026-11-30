2026-11-24 16:22 [register] registered 4 anchors, 1 plateau window(s), 7 decisions at ledger n=0
2026-11-24 16:22 [solve] clean: PASS E=0.400 T/gN=0.999999
2026-11-24 16:22 [ensemble] budget: pilot 61 ms/config, projected 0.054 CPU-h vs cap 200
2026-11-24 16:23 [ensemble] ensemble: 3200 new, 200 conf x 16 W at EF=0.4, 38.4s
2026-11-24 16:23 [stats] stats: <dG>=0.3397 (expect 0.39), flat=0.145, <G>min=0.49, verdicts={'flat': 'PASS', 'diffusive': 'NOT_APPLICABLE', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 16:23 [ensemble] budget: pilot 62 ms/config, projected 0.00343 CPU-h vs cap 200
2026-11-24 16:23 [ensemble] ensemble L40W40: 200 new, 200 conf x 1 W at EF=0.4, 12.4s
2026-11-24 16:23 [ensemble] budget: pilot 348 ms/config, projected 0.0194 CPU-h vs cap 200
2026-11-24 16:24 [ensemble] ensemble L80W80: 200 new, 200 conf x 1 W at EF=0.4, 10.4s
2026-11-24 16:24 [ensemble] budget: pilot 1007 ms/config, projected 0.0559 CPU-h vs cap 200
2026-11-24 16:24 [ensemble] ensemble L120W120: 200 new, 200 conf x 1 W at EF=0.4, 31.1s
2026-11-24 16:24 [stats] sizes: L40W40:0.3487, L80W80:0.3559, L120W120:0.3694 converged=True
2026-11-24 16:24 [predict] rmt: NOT_APPLICABLE -- L/W=1.00 < 2: 2/(15 beta)=0.3651 is the quasi-1D coefficient; for this aspect the field-theory value differs by O(20%) (2D square beta=1: 0.431), so register the right c_d as an anchor instead
2026-11-24 16:24 [predict] rmt: beta=1 pred=0.3651 measured=0.3397 rel_err=0.070 -> NOT_APPLICABLE
2026-11-24 16:25 [predict] wigner: KS={1: 0.01, 2: 0.074, 4: 0.151} best=1 declared=1 -> PASS
2026-11-24 16:25 [anchors] anchors: 1 agree, 0 disagree, 0 not comparable (registered at ledger n=0)
2026-11-24 16:25 [backend] backend: kwant T=7.000000000 vs rgf 6.999990308 (rel 1.38e-06)
2026-11-24 16:25 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 16:26 [report] report: 95 registered numbers, 10 ledger entries
2026-11-24 16:26 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png
2026-11-24 16:26 [report] report: 100 registered numbers, 10 ledger entries
2026-11-24 16:26 [anchors] anchors: 1 agree, 0 disagree, 0 not comparable (registered at ledger n=0)
2026-11-25 12:08 [register] amended decisions=8ae94537b8a2 thresholds=daf2cfed81f6 at ledger n=10: D9: sizes 每档改为完整 W=平台扫描 [1.0..2.5]（原单点 W=1.75），与 prb111-separate-leads 同步；窗口/锚点/
2026-11-25 12:09 [solve] clean: PASS E=0.400 T/gN=0.999999
2026-11-25 12:09 [ensemble] budget: pilot 66 ms/config, projected 0.059 CPU-h vs cap 200
2026-11-25 12:09 [ensemble] resume refused for ensemble.json: results were computed with a different solver/model, recomputing
2026-11-25 12:10 [ensemble] ensemble: 3200 new, 200 conf x 16 W at EF=0.4, 37.0s
2026-11-25 12:10 [stats] stats: <dG>=0.3397 (expect 0.39), flat=0.145, <G>min=0.49, verdicts={'flat': 'PASS', 'diffusive': 'NOT_APPLICABLE', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-25 12:10 [stats] stats: note: Delta G has a 5.0% statistical error (n=200); for 5.0% register n >= 201 (see spec/thresholds.json dg_sem_rel)
2026-11-25 12:11 [ensemble] budget: pilot 63 ms/config, projected 0.0246 CPU-h vs cap 200
2026-11-25 12:11 [ensemble] resume refused for ensemble_L40W40.json: results were computed with a different solver/model, recomputing
2026-11-25 12:11 [ensemble] ensemble L40W40: 1400 new, 200 conf x 7 W at EF=0.4, 21.9s
2026-11-25 12:11 [ensemble] budget: pilot 342 ms/config, projected 0.133 CPU-h vs cap 200
2026-11-25 12:11 [ensemble] resume refused for ensemble_L80W80.json: results were computed with a different solver/model, recomputing
2026-11-25 12:12 [ensemble] ensemble L80W80: 1400 new, 200 conf x 7 W at EF=0.4, 65.3s
2026-11-25 12:12 [ensemble] budget: pilot 1012 ms/config, projected 0.394 CPU-h vs cap 200
2026-11-25 12:12 [ensemble] resume refused for ensemble_L120W120.json: results were computed with a different solver/model, recomputing
2026-11-25 12:16 [ensemble] ensemble L120W120: 1400 new, 200 conf x 7 W at EF=0.4, 194.0s
2026-11-25 12:16 [stats] sizes: L40W40:0.3517, L80W80:0.3462, L120W120:0.3370 converged=True
2026-11-25 12:16 [stats] sizes: W sweep [1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5] per rung; per-W converged=True
2026-11-25 12:16 [predict] rmt: NOT_APPLICABLE -- L/W=1.00 < 2: 2/(15 beta)=0.3651 is the quasi-1D coefficient; for this aspect the field-theory value differs by O(20%) (2D square beta=1: 0.431), so register the right c_d as an anchor instead
2026-11-25 12:16 [predict] rmt: beta=1 pred=0.3651 measured=0.3397 rel_err=0.070 -> NOT_APPLICABLE
2026-11-25 12:17 [predict] wigner: KS={1: 0.01, 2: 0.074, 4: 0.151} best=1 declared=1 -> PASS
2026-11-25 12:17 [anchors] anchors: 1 agree, 0 disagree, 0 not comparable (registered at ledger n=0)
2026-11-25 12:17 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png
2026-11-25 12:17 [report] report: 163 registered numbers, 20 ledger entries
2026-11-25 13:01 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png
2026-11-25 13:01 [report] report: 163 registered numbers, 20 ledger entries
2026-11-25 15:40 [register] amended decisions=9ba5b498f623 thresholds=daf2cfed81f6 at ledger n=20: D10: 无序构型数 200 -> 1200（论文同款统计量），主系综与 sizes 三档都重跑；窗口/锚点/阈值不动。
2026-11-25 15:42 [ensemble] budget: pilot 220 ms/config, projected 1.17 CPU-h vs cap 200
2026-11-25 15:42 [ensemble] resume refused for ensemble.json: results were computed with a different solver/model, recomputing
2026-11-25 15:47 [ensemble] ensemble: 19200 new, 1200 conf x 16 W at EF=0.4, 316.4s
2026-11-25 15:47 [stats] stats: <dG>=0.3571 (expect 0.39), flat=0.174, <G>min=0.46, verdicts={'flat': 'PASS', 'diffusive': 'NOT_APPLICABLE', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-25 15:47 [predict] rmt: NOT_APPLICABLE -- L/W=1.00 < 2: 2/(15 beta)=0.3651 is the quasi-1D coefficient; for this aspect the field-theory value differs by O(20%) (2D square beta=1: 0.431), so register the right c_d as an anchor instead
2026-11-25 15:47 [predict] rmt: beta=1 pred=0.3651 measured=0.3571 rel_err=0.022 -> NOT_APPLICABLE
2026-11-25 15:49 [predict] wigner: KS={1: 0.01, 2: 0.074, 4: 0.151} best=1 declared=1 -> PASS
2026-11-25 15:49 [anchors] anchors: 1 agree, 0 disagree, 0 not comparable (registered at ledger n=0)
2026-11-25 15:49 [ensemble] budget: pilot 74 ms/config, projected 0.173 CPU-h vs cap 200
2026-11-25 15:49 [ensemble] resume refused for ensemble_L40W40.json: results were computed with a different solver/model, recomputing
2026-11-25 15:51 [ensemble] ensemble L40W40: 8400 new, 1200 conf x 7 W at EF=0.4, 136.4s
2026-11-25 15:51 [ensemble] budget: pilot 477 ms/config, projected 1.11 CPU-h vs cap 200
2026-11-25 15:51 [ensemble] resume refused for ensemble_L80W80.json: results were computed with a different solver/model, recomputing
2026-11-25 16:03 [ensemble] ensemble L80W80: 8400 new, 1200 conf x 7 W at EF=0.4, 717.1s
2026-11-25 16:03 [ensemble] budget: pilot 1738 ms/config, projected 4.06 CPU-h vs cap 200
2026-11-25 16:03 [ensemble] resume refused for ensemble_L120W120.json: results were computed with a different solver/model, recomputing
2026-11-25 16:39 [ensemble] ensemble L120W120: 8400 new, 1200 conf x 7 W at EF=0.4, 2147.5s
2026-11-25 16:39 [stats] sizes: L40W40:0.3571, L80W80:0.3496, L120W120:0.3494 converged=True
2026-11-25 16:39 [stats] sizes: W sweep [1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5] per rung; per-W converged=True
2026-11-25 16:39 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png
2026-11-25 16:39 [report] report: 163 registered numbers, 29 ledger entries
2026-11-26 11:15 [register] amended decisions=9ba5b498f623 thresholds=70a944e7ffa8 at ledger n=29: add wire_step_rel (gate B4): new tolerance for the quasi-1D subband/staircase ch
2026-11-26 11:16 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, subbands.png, quantized_conductance.png
2026-11-26 11:16 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, subbands.png, quantized_conductance.png
2026-11-26 11:16 [report] report: 163 registered numbers, 30 ledger entries
2026-11-26 11:38 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, subbands.png, quantized_conductance.png
2026-11-26 11:38 [report] report: 163 registered numbers, 30 ledger entries
