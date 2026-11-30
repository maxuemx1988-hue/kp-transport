2026-11-24 15:51 [register] registered 4 anchors, 1 plateau window(s), 8 decisions at ledger n=0
2026-11-24 15:52 [solve] clean: PASS E=0.400 T/gN=0.426349
2026-11-24 15:52 [ensemble] budget: pilot 71 ms/config, projected 0.0631 CPU-h vs cap 200
2026-11-24 15:52 [ensemble] ensemble: 3200 new, 200 conf x 16 W at EF=0.4, 42.2s
2026-11-24 15:52 [stats] stats: <dG>=0.3518 (expect 0.39), flat=0.184, <G>min=0.51, verdicts={'flat': 'PASS', 'diffusive': 'NOT_APPLICABLE', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-24 15:52 [ensemble] budget: pilot 63 ms/config, projected 0.00353 CPU-h vs cap 200
2026-11-24 15:53 [ensemble] ensemble L40W40: 200 new, 200 conf x 1 W at EF=0.4, 13.5s
2026-11-24 15:53 [ensemble] budget: pilot 346 ms/config, projected 0.0192 CPU-h vs cap 200
2026-11-24 15:53 [ensemble] ensemble L80W80: 200 new, 200 conf x 1 W at EF=0.4, 10.6s
2026-11-24 15:53 [ensemble] budget: pilot 1057 ms/config, projected 0.0587 CPU-h vs cap 200
2026-11-24 15:53 [ensemble] ensemble L120W120: 200 new, 200 conf x 1 W at EF=0.4, 31.7s
2026-11-24 15:53 [stats] sizes: L40W40:0.3495, L80W80:0.3486, L120W120:0.3627 converged=True
2026-11-24 15:53 [predict] rmt: NOT_APPLICABLE -- L/W=1.00 < 2: 2/(15 beta)=0.3651 is the quasi-1D coefficient; for this aspect the field-theory value differs by O(20%) (2D square beta=1: 0.431), so register the right c_d as an anchor instead
2026-11-24 15:53 [predict] rmt: beta=1 pred=0.3651 measured=0.3518 rel_err=0.037 -> NOT_APPLICABLE
2026-11-24 15:55 [predict] wigner: KS={1: 0.01, 2: 0.074, 4: 0.151} best=1 declared=1 -> PASS
2026-11-24 15:55 [anchors] anchors: 1 agree, 0 disagree, 0 not comparable (registered at ledger n=0)
2026-11-24 15:55 [backend] backend: kwant T=6.395246468 vs rgf 6.395235240 (rel 1.76e-06)
2026-11-24 15:55 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png
2026-11-24 15:55 [report] report: 104 registered numbers, 10 ledger entries
2026-11-24 15:55 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png
2026-11-24 15:55 [report] report: 109 registered numbers, 10 ledger entries
2026-11-24 15:56 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png
2026-11-24 15:56 [report] report: 109 registered numbers, 10 ledger entries
2026-11-24 16:19 [anchors] anchors: 1 agree, 0 disagree, 0 not comparable (registered at ledger n=0)
2026-11-24 16:19 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png
2026-11-24 16:19 [report] report: 109 registered numbers, 10 ledger entries
2026-11-25 11:57 [register] amended decisions=1d7fc18e5867 thresholds=daf2cfed81f6 at ledger n=10: D9: sizes 每档改为完整 W=平台扫描 [1.0..2.5]（原单点 W=1.75），与 prb111-separate-leads 同步；窗口/锚点/
2026-11-25 11:58 [solve] clean: PASS E=0.400 T/gN=0.426349
2026-11-25 11:58 [ensemble] budget: pilot 73 ms/config, projected 0.0653 CPU-h vs cap 200
2026-11-25 11:58 [ensemble] resume refused for ensemble.json: results were computed with a different solver/model, recomputing
2026-11-25 11:59 [ensemble] ensemble: 3200 new, 200 conf x 16 W at EF=0.4, 37.9s
2026-11-25 11:59 [stats] stats: <dG>=0.3518 (expect 0.39), flat=0.184, <G>min=0.51, verdicts={'flat': 'PASS', 'diffusive': 'NOT_APPLICABLE', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-25 11:59 [stats] stats: note: Delta G has a 5.0% statistical error (n=200); for 5.0% register n >= 201 (see spec/thresholds.json dg_sem_rel)
2026-11-25 11:59 [ensemble] budget: pilot 68 ms/config, projected 0.0265 CPU-h vs cap 200
2026-11-25 11:59 [ensemble] resume refused for ensemble_L40W40.json: results were computed with a different solver/model, recomputing
2026-11-25 12:00 [ensemble] ensemble L40W40: 1400 new, 200 conf x 7 W at EF=0.4, 22.6s
2026-11-25 12:00 [ensemble] budget: pilot 356 ms/config, projected 0.139 CPU-h vs cap 200
2026-11-25 12:00 [ensemble] resume refused for ensemble_L80W80.json: results were computed with a different solver/model, recomputing
2026-11-25 12:01 [ensemble] ensemble L80W80: 1400 new, 200 conf x 7 W at EF=0.4, 69.5s
2026-11-25 12:01 [ensemble] budget: pilot 1058 ms/config, projected 0.411 CPU-h vs cap 200
2026-11-25 12:01 [ensemble] resume refused for ensemble_L120W120.json: results were computed with a different solver/model, recomputing
2026-11-25 12:04 [ensemble] ensemble L120W120: 1400 new, 200 conf x 7 W at EF=0.4, 205.5s
2026-11-25 12:04 [stats] sizes: L40W40:0.3589, L80W80:0.3516, L120W120:0.3367 converged=True
2026-11-25 12:04 [stats] sizes: W sweep [1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5] per rung; per-W converged=False
2026-11-25 12:06 [predict] rmt: NOT_APPLICABLE -- L/W=1.00 < 2: 2/(15 beta)=0.3651 is the quasi-1D coefficient; for this aspect the field-theory value differs by O(20%) (2D square beta=1: 0.431), so register the right c_d as an anchor instead
2026-11-25 12:06 [predict] rmt: beta=1 pred=0.3651 measured=0.3518 rel_err=0.037 -> NOT_APPLICABLE
2026-11-25 12:07 [predict] wigner: KS={1: 0.01, 2: 0.074, 4: 0.151} best=1 declared=1 -> PASS
2026-11-25 12:07 [anchors] anchors: 1 agree, 0 disagree, 0 not comparable (registered at ledger n=0)
2026-11-25 12:07 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png
2026-11-25 12:07 [report] report: 172 registered numbers, 20 ledger entries
2026-11-25 13:01 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png
2026-11-25 13:01 [report] report: 172 registered numbers, 20 ledger entries
2026-11-25 15:40 [register] amended decisions=c75482a77965 thresholds=daf2cfed81f6 at ledger n=20: D10: 无序构型数 200 -> 1200（论文同款统计量），主系综与 sizes 三档都重跑；窗口/锚点/阈值不动。
2026-11-25 15:42 [ensemble] budget: pilot 227 ms/config, projected 1.21 CPU-h vs cap 200
2026-11-25 15:42 [ensemble] resume refused for ensemble.json: results were computed with a different solver/model, recomputing
2026-11-25 15:47 [ensemble] ensemble: 19200 new, 1200 conf x 16 W at EF=0.4, 335.8s
2026-11-25 15:47 [stats] stats: <dG>=0.3607 (expect 0.39), flat=0.147, <G>min=0.49, verdicts={'flat': 'PASS', 'diffusive': 'NOT_APPLICABLE', 'rmt': 'PASS', 'nconf': 'PASS'}
2026-11-25 15:47 [predict] rmt: NOT_APPLICABLE -- L/W=1.00 < 2: 2/(15 beta)=0.3651 is the quasi-1D coefficient; for this aspect the field-theory value differs by O(20%) (2D square beta=1: 0.431), so register the right c_d as an anchor instead
2026-11-25 15:47 [predict] rmt: beta=1 pred=0.3651 measured=0.3607 rel_err=0.012 -> NOT_APPLICABLE
2026-11-25 15:49 [predict] wigner: KS={1: 0.01, 2: 0.074, 4: 0.151} best=1 declared=1 -> PASS
2026-11-25 15:49 [anchors] anchors: 1 agree, 0 disagree, 0 not comparable (registered at ledger n=0)
2026-11-25 15:49 [ensemble] budget: pilot 123 ms/config, projected 0.287 CPU-h vs cap 200
2026-11-25 15:49 [ensemble] resume refused for ensemble_L40W40.json: results were computed with a different solver/model, recomputing
2026-11-25 15:52 [ensemble] ensemble L40W40: 8400 new, 1200 conf x 7 W at EF=0.4, 156.3s
2026-11-25 15:52 [ensemble] budget: pilot 493 ms/config, projected 1.15 CPU-h vs cap 200
2026-11-25 15:52 [ensemble] resume refused for ensemble_L80W80.json: results were computed with a different solver/model, recomputing
2026-11-25 16:04 [ensemble] ensemble L80W80: 8400 new, 1200 conf x 7 W at EF=0.4, 745.8s
2026-11-25 16:04 [ensemble] budget: pilot 1386 ms/config, projected 3.23 CPU-h vs cap 200
2026-11-25 16:04 [ensemble] resume refused for ensemble_L120W120.json: results were computed with a different solver/model, recomputing
2026-11-25 16:41 [ensemble] ensemble L120W120: 8400 new, 1200 conf x 7 W at EF=0.4, 2184.3s
2026-11-25 16:41 [stats] sizes: L40W40:0.3619, L80W80:0.3533, L120W120:0.3533 converged=True
2026-11-25 16:41 [stats] sizes: W sweep [1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5] per rung; per-W converged=True
2026-11-25 16:41 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png
2026-11-25 16:41 [report] report: 172 registered numbers, 29 ledger entries
2026-11-26 11:15 [register] amended decisions=c75482a77965 thresholds=70a944e7ffa8 at ledger n=29: add wire_step_rel (gate B4): new tolerance for the quasi-1D subband/staircase ch
2026-11-26 11:16 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, subbands.png
2026-11-26 11:16 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, subbands.png
2026-11-26 11:16 [report] report: 172 registered numbers, 30 ledger entries
2026-11-26 11:37 [plots] figures: G_vs_W.png, dG_vs_W.png, dG_vs_G.png, wigner_ps.png, scaling.png, dos.png, subbands.png
2026-11-26 11:37 [report] report: 172 registered numbers, 30 ledger entries
