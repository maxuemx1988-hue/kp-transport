"""Localization length xi(W) by the transfer-matrix (Lyapunov) method.

Why this exists next to `stats.py plateau`: a plateau in <G> can be a real
disorder plateau or the last gasp of a localized system before the modes die
(G ~ exp(-L/xi)). `xi` distinguishes them without any fitting: if L >> xi the
plateau is a localization artefact, however flat it looks.

Method: for the block chain, (H_b - E) psi_b + V psi_{b+1} + V^dag psi_{b-1} = 0
gives the transfer matrix

    T_b = [[V^-1 (E - H_b), -V^-1 V^dag], [I, 0]]

Accumulating T_b with QR and summing log|R_jj| gives the Lyapunov exponents
gamma_j; xi_j = 1/gamma_j (in blocks), xi = max_j xi_j is what limits transport.
Units: printed in lattice sites (blocks * p * a).
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import json
import time

import numpy as np
import scipy.linalg as sla

import device as D
import spec as S
from common import Ctx, FAIL, NA, PASS, jdump, jload, sha_file
from model import Model


def lyapunov(blocks, E, disorder=None, n_block=60, seed=0):
    """Smallest Lyapunov exponent (largest xi) of a block chain, in cells."""
    N = blocks.N
    V = np.asarray(blocks.V.todense(), dtype=complex)
    Vinv = np.linalg.inv(V)
    Vd = V.conj().T
    Q = np.eye(2 * N, dtype=complex)
    acc = np.zeros(2 * N)
    n_step = 0
    gen = blocks.onsite_by_block(disorder)
    for _ in range(n_block):
        for Hb in gen:
            A = np.asarray(Hb.todense(), dtype=complex)
            T = np.block([[Vinv @ (E * np.eye(N) - A), -Vinv @ Vd],
                          [np.eye(N), np.zeros((N, N), dtype=complex)]])
            Q, R = sla.qr(T @ Q)
            d = np.abs(np.diag(R))
            d[d < 1e-300] = 1e-300
            acc += np.log(d)
            n_step += 1
    gamma = acc / max(n_step, 1)
    # one exponent per mode and its reciprocal partner; the physical ones are the
    # N largest gamma (the others are -gamma by symplecticity of the transfer step)
    g = np.sort(gamma)[::-1][:N]
    g = np.maximum(g, 1e-12)
    xi = 1.0 / g
    return {"xi_min_cells": float(np.max(xi)), "xi_mean_cells": float(np.mean(xi)),
            "gamma": g.tolist(), "n_step": n_step}


def collect(ctx: Ctx, w_list=None, nconf=None, n_block=60, jobs=1):
    sp = S.load(ctx.root)
    model = Model.load(ctx.root)
    geo0 = D.geometry_from_spec(sp)
    th = jload(ctx.spec("thresholds.json"), {}) or {}
    op = S.operators(sp)
    a = sp["lattice"]["a"]
    a = float(a[0]) if isinstance(a, (list, tuple)) else float(a)
    tgt = sp["targets"]
    EF = float(tgt["energies"]["EF"])
    cfg = tgt.get("localization") or {}
    nconf = int(nconf or cfg.get("nconf", tgt["ensemble"]["nconf"] // 4 or 10))
    kind = cfg.get("disorder", "scalar")
    if w_list is None:
        w_list = cfg.get("w") or list(tgt["w_grid"])[-3:]
    seed_base = int(tgt.get("seed", 0)) + 101
    rows = []
    for wi, W in enumerate(w_list):
        geo = D.Geometry(geo0.label, geo0.L * cfg.get("length_factor", 4),
                         geo0.W, geo0.transverse_bc, geo0.dims, geo0.flux)
        blocks = D.build_blocks(model, geo)
        gam = []
        for ci in range(int(nconf)):
            rng = np.random.default_rng(seed_base + 7919 * wi + ci)
            fn = D.make_disorder(kind, float(W), rng, op)
            xi_c = lyapunov(blocks, EF, fn, n_block)["xi_min_cells"]
            gam.append(1.0 / max(xi_c, 1e-12))
        # xi is exponentially distributed, so average the exponent (self-averaging),
        # never xi itself: one resonant config would otherwise dominate the mean
        gam = np.asarray(gam, dtype=float)
        g_mean = float(gam.mean())
        xi_cells = 1.0 / g_mean if g_mean > 1e-9 else float("inf")
        site = blocks.p * a
        rows.append({"W": float(W), "nconf": int(nconf),
                     "gamma_min": g_mean,
                     "gamma_sem": float(gam.std() / np.sqrt(len(gam))),
                     "xi_min_cells": float(xi_cells),
                     "xi_median_cells": float(1.0 / np.median(gam)),
                     "xi_min_sites": float(xi_cells) * site,
                     "L_chain_cells": blocks.n_blocks,
                     # the *device* length matters for "is the plateau a metal",
                     # not the long chain used to estimate xi
                     "L_cells": int(geo0.L),
                     "L_over_xi": float(geo0.L / max(xi_cells, 1e-12))})
    return {"kind": "localization", "EF": EF, "disorder": kind, "nconf": int(nconf),
            "n_block": int(n_block), "length_factor": cfg.get("length_factor", 4),
            "rows": rows, "model_sha": sha_file(ctx.build_dir / "model.json"),
            "code_sha": sha_file(__import__("common").HERE / "localization.py"),
            "time": time.strftime("%Y-%m-%dT%H:%M:%S")}


def gate(ctx: Ctx):
    """L1: if localization is enabled, the plateau must not be L >> xi."""
    sp = S.load(ctx.root)
    cfg = (sp.get("targets") or {}).get("localization") or {}
    if not cfg.get("enabled"):
        return NA, "targets.localization.enabled = false (xi not requested)", {}
    data = jload(ctx.results_dir / "localization.json")
    if data is None:
        return FAIL, "results/localization.json missing: run scripts/localization.py", {}
    cur = sha_file(ctx.build_dir / "model.json")
    if data.get("model_sha") != cur:
        return FAIL, "localization.json was computed from a different build/model.json", {}
    thr = jload(ctx.spec("thresholds.json"), {}) or {}
    safe = float(thr.get("localization_safe", 0.5))
    bad = [r for r in data["rows"] if r["L_over_xi"] > safe]
    if bad:
        return FAIL, ("L/xi > %.2f at W=%s: the 'plateau' is the tail of a localized "
                      "system, not a metal" % (safe, [r["W"] for r in bad])), \
            {"rows": [(r["W"], round(r["L_over_xi"], 3)) for r in bad]}
    return PASS, ("max L/xi = %.3f (<= %.2f) at W=%s" %
                  (max(r["L_over_xi"] for r in data["rows"]), safe,
                   [r["W"] for r in data["rows"]])), \
        {"rows": [(r["W"], round(r["L_over_xi"], 3)) for r in data["rows"]]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="localization length xi(W) by transfer matrices")
    ap.add_argument("--root", default=None)
    ap.add_argument("--w", type=float, nargs="*", default=None)
    ap.add_argument("--nconf", type=int, default=None)
    ap.add_argument("--n-block", type=int, default=60)
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--plot", action="store_true")
    args = ap.parse_args(argv)
    ctx = Ctx(args.root).require_spec()
    res = collect(ctx, args.w, args.nconf, args.n_block, args.jobs)
    jdump(ctx.results_dir / "localization.json", res)
    __import__("ledger").append(ctx, "localization", {"file": "results/localization.json"})
    print("localization: " + ", ".join(
        f"W={r['W']:.2f} xi={r['xi_min_sites']:.2f} sites L/xi={r['L_over_xi']:.2f}"
        for r in res["rows"]))
    if args.plot:
        import plots
        print(plots.localization(ctx, res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
