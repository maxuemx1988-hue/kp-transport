"""Ensemble statistics: ⟨G⟩, ΔG, the ΔG plateau, and its size convergence.

The physics claim of the plan is a *plateau*: over a window of disorder W, ΔG is
constant while ⟨G⟩ stays above 1 (diffusive metal), and it stops moving as L
grows.  Each of those three words is a separate gate here, because each can fail
for an uninteresting reason that has nothing to do with the material:

  flat      the registered window really is flat (spread/mean <= plateau_flat)
  diffusive ⟨G⟩ > 1 inside the window, otherwise RMT has nothing to say
  converged ΔG of the two largest L agree within size_rel

plateau reads existing ensembles; sizes invokes the ensemble producer for each
paper geometry, then seals statistics and the per-rung ensemble references.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse

import numpy as np

import device as D
import ensemble as E
import ledger
import model as M
import spec as S
from common import Ctx, FAIL, INCOMPLETE, NA, PASS, jdump, jload, sha_file


def per_w(data: dict) -> list[dict]:
    rows = []
    for key in data.get("w", []):
        k = f"{float(key):.6f}"
        arr = np.array([x for x in data["G"][k] if x is not None], dtype=float)
        n = arr.size
        row = {"W": float(key), "n": int(n)}
        if n >= 2:
            row.update(mean=float(arr.mean()), var=float(arr.var(ddof=1)),
                       delta=float(arr.std(ddof=1)), sem=float(arr.std(ddof=1) / np.sqrt(n)),
                       min=float(arr.min()), max=float(arr.max()))
        elif n == 1:
            row.update(mean=float(arr[0]), var=None, delta=None, sem=None,
                       min=float(arr[0]), max=float(arr[0]))
        rows.append(row)
    return rows


def _item(pl: dict) -> dict:
    items = (pl or {}).get("items") or []
    if not items:
        raise SystemExit("spec/plateau.json has no items: register the window before the sweep")
    return items[0]


def plateau(ctx, data=None):
    sp = S.load(ctx.root)
    th = jload(ctx.spec("thresholds.json"), {})
    pl = jload(ctx.spec("plateau.json"), {})
    item = _item(pl)
    data = data or jload(ctx.results_dir / "ensemble.json")
    if data is None:
        raise SystemExit("results/ensemble.json is missing: run scripts/ensemble.py first")
    rows = per_w(data)
    by = {r["W"]: r for r in rows}
    want = [float(w) for w in item["w"]]
    have = [by[w] for w in want if w in by and by[w].get("delta")]
    if len(have) < len(want):
        raise SystemExit(f"plateau window {want} has no ensemble rows in results/ensemble.json")
    deltas = np.array([r["delta"] for r in have])
    means = np.array([r["mean"] for r in have])
    d_mean = float(deltas.mean())
    flat = float((deltas.max() - deltas.min()) / d_mean) if d_mean > 0 else float("inf")
    expect = ((item.get("expect") or {}).get("delta_G"))
    rel = ((item.get("tolerance") or {}).get("rel")) or th.get("ucf_rel", 0.3)
    rel_err = abs(d_mean - float(expect)) / float(expect) if expect else None
    # Diffusive means "many channels, but not ballistic": 1 << <G> << g*N.
    # The upper bound needs the clean channel count; without it, only <G> > 1.
    n_tot = None
    cl = jload(ctx.results_dir / "clean.json", {})
    if cl:
        n_tot = (cl.get("rows") or [{}])[0].get("gN")
    upper = 0.5 * float(n_tot) if n_tot else float("inf")
    diffusive = bool(means.min() > 1.0 and means.max() < upper)
    n_min = int(th.get("nconf_min", 50))
    enough = all(r["n"] >= n_min for r in have)
    # The gate only asks "nconf >= n_min".  That is a floor, not a sample-size
    # statement: the statistical error of Delta G falls as 1/sqrt(2(n-1)), so a
    # "plateau" measured on 50 realizations has a ~10% error bar on Delta G itself.
    # This is reported (and can be promoted to a gate by lowering dg_sem_rel); it
    # does not change the verdict, because the systematic disagreement with a paper
    # is what sign-off is about -- the error bar must be visible, not implied.
    n_stat = int(min(r["n"] for r in have))
    dg_target = float(th.get("dg_sem_rel", 0.05))
    dg_sem_rel = 1.0 / np.sqrt(2.0 * max(n_stat - 1, 1))
    statistical = {
        "n_min_window": n_stat,
        "dg_sem_rel": float(dg_sem_rel),
        "target_rel": dg_target,
        "sufficient": bool(dg_sem_rel <= dg_target),
        "nconf_recommended": int(np.ceil(1.0 + 1.0 / (2.0 * dg_target ** 2))),
    }
    verdicts = {
        "flat": PASS if flat <= th.get("plateau_flat", 0.25) else FAIL,
        "diffusive": PASS if diffusive else NA,
        # The universal 2/(15 beta) is a diffusive, many-channel, quasi-1D value.
        # Outside that regime (here: min <G> not >> 1 and L/W < 2) it must not be
        # quoted as an expectation at all: a FAIL would read as a disagreement with
        # the paper when it is only the wrong formula for this geometry (R9/R10).
        "rmt": ((PASS if rel_err is not None and rel_err <= rel else FAIL)
                if (expect is not None and diffusive) else NA),
        "nconf": PASS if enough else FAIL,
    }
    status = (FAIL if FAIL in verdicts.values()
              else (PASS if (enough and verdicts["diffusive"] == PASS) else INCOMPLETE))
    out = {"kind": "stats", "plot": "deltaG_vs_G", "EF": data["EF"],
           "definition": "delta_G.disorder_ensemble_fixed_EF",
           "per_w": rows, "window": want,
           "plateau": {"id": item.get("id"), "delta_mean": d_mean,
                       "delta_spread_rel": flat, "mean_G_min": float(means.min()),
                       "definition": "delta_G.disorder_ensemble_fixed_EF",
                       "expect": expect, "rel_err": rel_err, "tolerance_rel": rel,
                       "n_min": n_min, "verdicts": verdicts, "status": status,
                       "statistical": statistical,
                       "basis": item.get("basis")},
           "dg_vs_g": [[float(r["mean"]), float(r["delta"])] for r in have],
           "sha_ensemble": sha_file(ctx.results_dir / "ensemble.json")}
    jdump(ctx.results_dir / "stats.json", out)
    ledger.append(ctx, "stats", {"file": "results/stats.json", "status": status,
                                 "delta_G": d_mean, "flatness": flat,
                                 "expect": expect, "rel_err": rel_err})
    ctx.log(f"stats: <dG>={d_mean:.4f} (expect {expect}), flat={flat:.3f}, "
            f"<G>min={means.min():.2f}, verdicts={verdicts}", tag="[stats] ")
    if not statistical["sufficient"]:
        ctx.log(f"stats: note: Delta G has a {100 * dg_sem_rel:.1f}% statistical error "
                f"(n={n_stat}); for {100 * dg_target:.1f}% register n >= "
                f"{statistical['nconf_recommended']} (see spec/thresholds.json dg_sem_rel)",
                tag="[stats] ")
    return status, out


def _rung(r):
    """Accept {"label": "L40W32"} or {"L": 40, "W": 32}; the label is the name."""
    import re
    if isinstance(r, dict):
        if "L" in r and "W" in r:
            return {"label": r.get("label", f"L{r['L']}W{r['W']}"), "L": int(r["L"]), "W": int(r["W"])}
        r = r.get("label", "")
    m = re.fullmatch(r"L(\d+)W(\d+)", str(r).strip())
    if not m:
        raise SystemExit(f"cannot read size rung {r!r}: use 'L<L>W<W>' or {{L:..,W:..}}")
    return {"label": str(r).strip(), "L": int(m.group(1)), "W": int(m.group(2))}


def _window_avg(rows: list[dict], w_list: list[float]) -> dict:
    """Window averages of <G> and Delta G over the registered W sweep.

    Delta G is a plateau *amplitude*: quoting it at one hand-picked W is how a
    noisy sample is mistaken for a converged number.  Averaging the per-W
    amplitudes over the registered window is the same statistic stats.py plateau
    uses, so a rung and the main curve are compared on equal footing.
    """
    have = [r for r in rows if any(abs(r["W"] - w) < 1e-9 for w in w_list)
            and r.get("delta") is not None]
    if not have:
        return {"mean": None, "delta": None, "delta_sem": None, "n": 0}
    deltas = np.array([r["delta"] for r in have], dtype=float)
    means = np.array([r["mean"] for r in have], dtype=float)
    # SEM of the window mean: combine the per-W sample errors in quadrature.
    sems = np.array([r["sem"] for r in have], dtype=float)
    return {"mean": float(means.mean()), "delta": float(deltas.mean()),
            "delta_sem": float(np.sqrt((sems ** 2).sum()) / len(have)),
            "n": int(min(r["n"] for r in have))}


def sizes(ctx, nconf=None, jobs=None):
    sp = S.load(ctx.root)
    th = jload(ctx.spec("thresholds.json"), {})
    sz = jload(ctx.spec("sizes.json"), {})
    import size_protocol
    errors = size_protocol.problems(ctx, sz)
    if errors:
        raise SystemExit('invalid paper size protocol: ' + '; '.join(errors))
    rungs = sz.get('rungs') or []
    if len(rungs) < 3:
        raise SystemExit('paper must supply >=3 sizes for this convergence claim')
    pl = _item(jload(ctx.spec("plateau.json"), {}))
    # Each rung is a full W=plateau sweep (R10): a size-convergence statement is a
    # statement about the plateau amplitude, so every rung must cover the same
    # registered window, not a single hand-picked W.  sizes.json may override the
    # list explicitly; otherwise the registered plateau window is used.
    w_list = [float(w) for w in (sz.get("w") or pl.get("w") or [])]
    if not w_list:
        raise SystemExit("no W sweep: put 'w' in spec/sizes.json or a window in "
                         "spec/plateau.json")
    size_rel = float(th.get('size_rel', 0.10))
    window = [float(w) for w in pl['w']]
    if not all(any(abs(w - x) < 1e-9 for x in w_list) for w in window):
        raise SystemExit('size sweep must contain every registered convergence-window W')
    out_rows = []
    original = D.geometry_from_spec(sp)
    for r in rungs:
        geo = D.Geometry(r['label'], r['L'], r['W'], original.transverse_bc,
                         original.dims, original.flux)
        status, data = E.run(ctx, w_list=w_list, nconf=nconf, resume=True, jobs=jobs,
                             label=r["label"], geometry=geo)
        rows = per_w(data)
        by = {round(row["W"], 6): row for row in rows}
        per_w_rows = [by[round(w, 6)] for w in w_list if round(w, 6) in by]
        row = {"label": r["label"], "L": int(r["L"]), "W": r['W'],
               "status": status, "n_w": len(w_list), "per_w": per_w_rows,
               "geometry": geo.to_json(), "ensemble_file": f"results/ensemble_{r['label']}.json",
               "ensemble_sha": sha_file(ctx.results_dir / f"ensemble_{r['label']}.json")}
        row.update(_window_avg(rows, window))
        out_rows.append(row)
    ok = [r for r in out_rows if r.get('delta') is not None and r['status'] == PASS
          and len(r.get('per_w', [])) == len(w_list)]
    converged = None
    per_w_cmp = []
    if len(ok) >= 2:
        a, b = ok[-1]["delta"], ok[-2]["delta"]
        converged = abs(a - b) / max(a, b, 1e-12) <= size_rel
        # Both the window average and every sampled disorder point must agree.
        large = {round(q["W"], 6): q for q in ok[-1].get("per_w", [])}
        prev = {round(q["W"], 6): q for q in ok[-2].get("per_w", [])}
        for w in window:
            lw, pv = large.get(round(w, 6)), prev.get(round(w, 6))
            if lw and pv and lw.get('delta') is not None and pv.get('delta') is not None:
                rel = abs(lw['delta'] - pv['delta']) / max(lw['delta'], pv['delta'], 1e-12)
                per_w_cmp.append({"W": float(w), "delta_large": float(lw["delta"]),
                                  "delta_prev": float(pv["delta"]), "rel": float(rel),
                                  "converged": bool(rel <= size_rel)})
    per_w_converged = (len(per_w_cmp) == len(window) and all(q['converged'] for q in per_w_cmp))
    mean_converged = converged
    converged = bool(mean_converged and per_w_converged and len(ok) == len(rungs))
    paper_cmp = size_protocol.compare(sz, out_rows)
    status = (INCOMPLETE if len(ok) != len(rungs) or paper_cmp['status'] == INCOMPLETE
              else PASS if converged and paper_cmp['status'] == PASS else FAIL)
    out = {"kind": "scaling", "protocol_schema": 2,
           "sizes_sha": sha_file(ctx.spec('sizes.json')),
           "source_claim": sz['source_claim'], "mean_converged": mean_converged,
           "w": w_list, "window": window, "W": window[len(window) // 2],
           "EF": sp["targets"]["energies"]["EF"],
           "rows": out_rows, "per_w": per_w_cmp, "paper_curve": paper_cmp,
           "converged": converged, "per_w_converged": per_w_converged,
           "status": status, "criterion_rel": size_rel}
    jdump(ctx.results_dir / "scaling.json", out)
    ledger.append(ctx, "stats", {"file": "results/scaling.json", "status": status,
                                 "converged": converged, "w": w_list,
                                 "per_w_converged": per_w_converged})
    ctx.log(f"sizes: " + ", ".join(f"{r['label']}:{r['delta']:.4f}" if r.get("delta") else f"{r['label']}:?"
                                   for r in out_rows) + f" converged={converged}", tag="[stats] ")
    ctx.log(f"sizes: W sweep {w_list} per rung; per-W converged={per_w_converged}",
            tag="[stats] ")
    return status, out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("plateau", "sizes"))
    ap.add_argument("--root", default=None)
    ap.add_argument("--nconf", type=int, default=None)
    ap.add_argument("--jobs", type=int, default=None)
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    status, out = plateau(ctx) if a.command == "plateau" else sizes(ctx, a.nconf, a.jobs)
    print(f"{a.command}: {status}")
    if a.command == "plateau":
        p = out["plateau"]
        print(f"  <dG>={p['delta_mean']:.4f}  expect={p['expect']}  rel_err={p['rel_err']}  "
              f"spread={p['delta_spread_rel']:.3f}  <G>min={p['mean_G_min']:.2f}")
    return 0 if status == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
