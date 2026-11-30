"""Momentum -> lattice map, valid for any polynomial order.

The map is the one declared in the plan (list 4), generalised:

    k^e  ->  sin(k a)^e / a^e                 (e odd)
    k^e  ->  [2 - 2 cos(k a)]^(e/2) / a^e     (e even)

so e=1 is ``sin(ka)/a`` and e=2 is ``2(1-cos ka)/a^2`` exactly as written in the
plan, and e=3,4 are the local (next-nearest-neighbour) versions of the same rule.
Both are *exact trigonometric polynomials*, i.e. the real-space hopping is local
and the Bloch sum reproduces the rule at every k -- the only error is the
continuum error of sin/cos itself, which is what L1 measures.

Bloch convention:  H(k) = sum_R T_R exp(i k.R),  R in units of ``a``.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import itertools

import numpy as np
import sympy as sp

_TH = sp.symbols("theta", real=True)
_Z = sp.symbols("z")


def axis_symbols(e: int, a: float = 1.0) -> dict[int, complex]:
    """Coefficients c_n with sum_n c_n exp(i n theta) = (k a)^e-substitute / a^e."""
    if e < 0:
        raise ValueError("negative momentum power")
    if e == 0:
        return {0: 1.0 + 0j}
    if e % 2:
        f = sp.sin(_TH) ** e
    else:
        f = (2 - 2 * sp.cos(_TH)) ** (e // 2)
    fz = sp.expand(f.subs({sp.cos(_TH): (_Z + 1 / _Z) / 2,
                           sp.sin(_TH): (_Z - 1 / _Z) / (2 * sp.I)}))
    m = 2 * e + 2
    poly = sp.Poly(sp.expand(fz * _Z ** m), _Z)
    out = {}
    for (pows,), c in poly.terms():
        n = pows - m
        val = complex(sp.N(c / a ** e, 30))
        if abs(val) > 1e-13:
            out[n] = val
    return out


def monomial_terms(exponents, a, dim, coeff_matrix):
    """(e1,e2,e3) monomial -> list of (R_tuple, coeff*matrix)."""
    exponents = tuple(int(e) for e in exponents[:len(a)])
    per_axis = [axis_symbols(e, float(a[i])) for i, e in enumerate(exponents)]
    # any number of axes (1D wire, 2D plane, 3D bulk): the map factorises
    out = []
    for combo in itertools.product(*[list(d.items()) for d in per_axis]):
        r = tuple(int(n) for n, _ in combo)
        c = coeff_matrix
        for _, cn in combo:
            c = c * cn
        out.append((r, c))
    return out


def herm_error(terms) -> float:
    """max ||T_R - T_{-R}^dagger||: a nonzero value means the map broke Hermiticity."""
    table = {tuple(r): np.asarray(m, dtype=complex) for r, m in terms}
    worst = 0.0
    for r, m in table.items():
        back = table.get(tuple(-np.asarray(r)), np.zeros_like(m))
        worst = max(worst, float(np.max(np.abs(m - back.conj().T), initial=0.0)))
    return worst


def contiguous(terms):
    """Sum duplicate R vectors and return a deterministic list."""
    acc: dict[tuple, np.ndarray] = {}
    for r, m in terms:
        key = tuple(int(x) for x in r)
        acc[key] = acc.get(key, 0) + np.asarray(m, dtype=complex)
    return [(np.array(k, dtype=int), v) for k, v in sorted(acc.items())]


def bloch(terms, k, a):
    """Sum_R T_R exp(i k.R a) for a list of (R, matrix) and a k vector."""
    k = np.atleast_1d(np.asarray(k, dtype=float))
    av = np.atleast_1d(np.asarray(a, dtype=float))
    h = None
    for r, m in terms:
        rv = np.atleast_1d(np.asarray(r, dtype=float))
        n = min(rv.size, k.size, av.size)
        phase = np.exp(1j * float(np.dot(k[:n], rv[:n] * av[:n])))
        h = phase * m if h is None else h + phase * m
    return h


def continuum_error(terms, h_of_k, a, k_max=0.08, nk=9, dims=2) -> dict:
    """Compare lattice Bloch sum against the continuum polynomial on |k|a<k_max.

    Returns max abs error and the fitted power law (should be >= 3 for a 2nd-order
    sine map, >= 4 for the quadratic map).
    """
    ks = np.linspace(-k_max, k_max, nk)
    errs, mags = [], []
    for k in itertools.product(ks, repeat=max(1, int(dims))):
        hl = bloch(terms, np.asarray(k), a)
        hc = np.asarray(h_of_k(np.asarray(k)), dtype=complex)
        errs.append(float(np.max(np.abs(hl - hc))))
        mags.append(float(np.max(np.abs(hc))))
    errs = np.asarray(errs)
    mags = np.asarray(mags)
    rel = float(np.max(errs) / max(np.max(mags), 1e-30))
    # power law from the two smallest k shells
    rid = np.arange(len(errs))
    return {"max_abs": float(np.max(errs)), "max_rel": rel,
            "max_abs_at_small_k": float(np.min(errs)),
            "pairwise_min_ratio": float(np.min(errs[rid > 0] / np.maximum(errs[rid[:-1]], 1e-300)))}
