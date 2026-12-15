"""Single-shot transport solves: the clean limit and the T(E) sweep.

Two commands, both idempotent and both writing a fingerprinted result file:

    python3 scripts/solve.py clean --root CASE      # the gate that must pass first
    python3 scripts/solve.py sweep --root CASE      # T(E), N(E) on the declared grid

`clean` is not a formality.  In the ballistic limit Landauer gives
T = g * N_modes *exactly*, so a solver that fails this by more than
`thresholds.modecount_rel` is wrong, not merely inaccurate.  The check is
done twice: once at the requested grid and once on a grid twice as fine, so a
mode count that sits on a band edge (or a solver that miscounts evanescent
modes) cannot pass by accident.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import time

import numpy as np

from common import BLOCKED, Ctx, FAIL, INCOMPLETE, NA, PASS, jdump, jload, sha_file
import device as D
import ledger
import model as M
import rgf
import spec as S


def load_all(ctx):
    sp = S.load(ctx.root)
    model = M.Model.load(ctx.root)
    return sp, model


def build(ctx, sp=None, model=None):
    sp = sp or S.load(ctx.root)
    model = model or M.Model.load(ctx.root)
    geo = D.geometry_from_spec(sp)
    blocks = D.build_blocks(model, geo)
    return sp, model, geo, blocks


def _energies(sp, key="clean"):
    e = (sp.get("targets") or {}).get("energies") or {}
    grid = e.get("grid") or []
    if grid:
        return [float(x) for x in grid]
    return [float(e["EF"])]


def _count(blocks, model, E, nk):
    return rgf.count_modes(blocks.H0, blocks.V, E, p=blocks.p, a=model.a[0], nk=nk)


def count_for(blocks, model, E, nk):
    """(lead modes, device modes): different objects when the lead is a contact."""
    ld = getattr(blocks, "lead", None)
    if ld is None:
        c = _count(blocks, model, E, nk)
        return c, c
    lead = rgf.count_modes(ld["H0"], ld["V"], ld["EF"], p=blocks.p, a=model.a[0], nk=nk)
    dev = _count(blocks, model, E, nk)
    return lead, dev


def clean(ctx):
    sp, model = load_all(ctx)
    th = jload(ctx.spec("thresholds.json"), {})
    _, _, geo, blocks = build(ctx, sp, model)
    g = int(sp["basis"]["degeneracy"]["g"])
    nk = int(((sp.get("targets") or {}).get("ensemble") or {}).get("nk_modes", 401))
    ld = blocks.lead
    rows = []
    for E in _energies(sp):
        t0 = time.time()
        # T is what the *matrix* transmits; the reported conductance is g * T, where g
        # counts the degeneracy the spinor does not carry (1x1 band: g=2 for spin).
        # Keeping the two apart is what makes the ballistic identity meaningful: it
        # tests T = N_modes, and g cancels on both sides -- a wrong g cannot hide here,
        # it shows up later as a wrong <G> and delta G: deterministic G=g*T
        # gives Var(G)=g^2 Var(T), while independent block variances add separately.
        T_model = rgf.transmission(blocks, E)
        T = g * T_model
        c1, cdev = count_for(blocks, model, E, nk)
        c2, cdev2 = count_for(blocks, model, E, 2 * nk)     # grid-stability probe
        n, n2 = c1["n_modes"], c2["n_modes"]
        stable = abs(n - n2) <= th.get("mode_grid_stable", 0.01) * max(1.0, n)
        expect = g * n
        ratio = T / expect if expect > 0 else float("nan")
        floor = th.get("margin_floor", 1e-6)
        row = {"E": E, "T": T, "T_model": T_model, "n_modes": n, "n_modes_fine": n2,
               "n_modes_device": cdev["n_modes"], "g": g, "gN": expect, "T_over_gN": ratio,
               "margin_E": c1["margin_E"], "stable": bool(stable),
               "warn_band_edge": bool(c1["margin_E"] < th.get("band_edge_margin", 1e-3)),
               "eta": 0.0, "nk": nk, "wall_s": round(time.time() - t0, 3)}
        if ld is None:
            # lead == block 0: T = N_modes is an identity, so it can be a hard gate
            ok = (stable and c1["margin_E"] > floor
                  and abs(ratio - 1.0) <= th.get("modecount_rel", 2e-3))
        else:
            # A contact transmits at most min(N_lead, N_device) and loses to it by the
            # contact resistance.  The identity is gone; what survives is a bound, and
            # the certificate moves to the independent backend (gate K1b).
            bound = min(n, cdev["n_modes"])
            row["n_modes_bound"] = bound
            row["n_modes_device_fine"] = cdev2["n_modes"]
            row["contact_rel"] = (T_model / bound) if bound > 0 else float("nan")
            row["contact_cost"] = (1.0 - row["contact_rel"]) if bound > 0 else float("nan")
            row["e_lead"] = float(ld["EF"])
            row["step"] = float(ld["EF"]) - float(E)
            ok = (stable and c1["margin_E"] > floor and bound > 0
                  and 0.0 < T_model <= bound * (1.0 + th.get("modecount_rel", 2e-3)))
        row["verdict"] = PASS if ok else FAIL
        rows.append(row)
    status = PASS if all(r["verdict"] == PASS for r in rows) else FAIL
    lead_info = None if ld is None else {
        "mode": "separate", "EF": float(ld["EF"]), "coupling": ld["Vc_source"],
        "anisotropy": ld["anisotropy"],
        "identity": "T <= min(N_lead, N_device); T = N_modes does not apply",
        "gate": "K1 is NA for this CASE; K1b (bound + backend) is mandatory"}
    out = {"kind": "clean", "status": status, "geometry": geo.to_json(),
           "lead": lead_info,
           "code_sha": ctx_code(), "model_sha": sha_file(ctx.build_dir / "model.json"),
           "thresholds_sha": sha_file(ctx.spec("thresholds.json")),
           "rows": rows, "time": time.strftime("%Y-%m-%dT%H:%M:%S")}
    jdump(ctx.results_dir / "clean.json", out)
    ledger.append(ctx, "result", {"result": "clean", "status": status,
                                  "gN": {f"{r['E']:.6f}": r["T_over_gN"] for r in rows}})
    ctx.log(f"clean: {status} " + ", ".join(f"E={r['E']:.3f} T/gN={r['T_over_gN']:.6f}" for r in rows),
            tag="[solve] ")
    return status, out


def sweep(ctx):
    sp, model = load_all(ctx)
    th = jload(ctx.spec("thresholds.json"), {})
    _, _, geo, blocks = build(ctx, sp, model)
    g = int(sp["basis"]["degeneracy"]["g"])
    E0 = float(sp["targets"]["energies"]["EF"])
    grid = (sp["targets"]["energies"].get("grid")
            or list(np.round(np.linspace(E0 - 0.2, E0 + 0.2, 41), 6)))
    nk = int((sp["targets"].get("ensemble") or {}).get("nk_modes", 401))
    rows = []
    for E in grid:
        T = rgf.transmission(blocks, float(E))
        c = _count(blocks, model, float(E), nk)
        rows.append({"E": float(E), "T": T, "G": g * T, "n_modes": c["n_modes"],
                     "margin_E": c["margin_E"], "g": g})
    out = {"kind": "te", "geometry": geo.to_json(), "rows": rows,
           "code_sha": ctx_code(), "model_sha": sha_file(ctx.build_dir / "model.json"),
           "time": time.strftime("%Y-%m-%dT%H:%M:%S")}
    jdump(ctx.results_dir / "te.json", out)
    ledger.append(ctx, "result", {"result": "te", "n_points": len(rows)})
    ctx.log(f"sweep: {len(rows)} points", tag="[solve] ")
    return PASS, out


def ctx_code():
    from common import code_sha
    return code_sha()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("clean", "sweep", "info"))
    ap.add_argument("--root", default=None)
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    if a.command == "info":
        sp, model, geo, blocks = build(ctx)
        info = {"dim": model.dim, "dims": model.dims, "a": model.a,
                "max_range": model.max_range(), "p": blocks.p,
                "n_blocks": blocks.n_blocks, "L": geo.L, "W": geo.W,
                "nnz_H0": int(blocks.H0.nnz), "nnz_V": int(blocks.V.nnz),
                "model_sha": sha_file(ctx.build_dir / "model.json")}
        import json
        print(json.dumps(info, indent=2, default=str))
        return 0
    status, out = clean(ctx) if a.command == "clean" else sweep(ctx)
    print(f"{a.command}: {status}")
    return 0 if status == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
