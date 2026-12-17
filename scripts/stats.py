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
    import assurance
    if assurance.enabled(ctx,'records'):
        __import__('ensemble_records').verify(ctx,data)
    rows = per_w(data)
    by = {r["W"]: r for r in rows}
    want = [float(w) for w in item["w"]]
    have = [by[w] for w in want if w in by and by[w].get("delta") is not None]
    if len(have) < len(want):
        raise SystemExit(f"plateau window {want} has no ensemble rows in results/ensemble.json")
    deltas = np.array([r["delta"] for r in have])
    means = np.array([r["mean"] for r in have])
    import study as study_policy
    platform=study_policy.platform(ctx)
    policy=study_policy.policy(ctx) or {}
    acceptance=policy.get('acceptance') or {}
    variances=np.array([r['var'] for r in have],dtype=float)
    v_mean=float(variances.mean())
    v_flat=float((variances.max()-variances.min())/v_mean) if v_mean>0 else float('inf')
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
    if platform:
        regime_evidence=__import__('regime').evaluate(ctx,data,want)
        diffusive=regime_evidence['status']==PASS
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
        "flat": PASS if (v_flat <= acceptance.get('variance_flat_rel',.25) if platform else flat <= th.get("plateau_flat", 0.25)) else FAIL,
        "diffusive": PASS if diffusive else NA,
        # The universal 2/(15 beta) is a diffusive, many-channel, quasi-1D value.
        # Outside that regime (here: min <G> not >> 1 and L/W < 2) it must not be
        # quoted as an expectation at all: a FAIL would read as a disagreement with
        # the paper when it is only the wrong formula for this geometry (R9/R10).
        "rmt": ((PASS if rel_err is not None and rel_err <= rel else FAIL)
                if (expect is not None and diffusive and not platform) else NA),
        "nconf": PASS if enough else FAIL,
    }
    status = (FAIL if FAIL in verdicts.values()
              else (PASS if (enough and verdicts["diffusive"] == PASS) else INCOMPLETE))
    out = {"kind": "stats", "plot": "deltaG_vs_G", "EF": data["EF"],
           "definition": "delta_G.disorder_ensemble_fixed_EF",
           "per_w": rows, "window": want,
           "plateau": {"id": item.get("id"), "delta_mean": d_mean,
                       "variance_mean":v_mean,"variance_spread_rel":v_flat,
                       "delta_spread_rel": flat, "mean_G_min": float(means.min()),
                       "definition": "delta_G.disorder_ensemble_fixed_EF",
                       "expect": expect, "rel_err": rel_err, "tolerance_rel": rel,
                       "n_min": n_min, "verdicts": verdicts, "status": status,
                       "statistical": statistical,
                       "basis": item.get("basis")},
           "dg_vs_g": [[float(r["mean"]), float(r["delta"])] for r in have],
           "sha_ensemble": sha_file(ctx.results_dir / "ensemble.json")}
    import uncertainty
    cfg=uncertainty.config(ctx)
    if cfg is not None:
        out['uncertainty']=uncertainty.summarize(data,cfg,want,expect)
        if platform:
            vci=out['uncertainty']['window']['variance_mean_interval']
            half=(vci[1]-vci[0])/(2*v_mean) if v_mean>0 else float('inf')
            limit=float(acceptance.get('max_variance_ci_rel',.2))
            out['platform']={'objective':'ucf_platform','primary':'Var(G)',
                'variance_mean':v_mean,'variance_mean_interval':vci,
                'variance_spread_rel':v_flat,'variance_ci_relative_half_width':half,
                'variance_flat_limit':float(acceptance.get('variance_flat_rel',.25)),
                'variance_ci_limit':limit,
                'acceptance':'PASS' if v_flat<=float(acceptance.get('variance_flat_rel',.25)) and vci[0]>0 and half<=limit and diffusive else 'FAIL',
                'units':'(e^2/h)^2','delta_G_mean_of_sqrt_variance':d_mean,
                'delta_G_units':'e^2/h','variance_is_not_square_of_mean_delta':True}
        out['thresholds_sha']=sha_file(ctx.spec('thresholds.json'))
        window_boot=out['uncertainty']['window']
        dg_sem_rel=window_boot['delta_mean_bootstrap_sem']/d_mean if d_mean>0 else None
        statistical.update(method=cfg['method'],confidence=cfg['confidence'],
            dg_sem_rel=dg_sem_rel,sufficient=bool(dg_sem_rel is not None and dg_sem_rel<=dg_target),
            nconf_recommended=None,
            recommendation='precision diagnostic only; use a preregistered sampling rule or a new CASE',
            gaussian_approximation=False)
    if platform:
        out['regime']=regime_evidence
        out['window_selection']=__import__('window_selection').verify(ctx,data)
        if out['window_selection']['status']!=PASS:
            status=INCOMPLETE
        elif (out.get('platform') or {}).get('acceptance')!='PASS':
            status=FAIL if regime_evidence['status']!=INCOMPLETE else INCOMPLETE
        out['plateau']['status']=status
    jdump(ctx.results_dir / "stats.json", out)
    ledger.append(ctx, "stats", {"file": "results/stats.json", "artifact_file":"results/stats.json", "artifact_sha256":sha_file(ctx.results_dir/"stats.json"), "status": status,
                                 "delta_G": d_mean, "flatness": flat,
                                 "expect": expect, "rel_err": rel_err})
    ctx.log(f"stats: <dG>={d_mean:.4f} (expect {expect}), flat={flat:.3f}, "
            f"<G>min={means.min():.2f}, verdicts={verdicts}", tag="[stats] ")
    if not statistical["sufficient"] and cfg is None:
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
    # SEM of delta, not the unrelated SEM of the conductance mean.
    # This fallback is a Gaussian approximation; T4 uses raw-ensemble bootstrap.
    sems = np.array([r["delta"] / np.sqrt(2 * max(r["n"] - 1, 1)) for r in have], dtype=float)
    return {"mean": float(means.mean()), "delta": float(deltas.mean()),
            "delta_sem": float(np.sqrt((sems ** 2).sum()) / len(have)),
            "n": int(min(r["n"] for r in have))}


