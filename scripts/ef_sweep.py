"""EF-sweep conductance fluctuations: the operation a paper like Liu2014 Sect. 4 plots.

The tool's canonical ``delta_G`` (scripts/stats.py) is the rms over *disorder
realizations* at a fixed Fermi energy (UCF).  A different, equally common
operation fixes the disorder and sweeps the Fermi energy, then takes the rms of
G(E) about a smooth reference.  These are not the same number, and a paper that
plots one must not be compared against the other (R10).

This script measures the EF-sweep operation *inside the gated pipeline* and
writes results/ef_sweep.json, so the number a paper anchor is compared with is
produced by a registered, hashed script rather than a CASE-local helper.  Four
operational definitions are reported from the same G(c,E) table, because the
paper says the clean limit has no fluctuations and so a definition has to say
what it subtracts:

  A  mean_c rms_E G(c,E)                     (raw staircase; NOT zero at V=0)
  B  mean_c rms_E [G(c,E) - mean_c G(c,E)]   (ensemble-mean reference)
  C  mean_c ptp_E G(c,E)                     (peak-to-peak)
  D  mean_c rms_E [G(c,E) - G_clean(E)]      (clean reference; zero at V=0)

Configuration (spec/targets.ef_sweep; disabled or absent -> gate S1 is NA):

    targets:
      ef_sweep: {enabled: true, w: [0.0, 1.4, 2.8, 4.2, 5.6],
                 EF: [0.05, 0.25], nE: 41, nconf: 16, n_jobs: 4}

    python3 scripts/ef_sweep.py --root .
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import time

import numpy as np

import device as D
import ensemble as E
import ledger
import model as M
import rgf
import spec as S
from common import Ctx, PASS, FAIL, INCOMPLETE, NA, jdump, jload, sha_file

UNIT_NOTE = "G in units of e^2/h; a paper whose unit is 4e^2/h reports G/(4e^2/h)"


def cfg_of(sp: dict) -> dict:
    c = ((sp.get("targets") or {}).get("ef_sweep") or {})
    w = c.get("w") or (sp.get("targets") or {}).get("w_grid") or []
    ef = c.get("EF") or [0.05, 0.25]
    return {"enabled": bool(c.get("enabled", False)),
            "w": [float(x) for x in w],
            "EF": [float(ef[0]), float(ef[1])],
            "nE": int(c.get("nE", 41)),
            "nconf": int(c.get("nconf", 8)),
            "n_jobs": int(c.get("n_jobs", 0)) or None}


def run(ctx: Ctx):
    sp = S.load(ctx.root)
    cfg = cfg_of(sp)
    if not cfg["enabled"]:
        raise SystemExit("targets.ef_sweep.enabled is false: nothing to do")
    if not cfg["w"]:
        raise SystemExit("targets.ef_sweep.w is empty")
    model = M.Model.load(ctx.root)
    geo = D.geometry_from_spec(sp)
    blocks = D.build_blocks(model, geo)
    g = int(sp["basis"]["degeneracy"]["g"])
    ops = S.operators(sp)
    kind = (sp["targets"].get("disorder") or {}).get("kind", "scalar")
    seed_base = int(sp["targets"]["ensemble"]["seed"])
    nconf, nE = cfg["nconf"], cfg["nE"]
    lo, hi = cfg["EF"]
    Egrid = np.round(np.linspace(lo, hi, nE), 6)
    w_grid = cfg["w"]

    def one(wi, W, ci, seed):
        rng = np.random.default_rng(seed)
        fn = D.make_disorder(kind, float(W), rng, ops)
        gs = np.array([g * float(rgf.transmission(blocks, float(E), disorder=fn))
                       for E in Egrid])
        return [round(float(x), 6) for x in gs]

    from joblib import Parallel, delayed
    tasks = []
    for wi, W in enumerate(w_grid):
        sd = E.seeds_for(seed_base, wi, nconf)
        for ci in range(nconf):
            tasks.append((wi, W, ci, sd[ci]))
    t0 = time.time()
    res = Parallel(n_jobs=E.bounded_jobs(cfg['n_jobs'], len(tasks)), verbose=0)(delayed(one)(*t) for t in tasks)

    per_w: dict = {}
    for (wi, W, ci, _), gs in zip(tasks, res):
        per_w.setdefault(f"{W:.6f}", []).append({"config": ci, "G": gs})
    Gclean = np.mean([r["G"] for r in per_w[f"{w_grid[0]:.6f}"]], axis=0)

    rows = []
    for W in w_grid:
        Gall = np.array([r["G"] for r in per_w[f"{W:.6f}"]], dtype=float)
        Gbar = Gall.mean(axis=0)

        def _sem(x):
            x = np.asarray(x, dtype=float)
            return float(x.std(ddof=1) / np.sqrt(x.size)) if x.size > 1 else None
        defA = Gall.std(axis=1, ddof=1)
        defB = np.sqrt(((Gall - Gbar) ** 2).mean(axis=1))
        defC = Gall.max(axis=1) - Gall.min(axis=1)
        defD = np.sqrt(((Gall - Gclean) ** 2).mean(axis=1))
        # E: the disorder-ensemble fluctuation AVERAGED OVER THE SWEEP.  This is the
        # only operation that is 0 at V=0 with no reference subtracted AND
        # width-independent at the plateau (the paper's "a single mode"): D is 0 at
        # V=0 but its large-V asymptote is rms(G_clean) ~ N_modes, a mode-count meter.
        perE = Gall.std(axis=0, ddof=1)
        rows.append({
            "W": float(W), "nconf": nconf,
            "delta_mean": float(defA.mean()), "delta_sem": _sem(defA),
            "delta_ens": float(perE.mean()), "delta_ens_sem": _sem(perE),
            "delta_ens_rms": float(np.sqrt((perE ** 2).mean())),
            "delta_fluct": float(defB.mean()), "delta_fluct_sem": _sem(defB),
            "delta_ptp": float(defC.mean()),
            "delta_clean": float(defD.mean()), "delta_clean_sem": _sem(defD),
            "mean_G": float(Gall.mean())})
    out = {"kind": "ef_sweep",
           "definitions": {
               "A": "mean_c rms_E G(c,E)  (raw staircase)",
               "B": "mean_c rms_E [G(c,E)-mean_c G]  (ensemble-mean reference)",
               "C": "mean_c ptp_E G(c,E)  (peak-to-peak)",
               "E": "mean_E std_c G(c,E)  (disorder ensemble across the sweep; zero at V=0, no reference)",
               "D": "mean_c rms_E [G(c,E)-G_clean(E)]  (clean reference, V=0)"},
           "clean_G": [round(float(x), 6) for x in Gclean],
           "geometry": geo.to_json(), "EF_grid": list(Egrid), "nE": nE,
           "nconf": nconf, "g": g, "unit_note": UNIT_NOTE, "rows": rows,
           "wall_s": round(time.time() - t0, 1),
           "ef_sweep_code_sha": sha_file(__file__),
           "model_sha": sha_file(ctx.build_dir / "model.json")}
    jdump(ctx.results_dir / "ef_sweep.json", out)
    ledger.append(ctx, "result", {"result": "ef_sweep", "nconf": nconf, "nE": nE,
                                  "w": [f"{w:.2f}" for w in w_grid],
                                  "D": {f"{r['W']:.2f}": round(r["delta_clean"], 4) for r in rows}})
    ctx.log(f"ef_sweep: {nconf} conf x {nE} E x {len(w_grid)} V in {out['wall_s']}s",
            tag="[ef_sweep] ")
    return out


def gate(ctx: Ctx):
    """S1: if a paper anchor is on the EF-sweep operation, it must be measured here.

    A KIND=paper anchor whose metric is an EF-sweep fluctuation and which is not
    backed by results/ef_sweep.json is a number with no gated source.
    """
    anc = ((jload(ctx.spec("anchors.json"), {}) or {}).get("items") or [])
    ef_anchors = [a for a in anc
                  if str(a.get("metric", "")).startswith("delta_G_ef_sweep")]
    if not ef_anchors:
        return NA, "no anchor is on the EF-sweep operation", {}
    d = jload(ctx.results_dir / "ef_sweep.json")
    if not d:
        return INCOMPLETE, ("anchors on the EF-sweep operation exist but "
                            "results/ef_sweep.json is missing: run scripts/ef_sweep.py"), {}
    sp = S.load(ctx.root)
    if not cfg_of(sp)["enabled"]:
        return FAIL, "an EF-sweep anchor exists but targets.ef_sweep.enabled is false", {}
    if d.get("ef_sweep_code_sha") != sha_file(__file__):
        return FAIL, "results/ef_sweep.json was produced by a different ef_sweep.py", {}
    if d.get("model_sha") != sha_file(ctx.build_dir / "model.json"):
        return FAIL, "results/ef_sweep.json is from a different model build", {}
    return PASS, (f"{len(ef_anchors)} EF-sweep anchor(s) backed by results/ef_sweep.json "
                  f"({d.get('nconf')} conf x {d.get('nE')} E x {len(d.get('rows') or [])} V)"), {}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None)
    a = ap.parse_args()
    ctx = Ctx(a.root).require_spec()
    out = run(ctx)
    print(f"ef_sweep: {out['nconf']} conf x {out['nE']} E x {len(out['rows'])} V "
          f"in {out['wall_s']}s")
    print("  V      <G>   A(raw)   B(ens)   C(ptp)   D(clean)")
    for r in out["rows"]:
        print(f"  {r['W']:.2f}  {r['mean_G']:6.2f}  {r['delta_mean']:7.3f}  "
              f"{r['delta_fluct']:7.3f}  {r['delta_ptp']:7.3f}  {r['delta_clean']:8.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
