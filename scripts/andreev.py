"""BdG transport: normal leads, superconducting centre, channel-resolved S-matrix.

`rgf.transmission` returns one number, Tr(t^dag t). For a BdG device that number
mixes two different processes (electron -> electron, electron -> hole), and the
Andreev signal lives in the *reflection* matrix. So this module builds the full
S-matrix in the lead-mode basis:

    t = sqrt(v_R) U_R^dag G_1B U_L sqrt(v_L)          (mode-basis transmission)
    r = Phi_L^dag g0 V (1 - G_11 Sigma_L)^-1 G_11 V^dag Phi_L   (reflection)

with Phi_L = U_L sqrt(v_L) flux-normalised, g0 = V^-dag Sigma_L V^-1 the
left-going surface propagator, and the leads *normal* (the pairing parameter is
set to zero) so that every lead mode is purely electron or purely hole. Then

    G(E) = (e^2/h) [ T_ee + T_eh + 2 T_he ],   T_he = Tr(r_eh^dag r_eh)

is the zero-bias BTK conductance. Two identities make the numbers trustworthy
and both are checked, not assumed:

  * trace identity:  Tr(t^dag t) == Tr(Gamma_L G_1B Gamma_R G_1B^dag)
  * unitarity:       Tr(r^dag r) + Tr(t^dag t) == number of lead modes

and one physical identity for an ideal interface: G(0) = 2 per channel (doubled
subgap conductance), which gate A1 checks when the spec says `ideal_interface`.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import time

import numpy as np
import device as D
import leads as L
import model as M
import rgf
import spec as S
from common import Ctx, FAIL, NA, PASS, jdump, jload, sha_file

# The identities are exact; what is left is dense-linear-algebra noise, so the
# tolerances scale with the number of open channels rather than being absolute.
TOL_TRACE = 1e-6
TOL_UNIT = 1e-5


def flux_basis(sigma, tol=1e-9):
    """Gamma = i(sigma - sigma^dag) = P P^dag: columns of P are the open channels."""
    gam = 1j * (sigma - sigma.conj().T)
    w, q = np.linalg.eigh(gam)
    keep = w > tol * max(1.0, float(np.max(np.abs(w), initial=0.0)))
    return q[:, keep] * np.sqrt(w[keep]), w[keep]
TOL_UNIT = 1e-6


def nambu_subspaces(spec) -> tuple[list[int], list[int]]:
    """Orbital indices of the particle and hole blocks (declared, not guessed)."""
    order = (spec["basis"] or {}).get("nambu_order") or {}
    p = order.get("particle")
    h = order.get("hole")
    dim = int(spec["basis"]["dim"])
    if not p or not h:
        raise SystemExit("basis.nambu_order {particle:[...], hole:[...]} is required for BdG "
                         "transport: the S-matrix is split by particle/hole, and guessing "
                         "the order would silently swap Andreev and normal transmission")
    if sorted(list(p) + list(h)) != list(range(dim)):
        raise SystemExit(f"basis.nambu_order must partition 0..{dim - 1}, got "
                         f"particle={p}, hole={h}")
    return list(p), list(h)


def _block_indices(orb_idx, dim, n_sites):
    """Orbital indices -> full block indices for every site of the block."""
    out = []
    for s in range(n_sites):
        out.extend(s * dim + int(o) for o in orb_idx)
    return np.array(out, dtype=int)


def smatrix(ctx, spec, model, geo, E, kind="scalar", disorder_strength=0.0, seed=0):
    """Full t and r in the normal-lead mode basis at energy E."""
    gap = ((spec["targets"].get("andreev") or {}).get("gap_param") or "Delta")
    if gap not in model.params:
        raise SystemExit(f"andreev.gap_param {gap!r} is not a parameter of hamiltonian.params")
    normal = model.with_params(**{gap: 0.0})
    blocks_n = D.build_blocks(normal, geo)          # leads: Delta = 0
    blocks_s = D.build_blocks(model, geo)           # centre: full BdG
    if blocks_n.N != blocks_s.N or blocks_n.V.shape != blocks_s.V.shape:
        raise SystemExit("normal and BdG blocks disagree in shape")
    H0 = np.asarray(blocks_n.H0.todense(), dtype=complex)
    V = np.asarray(blocks_n.V.todense(), dtype=complex)
    SL, SR = L.self_energies(H0, V, E)
    dis = None
    if disorder_strength:
        rng = np.random.default_rng(seed)
        dis = D.make_disorder(kind, float(disorder_strength), rng, S.operators(spec))
    G1B, G11, _ = rgf.green_1B(blocks_s, E, SL, SR, disorder=dis)

    FL, gL = flux_basis(SL)
    FR, gR = flux_basis(SR)
    if FL.shape[1] == 0:
        raise SystemExit(f"no propagating modes at E={E}: nothing to scatter")
    # The channel basis is the *flux operator* Gamma = i(Sigma - Sigma^dag), not the
    # raw QEP eigenvectors: those are not orthogonal in the plain inner product, so
    # writing t in them violates unitarity (a 4x error at dim>1).  Gamma is exactly
    # what rgf.transmission uses, and in its eigenbasis both identities hold:
    #   T = Tr(t^dag t) == Tr(Gamma_L G_1B Gamma_R G_1B^dag),  R + T = N.
    t = 1j * FR.conj().T @ G1B @ FL
    r = 1j * FL.conj().T @ G11 @ FL - np.eye(FL.shape[1])

    GL = 1j * (SL - SL.conj().T)
    GR = 1j * (SR - SR.conj().T)
    T_trace = float(np.real(np.trace(GL @ G1B @ GR @ G1B.conj().T)))
    T_mode = float(np.real(np.trace(t.conj().T @ t)))
    R_mode = float(np.real(np.trace(r.conj().T @ r)))
    n_mode = FL.shape[1]
    checks = {
        "trace_identity_abs": abs(T_mode - T_trace),
        "unitarity_abs": abs(R_mode + T_mode - n_mode),
        "n_modes": n_mode,
        "T_trace": T_trace,
        "T_mode": T_mode,
        "R_mode": R_mode,
    }
    return {"t": t, "r": r, "modes_L": FL, "modes_R": FR, "flux_L": gL, "flux_R": gR,
            "checks": checks, "SL": SL, "SR": SR, "G1B": G1B, "G11": G11}


def conductance(ctx, spec, model, geo, E, **kw):
    sm = smatrix(ctx, spec, model, geo, E, **kw)
    dim = model.dim
    n_sites = sm["G11"].shape[0] // dim
    p_orb, h_orb = nambu_subspaces(spec)
    p_idx = _block_indices(p_orb, dim, n_sites)
    h_idx = _block_indices(h_orb, dim, n_sites)

    def particle_weight(modes, idx):
        """Fraction of each channel's norm sitting on the particle orbitals."""
        return np.sum(np.abs(modes[idx, :]) ** 2, axis=0)

    def label(modes):
        wp = particle_weight(modes, p_idx)
        return wp > 0.5, wp                    # True: electron-like

    eL, wpL = label(sm["modes_L"])
    eR, wpR = label(sm["modes_R"])
    amb = [float(w) for w in np.concatenate([wpL, wpR]) if 0.1 < w < 0.9]
    t, r = sm["t"], sm["r"]
    # t: rows = right modes, columns = left modes; r: rows = left outgoing, cols = left incident
    T_ee = float(np.sum(np.abs(t[np.ix_(eR, eL)]) ** 2))
    T_eh = float(np.sum(np.abs(t[np.ix_(~eR, eL)]) ** 2))     # crossed Andreev
    T_he = float(np.sum(np.abs(r[np.ix_(~eL, eL)]) ** 2))     # Andreev reflection
    R_ee = float(np.sum(np.abs(r[np.ix_(eL, eL)]) ** 2))
    R_hh = float(np.sum(np.abs(r[np.ix_(~eL, ~eL)]) ** 2))
    T_hh = float(np.sum(np.abs(t[np.ix_(~eR, ~eL)]) ** 2))
    # current from an incident electron: forward flux = e[1 - R_ee + R_he], so with
    # unitarity (1 = R_ee + R_he + T_ee + T_eh) this is e[T_ee + T_eh + 2 R_he]:
    # the Andreev term counts twice, because a reflected hole transfers charge 2e.
    G = T_ee + T_eh + 2.0 * T_he
    return {"E": float(E), "G": G, "ambiguous_channels": amb, "T_ee": T_ee, "T_he": T_he, "T_eh": T_eh,
            "T_hh": T_hh, "R_ee": R_ee, "R_hh": R_hh,
            "andreev_fraction": (T_he / G if G else None),
            "n_modes": sm["checks"]["n_modes"],
            "n_particle_L": int(eL.sum()), "n_hole_L": int((~eL).sum()),
            "checks": sm["checks"]}