def sizes(ctx, nconf=None, jobs=None):
    """Mandatory internal convergence; paper comparisons have an independent verdict."""
    import size_protocol as protocol
    sp = S.load(ctx.root)
    sz = jload(ctx.spec('sizes.json'), {}) or {}
    errors = protocol.problems(ctx, sz)
    if errors:
        raise SystemExit('invalid size protocol: ' + '; '.join(errors))
    registered_n = int(sp['targets']['ensemble']['nconf'])
    if nconf is not None and int(nconf) != registered_n:
        raise SystemExit('--nconf cannot override registered ensemble.nconf for size convergence')
    w_list, window = sz['w'], sz['window']
    limit = float(jload(ctx.spec('thresholds.json'), {})['size_rel'])
    original = D.geometry_from_spec(sp)
    out_rows, datasets = [], []
    internal_rungs = list(sz['rungs'])
    initial_count = int(sz.get('initial_rungs', 4))
    if initial_count < 4 or initial_count > len(internal_rungs):
        raise SystemExit('registered initial_rungs must be between four and the schedule length')
    internal_labels = {r['label'] for r in internal_rungs}
    base_label = internal_rungs[0]['label']
    processed = {}
    def run_rung(rung, role='internal'):
        geo = D.Geometry(rung['label'], rung['L'], rung['W'], original.transverse_bc,
                         original.dims, original.flux)
        label = '' if rung['label'] == base_label else rung['label']
        path = ctx.results_dir / ('ensemble.json' if label == '' else f"ensemble_{rung['label']}.json")
        if label == '' and path.is_file():
            prior = jload(path, {}) or {}
            from consistency import dimensions
            if (prior.get('label') != '' or dimensions(prior.get('geometry')) != dimensions(geo.to_json())
                    or prior.get('nconf') != registered_n or [float(x) for x in prior.get('w', [])] != w_list):
                raise SystemExit('base ensemble does not match the first internal size rung/grid/sample count')
            if any(len(prior.get('G', {}).get(f'{w:.6f}', [])) != registered_n
                   or any(v is None for v in prior.get('G', {}).get(f'{w:.6f}', [])) for w in w_list):
                raise SystemExit('base ensemble is incomplete for the registered size grid')
        run_status, data = E.run(ctx, w_list=w_list, nconf=registered_n, resume=True,
                                 jobs=jobs, label=label, geometry=geo)
        rows = per_w(data)
        row = {'label':rung['label'],'L':int(rung['L']),'W':rung['W'],
               'role':role,'roles':[role],'scale_factor':rung.get('scale_factor'),
               'aspect_rel_error':rung.get('aspect_rel_error'),
               'status':run_status,'per_w':rows,'geometry':geo.to_json(),
               'ensemble_file':str(path.relative_to(ctx.root)),'ensemble_sha':sha_file(path)}
        row.update(_window_avg(rows, window))
        processed[rung['label']] = (row,data)
        return row,data

    # Run the frozen initial tranche. Extension geometries are already registered
    # but execute only while the T4 criterion is unresolved and budget remains.
    projection = protocol.budget_preflight(ctx, sz, remaining_only=True)
    trial = None
    adaptive_history = []
    stop_reason = None
    for rung in internal_rungs[:initial_count]:
        row,data=run_rung(rung)
        out_rows.append(row);datasets.append(data)
        if len(datasets)>=4:
            metric='variance_G' if __import__('study').platform(ctx) else 'delta_G'
            if metric=='variance_G':
                acc=(__import__('study').policy(ctx) or {}).get('acceptance') or {}
                limit=float(acc.get('size_variance_rel',.1))
                absolute=float(acc.get('size_variance_abs',.0001))
            else:
                limit=limit;absolute=float(jload(ctx.spec('thresholds.json'),{}).get('size_abs',0.0))
            trial=protocol.convergence(datasets,sz,limit,
                size_abs=absolute,metric=metric)
            adaptive_history.append({'n_rungs':len(datasets),'status':trial['status'],
                                     'largest':rung['label'],'converged':trial['converged']})
            if trial['converged']:break
    if trial is None:
        metric='variance_G' if __import__('study').platform(ctx) else 'delta_G'
        acc=(__import__('study').policy(ctx) or {}).get('acceptance') or {}
        limit=float(acc.get('size_variance_rel',.1)) if metric=='variance_G' else limit
        absolute=float(acc.get('size_variance_abs',.0001)) if metric=='variance_G' else float(jload(ctx.spec('thresholds.json'),{}).get('size_abs',0.0))
        result=protocol.convergence(datasets,sz,limit,size_abs=absolute,metric=metric)
    else: result=trial
    if not result['converged']:
        for rung in internal_rungs[len(datasets):]:
            next_plan=dict(sz)
            next_plan['rungs']=internal_rungs[:len(datasets)+1]
            next_plan['paper_rungs']=[]
            projection=protocol.budget_preflight(ctx,next_plan,remaining_only=True)
            if projection['status']!=PASS:
                stop_reason='budget_exhausted'
                break
            try:
                row,data=run_rung(rung)
            except SystemExit as exc:
                if 'budget' not in str(exc).lower():
                    raise
                stop_reason='budget_exhausted'
                projection={'status':FAIL,'reasons':[str(exc)]}
                break
            out_rows.append(row);datasets.append(data)
            result=protocol.convergence(datasets,sz,limit,
                size_abs=absolute,metric=metric)
            adaptive_history.append({'n_rungs':len(datasets),'status':result['status'],
                                     'largest':rung['label'],'converged':result['converged']})
            if result['converged']:break
    if result['converged']:
        stop_reason='converged'
    elif stop_reason is None:
        stop_reason='maximum_registered_size_reached'
    # Paper geometries are a separate optional set; exact overlaps reuse the
    # computed geometry but carry both semantic roles.
    for rung in sz.get('paper_rungs') or []:
        if rung['label'] in processed:
            processed[rung['label']][0]['roles']=['internal','paper']
            processed[rung['label']][0]['role']='both'
            continue
        if stop_reason == 'budget_exhausted':
            continue
        row,data=run_rung(rung,'paper')
        out_rows.append(row)
    paper_labels={x['label'] for x in (sz.get('paper_rungs') or [])}
    paper_labels |= {x['label'] for x in (sz.get('paper_curves') or [])}
    paper_rows = [r for r in out_rows if r['label'] in paper_labels]
    paper = protocol.compare_paper(sz, paper_rows)
    internal_complete = all(r['status']==PASS for r in out_rows if 'internal' in r.get('roles', []))
    status = result['status'] if internal_complete else INCOMPLETE
    out = {'kind':'scaling', 'protocol_schema':protocol.INTERNAL_SCHEMA,
           'protocol':'internal_fixed_aspect', 'sizes_sha':sha_file(ctx.spec('sizes.json')),
           'model_sha':sha_file(ctx.build_dir/'model.json') if (ctx.build_dir/'model.json').is_file() else None,
           'thresholds_sha':sha_file(ctx.spec('thresholds.json')),
           'EF':sp['targets']['energies']['EF'], 'w':w_list, 'window':window,
           'rows':out_rows, 'internal_convergence':result, 'paper_curve':paper,
           'budget_preflight':projection,
           'adaptive_history':adaptive_history,'stop_reason':stop_reason,
           'computed_internal_rungs':len(datasets),
           'unused_registered_rungs':[r['label'] for r in internal_rungs[len(datasets):]],
           'converged':result['converged'], 'criterion_rel':limit, 'status':status,
           'mean_converged':all(p['window_converged'] for p in result['pairs']),
           'per_w_converged':all(p['per_w_converged'] for p in result['pairs'])}
    jdump(ctx.results_dir/'scaling.json', out)
    ledger.append(ctx,'stats',{'file':'results/scaling.json','status':status,
                              'converged':result['converged'],'w':w_list,
                              'stop_reason':stop_reason,
                              'computed_internal_rungs':len(datasets)})
    ctx.log(f"internal sizes: {status}; paper comparison: {paper['status']}", tag='[stats] ')
    return status,out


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
    # For `sizes`, numerical execution is complete when the registered schedule
    # either converged or reached an explicit bounded stop reason (`maximum_registered_size_reached`
    # or `budget_exhausted`) with all executed internal rungs complete. Scientific
    # non-convergence remains recorded in `scaling.json['status']` and gate `T4`.
    bounded_complete = (status == PASS or (
        out.get("stop_reason") in ("converged", "maximum_registered_size_reached", "budget_exhausted")
        and out.get("computed_internal_rungs", 0) >= 4
        and all(r.get("status") == PASS for r in out.get("rows", []) if "internal" in r.get("roles", []))
    ))
    return 0 if bounded_complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
