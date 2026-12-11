"""RMT predictions, registered before the measurement and compared afterwards.

Two independent predictions, both stated as formulas so they can be checked by
hand rather than trusted:

1. Universal conductance fluctuations of a quasi-1D diffusive wire
       var(G) = 2 / (15 beta) * (e^2/h)^2      =>   rms = sqrt(2/(15 beta))
   beta=1: 0.365, beta=2: 0.258, beta=4: 0.183  (Lee-Stone-Thouless)
   Valid when <G> >> 1; with <G> ~ 1 there is no universal value and the
   comparison is NOT_APPLICABLE, not a failure.

2. The symmetry class itself, from the level-spacing distribution of a closed
   finite sample: P_beta(s) with mean spacing 1 (Wigner-Dyson / Wigner surmise)
       P_1 = (pi/2) s exp(-pi s^2/4)
       P_2 = (32/pi^2) s^2 exp(-4 s^2/pi)
       P_4 = (2^18/(3^6 pi^3)) s^4 exp(-64 s^2/(9 pi))
   A Kolmogorov-Smirnov distance picks the class; the declared beta must be the
   argmin, otherwise the T/P-breaking bookkeeping in spec/model.yaml is wrong.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import re

import numpy as np
from scipy import special

import device as D
import ledger
import model as M
import spec as S
from common import Ctx, FAIL, INCOMPLETE, NA, PASS, jdump, jload, sha_file

A_BETA = {1: np.pi / 4, 2: 4.0 / np.pi, 4: 64.0 / (9 * np.pi)}
C_BETA = {1: np.pi / 2, 2: 32.0 / np.pi ** 2, 4: 2.0 ** 18 / (3.0 ** 6 * np.pi ** 3)}


def wd_pdf(s, beta):
    s = np.asarray(s, dtype=float)
    return C_BETA[beta] * s ** beta * np.exp(-A_BETA[beta] * s ** 2)


def wd_cdf(s, beta):
    """Analytic CDF with unit mean spacing (incomplete gamma form)."""
    s = np.asarray(s, dtype=float)
    m = 0.5 * (beta + 1)
    a = A_BETA[beta]
    norm = C_BETA[beta] / (2.0 * a ** m) * special.gamma(m)
    out = norm * special.gammainc(m, a * s ** 2)
    return np.clip(out, 0.0, 1.0)


def ucf(beta, s_deg=1, k_channels=1) -> dict:
    """Predicted rms of G in units of e^2/h."""
    if beta not in (1,2,4):raise ValueError('beta must be 1,2,4')
    if s_deg!=1 or k_channels!=1:
        raise ValueError('multi-block UCF requires an explicit covariance model; scalar helper accepts one block only')
    var = 2.0 / (15.0 * beta)
    return {"beta": beta, "s": s_deg, "k_channels": k_channels,
            "var": var, "rms": float(np.sqrt(var)),
            "formula": "var(G) = 2/(15 beta) (e^2/h)^2 for a quasi-1D diffusive wire",
            "source": "Lee & Stone, Phys. Rev. Lett. 55, 1622 (1985); "
                      "Beenakker, Rev. Mod. Phys. 69, 731 (1997), Sec. III"}


def _paper_aspect(sp, ctx):
    """The paper's own L/W, from spec/extracted.json (nm quotes).  None if absent."""
    ext = (jload(ctx.spec("extracted.json"), {}) or {}).get("items") or []
    blob = " ".join(str(i.get("quote", "")) + " " + str(i.get("value", ""))
                    for i in ext
                    if "nm" in (str(i.get("value", "")) + str(i.get("quote", ""))))

    def after(word):
        m = re.search(word + r"\b[^0-9]{0,40}?(\d+(?:\.\d+)?)\s*nm", blob, re.I)
        return float(m.group(1)) if m else None
    w, l = after("width"), after("length")
    return (l / w) if (l and w) else None


