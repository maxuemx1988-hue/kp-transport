# Derive g from the paper's absolute conductance, not from the spinor alone

- id: MEM-20261130-degeneracy-calibration
- status: active
- topics: degeneracy, g, units, calibration, paper-reproduction
- applies_when: A paper states a conductance unit or a staircase/plateau that fixes the channel quantum, and the model spinor may or may not carry every physical degeneracy.
- last_reviewed: 2026-11-30

## Experience

`g` is the only parameter that multiplies every absolute conductance and no internal consistency gate can catch. Do not infer it from the spinor alone ("both sublattices are explicit, so only spin is left"). Infer it from the paper's own absolute scale: its stated conductance unit, or the height of one step in its conductance staircase. Then verify that the model's raw mode count times `g` reproduces a printed value.

For Liu2014: the paper states the unit is `4e2/h` with "the factor of 4 comes from the spin degeneracy ... and sub-lattice degeneracy"; its Fig. 6(b) shows 6 units of `4e2/h` at `EF=250 meV`, and this model's clean mode count there is 6. So each propagating mode carries `g=4 e2/h` -> `g=4`. The earlier choice `g=2` halved every absolute conductance.

## How to use

1. Locate the paper's absolute anchor: a stated unit, a plateau value, or a staircase step height.
2. Compute the model's raw mode count at that condition (here `solve.py clean` / `wire.py`).
3. Set `g` so `g x N_modes` equals the paper's value; cross-check on a second printed quantity if available.
4. Record `kind: paper` with the verbatim unit statement, and prefer an anchor on an absolute quantity over a ratio (`T_over_gN` cancels `g`).

## Evidence

- Paper p.955 (Sect. 3.1), verbatim: "The unit of conductance is 4e2/h and the factor of 4 comes from the spin degeneracy of electrons and sub-lattice degeneracy of graphene" (`Liu2014_..._JCEL13_950.pdf`; also `spec/extracted.json` claim `unit`).
- Paper Fig. 6(b) (p.955): 199-atom (3p+1) ribbon, staircase steps at integer units, 6 units of `4e2/h` at `EF=250 meV`.
- Corrected CASE `/public/home/maxue/RSI/cases/liu2014-agNR-g4`:
  - `results/clean.json`: `g=4`, `n_modes=6`, `T=g*N=24.0 e2/h` (matches Fig. 6(b)).
  - `results/wire.json` + gate K3 (PASS): staircase quantum `= g = 4 e2/h`, `E_F` opens 24 channels.
  - `reports/REPORT.md`: `paper_plateau_single_mode` PASS 1.3686 <= 2.0.
- Previous CASE `/public/home/maxue/ucf/liu2014-agNR-v5`: `g=2`, same `N_modes=6`, `T=12 e2/h` -- half the paper's 6 units.

## Limits and counterexamples

- The paper's own Eq. (1) prints `2e2/h`; the "4" is the stated unit. The printed figure and the unit statement, not Eq. (1) alone, decide the reproduction target.
- The corrected `g=4` doubles the fixed-`EF` disorder-ensemble `delta_G` to `1.4294 e2/h`, so the metal GOE theory control (`0.3651`) now fails; the relation to the paper's "variance four times larger than metals" needs its own treatment and is not settled by this entry.
- The skill's `degeneracy.meaning` has no combined spin+valley label; the corrected CASE used `meaning: valley` (which permits `g>=2`) with the full reasoning in `basis`. This is a labeling limitation, not physics.

## Revision history

- 2026-11-30: created from the corrected `g=4` run; supersedes the earlier assumption that `g` can be read off the spinor contents alone.
