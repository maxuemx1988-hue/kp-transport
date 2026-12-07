# Paper-derived fixed-aspect finite-size convergence and numerical curve validation

- id: CHG-20261203-paper-size-convergence
- status: accepted (software/protocol implementation); demonstration remains INCOMPLETE (T5 FAIL)
- version: kp-transport 2.1.0
- target: scripts/size_protocol.py, stats.py, checks.py G3/T4/T5, register.py sizes freeze, rgf.py sparse backend, ensemble.py explicit solver config; templates, references/06 and tests
- CASE: /public/home/maxue/ucf/10.1103_PhysRevB.111.214203-size-validation/cases/fig3a-paper-sizes
- evidence: CASE reports/SIZE_VALIDATION.md, results/scaling.json, reports/iterations and ledger; work/paper-size-convergence/

## User correction and old error

The prior protocol let agents prefill arbitrary L sequences and G3 required fixed transverse W. Changing L alone changes L/W and confounds geometry with finite-size effects. A dimensionally consistent finite-size convergence experiment must preserve all physical aspect ratios and, for paper reproduction, use the actual paper sizes rather than agent-invented ladders. Agreement with an analytic theoretical line cannot replace the paper's numerical delta_G(W) curves.

## Implementation

- No default size ladder: templates/spec/sizes.json is empty until paper extraction.
- size_protocol.py recognizes literal equal-axis size series in PDF text layers; figure-only or other notation requires verified OCR/structured transcription. extracted.json stores quote, page/figure locator, unit cells and named x/y/z size_series. Generation refuses frozen CASEs.
- Conversion uses transport_axis/transverse_axes. Full paper series is required, sorted by size, at fixed all L/W_i. Fixed lattice constants preserve physical aspect ratios even when a_x/a_y/a_z differ. Supports vector transverse sizes in stats.py without flattening 3D geometry.
- G3 validates this protocol; register freezes sizes.json, and P3 checks sizes and extracted evidence against their frozen hashes.
- T4 independently rereads every ensemble: source hash, paper geometry, EF, full grid/sample count and mean/per-W convergence. Zero values are not missing. T5 independently recomputes same-size paper numerical residuals from raw ensembles. Missing points/sizes never PASS.
- Every registered size has paper numerical curves with locator, source-artifact hashes, definition/unit and preregistered uncertainty rationale. Analytic/theory reference lines are rejected.
- stats keeps full curve sweep separate from registered plateau window. Reports show both T4 and T5. scaling.png is one standalone plot comparing all computed/paper curves, not a two-panel montage.
- Explicit solver backend/eta in spec; sparse full-Hamiltonian LU matches dense inverse/RGF and independent Kwant/MUMPS. Diagonal-V RGF optimization is algebraically exact. No reference curve is embedded in the transport code.
- RSI prompts now include size/scaling diagnostics; failure requires bounded hypothesis/discriminator/verification/stop evidence, not blind retuning.

## Paper extraction and numerical demonstration

PRB111.214203 PDF page 5 Sec.III B explicitly lists square Ly=Lz=40,80,120,300 and rectangle 40x20,80x40,120x60,300x150. Demonstration uses all four square sizes, z transport, Ly/Lz=1, EF=.4, isotropic leads at .6, 8 disorder points, 256 configurations each. Paper used 1200; reduced precision is disclosed rather than equated with paper precision.

The theoretical 0.390 dashed line is not the registered numerical reference. Actual PDF Fig.3(a) vector marker coordinates were extracted with source hashes and calibrated to actual axis ticks. Existing raster CSV calibration used crop bounds rather than the true tick spacing; corrected evidence is in the new CASE. Kimi page OCR first returned an invalid empty response; crop OCR succeeded and confirmed tick labels. Both records retained. Author Figshare data download returned HTTP403.

Window W=[.6,1,1.5]: mean delta_G values .350179 (40), .384997 (80), .370453 (120), .378582 (300). Largest pair mean difference 2.1474%, per-W differences .2760%, 6.1457%, .3813%, all below registered 10%: T4 PASS.