def rmt(ctx):
    sp = S.load(ctx.root)
    th = jload(ctx.spec("thresholds.json"), {})
    pred = sp["symmetry"]["predicted"]
    st = jload(ctx.results_dir / "stats.json", {})
    if not st:
        raise SystemExit("results/stats.json is missing: run scripts/stats.py plateau")
    p = st["plateau"]
    beta = int(pred["beta"])
    u = ucf(beta)
    measured = p["delta_mean"]
    rel_err = abs(measured - u["rms"]) / u["rms"]
    diffusive = st["plot"] and p["mean_G_min"] > 1.0
    # 2/(15 beta) is the *quasi-1D* (L >> W) coefficient. For a square cross-section the
    # field-theory value is O(20%) larger (2D square, beta=1: 0.431 vs 0.365 -- e.g.
    # PRB 111, 214203 Fig. 3b), which a 30% band cannot tell apart from the wire value:
    # in that geometry the comparison is vacuous, so it is NA, not PASS.
    geo = (sp.get("targets") or {}).get("geometry") or {}
    L = float(geo.get("L") or 1)
    Wv = geo.get("W") or [1]
    Wbar = float(np.mean([float(x) for x in (Wv if isinstance(Wv, (list, tuple)) else [Wv])]))
    aspect = L / max(Wbar, 1e-9)
    quasi_1d = aspect >= 2.0
    enough = all(r["n"] >= th.get("nconf_min", 50) for r in st["per_w"]
                 if any(abs(r["W"] - w) < 1e-9 for w in st["window"]))
    # The scalar quasi-1D formula is for one coherent block. Degeneracy/channel
    # covariance cannot be inferred from s or k: independent variances add;
    # deterministic G=gT scales Var by g^2. Without a registered covariance model,
    # only the single-block case has a quantitative theory prediction.
    covariance=pred.get('block_covariance')
    covariance_factor=(covariance.get('variance_factor') if isinstance(covariance,dict) else None)
    covariance_declared=(isinstance(covariance,dict) and isinstance(covariance_factor,(int,float))
                         and np.isfinite(covariance_factor) and covariance_factor>0
                         and bool(covariance.get('source')) and bool(covariance.get('derivation')))
    covariance_applicable=(int(pred.get('s',1))==1 and int(pred.get('k_channels',1))==1) or covariance_declared
    if covariance_declared:
        u['var']*=float(covariance_factor);u['rms']=float(np.sqrt(u['var']))
        u['formula']+='; registered coherent-block covariance factor'
    elif not covariance_applicable:
        u['applicability_note']='multi-block/channel covariance unspecified; no block scaling inferred'
    # g is the deterministic multiplier used by ensemble.py, so its variance
    # multiplier is g^2; independent block sums belong in covariance_factor.
    g=float(sp['basis']['degeneracy']['g'])
    u['var']*=g*g;u['rms']=float(np.sqrt(u['var']))
    u.update(s=pred.get('s',1),k_channels=pred.get('k_channels',1),conductance_multiplier=g)
    rel_err=abs(measured-u['rms'])/u['rms']
    if __import__('study').platform(ctx):
        evidence=__import__('regime').evaluate(ctx,jload(ctx.results_dir/'ensemble.json'),st['window'])
        diffusive=evidence['status']==PASS
        shape=__import__('study').physical_shape(sp)
        aspect=shape['physical_lengths'][0]/max(shape['physical_lengths'][1:])
        theory=(__import__('study').policy(ctx) or {}).get('theory') or {}
        # Raw aspect alone cannot establish a quasi-1D diffusion metric in an
        # anisotropic medium. Explicit applicability/source is required.
        quasi_1d=bool(theory.get('regime')=='quasi_1d' and theory.get('applicability_basis') and aspect>=float(theory.get('min_aspect',5.)))
    # The RMT coefficient's validity is a property of the *device*, but whether it is
    # the right thing to quote for a given CASE is a property of the *paper*: if the
    # paper's own ribbon is not quasi-1D either, the comparison is unavailable for a
    # reason worth saying out loud, not hiding behind a bare NA (issue: a paper whose
    # device is L/W < 2 otherwise never gets its UCF checked at all).
    paper_aspect = _paper_aspect(sp, ctx)
    if not diffusive or not quasi_1d or not covariance_applicable:
        verdict = NA
    elif not enough:
        verdict = INCOMPLETE
    else:
        verdict = PASS if rel_err <= th.get("ucf_rel", 0.30) else FAIL
    out = {"kind": "predict", "beta": beta, "prediction": u, "measured_delta_G": measured,
           "rel_err": rel_err, "tolerance_rel": th.get("ucf_rel", 0.30),
           "mean_G_min": p["mean_G_min"], "verdict": verdict,
           "flags": {"diffusive": bool(diffusive), "ensemble_enough": bool(enough),
                     "quasi_1d": bool(quasi_1d), "aspect_L_over_W": aspect,
                     "paper_aspect_L_over_W": paper_aspect,
                     "paper_is_quasi_1d": (paper_aspect >= 2.0) if paper_aspect else None,
                     "block_covariance_declared":covariance_declared,
                     "block_variance_scaling_applicable":covariance_applicable},
           "registered": {"beta": beta, "s": pred.get("s"), "k": pred.get("k_channels"),
                          "basis": pred.get("basis")},
           "sha_ensemble": st.get("sha_ensemble")}
    jdump(ctx.results_dir / "predict.json", out)
    ledger.append(ctx, "predict", {"file": "results/predict.json", "verdict": verdict,
                                   "beta": beta, "pred_delta": u["rms"],
                                   "measured_delta": measured, "rel_err": rel_err})
    if not quasi_1d or not covariance_applicable:
        extra = (f"; aspect {aspect:.2f} is outside the quasi-1D regime" if not quasi_1d else
                 "; symmetry block/channel covariance is not declared, so no degeneracy scaling is assumed")
        ctx.log(f"rmt: NOT_APPLICABLE -- {extra}; scalar 2/(15 beta) value={u['rms']:.4f}; no platform result is rejected", tag="[predict] ")
    ctx.log(f"rmt: beta={beta} pred={u['rms']:.4f} measured={measured:.4f} "
            f"rel_err={rel_err:.3f} -> {verdict}", tag="[predict] ")
    return verdict, out


