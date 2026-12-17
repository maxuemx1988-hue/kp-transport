"""Disorder ensemble: G(W, config) at fixed EF, resumable, seed-recorded.

A curve is an ensemble, never a sample, so this is the only producer of the
conductance numbers that stats.py is allowed to average.  Three things are
non-negotiable here:

* the seed of every realization is derived from (seed_base, W index, config
  index) and written to disk, so a rerun reproduces the same array;
* the budget is checked *before* the first solve (R6), not after;
* the file is checkpointed after each W, so an interrupted run is resumed
  rather than restarted (and `--resume` never re-uses a different seed).
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import time

import numpy as np

import device as D
import ledger
import rgf
import spec as S
from common import Ctx, FAIL, PASS, jdump, jload, sha_file


def bounded_jobs(request, count):
    import os
    if request is not None and (type(request) is not int or request < 1):
        raise ValueError('jobs must be a positive integer')
    if os.environ.get('JOBLIB_MULTIPROCESSING') == '0':
        return 1
    return max(1, min(4, count, request or 4))


def seeds_for(seed_base: int, w_index: int, nconf: int) -> list[int]:
    """Deterministic, documented, and independent of the order tasks are run in."""
    base = int(seed_base) % (2 ** 32)
    tag = int(w_index) % 997
    return [int(np.random.SeedSequence([base, tag, i]).generate_state(1)[0]) for i in range(nconf)]


def _nconf(spec: dict) -> int:
    return int((spec["targets"].get("ensemble") or {}).get("nconf", 0))


def budget_check(blocks, spec, n_w, nconf, per_config_s, budget_override=None, remaining_configs=None) -> dict:
    """Pilot-measured cost vs the budget registered *before* the run (R6).

    The registered `estimate.cpuh_per_config` is a promise, the pilot is a
    measurement.  We block when the measurement turns the promise into a lie by
    more than `caps.factor`, instead of quietly overspending.
    """
    budget = budget_override if budget_override is not None else (jload(Ctx(spec["_root"]).spec("budget.json"), {}) or {})
    est = budget.get("estimate") or {}
    caps = budget.get("caps") or {}
    per_reg = float(est.get("cpuh_per_config") or 0.0)
    geometry_factor = 1.0
    if budget_override is None and getattr(blocks,'geo',None) is not None:
        base=D.geometry_from_spec(spec)
        geometry_factor=(blocks.geo.L/base.L)*(blocks.geo.n_transverse/base.n_transverse)**3
        per_reg *= geometry_factor
    total = float(est.get("total_cpuh") or 0.0)
    factor = float(caps.get("factor") or 2.0)
    per_meas = per_config_s / 3600.0
    ctx = Ctx(spec['_root'])
    spent = ledger.ensemble_wall_s(ctx) / 3600.0
    need = per_meas * (n_w*nconf if remaining_configs is None else remaining_configs)
    reasons = []
    if per_reg > 0 and per_meas > per_reg * factor:
        reasons.append(f"pilot {per_meas:.4g} CPU-h/config exceeds the registered "
                       f"{per_reg:.4g} by more than x{factor}: update spec/budget.json "
                       f"(or cut nconf) before producing numbers")
    if total > 0 and spent + need > total * factor and remaining_configs != 0:
        reasons.append(f"spent {spent:.3g} plus pilot projection {need:.3g} hours "
                       f"for {n_w}x{nconf} configs exceeds registered {total:.3g} x {factor:g}")
    return {"geometry_cost_factor":geometry_factor, "cpuh_per_config_registered": per_reg, "cpuh_per_config_pilot": per_meas,
            "total_cpuh": total, "projected_cpuh": need, "spent_hours": spent,
            "n_w": n_w, "nconf": nconf,
            "verdict": FAIL if reasons else PASS, "reasons": reasons}


def sample_identity(ctx, geometry, energy, label, w_list, nconf, seed_base):
    sp = S.load(ctx.root)
    solver = sp['targets'].get('solver') or {}
    return {'EF': float(energy), 'g': int(sp['basis']['degeneracy']['g']), 'label': label,
            'model_sha': sha_file(ctx.build_dir/'model.json'), 'physics_sha': __import__('common').physics_sha(),
            'solver_sha': __import__('common').solver_sha(),
            'geometry': geometry.to_json(), 'solver': {'backend': solver.get('backend','rgf'), 'eta': float(solver.get('eta',1e-8))},
            'seed_base': int(seed_base), 'w': list(map(float,w_list)), 'nconf': int(nconf),
            'disorder': sp['targets'].get('disorder') or {}}


def cached_samples(ctx, identity):
    """Verify partial immutable checkpoints without creating any evidence."""
    import ensemble_records
    from common import sha_obj
    for cand in (identity, {k: v for k, v in identity.items() if k != 'solver_sha'}):
        generation = sha_obj({'schema': ensemble_records.SCHEMA, 'identity': cand})
        root = ctx.runs_dir/'ensembles'/generation
        path = root/'manifest.json'
        if path.is_file():
            manifest = jload(path)
            if manifest != {'schema': ensemble_records.SCHEMA, 'generation': generation, 'identity': cand}:
                raise ValueError('immutable cached sample identity differs')
            seeds = [seeds_for(cand['seed_base'],i,cand['nconf']) for i in range(len(cand['w']))]
            return ensemble_records.Store(ctx, root, manifest).load(seeds)
    return {}


def run(ctx, w_list=None, nconf=None, resume=True, jobs=None, label="", geometry=None, pilot=False, seed_base=None, energy=None):
    import assurance, run_control
    if assurance.enabled(ctx,'records'):
        import hashlib
        with run_control.lease(ctx.root,'ensemble-'+hashlib.sha256(label.encode()).hexdigest()[:16]):
            return _run(ctx,w_list,nconf,resume,jobs,label,geometry,pilot,seed_base,energy)
    return _run(ctx,w_list,nconf,resume,jobs,label,geometry,pilot,seed_base,energy)


def _run(ctx, w_list=None, nconf=None, resume=True, jobs=None, label="", geometry=None,
        pilot=False, seed_base=None, energy=None):
    sp = S.load(ctx.root)
    if not pilot and __import__('feasibility').active(ctx):
        __import__('feasibility').verify_clean(ctx,sp)
    model = __import__("model").Model.load(ctx.root)
    geo = geometry or D.geometry_from_spec(sp)
    blocks = D.build_blocks(model, geo)
    th = jload(ctx.spec("thresholds.json"), {})
    g = int(sp["basis"]["degeneracy"]["g"])
    EF = float(sp["targets"]["energies"]["EF"] if energy is None else energy)
    dis = sp["targets"].get("disorder") or {}
    kind = dis.get("kind", "scalar")
    disorder_cfg = __import__('atomic_gaussian').protocol(sp) if kind=='atomic_gaussian_k0' else dict(dis)
    w_grid = [float(x) for x in (w_list or sp["targets"]["w_grid"])]
    nconf = int(nconf or _nconf(sp))
    seed_base = int((sp["targets"].get("ensemble") or {}).get("seed", 0) if seed_base is None else seed_base)
    ops = S.operators(sp)
    solver_cfg = sp['targets'].get('solver') or {}
    backend = solver_cfg.get('backend', 'rgf')
    if backend not in ('rgf', 'sparse'):
        raise SystemExit('targets.solver.backend must be rgf or sparse')
    eta = float(solver_cfg.get('eta', 1e-8))
    contacts = rgf.sparse_contacts(blocks, EF) if backend == 'sparse' else None
    def transmit(blocks, energy, disorder=None):
        if backend == 'sparse':
            return rgf.sparse_transmission(blocks, energy, eta=eta, disorder=disorder, contacts=contacts)
        return rgf.transmission(blocks, energy, eta=eta, disorder=disorder)
    if pilot:
        path = ctx.results_dir / "pilot.json"
    else:
        path = ctx.results_dir / (f"ensemble_{label}.json" if label else "ensemble.json")
    data = jload(path, {}) if resume else {}
    if data:
        # Resume is only legal for the *same physics*: cached G values were produced by
        # a particular solver+model, and re-labelling them with today's fingerprint is
        # how a stale number becomes a fresh one (R7).
        from common import compatible_physics_sha
        same = (compatible_physics_sha(data)
                and data.get("model_sha") == sha_file(ctx.build_dir / "model.json"))
        if not same:
            ctx.log(f"resume refused for {path.name}: results were computed with a "
                    f"different solver/model, recomputing", tag="[ensemble] ")
            data = {}
    if data and (data.get('seed_base') != seed_base or data.get('geometry') != geo.to_json()
                 or data.get('solver') != {'backend': backend, 'eta': eta}):
        raise ValueError('ensemble resume identity differs: seed/geometry/solver')
    if not data or data.get("EF") != EF or data.get("label", "") != label:
        data = {"kind": "ensemble", "label": label, "EF": EF, "g": g, "disorder": kind,
                "geometry": geo.to_json(), "seed_base": seed_base,
                "nconf": nconf, "w": [], "G": {}, "seeds": {}, "wall_s": 0.0,
                "solver": {"backend": backend, "eta": eta},
                "code_sha": __import__("common").code_sha(),
                "physics_sha": __import__("common").physics_sha(),
                "solver_sha": __import__("common").solver_sha(),
                "hamiltonian_sha": model.data['sha256'],
                "disorder_protocol_sha": __import__('common').sha_obj(dis),
                "model_sha": sha_file(ctx.build_dir / "model.json")}
    import assurance
    store=None
    expected_seeds=[seeds_for(seed_base,wi,nconf) for wi in range(len(w_grid))]
    if assurance.enabled(ctx,'records') and not pilot:
        import ensemble_records
        identity=sample_identity(ctx,geo,EF,label,w_grid,nconf,seed_base)
        data.update({name:identity[name] for name in ('EF','g','label','model_sha','physics_sha','geometry','solver','seed_base')})
        store=ensemble_records.create(ctx,identity)
        cached=store.load(expected_seeds)
        # Never import mutable legacy G values into new immutable evidence.
        data['G']={f'{w:.6f}':[cached.get((wi,ci)) for ci in range(nconf)] for wi,w in enumerate(w_grid)}
    tasks = []
    for wi, W in enumerate(w_grid):
        key = f"{W:.6f}"
        arr = data["G"].get(key)
        if arr is None or len(arr) != nconf:
            arr = [None] * nconf
            data["G"][key] = arr
        sd = seeds_for(seed_base, wi, nconf)
        data["seeds"][key] = sd
        for ci in range(nconf):
            if arr[ci] is None:
                tasks.append((wi, W, ci, sd[ci]))
    # Pilot discarded from production; cached records are validated first.
    pilot_w = float(w_grid[len(w_grid) // 2])
    tp = time.time()
    for i in range(2 if tasks or pilot else 0):
        fn = D.make_disorder(kind, pilot_w, np.random.default_rng(seeds_for(seed_base, -1, 2)[i]), ops,
                              disorder_cfg=disorder_cfg, geometry=geo)
        transmit(blocks, EF, disorder=fn)
    per_config_s = (time.time() - tp) / 2.0 if tasks or pilot else 0.
    # One scaling path for ordinary, regime, sizes and posthoc ensembles.
    bget = budget_check(blocks, sp, len(w_grid), nconf, per_config_s, remaining_configs=len(tasks))
    if bget["verdict"] == FAIL:
        raise SystemExit("budget (R6):\n  " + "\n  ".join(bget["reasons"]))
    ctx.log(f"budget: pilot {per_config_s*1000:.0f} ms/config, "
            f"projected {bget['projected_cpuh']:.3g} CPU-h vs cap {bget['total_cpuh']:.3g}",
            tag="[ensemble] ")

    t0 = time.time()
    run_wall_s = 0.0
    n_jobs = 1
    if tasks:
        from joblib import Parallel, delayed

        def one(W, seed):
            rng = np.random.default_rng(seed)
            fn = D.make_disorder(kind, float(W), rng, ops,
                                 disorder_cfg=disorder_cfg, geometry=geo)
            # G = g * T: g counts the degeneracy outside the spinor (see solve.clean)
            return g * float(transmit(blocks, EF, disorder=fn))

        n_jobs = bounded_jobs(jobs, len(tasks))
        batch_size = min(32,len(tasks)) if store else len(tasks)
        for offset in range(0,len(tasks),batch_size):
            batch=tasks[offset:offset+batch_size]
            vals=Parallel(n_jobs=n_jobs,verbose=0)(delayed(one)(W,sd) for _,W,_,sd in batch)
            for (wi,W,ci,seed),value in zip(batch,vals):
                if store:store.add(wi,ci,seed,value)
                data['G'][f'{W:.6f}'][ci]=value
        run_wall_s = time.time() - t0
        data["wall_s"] = float(data.get("wall_s") or 0.0) + run_wall_s
        jdump(path, data)
    data["w"] = [float(x) for x in w_grid]
    data["nconf"] = nconf
    if store:
        data["record_receipt"]=store.receipt(expected_seeds)
    jdump(path, data)

    done = all(all(v is not None for v in data["G"][f"{W:.6f}"]) for W in w_grid)
    if pilot:
        ctx.log(f"PILOT: {len(tasks)} new configs, not a production number",
                tag="[ensemble] ",)
        jdump(path, data)
        return (PASS if done else "INCOMPLETE"), data
    ledger.append(ctx, "ensemble", {"file": str(path.relative_to(ctx.root)), "label": label,
                                    "sha_ensemble": sha_file(path), "artifact_sha256": sha_file(path), "artifact_file": str(path.relative_to(ctx.root)),
                                    "nconf": nconf, "n_w": len(w_grid),
                                    "n_new": len(tasks), "complete": bool(done),
                                    "pilot_s_per_config": round(per_config_s, 4),
                                    "projected_cpuh": bget["projected_cpuh"],
                                    "wall_s": round(data["wall_s"], 2),
                                    "run_wall_s": run_wall_s, "worker_limit": n_jobs})
    ctx.log(f"ensemble{(' ' + label) if label else ''}: {len(tasks)} new, "
            f"{nconf} conf x {len(w_grid)} W at EF={EF}, "
            f"{data['wall_s']:.1f}s", tag="[ensemble] ")
    return (PASS if done else "INCOMPLETE"), data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None)
    ap.add_argument("--w", nargs="*", type=float, default=None)
    ap.add_argument("--nconf", type=int, default=None)
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--fresh", action="store_true", help="discard results/ensemble.json and start over")
    ap.add_argument("--pilot", action="store_true",
                    help="exploratory run to results/pilot.json; never a production number")
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    status, data = run(ctx, a.w, a.nconf, resume=not a.fresh, jobs=a.jobs, pilot=a.pilot)
    print(f"{'pilot' if a.pilot else 'ensemble'}: {status}")
    return 0 if status == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
