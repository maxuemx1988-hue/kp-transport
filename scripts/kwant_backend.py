"""Second opinion: the same device in Kwant, compared with the RGF solver.

The point is not that Kwant is better; it is that two independent mode-decomposition
implementations must agree to `backend_rel` on the *clean* system.  A disagreement
means one of the two is wrong about something (a lead self-energy, a hopping
convention, a spinor ordering), which is exactly the class of bug that produces
plausible-looking conductance curves.

If Kwant cannot be imported the result is BLOCKED_ENV, not FAIL and not a silent
skip: an environment problem is not evidence about the physics (and gate Q1 is
declared optional in scripts/audit.py).

    python3 scripts/kwant_backend.py --root . [--E 0.8]
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse

import numpy as np

import device as D
import model as M
import rgf as R
import spec as S
from common import BLOCKED, Ctx, jdump, jload

NOTE = ("kwant 1.5.0 was built against numpy 1.x; with numpy>=2 the import dies with "
        "'numpy.dtype size changed ... Expected 96 ... got 88'. Workaround used here: "
        "PYTHONPATH=<dir with numpy-1.26> python3 scripts/kwant_backend.py")


def _material(model, p=None):
    """(onsite matrix, {R: hopping matrix}) of one model, in kwant's flat-site form."""
    terms = {tuple(int(x) for x in r): m for r, m in model.onsite_and_hoppings(p)}
    onsite = np.zeros((model.dim, model.dim), complex)
    hops = {}
    for r, mat in terms.items():
        if r == (0,) * len(r):
            onsite += mat
        else:
            hops[r] = mat
    if any(abs(r[0]) > 1 for r in hops):
        raise SystemExit("only nearest-neighbour x couplings are supported by this backend")
    return onsite, hops


def _kwant_builder(kw, lat, model, geo, p=None):
    """Finite device L x W with the model's onsite and range-1 x-hoppings."""
    onsite, hops = _material(model, p)
    b = kw.Builder()
    Wd = geo.n_transverse          # sites across, i.e. the product of the transverse extents
    for x in range(geo.L):
        for y in range(Wd):
            b[lat(x, y)] = onsite
    for x in range(geo.L):
        for y in range(Wd):
            for r, mat in hops.items():
                tgt = (x + r[0], y + (r[1] if len(r) > 1 else 0))
                if not (0 <= tgt[0] < geo.L and 0 <= tgt[1] < Wd):
                    continue
                if tgt <= (x, y):
                    continue
                b[lat(x, y), lat(*tgt)] = mat
    return b, onsite, hops, Wd


def _kwant_lead(kw, lat, onsite, hops, geo):
    sym = kw.TranslationalSymmetry(lat.vec((1, 0)))
    lead = kw.Builder(sym)
    Wt = geo.n_transverse
    for y in range(Wt):
        lead[lat(0, y)] = onsite
    for y in range(Wt):
        for r, mat in hops.items():
            dy = r[1] if len(r) > 1 else 0
            if r[0] == 0:                       # within the unit cell of the lead
                tgt = (0, y + dy)
                if 0 <= tgt[1] < Wt and tgt > (0, y):
                    lead[lat(0, y), lat(*tgt)] = mat
            elif r[0] == 1:                     # hopping into the next unit cell
                tgt = (1, y + dy)
                if 0 <= tgt[1] < Wt:
                    lead[lat(0, y), lat(*tgt)] = mat
    return lead


