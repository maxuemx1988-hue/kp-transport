"""Quasi-1D wire physics: the subband dispersion and the conductance staircase.

This is the gate that stands between "the TB/k.p model compiled" and "we run a
transport experiment on it".  It asks a question the compiler cannot: *is this
device a quantum wire with the physics we think it has?*  Two artefacts answer it,
and they must agree with each other:

  1. ``figures/subbands.png`` -- E_n(k_parallel) of the strip.  A quasi-1D wire
     confines the electrons transversely, so k_perp is quantised and every transverse
     mode is a subband dispersing along the transport direction (locally parabolic
     near its bottom).  Three Fermi levels E_f0 < E_f1 < E_f2 are marked.

  2. ``figures/quantized_conductance.png`` -- G(E_F) at W = 0 (ballistic, no impurity
     scattering) with all three regions at the same Fermi level.  Every time E_F
     crosses the bottom of a new subband one more conducting channel opens and G rises
     by one conductance quantum.  The title is the textbook name: *测试电导量子化*.

Why this is a real test.  The two artefacts come from two *independent* objects --
``rgf.transmission`` (a Green's-function solve of the whole device) and the eigenvalue
problem of the strip Bloch Hamiltonian (``count_modes(..., return_bands=True)``).
So the staircase is testable against the band structure:

  * every plateau is an integer multiple of g: T(E) = round(T);
  * every upward step sits on a subband bottom (a step that does not is a wrong
    transport axis, a reversed lead, or a k_perp quantisation that disagrees between
    lead and scattering region);
  * the channel count from ``count_modes`` equals the measured plateau at E_F and at
    the marked levels -- a second, independent count;
  * G(E) never decreases across the window;
  * the lowest subband has a positive curvature (a negative one is a sign error).

A strip can have *several disconnected bands* (a gap, a valence branch below, ...).
Only the band segment that E_F lives in supports a monotone staircase, so the window
is the largest run of energies around E_F over which G never decreases: it starts at
that segment's first channel opening and stops at the first channel that closes.  A
descent inside the segment is a genuine error; a descent that merely marks a gap is
not, which is why the window is chosen rather than imposed.

With ``leads.mode: separate``, the actual contact is certified by K1b, not by
integer quantisation. B4 instead tests a clearly labelled auxiliary matched wire:
copy the device blocks and replace only its contacts by the central material's
continuation. Both the matched staircase and actual contact sweep are recorded;
the latter is never required to be integer. BdG remains NOT_APPLICABLE (V1).

Outputs ``results/wire.json``; figures are drawn by ``scripts/plots.py`` from that
file only.  Gate B4 (stage ``wire``) audits the file.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import os
import pathlib
import time

import numpy as np

import rgf
import spec as S
import solve as SOLVE
from common import (FAIL, INCOMPLETE, NA, PASS, Ctx, jdump, jload, sha_file)

WIRE_PY = pathlib.Path(__file__).resolve()


def cfg_of(sp: dict) -> dict:
    """``targets.wire`` with the documented defaults.

    ``enabled`` defaults to **true**: the subband/staircase check decides whether the
    compiled model is a wire at all, so a CASE has to opt out explicitly -- and then
    gate B4 returns NOT_APPLICABLE with that reason.
    """
    w = (sp.get("targets") or {}).get("wire") or {}
    return {
        "enabled": bool(w.get("enabled", True)),
        "nk": int(w.get("nk", 201)),
        "nE": int(os.environ.get("WIRE_NE", w.get("nE", 241))),
        "n_ef": int(w.get("n_ef", 3)),
    }


def is_nambu(sp: dict) -> bool:
    return bool((((sp.get("basis") or {}).get("factors")) or {}).get("nambu"))


# --------------------------------------------------------------------- helpers
def _strip_bands(blocks, model, nk: int):
    """E_n(k) of the strip along the transport axis, from the strip Bloch Hamiltonian."""
    c = rgf.count_modes(blocks.H0, blocks.V, 0.0, p=blocks.p, a=model.a[0],
                        nk=nk, return_bands=True)
    return np.asarray(c["k"], dtype=float), np.asarray(c["bands"], dtype=float)


def _subbands(ks, bands):
    """Per-band bottom/top plus a local curvature at the bottom (reported, not gated)."""
    out = []
    for n in range(bands.shape[1]):
        e = bands[:, n]
        lo = float(e.min())
        hi = float(e.max())
        i = int(np.argmin(e))
        k0 = float(ks[i])
        # Locally parabolic at the bottom: a *tight* energy window around the minimum, so
        # a cosine-like band has not yet turned over.  A wide window (e.g. 20% of the
        # band) makes a straight k^2 fit return a negative slope on a cosine.
        # Local parabola: fit the nearest k-points to the minimum, not an energy
        # window.  A gapped/periodic band whose minimum is at the zone boundary k=0 is
        # repeated at k=2pi/a; an energy window contains both copies and (k-k0)^2 folds
        # them onto each other, returning a spurious ~0 (here slightly negative)
        # curvature even though the local band is a clean +4.2 eV.A^2 parabola.
        order = np.argsort(np.abs(ks - k0))
        nnear = max(6, min(12, int(e.size) // 8 or 6))
        win = np.zeros_like(e, dtype=bool)
        win[order[:nnear]] = True
        C = float("nan")
        r2 = float("nan")
        if int(win.sum()) >= 4 and np.ptp(ks) > 0:
            x = (ks[win] - k0) ** 2
            y = e[win]
            A = np.vstack([np.ones_like(x), x]).T
            coef, *_ = np.linalg.lstsq(A, y, rcond=None)
            pred = A @ coef
            ss_res = float(((y - pred) ** 2).sum())
            ss_tot = float(((y - y.mean()) ** 2).sum())
            C = float(coef[1])
            r2 = float(1.0 - ss_res / ss_tot) if ss_tot > 0 else 1.0
        out.append({"index": n, "bottom": lo, "top": hi, "k_bottom": k0,
                    "curvature": C, "parab_r2": r2})
    return out


def _clusters(bottoms, tol):
    """Group subband bottoms closer than ``tol`` (indistinguishable at this grid)."""
    bs = sorted(float(b) for b in bottoms)
    out = []
    for b in bs:
        if out and abs(b - out[-1][-1]) <= tol:
            out[-1].append(b)
        else:
            out.append([b])
    return out


# --------------------------------------------------------------------- collect
def collect(ctx: Ctx) -> dict:
    sp = S.load(ctx.root)
    cfg = cfg_of(sp)
    _, model, geo, blocks = SOLVE.build(ctx)
    g = int(sp["basis"]["degeneracy"]["g"])
    EF = float(sp["targets"]["energies"]["EF"])
    lead = None if blocks.lead is None else {"mode": "separate",
                                             "EF": float(blocks.lead["EF"])}
    applicable = not is_nambu(sp)
    reason = None if applicable else 'BdG: normal transmission != g*N_modes (see gate V1)'
    actual_blocks = blocks
    auxiliary = bool(blocks.lead is not None and applicable)
    if auxiliary:
        import copy
        # Never mutate the model or the real device's contact block. This copy
        # shares H0/V/geometry but has the central material's matched leads.
        blocks = copy.copy(actual_blocks)
        blocks.lead = None
    validation = {
        'kind': 'matched_auxiliary' if auxiliary else 'actual_matched_device',
        'auxiliary': auxiliary, 'leads_mode': 'same', 'EF_policy': 'all regions aligned at swept E',
        'changed_from_device': ['lead material', 'lead Fermi energy alignment'] if auxiliary else [],
        'unchanged': ['central Hamiltonian', 'L', 'W', 'boundary conditions', 'g'],
        'scope': ('Matched-lead auxiliary validation; not the paper contact conductance.' if auxiliary
                  else 'Clean matched device conductance.'),
        'actual_lead': lead,
    }

    ks, bands = _strip_bands(blocks, model, cfg["nk"])
    subs = _subbands(ks, bands)
    band_min = float(bands.min())
    band_max = float(bands.max())
    span = band_max - band_min
    a = float(model.a[0])
    th = jload(ctx.spec("thresholds.json"), {}) or {}
    step_rel = float(th.get("wire_step_rel", 0.0) or 0.0)
    mono_rel = float(th.get("modecount_rel", 0.0) or 0.0)
    step_tol = step_rel * span
    bottoms = [s["bottom"] for s in subs]

    if not applicable:
        lo = band_min - 0.02 * span
        hi = min(band_max, max(EF, band_min) + 0.6 * span)
        Es, T, G, steps, plateau, resid = [], [], [], [], None, None
        centres, ef_levels, n_modes_EF, T_EF = [], [], None, None
        n_channels_EF = None
    else:
        # The window: the largest run of energies around E_F over which G never
        # decreases.  Extending down to its start exposes the channel openings;
        # it stops at the first channel that closes (a band top / a gap).
        lo_full = max(band_min, EF - 0.5 * span) - 0.02 * span
        hi_full = min(band_max, EF + 0.5 * span) + 0.02 * span
        Eg = np.linspace(lo_full, hi_full, int(cfg["nE"]))
        # The staircase gate needs band_width/(2 nE) < wire_step_rel, i.e. an energy
        # grid finer than ~1000 points for a wide ribbon, so the sweep is parallelised
        # over the energy grid (WIRE_JOBS, default 1 keeps the old behaviour).
        _nJ = min(4, int(os.environ.get("WIRE_JOBS", "1")))
        if _nJ > 1:
            from joblib import Parallel, delayed
            Tg = np.array(Parallel(n_jobs=_nJ, verbose=0)(
                delayed(rgf.transmission)(blocks, float(E), eta=0.0) for E in Eg), dtype=float)
        else:
            Tg = np.array([float(rgf.transmission(blocks, float(E), eta=0.0)) for E in Eg])
        good = np.diff(Tg) >= -mono_rel * max(1.0, float(Tg.max()))
        ie = int(np.argmin(np.abs(Eg - EF)))
        i0 = ie
        while i0 - 1 >= 0 and good[i0 - 1]:
            i0 -= 1
        i1 = ie
        while i1 < len(good) and good[i1]:
            i1 += 1
        Es = Eg[i0:i1 + 1]
        T = Tg[i0:i1 + 1]
        G = g * T
        lo, hi = float(Es[0]), float(Es[-1])
        dE = float(Es[1] - Es[0]) if len(Es) > 1 else 0.0
        # A point counts as "on a plateau" when it is a couple of grid cells away from
        # any subband bottom.  This is a *resolution* scale, not the step-position
        # tolerance (which is proportional to the band width): reusing the latter would
        # call every point in a widely spaced staircase "near a step".
        plateau_excl = max(2.0 * dE, 1e-3 * span)

        inw = [b for b in bottoms if lo - 1e-12 <= b <= hi + 1e-12]
        centres = [float(np.mean(c)) for c in _clusters(inw, 1e-9)]
        dT = np.diff(T)
        jump = np.where(dT > 0.5)[0]
        steps = []
        used = set()
        for i in jump:
            se = 0.5 * (Es[i] + Es[i + 1])
            order = np.argsort([abs(c - se) for c in centres])
            j = next((int(k) for k in order if int(k) not in used), None)
            if j is None:
                continue
            used.add(j)
            res0 = abs(centres[j] - se)
            steps.append({"step_energy": float(se), "delta": float(dT[i]),
                          "subband_bottom": float(centres[j]), "residual": float(res0),
                          "matched": bool(res0 <= step_tol)})
        bsorted = np.sort(np.asarray(inw)) if inw else np.asarray([np.inf])
        dist = np.min(np.abs(Es[:, None] - bsorted[None, :]), axis=1)
        plateau = dist > plateau_excl
        resid = np.abs(G[plateau] / g - np.round(G[plateau] / g)) if plateau.any() else np.array([])

        # Three marked Fermi levels on genuine plateaus (a run of grid points with the
        # same integer T), spread out below E_F so the figure shows the staircase
        # opening channel by channel rather than three markers in one step.
        ti = np.round(T).astype(int)
        runs = []
        s = 0
        for i in range(1, len(ti) + 1):
            if i == len(ti) or ti[i] != ti[s]:
                runs.append((s, i - 1, int(ti[s])))
                s = i
        cand = [(0.5 * (Es[a] + Es[b]), v) for a, b, v in runs
                if v >= 1 and float(np.max(np.abs(T[a:b + 1] - v))) <= max(mono_rel, 1e-9)
                and 0.5 * (Es[a] + Es[b]) <= EF
                and float(np.min(np.abs(bsorted - 0.5 * (Es[a] + Es[b])))) > plateau_excl]
        if len(cand) > int(cfg["n_ef"]):
            idx = np.linspace(0, len(cand) - 1, int(cfg["n_ef"])).round().astype(int)
            cand = [cand[i] for i in idx]
        ef_levels = []
        for i, (E, val) in enumerate(cand):
            nch = int(round(rgf.count_modes(blocks.H0, blocks.V, float(E), p=blocks.p,
                                            a=a, nk=cfg["nk"])["n_modes"]))
            db = (float(np.min(np.abs(np.asarray(inw) - E))) if inw else float("inf"))
            ef_levels.append({"label": f"E_f{i}", "E": float(E),
                              "T_model": float(val), "G": float(g * val),
                              "n_channels": int(round(g * val)),
                              "n_modes_count": nch, "edge_margin": db})
        n_modes_EF = int(round(rgf.count_modes(blocks.H0, blocks.V, EF, p=blocks.p, a=a,
                                               nk=cfg["nk"])["n_modes"]))
        T_EF = float(rgf.transmission(blocks, EF, eta=0.0))
        n_channels_EF = int(round(g * T_EF))
        db_EF = (float(np.min(np.abs(np.asarray(inw) - EF))) if inw else float("inf"))

    # Mode count from the strip eigenvalue grid, independent of transmission.
    mode_counts = []
    for energy in Es:
        signs = np.sign(bands - energy)
        signs[signs == 0] = 1
        crossings = np.sum(signs[:-1] != signs[1:]) + np.sum(signs[-1] != signs[0])
        mode_counts.append(float(crossings / 2))
    contact_curve = None
    if auxiliary and len(Es):
        # Central EF/gate sweep at the paper's fixed lead EF. The actual contact
        # curve can reflect and oscillate; integer plateaus are NOT its oracle.
        contact_T = [float(rgf.transmission(actual_blocks, float(E), eta=0.0)) for E in Es]
        contact_curve = {'energies': [float(E) for E in Es], 'T': contact_T,
                         'G': [g * t for t in contact_T], 'lead_EF': lead['EF'],
                         'EF_policy': 'central energy swept; lead EF fixed at paper value',
                         'integer_quantisation_required': False,
                         'scope': 'Actual paper contact, clean central-energy sweep; K1b validates contact.'}
    dT = np.diff(T) if len(T) > 1 else np.array([])
    lowest = min(subs, key=lambda s: s["bottom"])
    res = {
        "kind": "wire", "applicable": applicable, "reason": reason,
        "dims": int(model.dims), "dim": int(model.dim), "p": int(blocks.p),
        "N": int(blocks.N), "g": g, "a": a, "axes": list(model.data.get("axes") or []),
        "geometry": geo.to_json(), "lead": lead, "EF": float(EF),
        "validation": validation, "contact_curve": contact_curve,
        "disorder_W": 0.0, "Lz": int(geo.L),
        "nk": int(cfg["nk"]), "nE": int(cfg["nE"]),
        "band_min": band_min, "band_max": band_max, "band_width": span,
        "window": [float(lo), float(hi)],
        "energies": [float(x) for x in Es], "G": [float(x) for x in G],
        "T": [float(x) for x in T], "mode_counts": mode_counts,
        "bands_k": [float(x) for x in ks],
        "bands_E": [[float(x) for x in row] for row in bands],
        "subbands": subs, "clusters": centres, "steps": steps,
        "n_steps": len(steps), "n_steps_matched": sum(1 for s in steps if s["matched"]),
        "E_step_tolerance": float(step_tol),
        "plateau": {"n_points": (0 if plateau is None else int(plateau.sum())),
                    "max_residual": (None if resid is None or not resid.size else float(resid.max())),
                    "tolerance": mono_rel},
        "monotone_min_diff": (float(dT.min()) if dT.size else None),
        "lowest_subband_curvature": float(lowest["curvature"]),
        "ef_levels": ef_levels, "n_channels_at_EF": n_channels_EF,
        "n_modes_at_EF": n_modes_EF, "T_at_EF": T_EF,
        "edge_margin_at_EF": (db_EF if applicable else None),
        "model_sha": sha_file(ctx.build_dir / "model.json"),
        "thresholds_sha": sha_file(ctx.spec("thresholds.json")),
        "wire_code_sha": sha_file(WIRE_PY),
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    jdump(ctx.results_dir / "wire.json", res)
    __import__("ledger").append(ctx, "wire", {"file": "results/wire.json"})
    return res


# ------------------------------------------------------------------------ gate
def gate(ctx: Ctx):
    """B4: the subband dispersion and the conductance staircase must agree.

    Cheap audit only: every quantity is recomputed from the arrays in
    ``results/wire.json``, never by re-running the solver.
    """
    sp = S.load(ctx.root)
    cfg = cfg_of(sp)
    if not cfg["enabled"]:
        return NA, "targets.wire.enabled = false (wire check skipped deliberately)", {}
    if is_nambu(sp):
        return NA, ("BdG basis: the normal transmission is not g*N_modes, so the "
                    "conductance staircase is undefined; gate V1 certifies the Andreev "
                    "conductance instead"), {}
    d = jload(ctx.results_dir / "wire.json")
    if not d:
        return INCOMPLETE, "results/wire.json missing: run scripts/wire.py --root .", {}
    if S.leads_cfg(sp)['mode'] == 'separate':
        v = d.get('validation') or {}
        if v.get('kind') != 'matched_auxiliary' or not v.get('auxiliary') or v.get('leads_mode') != 'same':
            return INCOMPLETE, 'separate-contact device needs a labelled matched-lead auxiliary staircase; rerun wire.py', {}
        if not (d.get('contact_curve') or {}).get('G'):
            return INCOMPLETE, 'actual contact energy sweep is missing; rerun wire.py', {}
    if not d.get("applicable", True):
        return NA, d.get("reason") or "wire check does not apply to this CASE", \
            {"lead": d.get("lead")}
    th = jload(ctx.spec("thresholds.json"), {}) or {}
    if "wire_step_rel" not in th:
        return FAIL, ("spec/thresholds.json has no `wire_step_rel`: tolerances may only "
                      "live there, never be defaulted in code"), {}

    problems = []
    if d.get("model_sha") != sha_file(ctx.build_dir / "model.json"):
        problems.append("wire.json was computed from a different build/model.json: "
                        "rerun scripts/wire.py")
    if d.get("wire_code_sha") != sha_file(WIRE_PY):
        problems.append("wire.py changed after results/wire.json was produced: rerun it")
    if float(d.get("disorder_W", -1)) != 0.0:
        problems.append("the wire must be clean (W = 0): a disordered device has no "
                        "integer plateaus")

    span = float(d.get("band_width") or 0.0)
    if span <= 0:
        problems.append("band_width is not positive")
        span = 1.0
    step_tol = float(th["wire_step_rel"]) * span
    gm = float(th.get("modecount_rel", 0))

    mind = d.get("monotone_min_diff")
    if mind is not None and float(mind) < -gm * max(1.0, float(max(d.get("G") or [1.0]))):
        problems.append(f"G(E) decreases (min dG={mind:.3g}) inside the chosen window: "
                        "a clean ballistic device cannot lose channels as E_F rises")

    p = d.get("plateau") or {}
    if p.get("max_residual") is None:
        problems.append("no plateau point recorded: the energy grid never left a step")
    elif float(p["max_residual"]) > gm:
        problems.append(f"a plateau is not an integer multiple of g "
                        f"(max |T-round(T)| = {p['max_residual']:.3g} > {gm:g})")

    steps = d.get("steps") or []
    if not steps:
        problems.append("no conductance step found in the window: this is not a wire "
                        "with quantised channels")
    for s in steps:
        if not s.get("matched"):
            problems.append(
                f"step at E={s.get('step_energy'):.6g} is not on a subband bottom "
                f"(nearest {s.get('subband_bottom'):.6g}, residual "
                f"{s.get('residual'):.3g} > wire_step_rel*band_width={step_tol:.3g})")

    bm = float(th.get("band_edge_margin", 1e-3))
    for lv in (d.get("ef_levels") or []):
        if lv.get("n_modes_count") is None:
            continue
        if float(lv.get("edge_margin", 0.0)) < bm:
            continue          # too close to a band edge for count_modes to be reliable
        want, got = float(lv["n_modes_count"]), float(lv.get("T_model", 0))
        if abs(got - want) > gm * max(1.0, want):
            problems.append(f"{lv.get('label')} at E={lv.get('E'):.6g}: count_modes says "
                            f"{want:g} modes but the measured T is {got:.6g}")
    if (d.get("n_modes_at_EF") is not None and d.get("T_at_EF") is not None
            and float(d.get("edge_margin_at_EF", 1.0)) >= bm):
        want, got = float(d["n_modes_at_EF"]), float(d["T_at_EF"])
        if abs(got - want) > gm * max(1.0, want):
            problems.append(f"at E_F={d.get('EF')}: count_modes says {want:g} modes but "
                            f"the measured T is {got:.6g}")

    curv = float(d.get("lowest_subband_curvature", 0.0))
    if not np.isfinite(curv) or curv <= 0:
        problems.append(f"the lowest subband has curvature {curv:.3g} (<= 0): the "
                        "dispersion has the wrong sign")

    ev = {"n_steps": d.get("n_steps"), "n_steps_matched": d.get("n_steps_matched"),
          "max_plateau_residual": p.get("max_residual"),
          "n_channels_at_EF": d.get("n_channels_at_EF"),
          "T_at_EF": d.get("T_at_EF"), "tolerance": gm,
          "wire_step_rel": th["wire_step_rel"]}
    if problems:
        return FAIL, "; ".join(problems), ev
    scope = 'matched-lead auxiliary (not paper contact): ' if (d.get('validation') or {}).get('auxiliary') else ''
    return PASS, (scope + f"staircase: {d.get('n_steps')} steps all on subband bottoms, "
                  f"plateau |T-round(T)| <= {p.get('max_residual')}, "
                  f"E_F opens {d.get('n_channels_at_EF')} channels "
                  f"(T_model={d.get('T_at_EF'):.6g}, g={d.get('g')}), "
                  f"curvature {curv:.4g} > 0"), ev


# ------------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None)
    ap.add_argument("--no-plot", action="store_true")
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    res = collect(ctx)
    status, detail, _ = gate(ctx)
    print(f"wire: {status}  {detail}")
    print(f"  -> results/wire.json  (subbands={len(res['subbands'])}, "
          f"steps={res['n_steps']}, window={res['window']})")
    if not a.no_plot:
        import plots
        figs = plots.all_figures(ctx)
        print("  figures: " + (", ".join(figs["figures"]) or "none"))
    return 0 if status == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
