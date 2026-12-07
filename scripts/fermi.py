"""Fermi surface / density of states preview, and the checks it enables.

`solve.py clean` answers "how many channels at EF" for the *strip you built*.
This script answers it for the *bulk*: it diagonalises H(k) on a k-grid, so you
can see before any transport run whether EF sits in a band (and how), and
whether the Fermi surface is a circle (2D metal, UCF with beta from symmetry),
a long thin ellipse (quasi-1D, plateau behaviour) or absent (EF in a gap: the
run would be pointless).

Outputs `results/fermi.json` and, with --plot, figures/dos.png +
figures/fermi_surface.png. Gate M1 (stage build) requires this preview to exist
and to agree with the compiled model for every dimension (1D, 2D, 3D); it is NA
when `targets.fermi.enabled` is false.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import json
import time

import numpy as np

import device as D
import spec as S
from common import Ctx, FAIL, NA, PASS, jdump, sha_file
from model import Model

# A 3D k-grid costs nk^3 diagonalisations, so the 1D/2D default is far too big there.
NK_DEFAULT = 121
NK_DEFAULT_3D = 41


def _grid(dims, a, nk):
    """k-grid over the first BZ, one linspace per lattice direction."""
    ks = [np.linspace(-np.pi / a[i], np.pi / a[i], nk, endpoint=False) for i in range(dims)]
    return ks, [k.size for k in ks]


def bands(model: Model, dims: int, a: list, nk: int):
    ks, shape = _grid(dims, a, nk)
    E = np.empty(tuple(shape) + (model.dim,))
    if dims == 1:
        for i, kx in enumerate(ks[0]):
            E[i] = np.linalg.eigvalsh(model.h([kx]))
    elif dims == 2:
        for i, kx in enumerate(ks[0]):
            for j, ky in enumerate(ks[1]):
                E[i, j] = np.linalg.eigvalsh(model.h([kx, ky]))
    else:
        for i, kx in enumerate(ks[0]):
            for j, ky in enumerate(ks[1]):
                for l, kz in enumerate(ks[2]):
                    E[i, j, l] = np.linalg.eigvalsh(model.h([kx, ky, kz]))
    return ks, E


def dos(E, grid_E, sigma):
    """Gaussian-broadened density of states per cell (states / energy)."""
    nk_tot = int(np.prod(E.shape[:-1]))
    out = np.zeros_like(grid_E)
    flat = E.reshape(-1, E.shape[-1])
    for b in range(flat.shape[1]):
        d = (grid_E[:, None] - flat[:, b][None, :]) / sigma
        out += np.exp(-0.5 * d * d).sum(axis=1) / (sigma * np.sqrt(2 * np.pi))
    return out / nk_tot


def fermi_surface(E, ks, EF, a):
    """Zero-crossings of (E - EF) on the grid, with the local Fermi velocity.

    Returns the per-band crossing points, the gradient-normalised FS length, the
    anisotropy of the velocity measure and the number of connected sheets.
    """
    dims = len(ks)
    bands = E.shape[-1]
    pts = []          # (band, k_point..., |grad E|)
    seg = 0.0         # 2D Fermi-surface length, Int dS/|grad E|
    surf = 0.0        # 3D Fermi-surface area, Int |grad E| delta(E-EF) dV
    dk = [(np.diff(np.append(x, x[0] + (x[1] - x[0])))) for x in ks]
    for b in range(bands):
        Eb = E[..., b]
        f = Eb - EF
        grads = []
        for ax in range(dims):
            g = np.gradient(Eb, ks[ax], axis=ax)
            grads.append(g)
        if dims == 1:
            n = f.shape[0]
            for i in range(n):
                j = (i + 1) % n
                if f[i] == 0 or f[i] * f[j] < 0:
                    w = abs(f[i]) / (abs(f[i]) + abs(f[j]) + 1e-300)
                    kp = ks[0][i] + w * (ks[0][j] - ks[0][i])
                    gp = abs(grads[0][i] * (1 - w) + grads[0][j] * w)
                    pts.append([b, float(kp), float(gp)])
        elif dims == 2:
            nx, ny = f.shape
            for i in range(nx):
                for j in range(ny):
                    i2, j2 = (i + 1) % nx, j
                    if f[i, j] * f[i2, j2] < 0:
                        w = abs(f[i, j]) / (abs(f[i, j]) + abs(f[i2, j2]))
                        kx = ks[0][i] + w * (ks[0][i2] - ks[0][i]) if i2 != i else ks[0][i]
                        gp = np.hypot(grads[0][i, j], grads[1][i, j])
                        pts.append([b, float(kx), float(ks[1][j]), float(gp)])
                        seg += abs(dk[1][j]) / max(gp, 1e-12)
                    i2, j2 = i, (j + 1) % ny
                    if f[i, j] * f[i2, j2] < 0:
                        w = abs(f[i, j]) / (abs(f[i, j]) + abs(f[i2, j2]))
                        ky = ks[1][j] + w * (ks[1][j2] - ks[1][j]) if j2 != j else ks[1][j]
                        gp = np.hypot(grads[0][i, j], grads[1][i, j])
                        pts.append([b, float(ks[0][i]), float(ky), float(gp)])
                        seg += abs(dk[0][i]) / max(gp, 1e-12)
        else:
            nx, ny, nz = f.shape
            gm = np.sqrt(sum(g * g for g in grads))
            for ax in range(3):
                roll = np.roll(gm, -1, axis=ax)
                for cell in np.argwhere(f * np.roll(f, -1, axis=ax) < 0):
                    i0 = tuple(int(c) for c in cell)
                    i1 = list(i0)
                    i1[ax] = (i1[ax] + 1) % f.shape[ax]
                    i1 = tuple(i1)
                    fa, fb = f[i0], f[i1]
                    w = abs(fa) / (abs(fa) + abs(fb))
                    kpt = [ks[d][i0[d]] + (w * (ks[d][i1[d]] - ks[d][i0[d]]) if i1[d] != i0[d] else 0.0)
                           for d in range(3)]
                    pts.append([b] + [float(k) for k in kpt] +
                               [float(gm[i0] * (1 - w) + roll[i0] * w)])
            # coarea formula: A(EF) = Int |grad E| delta(E - EF) dV
            dV = float(np.prod([abs(np.mean(np.diff(k))) for k in ks]))
            dkbar = float(np.mean([abs(np.mean(np.diff(k))) for k in ks]))
            sig = max(float(gm.mean()) * dkbar * 2.0, 1e-12)
            gauss = np.exp(-0.5 * ((EF - Eb) / sig) ** 2) / (sig * np.sqrt(2 * np.pi))
            surf += float((gm * gauss).sum()) * dV
    out = {"n_points": len(pts)}
    if dims == 3:
        out["fs_length_over_2pi"] = None
        out["fs_area_over_4pi"] = surf / (4 * np.pi)
    else:
        out["fs_length_over_2pi"] = seg / (2 * np.pi)
    if not pts:
        out.update({"anisotropy": None, "kext_x": None, "kext_y": None, "kext_z": None,
                    "n_sheets": 0})
        return out
    arr = np.asarray(pts)
    w = 1.0 / np.maximum(arr[:, -1], 1e-12)
    if dims == 2:
        kx, ky = arr[:, 1], arr[:, 2]
        mx = (w * kx * kx).sum() / w.sum()
        my = (w * ky * ky).sum() / w.sum()
        out["anisotropy"] = float(np.sqrt(mx / max(my, 1e-30)))
        out["kext_x"] = float(np.ptp(kx))
        out["kext_y"] = float(np.ptp(ky))
        out["kext_z"] = None
    elif dims == 3:
        kx, ky, kz = arr[:, 1], arr[:, 2], arr[:, 3]
        m = [(w * k * k).sum() / w.sum() for k in (kx, ky, kz)]
        out["anisotropy"] = float(np.sqrt(max(m) / max(min(m), 1e-30)))
        out["kext_x"] = float(np.ptp(kx))
        out["kext_y"] = float(np.ptp(ky))
        out["kext_z"] = float(np.ptp(kz))
    else:
        out["anisotropy"] = None
        out["kext_x"] = float(np.ptp(arr[:, 1]))
        out["kext_y"] = None
        out["kext_z"] = None
    # sheets = connected clusters of crossing points (grid-neighbour adjacency)
    try:
        from scipy.spatial import cKDTree
        kd = cKDTree(arr[:, 1:1 + dims])
        pitch = float(np.mean([abs(np.mean(np.diff(k))) for k in ks]))
        pairs = kd.query_pairs(r=1.5 * pitch)
        parent = list(range(len(arr)))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for i, j in pairs:
            ri, rj = find(i), find(j)
            if ri != rj:
                parent[ri] = rj
        out["n_sheets"] = len({find(i) for i in range(len(arr))})
    except Exception:                                    # noqa: BLE001
        out["n_sheets"] = None
    return out


def collect(ctx: Ctx, nk: int = 121, sigma: float | None = None) -> dict:
    sp = S.load(ctx.root)
    model = Model.load(ctx.root)
    dims = int(sp["lattice"]["dims"])
    a = sp["lattice"]["a"]
    a = [float(x) for x in a] if isinstance(a, (list, tuple)) else [float(a)]
    a = (a * max(1, dims))[:max(1, dims)]
    EF = float(sp["targets"]["energies"]["EF"])
    fcfg = (sp["targets"].get("fermi") or {})
    sigma = float(sigma if sigma is not None else fcfg.get("dos_sigma", 0.02))
    ks, E = bands(model, dims, a, nk)
    lo, hi = float(E.min()), float(E.max())
    grid = np.linspace(lo - 4 * sigma, hi + 4 * sigma, 401)
    d = dos(E, grid, sigma)
    iEF = int(np.argmin(np.abs(grid - EF)))
    fs = fermi_surface(E, ks, EF, a)
    gap = (EF < lo) or (EF > hi)
    res = {
        "kind": "fermi", "dims": dims, "nk": nk, "sigma": sigma,
        "band_min": lo, "band_max": hi, "EF": EF, "EF_in_band": (not gap),
        "margin_to_edge": float(min(EF - lo, hi - EF)),
        "dos_EF": float(d[iEF]),
        "dos_peak": float(d.max()),
        "n_bands": int(model.dim),
        "n_sheets": fs["n_sheets"], "anisotropy": fs["anisotropy"],
        "fs_length_over_2pi": fs["fs_length_over_2pi"],
        "fs_area_over_4pi": fs.get("fs_area_over_4pi"),
        "kext_x": fs["kext_x"], "kext_y": fs["kext_y"], "kext_z": fs.get("kext_z"),
        "model_sha": sha_file(ctx.build_dir / "model.json"),
        "grid": {"E": grid.tolist(), "dos": d.tolist()},
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    if dims == 2:
        W = sp["targets"]["geometry"]["W"]
        W = W[0] if isinstance(W, (list, tuple)) else W
        # strip modes = transverse momenta j*pi/(W+1) inside the FS: the FS spans
        # ky in [-ky_max, ky_max], so the count is W*ky_max/pi = W*kext_y/(2*pi)
        res["n_modes_estimate"] = float(W * (fs["kext_y"] or 0.0) / (2 * np.pi))
    return res


def gate(ctx: Ctx):
    """M1: if a Fermi preview was produced it must be current and EF must be in a band."""
    sp = S.load(ctx.root)
    tgt = sp.get("targets") or {}
    cfg = tgt.get("fermi") or {}
    if cfg.get("enabled") is False:
        return NA, "targets.fermi.enabled = false (preview not requested)", {}
    data = json_load(ctx)
    if data is None:
        return FAIL, ("results/fermi.json missing: run scripts/fermi.py "
                      "(or set targets.fermi.enabled=false to skip deliberately)"), {}
    cur = sha_file(ctx.build_dir / "model.json")
    if data.get("model_sha") != cur:
        return FAIL, "fermi.json was computed from a different build/model.json", {}
    if not data.get("EF_in_band"):
        return FAIL, (f"EF={data['EF']} is outside the bands "
                      f"[{data['band_min']:.4f}, {data['band_max']:.4f}]: no modes"), {}
    thr = jload_thresholds(ctx)
    if data["margin_to_edge"] < thr.get("band_edge_margin", 1e-3):
        return FAIL, (f"EF is {data['margin_to_edge']:.2e} from a band edge "
                      f"(< {thr.get('band_edge_margin', 1e-3)}): the mode count is not stable"), {}
    return PASS, (f"EF in band, dos={data['dos_EF']:.3g}, "
                  f"sheets={data['n_sheets']}, anis={data['anisotropy']}"), \
        {"model_sha": cur, "n_sheets": data["n_sheets"]}


def json_load(ctx):
    import common
    return common.jload(ctx.results_dir / "fermi.json")


def jload_thresholds(ctx):
    import common
    return common.jload(ctx.spec("thresholds.json"), {}) or {}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fermi surface / DOS preview at EF")
    ap.add_argument("--root", default=None)
    ap.add_argument("--nk", type=int, default=121)
    ap.add_argument("--sigma", type=float, default=None)
    ap.add_argument("--plot", action="store_true")
    args = ap.parse_args(argv)
    ctx = Ctx(args.root).require_spec()
    # a 3D grid is nk^3: keep the 1D/2D default out of the 3D path
    nk = args.nk
    if nk == NK_DEFAULT and int(S.load(ctx.root)["lattice"]["dims"]) == 3:
        nk = NK_DEFAULT_3D
    res = collect(ctx, nk, args.sigma)
    jdump(ctx.results_dir / "fermi.json", res)
    __import__("ledger").append(ctx, "fermi", {"file": "results/fermi.json"})
    msg = (f"fermi: {'PASS' if res['EF_in_band'] else 'FAIL'}  "
           f"dims={res['dims']} nk={res['nk']} "
           f"bands=[{res['band_min']:.3f}, {res['band_max']:.3f}] EF={res['EF']} "
           f"dos(EF)={res['dos_EF']:.3g} sheets={res['n_sheets']} "
           f"anis={res['anisotropy'] if res['anisotropy'] is None else round(res['anisotropy'], 3)}")
    if res.get("n_modes_estimate"):
        msg += f" N~{res['n_modes_estimate']:.1f}"
    if res.get("fs_area_over_4pi"):
        msg += f" A_FS/4pi={res['fs_area_over_4pi']:.3f}"
    print(msg)
    if args.plot:
        import plots
        print(plots.fermi(ctx, res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