def run(ctx, E=None, params=None):
    sp = S.load(ctx.root)
    geo = D.geometry_from_spec(sp)
    EF = float(E if E is not None else sp["targets"]["energies"]["EF"])
    out = {"kind": "backend", "EF": EF, "geometry": geo.to_json(), "note": NOTE}
    # the home-grown number first, so the comparison exists even if kwant is broken
    m = M.Model.load(ctx.root)
    blocks = D.build_blocks(m, geo)
    # Kwant's scattering matrix is evaluated on the real energy axis. Match
    # that clean-reference limit instead of comparing it with RGF absorption.
    T_ref = float(R.transmission(blocks, EF, eta=0.0))
    nk = int(sp["targets"]["ensemble"]["nk_modes"])
    a_raw = sp["lattice"]["a"]
    a = np.array([a_raw] * 2 if np.isscalar(a_raw) else a_raw, dtype=float)
    lead = blocks.lead
    E_lead = EF if lead is None else float(lead["EF"])
    # the modes that cap the transmission are the *lead's*, at the lead's Fermi level
    n_ref = int(round(R.count_modes(blocks.H0, blocks.V, EF, p=blocks.p, a=float(a[0]),
                                   nk=nk)["n_modes"]))
    n_dev = n_ref
    if lead is not None:
        n_ref = int(round(R.count_modes(lead["H0"], lead["V"], E_lead, p=blocks.p,
                                        a=float(a[0]), nk=nk)["n_modes"]))
        n_dev = int(round(R.count_modes(blocks.H0, blocks.V, EF, p=blocks.p,
                                        a=float(a[0]), nk=nk)["n_modes"]))
    g = int(sp["basis"]["degeneracy"]["g"])
    out.update(T_rgf=T_ref, eta_rgf=0.0, eta_kwant=0.0,
               g=g, n_modes=n_ref, n_modes_device=n_dev, E_lead=E_lead,
               lead_mode=(None if lead is None else "separate"),
               T_over_gN=T_ref / max(1, g * n_ref))
    try:
        import kwant as kw
        import kwant.solvers.default  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        out.update(status=BLOCKED, detail=f"kwant import failed: {type(exc).__name__}: {exc}")
        jdump(ctx.results_dir / "backend.json", out)
        __import__("ledger").append(ctx, "backend", {"file": "results/backend.json", "status": out["status"]})
        ctx.log(f"backend: BLOCKED (kwant import: {type(exc).__name__})", tag="[backend] ")
        return out
    if len(a) != 2 or len(np.atleast_1d(geo.W)) != 1:
        out.update(status=BLOCKED, detail="this backend only knows 2D devices")
        jdump(ctx.results_dir / "backend.json", out)
        __import__("ledger").append(ctx, "backend", {"file": "results/backend.json", "status": out["status"]})
        return out
    lat = kw.lattice.general([(a[0], 0.0), (0.0, a[1])], norbs=m.dim)
    sysb, onsite, hops, _ = _kwant_builder(kw, lat, m, geo, params)
    if lead is None:
        kl = _kwant_lead(kw, lat, onsite, hops, geo)
    else:
        # A different lead material: build its own onsite/hoppings.  A different lead
        # *Fermi level* is exact as a shift of the lead's onsite, using
        #   (E - H - S(E_L))^-1 = (E_L - (H + E - E_L) - S(E_L))^-1,
        # i.e. evaluate the lead at E_L, or shift it by dE and evaluate everything at E.
        # kwant's smatrix takes a single energy for the whole system, so the shift is
        # the only exact way to say "the contact is at another Fermi level".
        l_on, l_hop = _material(m.lead_model, params)
        dE = EF - E_lead
        l_on = l_on + dE * np.eye(m.lead_model.dim)
        out["lead_onsite_shift_eV"] = float(dE)
        kl = _kwant_lead(kw, lat, l_on, l_hop, geo)
    sysb.attach_lead(kl)
    sysb.attach_lead(kl.reversed())
    fsys = sysb.finalized()
    sm = kw.smatrix(fsys, EF, check_hermiticity=True)
    T_kw = float(sm.transmission(1, 0))
    rel = abs(T_kw - T_ref) / max(abs(T_ref), 1e-12)
    th = jload(ctx.spec("thresholds.json"), {})
    lim = float(th.get("backend_rel", 1e-6))
    out.update(status="PASS" if rel <= lim else "FAIL", T_kwant=T_kw, rel_diff=rel,
               limit=lim, n_sites=len(fsys.sites),
               coupling_note=(None if lead is None else
                              "kwant takes the interface hopping from the central region's "
                              "boundary, i.e. leads.coupling: device"))
    import reference_evidence
    unitarity = float(np.linalg.norm(sm.data.conj().T @ sm.data - np.eye(sm.data.shape[1]), ord=np.inf))
    out['reference_provenance'] = reference_evidence.kwant_reference(
        R.transmission, kw.solvers.default.smatrix, unitarity, lim)
    provenance_errors = reference_evidence.validate(out['reference_provenance'], require_independent=True)
    if provenance_errors:
        out['status'] = 'FAIL'
        out['reference_errors'] = provenance_errors
    jdump(ctx.results_dir / "backend.json", out)
    __import__("ledger").append(ctx, "backend", {"file": "results/backend.json", "status": out["status"]})
    ctx.log(f"backend: kwant T={T_kw:.9f} vs rgf {T_ref:.9f} (rel {rel:.2e})", tag="[backend] ")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None)
    ap.add_argument("--E", type=float, default=None)
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    out = run(ctx, a.E)
    print(f"backend: {out['status']}")
    for k in ("T_rgf", "T_kwant", "rel_diff", "detail", "note"):
        if k in out:
            print(f"  {k}: {out[k]}")
    return 0 if out["status"] in ("PASS", BLOCKED) else 1


if __name__ == "__main__":
    raise SystemExit(main())
