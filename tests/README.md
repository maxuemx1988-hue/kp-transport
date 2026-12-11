# tests/ — the skill's own guarantees

The authoritative test count comes from pytest (the per-file table below is historical). Tests check mechanisms and identities, not paper-specific physics numbers:

```bash
cd ~/.pi/agent/skills/kp-transport && python3 -m pytest tests -q     # ~3 min
```

| file | tests | guarantees |
|---|---|---|
| `test_core.py` | 19 | sha/atomic-json/find_root; k^1..k^4 mapping is Hermitian and converges to the continuum; losing a conjugation is caught; 1-band lead self-energy is analytic (Im Σ < 0); T=1 inside the band, T=0 outside, T=2 through two channels (K1's mechanism); ledger chain verifies, tampering is detected and order is respected; Wigner surmises normalise; UCF constant; KS separates GOE from GUE |
| `test_flows.py` | 27 | the shipped template validates; S1/S2/S3/S5/S6/S7/S9 each fire on purpose; Nambu forces g=1; double-counted spin is refused; `spec_sha` survives moving the CASE; **every gate returns a legal state and a crashing gate is FAIL, not PASS**; an empty workspace is never admitted; `INCOMPLETE` != `PASS`; the four plateau verdicts each flip; a field that cannot reach H(k) is refused (no silent no-op); resume refuses cached G from another solver; REPORT.md's number regex and gate-table stripping; SKILL.md version == VERSION; loosening a tolerance after the numbers needs a recorded amendment (P7); an anchor registered for another configuration is NA, not PASS; the expert-review HTML is built from files only -- it survives an empty CASE and never prints None/nan |
| `test_generality.py` | 9 | the "any dimension, any order" promise: 1×1 (g=2), 2×2, 4×4, 6×6 (explicit operator basis), 8×8 (spin×orbital×valley), BdG 4×4 (Nambu), k³/k⁴ warping — each through the real `model.py → symmetry_check.py → solve.py clean` and each requiring `T = g·N` plus the declared symmetry class; **plus the device-axis promise**: transport along `z` (the paper case) really hops along `z`, a hopping on a dropped axis is REFUSED, and `transverse_axes` must be declared |

| `test_leads.py` | 8 | separate leads: a potential step across the interface matches a transfer-matrix oracle (`|t|²+|r|²=1` checked first) at L=4 and L=8; `mode: same` is still exactly `T = N_modes`; the lead's own `H0`/`V`/`EF` reach the self-energy (a higher `EF_lead` really transmits more); `T > min(N_lead,N_device)` is refused by **K1b** (missing `backend.json` is FAIL, not NA); K1 reports NA for `separate` and says why; a lead in another Hilbert space (`basis.dim`) or hopping along a dropped axis is refused by S11; `coupling: mean` and an explicit `EF_lead` are recorded as a contact step |

| `test_previews.py` | 5 | the four optional analyses: M1 passes inside a band and FAILs in the gap; L1's transfer-matrix `xi` equals the independent `-2/slope(lnT)` estimate and falls like `W^-2` (1D Anderson); X1 refuses a scan point with `nconf < nconf_min`; V1's Andreev conductance is `2 N_particle` with `R + T = N_modes` |
| `test_wire.py` | 7 | gate B4 (stage `wire`): a tiny clean strip PASSes and the identity `count_modes == measured T` holds at E_F; every step sits on a subband bottom; a step moved off its bottom, a non-integer plateau, a stale `model_sha`, a defaulted `wire_step_rel` and an opted-out CASE each make B4 FAIL or NA on purpose |

`test_generality.py` and `test_previews.py` are the slow ones (~60 s each); they build
L=8..200 devices in `tmp_path` and run the scripts as subprocesses, exactly as a user would.

`test_assurance.py` covers versioned assurance policy, falsifiable diagnostics in isolated clones, rejection of production mutations and failed evidence promotion, plus independent-reference identity/hash/self-validation. These records remain process/reference evidence, never standalone physics admission.

`test_iteration.py` covers the agent-driven correction archive: proposal-before-outcome pairing, round/no-progress limits, immutable evidence hashes, final-stop checks including report gates, paper comparison required for a tolerance stop, unfinished-session rendering, changed-file fingerprints, next-action routing, and report F1/F2 compatibility. The current authoritative suite count is the pytest result, not the historical per-file counts above.

`test_run_control.py` verifies process-group timeout/worker cleanup, leases and crashed supervisors, failed-stage isolation, publication replay, immutable samples and real-ensemble restart. `test_uncertainty.py` verifies reproducible bootstrap intervals, heavy-tail diagnostics, repeated-sample Gaussian variance coverage, tied/boundary/grid peaks, and independent source recomputation.

The rule they encode: a gate that cannot check something must say `INCOMPLETE`,
never `PASS`. A helper that raises is a bug; a helper that silently returns True is worse.
