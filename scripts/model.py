"""Compile spec/model.yaml into a parameter-linear real-space model (build/model.json).

Output, for every monomial kx^a ky^b kz^c, its coefficient matrix as

    M(p) = base + sum_p p * lin[p]

which is exact because a k.p Hamiltonian is linear in its parameters. At run time
`Model.terms(params)` is then pure numpy, so a sweep over (W, E_F, mass ratio, ...)
never re-runs symbolic algebra.

Guarantees recorded in build/model.json and re-checked by check_model:
  * every monomial coefficient is Hermitian  (H(k) Hermitian for real k)
  * the real-space map is Hermitian: T_R = T_{-R}^dagger
  * the Bloch sum reproduces H(k) for |k|a < 0.08 (continuum limit, L1)
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import numpy as np
import sys
import sympy as sp

import discretize
import spec as specmod
from common import Ctx, FAIL, jdump, jload, sha_obj

VERSION = 1
KS = ("kx", "ky", "kz")
PS = {k: specmod.psym(k) for k in KS}


# ------------------------------------------------------------- matrix <-> json
def m2j(mat) -> list:
    arr = np.asarray(mat, dtype=complex)
    return [[[float(v.real), float(v.imag)] for v in row] for row in arr]


def j2m(data) -> np.ndarray:
    return np.asarray([[complex(v[0], v[1]) for v in row] for row in data], dtype=complex)


# ------------------------------------------------------------------ compile
def _require_polynomial(h, dim):
    ks = [PS[k] for k in KS]
    polys = {}
    for i in range(dim):
        for j in range(dim):
            expr = sp.expand(h[i, j])
            if expr == 0:
                continue
            try:
                polys[(i, j)] = sp.Poly(expr, *ks)
            except sp.PolynomialError as exc:
                raise SystemExit(
                    f"H[{i},{j}] is not a polynomial in k ({exc}). The lattice map is "
                    f"defined for polynomials; sqrt/k- denominators must be given as "
                    f"explicit hoppings in hamiltonian.hoppings (route A).")
    return polys


def _decompose(h, dim):
    """monomial tuple -> complex matrix of symbolic coefficients."""
    polys = _require_polynomial(h, dim)
    mono: dict[tuple, sp.Matrix] = {}
    for (i, j), poly in polys.items():
        for m, c in zip(poly.monoms(), poly.coeffs()):
            m = tuple(int(x) for x in m) + (0,) * (3 - len(m))
            if m not in mono:
                mono[m] = sp.zeros(dim, dim)
            mono[m][i, j] = mono[m][i, j] + c
    return mono


def _linear_form(expr, params: list[str]):
    """Split a sympy expression into base + sum_p p*coef (exact for linear)."""
    ps = {p: specmod.psym(p) for p in params}
    base = sp.expand(expr.subs({ps[p]: 0 for p in params}))
    lin = {}
    for p in params:
        c = sp.expand(sp.diff(expr, ps[p]))
        if c.free_symbols & set(ps.values()):
            return None, None  # not linear
        lin[p] = c
    # verify linearity on a random point
    rng = np.random.default_rng(7)
    test = {ps[p]: sp.Float(rng.uniform(-2, 2)) for p in params}
    lhs = complex(sp.N(expr.subs(test), 25))
    rhs = complex(sp.N(base.subs(test), 25)) + sum(
        complex(sp.N(lin[p].subs(test), 25)) * float(test[ps[p]]) for p in params)
    if abs(lhs - rhs) > 1e-10 * max(1.0, abs(lhs)):
        return None, None
    return base, lin


AXIS_NAMES = ("x", "y", "z")


def axis_order(spec: dict) -> list[str]:
    """Lattice axes in device order: [transport, transverse...].

    The device builder always takes R[0] as the transport direction, so the
    spec's axis *names* have to be turned into an order here.  Without this,
    `transport_axis: z` would be printed in the report while the solver quietly
    transported along kx -- the model would be a different material.
    """
    tgt = spec.get("targets") or {}
    transport = str(tgt.get("transport_axis", "x"))
    if transport not in AXIS_NAMES:
        raise SystemExit(f"targets.transport_axis={transport!r} is not x/y/z")
    dims = int((spec.get("lattice") or {}).get("dims", 2))
    rest = tgt.get("transverse_axes")
    rest = list(rest) if rest else [k for k in AXIS_NAMES if k != transport][:max(0, dims - 1)]
    axes = [transport] + [str(k) for k in rest]
    if len(axes) != dims:
        raise SystemExit(f"lattice.dims={dims} but transport_axis + transverse_axes "
                         f"gives {len(axes)} axes ({axes})")
    if len(set(axes)) != len(axes) or any(k not in AXIS_NAMES for k in axes):
        raise SystemExit(f"axis list {axes} repeats an axis or names a non-axis")
    return axes


def _permute(terms, a, axes):
    """Reorder R components and lattice constants into device order; refuse a dead axis."""
    idx = [AXIS_NAMES.index(k) for k in axes]
    for r, _ in terms:
        r = [int(x) for x in np.atleast_1d(r)]
        dead = [AXIS_NAMES[i] for i in range(len(r)) if i not in idx and abs(r[i])]
        if dead:
            raise SystemExit(
                f"a hopping runs along {dead}, which the device does not have "
                f"(device axes: {axes}). Either give that axis an extent (lattice.dims, "
                f"geometry.W) or set its coefficient to zero -- dropping it silently "
                f"would change the model.")
    out = [(np.asarray([int(np.atleast_1d(r)[i]) if i < len(np.atleast_1d(r)) else 0
                        for i in idx], dtype=int), m) for r, m in terms]
    afull = list(a) + [float(a[-1]) if a else 1.0] * 3
    return out, [float(afull[i]) for i in idx]


def compile_model(spec: dict, ctx: Ctx, write=True) -> dict:   # noqa: C901
    if (spec.get('lattice') or {}).get('crystal') and '_crystal_geometry' not in spec:
        from lattice_geometry import resolve
        spec = resolve(spec)
    dim = int(spec["basis"]["dim"])
    dims = int(spec["lattice"]["dims"])
    a = spec["lattice"]["a"]
    a = [float(x) for x in (a if isinstance(a, (list, tuple)) else [a] * dims)]
    params = specmod.parameters(spec)
    pnames = sorted(params)

    hoppings = spec["hamiltonian"].get("hoppings") or []
    if hoppings:
        # Resolve basis aliases once. Store symbolic matrices so parameter sweeps
        # still work without carrying the input operator namespace into runtime.
        ops = specmod.operators(spec) if spec['basis'].get('tensor') or spec['basis'].get('operators') or dim <= 2 else None
        out_terms = []
        for item in hoppings:
            r = [int(x) for x in item["R"]]
            expr = specmod.hopping_matrix(item['expr'], params, dim, ops)
            out_terms.append((r, expr, dim))
        h = None
        mono_json = []
        herm = discretize.herm_error([(r, _eval_matrix(expr, dim, params)) for r, expr, _ in out_terms])
        terms_rt = [(r, _eval_matrix(expr, dim, params)) for r, expr, _ in out_terms]
        axes = axis_order(spec)
        terms_rt, a = _permute(terms_rt, a, axes)
        # route A: the real-space hoppings *are* H(k) (H(k)=sum_R T_R e^{ik.R}), so there is
        # no polynomial expansion to take a continuum limit of; the check is exact by
        # construction and recorded as 0 rather than skipped, so gate B3 can read it.
        cont = {"max_rel": 0.0,
                "note": "route A explicit hoppings: H(k) equals the Bloch sum exactly; "
                        "no polynomial continuum limit to test"}
        checks = {"hermitian_T": herm, "continuum": cont,
                  "max_range": int(max((np.max(np.abs(r)) for r, _ in terms_rt), default=0))}
        model = {"version": VERSION, "dim": dim, "dims": dims, "a": a,
                 "params": params, "monomials": [],
                 "hoppings": [{"R": [int(x) for x in it["R"]], "expr": it["expr"]} for it in hoppings],
                 "checks": checks}
    else:
        h = specmod.h_symbolic(spec)
        mono = _decompose(h, dim)
        mono_json = []
        for m, mat in sorted(mono.items()):
            base = sp.zeros(dim, dim)
            lin = {p: sp.zeros(dim, dim) for p in pnames}
            nonlinear = False
            for i in range(dim):
                for j in range(dim):
                    e = mat[i, j]
                    if e == 0:
                        continue
                    b, l = _linear_form(e, pnames)
                    if b is None:
                        nonlinear = True
                        break
                    base[i, j] = b
                    for p in pnames:
                        lin[p][i, j] = l[p]
                if nonlinear:
                    break
            if nonlinear:
                raise SystemExit(
                    "H(k) is not linear in the declared parameters; the sweep machinery "
                    "assumes linearity. Move the nonlinearity into a new parameter or "
                    "give explicit hoppings.")
            mono_json.append({
                "e": [int(x) for x in m],
                "base": m2j(np.asarray(base.tolist(), dtype=complex)),
                "lin": {p: m2j(np.asarray(lin[p].tolist(), dtype=complex)) for p in pnames
                        if lin[p] != sp.zeros(dim, dim)},
            })

        # real-space map
        terms = []
        h_num = h.subs({specmod.psym(q): v for q, v in params.items()})
        hk = sp.lambdify([PS[k] for k in KS], h_num, "numpy")
        # the map is built on all three axes and permuted into device order below:
        # truncating to `dims` axes here would drop a k_z term without saying so
        a3 = list(a) + [float(a[-1]) if a else 1.0] * 3
        for item in mono_json:
            M0 = j2m(item["base"]) + sum(params[p] * j2m(m) for p, m in item["lin"].items())
            terms += discretize.monomial_terms(item["e"], a3, dim, M0)
        terms = discretize.contiguous(terms)
        axes = axis_order(spec)
        idx = [AXIS_NAMES.index(k) for k in axes]
        # the runtime rebuilds the hoppings from these exponents, so they must be in
        # device order too -- otherwise a permuted `a` would be paired with unpermuted
        # exponents and the k_z hopping would land on component 0 with weight 0.
        kp = {ax: int(max((it["e"][AXIS_NAMES.index(ax)] for it in mono_json), default=0))
              for ax in axes}
        # device order, padded back to 3 so the file stays readable on its own
        mono_json = [dict(it, e=[int(it["e"][i]) for i in idx] + [0] * (3 - len(idx)))
                     for it in mono_json]
        terms, a = _permute(terms, a, axes)

        def hk_dev(k):
            full = [0.0, 0.0, 0.0]
            for i, v in enumerate(np.atleast_1d(k)):
                full[idx[i]] = float(v)
            return hk(*full)

        herm = discretize.herm_error(terms)
        cont = discretize.continuum_error(terms, hk_dev, a, dims=dims)
        checks = {"hermitian_T": herm, "continuum": cont,
                  "max_range": int(max(np.max(np.abs(r)) for r, _ in terms)),
                  "k_powers": kp}
        model = {"version": VERSION, "dim": dim, "dims": dims, "a": a,
                 "params": params, "monomials": mono_json, "hoppings": [],
                 "checks": checks}

    model["a"] = a
    if spec.get('_crystal_geometry'):
        model['crystal_geometry'] = spec['_crystal_geometry']
    model["axes"] = axes
    if model.get("hoppings"):
        # Keep each expression attached to its original hopping while reordering
        # only the integer vector into device axes. Zipping the sorted numerical
        # matrices with source rows misassigned bonds whenever axes are permuted.
        idx = [AXIS_NAMES.index(ax) for ax in axes]
        remapped = []
        for r, expr, _ in out_terms:
            full = r + [0] * (3 - len(r))
            dead = [AXIS_NAMES[i] for i, value in enumerate(full)
                    if i not in idx and value]
            if dead:
                raise SystemExit(f'crystal hopping R={r} runs along unused axes {dead}')
            remapped.append({'R':[full[i] for i in idx], 'expr':str(expr)})
        model["hoppings"] = remapped
    model["case_id"] = (spec.get("meta") or {}).get("id")
    model["units"] = (spec.get("meta") or {}).get("units")
    model["transport_axis"] = (spec.get("targets") or {}).get("transport_axis", "x")

    # A separate lead is part of the *model*, not of the solver: the contact is the
    # only place where T = N_modes can fail, so its parameters belong in the same
    # fingerprint as the central region (otherwise a lead swap would look like a
    # reproduced number -- R7).
    cfg = specmod.leads_cfg(spec) if spec.get("targets") is not None else {"mode": "same"}
    if cfg["mode"] == "separate":
        lead = specmod.load_lead(spec)
        if lead is None:
            raise SystemExit(f"targets.leads.mode=separate but spec/{cfg['file']} is missing")
        lm = compile_model(lead, ctx, write=False)          # no leads block -> no recursion
        model["lead"] = {"model": lm, "EF": float(cfg["EF"]), "coupling": cfg["coupling"],
                         "file": cfg["file"], "mode": "separate"}
    else:
        model["lead"] = None

    model["sha256"] = sha_obj({"dim": model["dim"], "dims": model["dims"], "a": model["a"],
                              "axes": model["axes"], "params": model["params"],
                              "monomials": model["monomials"], "hoppings": model["hoppings"],
                              **({'crystal_geometry': model['crystal_geometry']} if 'crystal_geometry' in model else {}),
                              "lead": (None if model["lead"] is None else
                                       {"sha256": model["lead"]["model"]["sha256"],
                                        "EF": model["lead"]["EF"],
                                        "coupling": model["lead"]["coupling"]})})
    model["spec_sha256"] = specmod.spec_sha(spec)
    if write:
        jdump(ctx.build_dir / "model.json", model)
    return model


def _eval_matrix(expr: sp.Matrix, dim: int, params: dict) -> np.ndarray:
    sub = {specmod.psym(p): v for p, v in params.items()}
    return np.asarray([[complex(sp.N(expr[i, j].subs(sub), 25)) for j in range(dim)] for i in range(dim)])


# ------------------------------------------------------------------- runtime
class Model:
    """Fast evaluator: build/model.json -> (R, T_R) at any parameter point."""

    def __init__(self, data: dict):
        self.data = data
        self.dim = int(data["dim"])
        self.dims = int(data["dims"])
        self.a = [float(x) for x in data["a"]]
        self.params = dict(data.get("params") or {})
        self._cache: dict[tuple, list] = {}
        ld = data.get("lead") or None
        self.lead_model = Model(ld["model"]) if ld else None
        self.lead_EF = float(ld["EF"]) if ld else None
        self.lead_coupling = str(ld.get("coupling", "device")) if ld else None

    @classmethod
    def load(cls, root=None):
        ctx = Ctx(root)
        data = jload(ctx.build_dir / "model.json")
        if data is None:
            raise SystemExit(f"{ctx.build_dir}/model.json missing; run scripts/model.py --root {ctx.root}")
        data['_root'] = str(ctx.root)
        return cls(data)

    def with_params(self, **over) -> "Model":
        m = Model(dict(self.data))
        m.params.update({k: float(v) for k, v in over.items()})
        return m

    def terms(self, params: dict | None = None) -> list[tuple[np.ndarray, np.ndarray]]:
        p = dict(self.params)
        if params:
            p.update({k: float(v) for k, v in params.items()})
        key = tuple(sorted(p.items()))
        if key in self._cache:
            return self._cache[key]
        if self.data.get("hoppings"):
            sub = {specmod.psym(k): v for k, v in p.items()}
            acc: dict[tuple, np.ndarray] = {}
            for item in self.data["hoppings"]:
                expr = specmod.hopping_matrix(item['expr'], p, self.dim)
                mat = np.asarray([[complex(sp.N(expr[i, j].subs(sub), 25))
                                   for j in range(self.dim)] for i in range(self.dim)])
                r = tuple(int(x) for x in item["R"])
                acc[r] = acc.get(r, 0) + mat
            out = [(np.array(r), m) for r, m in sorted(acc.items())]
        else:
            raw = []
            for item in self.data["monomials"]:
                M = j2m(item["base"]) + sum(p[q] * j2m(m) for q, m in item["lin"].items())
                raw += discretize.monomial_terms(item["e"], self.a, self.dim, M)
            out = discretize.contiguous(raw)
        self._cache[key] = out
        return out

    def h(self, k, params=None) -> np.ndarray:
        return discretize.bloch(self.terms(params), k, self.a)

    def onsite_and_hoppings(self, params=None):
        out = []
        for r, m in self.terms(params):
            out.append((tuple(int(x) for x in r), np.asarray(m, dtype=complex)))
        return out

    def max_range(self) -> int:
        return max(int(np.max(np.abs(r))) for r, _ in self.terms())


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="compile spec/model.yaml -> build/model.json")
    ap.add_argument("--root", default=None)
    ap.add_argument("--print", action="store_true", help="print the model instead of writing")
    args = ap.parse_args(argv)
    ctx = Ctx(args.root).require_spec()
    import pipeline
    pipeline.guard(ctx, 'build')
    spec = specmod.load(ctx.root)
    # Never compile a spec that is already known to be wrong: without this a
    # misspelled operator becomes a symbol, the term vanishes, and the model looks
    # fine (it just is not the model the author wrote).
    res = specmod.validate_spec(spec)
    hard = [r for r in res if r[0] == FAIL]
    if hard:
        print("model: REFUSED, the spec does not validate (S-gates):", file=sys.stderr)
        for _st, code, msg in hard[:12]:
            print(f"  [{code}] {msg}", file=sys.stderr)
        return 2
    model = compile_model(spec, ctx, write=not args.print)
    if args.print:
        print(jdump.__doc__ or "")
        print(model)
    else:
        print(f"wrote {ctx.build_dir/'model.json'}")
        print(f"  dim={model['dim']} dims={model['dims']} max_range={model['checks'].get('max_range')}")
        cr = (model['checks'].get('continuum') or {}).get('max_rel')
        _cont = f"{cr:.2e}" if cr is not None else "n/a"
        print(f"  herm(T)={model['checks']['hermitian_T']:.2e} continuum_rel={_cont}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