def collect(ctx, energies=None):
    sp = S.load(ctx.root)
    model = M.Model.load(ctx.root)
    geo = D.geometry_from_spec(sp)
    cfg = (sp["targets"].get("andreev") or {})
    gap = cfg.get("gap_param", "Delta")
    if energies is None:
        dgap = abs(float(model.params.get(gap, 0.0)))
        energies = cfg.get("E") or [0.0, 0.25 * dgap, 0.5 * dgap, 0.9 * dgap]
    rows = [conductance(ctx, sp, model, geo, float(E)) for E in energies]
    ok = all(r["checks"]["trace_identity_abs"] < TOL_TRACE * max(1, r["checks"]["n_modes"])
             and r["checks"]["unitarity_abs"] < TOL_UNIT * max(1, r["checks"]["n_modes"])
             for r in rows)
    return {"kind": "andreev", "gap_param": gap, "gap": abs(float(model.params.get(gap, 0.0))),
            "rows": rows, "checks_ok": bool(ok),
            "model_sha": sha_file(ctx.build_dir / "model.json"),
            "code_sha": sha_file(__import__("common").HERE / "andreev.py"),
            "time": time.strftime("%Y-%m-%dT%H:%M:%S")}


def gate(ctx):
    """A1: BdG devices must have a channel-resolved conductance whose S-matrix is unitary."""
    sp = S.load(ctx.root)
    fac = (sp["basis"].get("factors") or {})
    cfg = (sp["targets"].get("andreev") or {})
    if not fac.get("nambu"):
        return NA, "not a BdG basis (factors.nambu = false)", {}
    if cfg.get("enabled") is False:
        has_pairing = any(t.get("class") == "pairing" for t in (sp["hamiltonian"].get("terms") or []))
        if has_pairing:
            return FAIL, ("BdG basis with a class=pairing term but targets.andreev.enabled = "
                          "false: the normal-state T is not the superconducting conductance. "
                          "Enable the Andreev analysis and run scripts/andreev.py, or remove "
                          "the pairing term (a superconducting claim needs this number)"), {}
        return NA, "targets.andreev.enabled = false", {}
    data = jload(ctx.results_dir / "andreev.json")
    if data is None:
        return FAIL, "results/andreev.json missing: run scripts/andreev.py", {}
    cur = sha_file(ctx.build_dir / "model.json")
    if data.get("model_sha") != cur:
        return FAIL, "andreev.json was produced from a different build/model.json", {}
    if not data.get("checks_ok"):
        bad = [(r["E"], r["checks"]["trace_identity_abs"], r["checks"]["unitarity_abs"])
               for r in data["rows"]]
        return FAIL, f"S-matrix self-checks failed (trace identity / unitarity): {bad[:3]}", {}
    amb = [r["E"] for r in data["rows"] if r.get("ambiguous_channels")]
    if amb:
        return FAIL, (f"channels that are neither electron nor hole at E={amb[:3]}: the "
                      f"particle/hole split of the conductance is undefined"), {}
    if not cfg.get("ideal_interface"):
        return PASS, f"{len(data['rows'])} energies, unitary, T_he recorded", {}
    r0 = next((r for r in data["rows"] if abs(r["E"]) < 1e-12), None)
    if r0 is None:
        return FAIL, "ideal_interface needs E=0 in targets.andreev.E", {}
    if r0["n_particle_L"] == 0:
        return FAIL, "no particle channel at E=0", {}
    ratio = r0["G"] / r0["n_particle_L"]
    thr = float(jload(ctx.spec("thresholds.json"), {}).get("andreev_double_rel", 0.10))
    detail = {"ratio": ratio, "n_particle": r0["n_particle_L"],
              "normal_reflection_per_channel": r0["R_ee"] / r0["n_particle_L"]}
    if abs(ratio - 2.0) > thr * 2.0:
        return FAIL, (f"G(0)/N_particle = {ratio:.3f}, expected 2 (doubled subgap "
                      f"conductance for an ideal interface): normal reflection "
                      f"{detail['normal_reflection_per_channel']:.3f} per channel"), detail
    return PASS, (f"G(0)/N = {ratio:.3f} (ideal interface: 2; normal reflection "
                  f"{detail['normal_reflection_per_channel']:.3f}/channel)"), detail


def main(argv=None):
    ap = argparse.ArgumentParser(description="BdG: channel-resolved Andreev conductance")
    ap.add_argument("--root", default=None)
    ap.add_argument("--E", type=float, nargs="*", default=None)
    args = ap.parse_args(argv)
    ctx = Ctx(args.root).require_spec()
    res = collect(ctx, args.E)
    if not res["rows"]:
        print("andreev: NA  (no energies)")
        return 0
    jdump(ctx.results_dir / "andreev.json", res)
    __import__("ledger").append(ctx, "andreev", {"file": "results/andreev.json"})
    print("andreev: " + ("PASS" if res["checks_ok"] else "FAIL") + "  " + ", ".join(
        f"E={r['E']:+.3f} G={r['G']:.3f} (T_ee={r['T_ee']:.3f} T_he={r['T_he']:.3f})"
        for r in res["rows"]))
    print("  checks: max|T_mode-T_trace|=%.1e  max|R+T-N|=%.1e" % (
        max(r["checks"]["trace_identity_abs"] for r in res["rows"]),
        max(r["checks"]["unitarity_abs"] for r in res["rows"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