Same-size numerical curve points: 30/32 within preregistered abs=.005 + rel=.15 tolerance; W=4 localized-tail points for size80 and size300 fail: T5 FAIL. These originals remain unchanged. Production is not signed off.

## Bounded diagnosis and actual fixes

- Default eta=1e-8 produced a large-size same-configuration absorption bias. eta=0 RGF agreed with MUMPS (~9e-12 relative); new CASE explicitly freezes zero eta.
- Same-config tail checks among RGF/sparse/MUMPS agree with maximum absolute transmission difference ~1.55e-11, including size300's near-unit rare transmission.
- Tail bootstrap and independent 1200-sample diagnostics show heavy-tail uncertainty. Size80 W=4 delta_G=.104927 with bootstrap95 [.086908,.122127]; size300 .010142 with [.002315,.016323]. Original 256-sample points .149241/.060808 remain FAIL. Bootstrap can miss unseen rare resonances; unique attribution is not established.
- Auto reasoning request hit output token cap and was rejected; no failover or truncated proposal execution. Agent archived one diagnosis-only round, captured backend, independent size300 diagnostic and final full regression. Stopped cannot_attribute, T5 retained.
- During preparation the prior frozen fig3-feg-ucf sizes.json was mistakenly changed. Rejected draft archived in work/paper-size-convergence/rejected-mutated-sizes.json; exact registered bytes restored and verified against original input_artifacts hash before new production. No old ledger/result was rewritten.

## Verification and delivery

- Final captured full suite: 254 passed in 304.98 s, exit0 (CASE iteration_command n=18). Earlier full suite 254 passed in 384.53 s.
- New CASE final report F1-F5 PASS; P6 PASS, G3 PASS, T4 PASS, T5 FAIL. 36 PASS / 11 NA / 1 FAIL / 2 INCOMPLETE (unrequested R2/R3 remain incomplete). --complete-task refuses specifically T5 FAIL. Ledger verifies and all inputs frozen.
- Reports: project REPORT.md, CASE reports/REPORT.md, reports/SIZE_VALIDATION.md; exact supplement field provenance size_validation_numbers.json (76 sealed fields verified), standard reports/numbers.json and images registry.
- Independent standard PNGs: subbands.png, G_vs_W.png, dG_vs_W.png, dG_vs_G.png, scaling.png. quantized conductance NA (separate contacts), optional spectral/DOS/localization scans not requested.

## Follow-up after recharge

A read-only review using the configured primary deepseek-v4.1-flash was retried with bounded context. The long review again exhausted the output token limit (not a balance failure); a shorter scientific-evidence review succeeded with no GPT failover. It recommended disjoint-batch checks but incorrectly assigned the 6.15% convergence-window difference to W=4; the actual coordinate is W=1. The error was explicitly corrected instead of adopted.

Existing independently seeded 1200-sample diagnostics were split into four disjoint batches and cumulative prefixes, with no new physical configurations or altered acceptance criteria. Source-sealed results and model review artifacts are in results/size_review_followup.json and reports/SIZE_REVIEW_FOLLOWUP.md. Original T4-window PASS and T5 FAIL are preserved. Change/memory indexes updated; the old fixed-width memory is marked superseded. Site metadata now groups the new numerical-validation CASE as the current PRB111 branch; site S1-S4 checks pass and disclose incomplete status. Frozen CASE input hashes remain unchanged.

## Limits

Only Fig.3(a) is an end-to-end numerical example; 3D axis/geometry mapping is tested but no full 3D production is claimed. Text extraction recognizes explicit equal-axis sequences, not arbitrary notation; verified OCR/transcription is required otherwise. Paper curve coverage is the registered sampled grid, not every pixel of a continuous figure. Sparse projection discards negligible lead broadening modes at a numerical threshold; independent tests constrain accuracy for tested configurations. Further tail precision needs a fresh preregistered larger-sample study, not rewriting the failed CASE.
