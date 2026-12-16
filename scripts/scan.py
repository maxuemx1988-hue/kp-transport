"""Multi-parameter scan: the "regulate one axis at a time" step of the plan.

`ensemble.py` varies disorder at one (EF, parameter set). This script varies the
*physics*: the plan's examples are E_F, anisotropy (t_x/t_y), SOC strength and the
magnetic field. Every point is the same measurement as `ensemble` -- <G> and the
rms of G over configs at each W -- so a scan point and a plateau are the same
kind of number and can be put on one figure.

What it will not do: rebuild a model for you. A `param` axis overrides a
*declared* parameter of `hamiltonian.params` (so the model stays the one the spec
describes), an `energy` axis overrides `targets.energies.EF`, and a `field` axis
overrides a field whose numeric `value` enters the compiled device
(`fields.orbital_B`, i.e. the Peierls flux -- the only such field; a field written
as `{expr: ...}` is scanned through its parameter). If you need a different
functional form, that is a different CASE.

spec/axes.json:

    {"nconf": 40, "w": [0.9, 1.2],
     "axes": [{"name": "EF", "kind": "energy", "values": [0.7, 0.8]},
              {"name": "Ax", "kind": "param", "values": [0.4, 0.6]},
              {"name": "orbital_B", "kind": "field", "values": [0.0, 0.02]}]}

Gate X1 (stage ensemble) requires every point to be complete with >= nconf_min
configs; it is NA when `axes` is empty (a single-point CASE is a legitimate CASE).
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import copy
import itertools
import time

import numpy as np

import device as D
import model as M
import predict
import rgf
import spec as S
from common import Ctx, FAIL, INCOMPLETE, NA, PASS, jdump, jload, sha_file


KINDS = ("param", "energy", "field")
# Fields whose numeric `value` is applied by this code (so a scan can move them).
# Every other declared field reaches H(k) through `{expr: ...}` over params and is
# therefore scanned with kind='param' -- scanning it as a field would be a no-op.
FIELD_AXES = ("orbital_B",)


def load_axes(ctx) -> dict:
    return jload(ctx.spec("axes.json"), {}) or {}


def stretched_spec(sp: dict, fields: dict) -> dict:
    """Copy of the spec with `fields.<name>.value` moved to the scan point."""
    s = copy.deepcopy(sp)
    f = s.setdefault("fields", {})
    for name, value in fields.items():
        decl = dict(f.get(name) or {})
        decl["value"] = float(value)
        f[name] = decl
    return s


def _points(axes: list) -> list[dict]:
    names = [a["name"] for a in axes]
    kinds = {a["name"]: a.get("kind", "param") for a in axes}
    out = []
    for combo in itertools.product(*[a["values"] for a in axes]):
        out.append({"values": dict(zip(names, [float(v) for v in combo])),
                    "kinds": kinds})
    return out


def seeds_for(seed_base, point, wi, ci):
    """Deterministic, independent of how the scan is split across jobs."""
    return int((seed_base + 7919 * point + 104729 * wi + ci) % (2**63 - 1))


def run(ctx, nconf=None, jobs=None, resume=True):
    sp = S.load(ctx.root)
    th = jload(ctx.spec("thresholds.json"), {}) or {}
    cfg = load_axes(ctx)
    axes = cfg.get("axes") or []
    if not axes:
        return NA, {"kind": "scan", "points": [], "axes": []}
    for a in axes:
        kind = a.get("kind", "param")
        if kind not in KINDS:
            raise SystemExit(f"axis {a['name']!r}: kind must be one of {KINDS}")
        if len(a.get("values") or []) < 2:
            raise SystemExit(f"axis {a['name']!r}: a scan axis needs >= 2 values")
        if kind == "field" and a["name"] not in FIELD_AXES:
            raise SystemExit(
                f"field axis {a['name']!r}: only {list(FIELD_AXES)} carries a numeric `value` "
                f"into the device. A field written as {{expr: ...}} is moved through its "
                f"parameter -- use kind='param' with the parameter's name.")
    model = M.Model.load(ctx.root)
    geo0 = D.geometry_from_spec(sp)
    tgt = sp["targets"]
    EF0 = float(tgt["energies"]["EF"])
    nconf = int(nconf or cfg.get("nconf") or tgt["ensemble"]["nconf"])
    w_list = [float(x) for x in (cfg.get("w") or tgt["w_grid"][-2:])]
    kind = cfg.get("disorder", (tgt.get("ensemble") or {}).get("disorder", "scalar"))
    op = S.operators(sp)
    g = int(sp["basis"]["degeneracy"]["g"])
    seed_base = int(tgt.get("seed", 0)) + 313
    pred = (sp["symmetry"].get("predicted") or {})
    dg_expect = (predict.ucf(int(pred.get("beta", 1)),
                            int(pred.get("s", 1)),
                            int(pred.get("k_channels", 1)))["rms"]
                 if pred.get("beta") in (1, 2, 4) else None)

    path = ctx.results_dir / "scan.json"
    data = jload(path, {}) if resume else {}
    axis_cfg = [{"name": a["name"], "kind": a.get("kind", "param"),
                 "values": [float(v) for v in a["values"]]} for a in axes]
    key0 = {"label": geo0.label, "axes": axis_cfg, "w": w_list, "nconf": nconf}
    if not data or data.get("key") != key0:
        data = {"kind": "scan", "key": key0, "label": geo0.label, "nconf": nconf,
                "w": w_list, "disorder": kind, "seed_base": seed_base,
                "axes": axis_cfg,
                "model_sha": sha_file(ctx.build_dir / "model.json"),
                "code_sha": __import__("common").code_sha(),
                "points": [], "wall_s": 0.0}

    pts = _points(axes)
    done_pts = {p["index"]: p for p in data.get("points", [])}
    tasks = []
    for pi, point in enumerate(pts):
        prm = dict(model.params)
        ef = EF0
        fvals = {}
        for name, val in point["values"].items():
            knd = point["kinds"][name]
            if knd == "energy":
                if name not in ("EF", "E"):
                    raise SystemExit(f"energy axis {name!r} must be named EF (or E)")
                ef = float(val)
            elif knd == "field":
                fvals[name] = float(val)
            else:
                if name not in prm:
                    raise SystemExit(f"param axis {name!r} is not declared in hamiltonian.params")
                prm[name] = float(val)
        sub = model.with_params(**{k: v for k, v in prm.items() if k in model.params})
        # A field axis moves the compiled device, not the model: rebuild the geometry
        # with the point's flux.  The Peierls phase is the only field form this code
        # applies, so the rebuilt blocks are the whole effect.
        if fvals:
            flux = S.flux_per_plaquette(stretched_spec(sp, fvals))
            geo = D.Geometry(geo0.label, geo0.L, geo0.W, geo0.transverse_bc,
                             geo0.dims, flux=flux)
        else:
            flux = geo0.flux
            geo = geo0
        blocks = D.build_blocks(sub, geo)
        rec = done_pts.get(pi) or {"index": pi, "axes": point["values"], "EF": ef,
                                  "flux": float(flux),
                                  "params": {k: prm[k] for k in prm if k in model.params},
                                  "G": {f"{W:.6f}": [None] * nconf for W in w_list},
                                  "wall_s": 0.0}
        for wi, W in enumerate(w_list):
            arr = rec["G"][f"{W:.6f}"]
            for ci in range(nconf):
                if arr[ci] is None:
                    tasks.append((pi, wi, W, ci, ef, blocks))
        done_pts[pi] = rec

    t0 = time.time()
    if tasks:
        from joblib import Parallel, delayed

        def one(ef, blocks, W, seed):
            rng = np.random.default_rng(seed)
            fn = D.make_disorder(kind, float(W), rng, op)
            return g * float(rgf.transmission(blocks, ef, disorder=fn))

        from ensemble import bounded_jobs
        nj = bounded_jobs(jobs, len(tasks))
        vals = Parallel(n_jobs=nj, verbose=0)(
            delayed(one)(ef, blocks, W, seeds_for(seed_base, pi, wi, ci))
            for pi, wi, W, ci, ef, blocks in tasks)
        for (pi, wi, W, ci, ef, _), v in zip(tasks, vals):
            done_pts[pi]["G"][f"{W:.6f}"][ci] = v
    wall = time.time() - t0

    out = []
    for pi, rec in sorted(done_pts.items()):
        rows = []
        for W in w_list:
            arr = np.array([x for x in rec["G"][f"{W:.6f}"] if x is not None], dtype=float)
            row = {"W": float(W), "nconf": int(arr.size)}
            if arr.size >= 2:
                row.update(mean=float(arr.mean()), delta=float(arr.std(ddof=1)),
                           sem=float(arr.std(ddof=1) / np.sqrt(arr.size)),
                           dg_expect=dg_expect,
                           dg_rel=(float(arr.std(ddof=1)) / dg_expect if dg_expect else None))
            rows.append(row)
        rec["rows"] = rows
        rec["complete"] = all(r["nconf"] >= nconf for r in rows)
        rec["wall_s"] = wall
        out.append(rec)
    data["points"] = out
    data["wall_s"] = float(data.get("wall_s") or 0.0) + wall
    jdump(path, data)

    incomplete = [p["index"] for p in out if not p["complete"]]
    status = PASS if not incomplete else INCOMPLETE
    for p in out:
        ctx.log(f"point {p['index']} axes={p['axes']} EF={p['EF']}: " +
                ", ".join(f"W={r['W']:.2f} <G>={r.get('mean', float('nan')):.3f}"
                          for r in p["rows"]), tag="[scan] ")
    if status == PASS:
        import ledger
        ledger.append(ctx, "scan", {"file": str(path.relative_to(ctx.root)),
                                    "sha_scan": sha_file(path), "n_points": len(out),
                                    "n_w": len(w_list), "nconf": nconf,
                                    "wall_s": round(data["wall_s"], 2)})
    return status, data


def gate(ctx):
    """X1: a declared scan must be complete and use >= nconf_min configs."""
    cfg = load_axes(ctx)
    axes = cfg.get("axes") or []
    if not axes:
        return NA, "spec/axes.json declares no axes (single-point CASE)", {}
    data = jload(ctx.results_dir / "scan.json")
    if not data or not data.get("points"):
        return FAIL, "results/scan.json missing: run scripts/scan.py", {}
    thr = jload(ctx.spec("thresholds.json"), {}) or {}
    nmin = int(thr.get("nconf_min", 50))
    want = 1
    for a in axes:
        want *= len(a["values"])
    have = len(data["points"])
    if have != want:
        return FAIL, f"scan has {have} points, axes.json asks for {want}", {}
    cur_axes = [{"name": a["name"], "kind": a.get("kind", "param"),
                 "values": [float(v) for v in a["values"]]} for a in axes]
    if data.get("axes") != cur_axes:
        return FAIL, "scan.json was produced from different axis values/kind: rerun scan.py", {}
    thin = [(p["index"], min(r["nconf"] for r in p["rows"]))
            for p in data["points"] if min(r["nconf"] for r in p["rows"]) < nmin]
    if thin:
        return FAIL, f"scan points below nconf_min={nmin}: {thin[:5]}", {}
    cur = sha_file(ctx.build_dir / "model.json")
    if data.get("model_sha") != cur:
        return FAIL, "scan.json was produced from a different build/model.json", {}
    return PASS, (f"{have} points x {len(data['w'])} W x {data['nconf']} configs"), \
        {"n_points": have, "w": data["w"], "nconf": data["nconf"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="scan declared axes (EF / parameters)")
    ap.add_argument("--root", default=None)
    ap.add_argument("--nconf", type=int, default=None)
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--plot", action="store_true")
    args = ap.parse_args(argv)
    ctx = Ctx(args.root).require_spec()
    status, data = run(ctx, args.nconf, args.jobs, resume=not args.fresh)
    print(f"scan: {status}  {len(data.get('points') or [])} points")
    if args.plot and data.get("points"):
        import plots
        print(plots.scan(ctx, data))
    return 0 if status in (PASS, NA) else 1


if __name__ == "__main__":
    raise SystemExit(main())