# --------------------------------------------------------------- P(S) check
def _ring_spectrum(blocks, W, seed, kind, ops):
    """Eigenvalues of a closed (periodic) chain with disorder: no leads."""
    import scipy.sparse as sps
    import numpy as np
    B = blocks.n_blocks
    rng = np.random.default_rng(seed)
    dis = D.make_disorder(kind, W, rng, ops)
    H = sps.lil_matrix((blocks.N * B, blocks.N * B), dtype=complex)
    for b, Hb in enumerate(blocks.onsite_by_block(dis)):
        sl = slice(b * blocks.N, (b + 1) * blocks.N)
        H[sl, sl] = Hb.todense()
        nb = (b + 1) % B
        sl2 = slice(nb * blocks.N, (nb + 1) * blocks.N)
        H[sl, sl2] = blocks.V.todense()
        H[sl2, sl] = blocks.V.getH().todense()
    ev = np.linalg.eigvalsh(H.toarray())
    return ev


def _unfold(ev: np.ndarray) -> np.ndarray:
    """Local unfolding: divide each spacing by the local mean spacing."""
    ev = np.sort(ev)
    sp = np.diff(ev)
    w = max(3, len(sp) // 20)
    kern = np.ones(w) / w
    local = np.convolve(np.concatenate([sp[:w][::-1], sp, sp[-w:][::-1]]), kern, mode="same")[w:-w]
    local = np.where(local > 0, local, sp.mean())
    return sp / local


def wd(ctx, nconf=40, w_frac=0.15, n_keep=None):
    sp = S.load(ctx.root)
    model = M.Model.load(ctx.root)
    geo = D.geometry_from_spec(sp)
    # Level statistics need a *closed finite sample*, not the device length: cap the
    # ring at a few unit cells so the dense eigvalsh stays affordable.  At the device
    # L=50 the matrix is (n_transverse*dim*L)^2 = 12400^2 complex (hours per
    # realization); L<=10 is ~2480^2 and converges the same P(s), which is a bulk
    # property.  Width, material and disorder strength are unchanged.
    ring_L = min(int(geo.L), 10)
    if ring_L < int(geo.L):
        geo = D.Geometry(geo.label + f" ring{ring_L}", ring_L, geo.W,
                         geo.transverse_bc, geo.dims, flux=geo.flux)
    blocks = D.build_blocks(model, geo)
    ops = S.operators(sp)
    ef = float(sp["targets"]["energies"]["EF"])
    kind = (sp["targets"].get("disorder") or {}).get("kind", "scalar")
    w = float(w_frac) * _bandwidth(blocks, model)
    seed0 = int((sp["targets"].get("ensemble") or {}).get("seed", 0))
    beta_decl = int(sp["symmetry"]["predicted"]["beta"])
    samples = []
    for i in range(int(nconf)):
        ev = _ring_spectrum(blocks, w, seed0 + 7919 * (i + 1), kind, ops)
        e0 = np.median(ev)
        half = 0.25 * (ev.max() - ev.min())
        core = ev[np.abs(ev - e0) < half]
        samples.append(_unfold(core))
    s = np.concatenate(samples)
    ks = {b: _ks(s, b) for b in (1, 2, 4)}
    best = min(ks, key=ks.get)
    verdict = PASS if best == beta_decl else FAIL
    grid = np.linspace(0.0, 4.0, 81)
    hist, edges = np.histogram(s[s < 4.0], bins=grid, density=True)
    curves = {str(b): [float(x) for x in wd_pdf(grid, b)] for b in (1, 2, 4)}
    out = {"kind": "wigner", "W": w, "n_eigen": int(s.size), "nconf": int(nconf),
           "ks": {str(k): v for k, v in ks.items()}, "best_beta": int(best),
           "hist": {"s": [float(x) for x in 0.5 * (grid[1:] + grid[:-1])],
                    "p": [float(x) for x in hist]},
           "curves": curves, "grid": [float(x) for x in grid],
           "declared_beta": beta_decl, "verdict": verdict,
           "models": {str(b): {"C": C_BETA[b], "a": A_BETA[b],
                               "pdf": _pdf_str(b)} for b in (1, 2, 4)}}
    jdump(ctx.results_dir / "wigner.json", out)
    ledger.append(ctx, "predict", {"file": "results/wigner.json", "verdict": verdict,
                                   "best_beta": int(best), "declared_beta": beta_decl})
    ctx.log(f"wigner: KS={ {k: round(v, 3) for k, v in ks.items()} } best={best} "
            f"declared={beta_decl} -> {verdict}", tag="[predict] ")
    return verdict, out


def _ks(s, beta):
    s = np.sort(s)
    n = s.size
    emp = np.arange(1, n + 1) / n
    return float(np.max(np.abs(emp - wd_cdf(s, beta))))


def _pdf_str(b):
    return {1: "(pi/2) s exp(-pi s^2/4)",
            2: "(32/pi^2) s^2 exp(-4 s^2/pi)",
            4: "(2^18/(3^6 pi^3)) s^4 exp(-64 s^2/(9 pi))"}[b]


def _bandwidth(blocks, model):
    import rgf
    lo, hi = rgf.band_range(blocks.H0, blocks.V, p=blocks.p, a=model.a[0], nk=201)
    return float(hi - lo)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("rmt", "wd"))
    ap.add_argument("--root", default=None)
    ap.add_argument("--nconf", type=int, default=40)
    ap.add_argument("--w-frac", type=float, default=0.15)
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    status, out = rmt(ctx) if a.command == "rmt" else wd(ctx, a.nconf, a.w_frac)
    print(f"{a.command}: {status}")
    return 0 if status == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
