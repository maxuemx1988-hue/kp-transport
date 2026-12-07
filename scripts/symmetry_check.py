"""Is the declared symmetry class the class the Hamiltonian actually has?

This gate runs *before* any disorder and therefore cannot be tuned by data: it asks
whether the compiled H(k) is invariant under a time-reversal and/or inversion
operator, and whether the declared `symmetry.predicted.beta` follows from the
answer through the three-fold way.

    no TRS                     -> beta = 2  (unitary)
    Theta H* Theta^-1 = H(-k) and Theta Theta* = +1 -> beta = 1  (orthogonal)
    ... and Theta Theta* = -1                        -> beta = 4  (symplectic)

The reason this is worth a gate: a model with an odd term in a real Pauli matrix
(say kx*sx) silently breaks T while the spec can happily say "T preserved", and
the only symptom is that the measured fluctuation is 0.34 instead of 0.26.  That
symptom then gets written up as a finite-size effect.  The check is cheap, so it
is not allowed to be a symptom.

For a 2x2 (or any even-dimensional) model the operator is looked for among the
identity and the Pauli-type generators of the basis; for larger bases the
candidate set is the identity plus the basis operators from the spec.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import itertools

import numpy as np

import model as M
import spec as S
from common import Ctx, FAIL, PASS, jdump

TOL = 1e-8


def _candidates(sp, dim):
    """Unitary operators that could be the T or P operator, in the given basis."""
    out = [("I", np.eye(dim, dtype=complex))]
    try:
        ops = S.operators(sp)           # name -> matrix, from the tensor product / explicit list
    except Exception:                   # noqa: BLE001
        ops = {}
    for name, mat in ops.items():
        mat = np.asarray(mat, dtype=complex)
        if mat.shape == (dim, dim):
            out.append((name, mat))
    return out


def _invariance(H, U, kfun, rng, n=12):
    worst = 0.0
    for _ in range(n):
        k = rng.uniform(-0.3, 0.3, kfun)
        # Theta = U K  =>  Theta H(k) Theta^-1 = U H(k)* U^dagger, with U^dagger = U.conj().T.
        # (Writing U.conj() here was wrong for any complex U: it hid a real symmetry
        # whose operator is, say, sy*K.  For real U the two coincide, which is why
        # only a 4x4/8x8 model could expose it.)
        lhs = U @ H.h(k).conj() @ U.conj().T
        rhs = H.h(-k)
        worst = max(worst, float(np.max(np.abs(lhs - rhs))))
    return worst


def _inversion(H, U, rng, n=12):
    worst = 0.0
    for _ in range(n):
        k = rng.uniform(-0.3, 0.3, H.nk)
        worst = max(worst, float(np.max(np.abs(U @ H.h(k) @ U.conj().T - H.h(-k)))))
    return worst


def classify(ctx):
    sp = S.load(ctx.root)
    m = M.Model.load(ctx.root)
    m.nk = int(m.data.get("dims", sp["lattice"].get("dims", 1)))
    dim = m.dim
    rng = np.random.default_rng(7)
    cands = _candidates(sp, dim)
    trs, inv = [], []
    for name, U in cands:
        e = _invariance(m, U, m.nk, rng)
        if e < TOL:
            # Theta Theta* = +1 for Theta=U K, -1 when U is antisymmetric
            kramers = bool(np.allclose(U @ U.conj(), -np.eye(dim)))
            trs.append({"op": name, "err": e, "T2": -1 if kramers else +1})
        e2 = _inversion(m, U, rng)
        if e2 < TOL:
            inv.append({"op": name, "err": e2})
    if not trs:
        beta = 2
    else:
        betas = sorted({1 if t["T2"] == +1 else 4 for t in trs})
        beta = betas[0]
        if len(betas) > 1:
            beta = 1 if 1 in betas else 4
    spec_beta = int((sp.get("symmetry", {}).get("predicted") or {}).get("beta", 0))
    decl_trs = not bool((sp.get("symmetry", {}).get("time_reversal") or {}).get("broken", False))
    decl_inv = not bool((sp.get("symmetry", {}).get("inversion") or {}).get("broken", False))
    out = {
        "kind": "symmetry",
        "trs": trs, "inversion": inv,
        "beta_computed": beta, "beta_declared": spec_beta,
        "trs_computed": bool(trs), "trs_declared": decl_trs,
        "inversion_computed": bool(inv), "inversion_declared": decl_inv,
        "kramers": any(t["T2"] == -1 for t in trs),
        "tolerance": TOL,
    }
    problems = []
    if spec_beta != beta:
        problems.append(f"declared beta={spec_beta} but the Hamiltonian is beta={beta}")
    if decl_trs != bool(trs):
        problems.append(f"declared time_reversal broken={not decl_trs}, "
                        f"but the Hamiltonian {'has' if trs else 'has no'} time-reversal operator")
    if decl_inv != bool(inv):
        problems.append(f"declared inversion broken={not decl_inv}, "
                        f"but the Hamiltonian {'has' if inv else 'has no'} inversion operator")
    if out["kramers"]:
        e = np.sort(np.linalg.eigvalsh(m.h(np.zeros(m.nk))))
        deg = np.min(np.diff(e)) if e.size > 1 else 1.0
        out["kramers_gap"] = float(deg)
        if deg > 1e-6:
            problems.append("a Kramers (T^2=-1) operator exists but the spectrum is not "
                            f"two-fold degenerate (smallest splitting {deg:.2e}): "
                            "the basis is not a Kramers pair, so beta=4 cannot be claimed")
    out["problems"] = problems
    out["status"] = PASS if not problems else FAIL
    if beta == 1:
        out["ucf_rms"] = float(np.sqrt(2.0 / 15.0))
    elif beta == 2:
        out["ucf_rms"] = float(np.sqrt(2.0 / 30.0))
    else:
        out["ucf_rms"] = float(np.sqrt(2.0 / 60.0))
    jdump(ctx.results_dir / "symmetry.json", out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None)
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    import pipeline
    pipeline.guard(ctx, 'symmetry')
    out = classify(ctx)
    print(f"symmetry: {out['status']}")
    trs_txt = ", ".join(f"{t['op']} (T^2={t['T2']:+d})" for t in out["trs"]) or "none"
    print(f"  TRS: {trs_txt}")
    print(f"  inversion: {[i['op'] for i in out['inversion']] or 'none'}")
    print(f"  beta computed {out['beta_computed']} vs declared {out['beta_declared']}; "
          f"UCF rms {out['ucf_rms']:.4f}")
    for p in out["problems"]:
        print("  ! " + p)
    return 0 if out["status"] == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
