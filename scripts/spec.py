"""Read spec/model.yaml, resolve operator names, audit the four checklists.

The four checklists of the plan are the four sections of the spec file:

  1. basis      -- spinor order, factors, degeneracy g and where it came from
  2. hamiltonian-- H0(k) terms + every parameter with unit and source
  3. fields     -- time-reversal / inversion / field terms (even when zero)
  4. lattice    -- the momentum->lattice map and the geometry it will be used on

`validate_spec` only audits *declarations*. Whether the declarations describe the
paper is decided by check_model (Hermiticity, continuum limit) and check_anchors
(numbers pre-registered from the paper).
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import itertools
import re

import numpy as np
import sympy as sp
import yaml

from common import Ctx, INCOMPLETE, NA, PASS, FAIL

OP_LETTERS = ("0", "x", "y", "z")


def psym(name: str):
    """One symbol factory: assumptions must agree or substitutions silently miss."""
    return sp.Symbol(name, real=True)


KS = tuple(psym(k) for k in ("kx", "ky", "kz"))
CLASSES = {"scalar", "mass", "soc", "tilt", "warping", "pairing", "other"}
MEANINGS = {"none", "spin", "valley", "orbital", "layer", "nambu"}


# --------------------------------------------------------------------------- io
def load(root=None) -> dict:
    ctx = Ctx(root).require_spec()
    with open(ctx.spec("model.yaml"), "r", encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    spec["_root"] = str(ctx.root)
    from lattice_geometry import resolve
    return resolve(spec)


def get_thresholds(ctx) -> dict:
    from common import jload
    th = jload(ctx.spec("thresholds.json"), {})
    return th


def spec_sha(spec: dict) -> str:
    """Hash of the *semantic* spec (no workspace path), so moving a CASE is not a rebuild."""
    from common import sha_obj
    return sha_obj({k: v for k, v in spec.items() if k != "_root"})


# --------------------------------------------------------------------- leads
def leads_cfg(spec: dict) -> dict:
    """`targets.leads`: whether the lead is the central region's own material.

    mode=same      (default) -> lead = block 0, T = N_modes is an identity
    mode=separate            -> spec/leads.yaml describes another material; the
                                interface is then a contact and the identity is gone
    """
    tgt = spec.get("targets") or {}
    raw = tgt.get("leads") or {}
    mode = str(raw.get("mode", "same") or "same")
    ef_self = float((tgt.get("energies") or {}).get("EF", 0.0))
    ef = raw.get("EF", None)
    return {"mode": mode,
            "file": str(raw.get("file", "leads.yaml") or "leads.yaml"),
            "EF": float(ef) if ef is not None else ef_self,
            "EF_explicit": ef is not None,
            "coupling": str(raw.get("coupling", "device") or "device")}


def load_lead(spec: dict) -> dict | None:
    """Read spec/leads.yaml as a *model* spec (basis + hamiltonian + lattice only).

    The device's axis mapping and Peierls gauge are injected so the lead is compiled
    by exactly the same code path as the central region (same operator resolution,
    same real-space map, same dead-axis refusal).
    """
    cfg = leads_cfg(spec)
    if cfg["mode"] != "separate":
        return None
    ctx = Ctx(spec.get("_root"))
    path = ctx.spec(cfg["file"])
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        lead = yaml.safe_load(f) or {}
    lead["_root"] = spec.get("_root")
    tgt = spec.get("targets") or {}
    lead["targets"] = {"transport_axis": tgt.get("transport_axis", "x"),
                       "transverse_axes": tgt.get("transverse_axes")}
    lead["fields"] = {}
    lead.setdefault("meta", {})
    from lattice_geometry import resolve
    return resolve(lead)


def validate_lead(lead: dict, dev: dict) -> list[tuple[str, str, str]]:
    """S11: a separate lead must live in the same Hilbert space and on the same lattice.

    Everything checked here is something that would otherwise fail much later as a
    shape error or -- worse -- silently give a contact with a different cross-section.
    """
    out: list[tuple[str, str, str]] = []

    def bad(msg):
        out.append((FAIL, "S11", msg))

    db = dev.get("basis") or {}
    lb = lead.get("basis") or {}
    if int(lb.get("dim", -1) or -1) != int(db.get("dim", -2) or -2):
        bad(f"leads.yaml basis.dim={lb.get('dim')} != model.yaml basis.dim={db.get('dim')}: "
            f"the lead must have the same spinor")
    if list(lb.get("order") or []) != list(db.get("order") or []):
        bad(f"leads.yaml basis.order={lb.get('order')} != {db.get('order')}: the block "
            f"matrices would be in different bases")
    for key in ("spin", "orbital", "valley", "layer", "nambu"):
        if (lb.get("factors") or {}).get(key) != (db.get("factors") or {}).get(key):
            bad(f"leads.yaml basis.factors.{key} differs from model.yaml: the Hilbert spaces "
                f"are not the same, so there is no block structure to couple")
    dl = dev.get("lattice") or {}
    ll = lead.get("lattice") or {}
    if int(ll.get("dims", -1) or -1) != int(dl.get("dims", -2) or -2):
        bad(f"leads.yaml lattice.dims={ll.get('dims')} != model.yaml lattice.dims={dl.get('dims')}")
    a_dev = dl.get("a")
    a_lead = ll.get("a")
    ad = [float(x) for x in (a_dev if isinstance(a_dev, (list, tuple)) else [a_dev] * 3)]
    al = [float(x) for x in (a_lead if isinstance(a_lead, (list, tuple)) else [a_lead] * 3)]
    n = max(len(ad), len(al))
    pad = lambda v: v + [v[-1]] * (n - len(v)) if v else v          # noqa: E731
    ad, al = pad(ad), pad(al)
    if any(abs(x - y) > 1e-12 * max(1.0, abs(x)) for x, y in zip(ad, al)):
        bad(f"leads.yaml lattice.a={a_lead} != model.yaml lattice.a={a_dev}: a contact "
            f"between different lattice constants is a different (commensurate) device")
    if (lead.get("fields") or {}).get("orbital_B"):
        bad("leads.yaml may not declare fields.orbital_B: the Peierls gauge is tied to the "
            "central region's geometry, so a separate lead under a field is not implemented")
    for name, p in ((lead.get("hamiltonian") or {}).get("params") or {}).items():
        if not isinstance(p, dict) or not p.get("unit") or not p.get("source"):
            bad(f"leads.yaml param {name} needs a unit and a source (same rule as C2)")
    try:
        ops = operators(lead)
        h = h_symbolic(lead)
    except Exception as exc:                                        # noqa: BLE001
        bad(f"leads.yaml H(k) does not resolve: {exc}")
        ops, h = {}, None
    if not ops:
        bad("leads.yaml operator basis is empty")
    if h is not None:
        unk = unknown_symbols(h, lead)
        if unk:
            bad(f"leads.yaml H(k) contains unknown symbols {sorted(unk)}: a misspelled "
                f"operator would be dropped silently")
    return out


# ------------------------------------------------------------------ operators
def _kron(a, b):
    """Kronecker product of two explicit sympy matrices (a (x) b)."""
    a = sp.Matrix(a); b = sp.Matrix(b)
    return sp.Matrix(sp.BlockMatrix([[a[i, j] * b for j in range(a.cols)] for i in range(a.rows)]))


def _pauli(dim: int) -> list[sp.Matrix]:
    if dim == 1:
        return [sp.eye(1)]
    if dim == 2:
        return [sp.eye(2), sp.Matrix([[0, 1], [1, 0]]),
                sp.Matrix([[0, -sp.I], [sp.I, 0]]), sp.Matrix([[1, 0], [0, -1]])]
    raise ValueError(f"no built-in operator basis for factor dimension {dim}; "
                     f"declare basis.operators explicitly")


def operators(spec: dict) -> dict[str, sp.Matrix]:
    """Name -> sympy Matrix. Two accepted declarations:

    * ``basis.tensor: [{name: s, dim: 2}, {name: t, dim: 2}]`` -> ``sx`` is the
      x operator on the ``s`` factor (identity elsewhere), ``sx_ty`` is the
      product, ``s0``/``t0`` are identities.
    * ``basis.operators: [{name: ..., matrix: [[re,im]...]}]`` for anything else
      (e.g. an 8-band Kane basis that is not a tensor product).
    """
    dim = int(spec["basis"]["dim"])
    basis = spec["basis"]
    ops: dict[str, sp.Matrix] = {}
    if basis.get("operators"):
        for item in basis["operators"]:
            mat = item["matrix"]
            m = sp.Matrix([[sp.sympify(v) if not isinstance(v, list) else
                            sp.Float(v[0]) + sp.I * sp.Float(v[1]) for v in row] for row in mat])
            if m.shape != (dim, dim):
                raise ValueError(f"basis.operators[{item['name']}] is {m.shape}, dim={dim}")
            ops[item["name"]] = m
        ops["eye"] = sp.eye(dim)
        ops["One"] = ops["eye"]
        return ops

    factors = basis.get("tensor") or [{"name": "s", "dim": dim}]
    names = [f["name"] for f in factors]
    if len(set(names)) != len(names) or any(len(n) != 1 for n in names):
        raise ValueError("basis.tensor factor names must be distinct single letters (s, t, m, n)")
    per = [_pauli(int(f["dim"])) for f in factors]
    for combo in itertools.product(*[range(len(p)) for p in per]):
        label = "_".join(names[i] + OP_LETTERS[combo[i]] for i in range(len(names)))
        m = sp.eye(1)
        for i, c in enumerate(combo):
            m = _kron(m, per[i][c])
        ops[label] = m
    # Aliases so a subset of factors may be written without naming the identities:
    # with factors s,t,n, `sx_tz` means sx (x) tz (x) I and is what a Kane-style
    # 8-band Hamiltonian actually writes.  Without this the name stayed a *Symbol*
    # and disappeared from the matrix entirely (a silent physics bug).
    for size in range(1, len(names) + 1):
        for idx in itertools.combinations(range(len(names)), size):
            for comp in itertools.product(*[range(len(per[i])) for i in idx]):
                if size == len(names) and all(c == 0 for c in comp):
                    continue                     # = eye, already there
                combo = [0] * len(names)
                for i, c in zip(idx, comp):
                    combo[i] = c
                label = "_".join(names[j] + OP_LETTERS[combo[j]] for j in range(len(names)))
                alias = "_".join(names[i] + OP_LETTERS[c] for i, c in zip(idx, comp))
                ops.setdefault(alias, ops[label])
    # `I` is sympy's imaginary unit: identity here is `eye`/`One`/`s0`/`t0`.
    ops["eye"] = sp.eye(dim)
    ops["One"] = ops["eye"]
    return ops


def unknown_symbols(h: sp.MatrixBase, spec: dict) -> set[str]:
    """Symbols left in H(k): anything that is not a momentum or a declared parameter.

    A misspelled operator (``sX_tz``, or a product name the basis does not define)
    does not raise: sympy happily keeps it as a symbol and the term silently vanishes
    from the matrix.  This is the check that turns that into a red gate.
    """
    allowed = {s.name for s in KS} | set(parameters(spec))
    found: set[str] = set()
    for e in h:
        found |= {s.name for s in e.free_symbols} if hasattr(e, "free_symbols") else set()
    return {s for s in found if s not in allowed}


def parse_expr(expr: str, spec: dict, extra: dict | None = None) -> sp.Expr:
    ns = dict(operators(spec))
    # NB: `I` must stay sympy's imaginary unit.  Binding it to the identity matrix
    # silently deleted every "1j" in a spec (1j*kx*s0 -> kx*s0), which turned a
    # non-Hermitian Hamiltonian into a Hermitian one and passed validation.
    ns.update({"kron": _kron,
               "eye": sp.eye(int(spec["basis"]["dim"])),
               "One": sp.eye(int(spec["basis"]["dim"]))})
    for ax, sym in zip(("kx", "ky", "kz"), KS):
        ns[ax] = sym
    for name in parameters(spec):
        ns[name] = psym(name)
    ns.update(extra or {})
    e = sp.sympify(expr, locals=ns)
    if not isinstance(e, sp.MatrixBase):
        e = sp.eye(int(spec["basis"]["dim"])) * e
    return e


def hopping_matrix(raw, params, dim, ops=None):
    """Normalize reviewed Route A matrices before S4, compilation and reload."""
    ns = dict(ops or {})
    ns.update({name: psym(name) for name in params})
    value = sp.sympify(raw, locals=ns)
    if isinstance(value, (list, tuple)):
        if len(value) != dim or any(not isinstance(row, (list, tuple)) or len(row) != dim for row in value):
            raise ValueError(f'hopping must be a {dim}x{dim} matrix')
        value = sp.Matrix(value)
    if dim == 1 and isinstance(value, sp.Expr):
        value = sp.Matrix([[value]])
    if not isinstance(value, sp.MatrixBase) or value.shape != (dim, dim):
        raise ValueError(f'hopping must be a {dim}x{dim} matrix')
    unknown = value.free_symbols - {psym(k) for k in params}
    if unknown:
        raise ValueError(f'undeclared hopping symbols: {sorted(map(str, unknown))}')
    if any(not isinstance(x, sp.Expr) or x.has(sp.nan, sp.zoo, sp.oo, -sp.oo) for x in value):
        raise ValueError('invalid hopping entry')
    return value


def parameters(spec: dict) -> dict[str, float]:
    """`{M0: {value: 0.2, unit: eV}}` and the bare `{M0: 0.2}` both work: a number
    must stay a number when the unit is dimensionless (see meta.units)."""
    out = {}
    for k, v in (spec["hamiltonian"].get("params") or {}).items():
        out[k] = float(v["value"] if isinstance(v, dict) else v)
    return out


PHI0 = 4.135667696e-15   # h/e in T*m^2


def flux_per_plaquette(spec: dict) -> float:
    """Perpendicular flux through one plaquette, in units of the flux quantum.

    `fields.orbital_B` is either a physical field (`unit: T`, converted with
    `lattice.a` in nm) or a dimensionless flux (`unit: phi0`, 1 = one flux
    quantum per plaquette -- what toy models actually use, because a real 1 T
    field through a 1 nm^2 plaquette is 2.4e-4 phi0).
    """
    f = ((spec.get("fields") or {}).get("orbital_B") or {})
    val = float(f.get("value", 0.0) or 0.0)
    if val == 0.0:
        return 0.0
    unit = str(f.get("unit", "") or "").strip()
    if unit in ("phi0", "phi0_per_plaquette", "flux_quantum"):
        return val
    if unit == "T":
        a = [float(x) for x in (spec.get("lattice") or {}).get("a") or []]
        if len(a) == 1:
            a = a * 2
        if len(a) < 2:
            raise SystemExit("fields.orbital_B in T needs lattice.a in nm for two axes")
        area_m2 = (a[0] * 1e-9) * (a[1] * 1e-9)
        return val * area_m2 / PHI0
    raise SystemExit(f"fields.orbital_B.unit must be 'T' or 'phi0', got {unit!r}")


def h_symbolic(spec: dict) -> sp.Matrix:
    dim = int(spec["basis"]["dim"])
    h = sp.zeros(dim, dim)
    for term in spec["hamiltonian"]["terms"]:
        h = h + parse_expr(term["expr"], spec)
    for field in (spec.get("fields") or {}).values():
        if isinstance(field, dict) and field.get("expr"):
            h = h + parse_expr(field["expr"], spec)
    return sp.expand(h)


# --------------------------------------------------------------------- audit
def validate_spec(spec: dict) -> list[tuple[str, str, str]]:
    """Return [(status, code, message)]; status is FAIL or INCOMPLETE."""
    out: list[tuple[str, str, str]] = []

    def bad(code, msg):
        out.append((FAIL, code, msg))

    def inc(code, msg):
        out.append((INCOMPLETE, code, msg))

    meta = spec.get("meta") or {}
    if not (meta.get("source") or {}).get("locator"):
        bad("S1", "meta.source.locator is empty: the model must name chapter/equation/table")
    units = (meta.get("units") or {})
    if not units.get("energy") or not units.get("length"):
        bad("S1", "meta.units must declare energy and length (a number without a unit is not a number)")
    if meta.get("source", {}).get("verified") and not (Ctx(spec["_root"]).spec("extracted.json")).exists():
        bad("S1", "source.verified=true but spec/extracted.json is missing (R8)")

    basis = spec.get("basis") or {}
    order = basis.get("order") or []
    try:
        dim = int(basis.get("dim"))
    except (TypeError, ValueError):
        dim = -1
    if dim < 1 or dim > 16:
        bad("S2", f"basis.dim={basis.get('dim')} not in 1..16")
    if len(order) != dim:
        bad("S2", f"basis.order has {len(order)} entries but dim={dim}: the spinor order must be explicit")
    if len(set(order)) != len(order):
        bad("S2", "basis.order repeats a label")
    fac = basis.get("factors") or {}
    for key in ("spin", "orbital", "valley", "layer", "nambu"):
        if key not in fac:
            bad("S2", f"basis.factors.{key} not declared (declare false, do not omit)")
    try:
        ops = operators(spec)
    except Exception as exc:
        bad("S2", f"operator basis does not resolve: {exc}")
        ops = {}
    if not ops:
        bad("S2", "operator basis is empty")
    if not basis.get("spinor_meaning"):
        bad("S2", "basis.spinor_meaning is empty: say what the spinor physically is")

    deg = basis.get("degeneracy") or {}
    try:
        g = int(deg.get("g"))
    except (TypeError, ValueError):
        g = 0
    if g < 1:
        bad("S3", "basis.degeneracy.g must be an integer >= 1")
    meaning = deg.get("meaning")
    if meaning not in MEANINGS:
        bad("S3", f"degeneracy.meaning={meaning!r} not in {sorted(MEANINGS)}")
    elif meaning == "none" and g != 1:
        bad("S3", "meaning=none requires g=1")
    elif meaning == "spin" and g not in (1, 2):
        bad("S3", "meaning=spin requires g in {1,2}")
    elif meaning in ("valley", "orbital", "layer") and g < 2:
        bad("S3", f"meaning={meaning} requires g>=2 (the degeneracy is not in the spinor)")
    elif meaning == "nambu" and g != 1:
        bad("S3", "meaning=nambu requires g=1: the particle-hole copy is a row/column of the "
                  "matrix, so multiplying by g again double counts it")
    if fac.get("spin") and meaning == "spin":
        bad("S3", "basis.factors.spin=true and degeneracy.meaning=spin: the spinor already "
                  "contains the spin, so multiplying by g=2 would double count it. "
                  "g counts degeneracies OUTSIDE the spinor (use meaning=none, g=1)")
    if fac.get("nambu") and g != 1:
        bad("S3", "basis.factors.nambu=true requires g=1: particle-hole doubling is in the matrix")
    if deg.get("kind") not in ("paper", "convention", "textbook"):
        bad("S3", "degeneracy.kind must be paper|convention|textbook (R5b)")
    elif deg.get("kind") != "paper":
        from common import jload
        dec = jload(Ctx(spec["_root"]).spec("decisions.json"), {}) or {}
        items = dec.get("items", dec if isinstance(dec, list) else [])
        ok = any(d.get("amendment") == "degeneracy_decision" and "degeneracy" in (d.get("fields") or [])
                 for d in items)
        if not ok:
            bad("S3", "degeneracy.kind != paper requires a decisions.json item "
                      "amendment='degeneracy_decision', fields=['degeneracy'] (R5b)")
    if not deg.get("basis"):
        bad("S3", "degeneracy.basis is empty: give page/equation or say 'no paper'")

    ham = spec.get("hamiltonian") or {}
    params = ham.get("params") or {}
    terms = ham.get("terms") or []
    if not terms and not ham.get("hoppings"):
        bad("S4", "hamiltonian has neither terms nor hoppings")
    seen = set()
    used = set()
    for t in terms:
        tid = t.get("id")
        if not tid or tid in seen:
            bad("S4", f"hamiltonian term id {tid!r} missing or duplicated")
        seen.add(tid)
        if t.get("class") not in CLASSES:
            bad("S4", f"term {tid}: class={t.get('class')!r} not in {sorted(CLASSES)}")
        if t.get("class") == "pairing" and not fac.get("nambu"):
            bad("S12", f"term {tid}: class=pairing but basis.factors.nambu is false. The pairing "
                       f"potential is off-diagonal in particle-hole space; without the Nambu "
                       f"doubling the term is either a normal-state hybridisation or vanishes, "
                       f"and the reported T would be a normal-state transmission, not a "
                       f"superconducting conductance. Set basis.factors.nambu: true (which "
                       f"requires degeneracy.g=1) or reclassify the term.")
        try:
            e = parse_expr(t["expr"], spec)
            used |= {s.name for s in e.free_symbols if s.name in params}
        except Exception as exc:
            bad("S4", f"term {tid} does not parse: {exc}")
    # route A: the parameters also live in the explicit hopping expressions
    for it in (ham.get("hoppings") or []):
        try:
            e = hopping_matrix(it.get('expr', ''), params, dim, operators(spec))
            used |= {s.name for s in e.free_symbols if s.name in params}
        except Exception as exc:
            bad("S4", f"hopping R={it.get('R')} does not parse: {exc}")
    try:
        unk = unknown_symbols(h_symbolic(spec), spec)
    except Exception as exc:
        unk = set()
        bad("S4", f"H(k) does not build: {exc}")
    if unk:
        bad("S4", f"unknown symbol(s) {sorted(unk)} in H(k): every name must be a momentum "
                  f"kx/ky/kz, a declared param, or an operator of the basis "
                  f"(a misspelled operator would otherwise vanish from the matrix)")
    for name, p in params.items():
        if not isinstance(p, dict):
            bad("S5", f"param {name} is a bare number: declare {{value, unit, source}}")
            continue
        if not p.get("unit"):
            bad("S5", f"param {name} has no unit")
        if not p.get("source"):
            bad("S5", f"param {name} has no source (table/equation/page)")
        try:
            float(p.get("value"))
        except (TypeError, ValueError):
            bad("S5", f"param {name} has no numeric value")
    missing = sorted(used - set(params))
    if missing:
        bad("S4", f"parameters used by terms but not declared: {missing}")
    unused = sorted(set(params) - used)
    if unused:
        out.append((INCOMPLETE, "S4", f"declared but unused parameters: {unused}"))

    try:
        h = h_symbolic(spec)
        bad_pairs = []
        for i in range(dim):
            for j in range(i, dim):
                diff = sp.simplify(sp.expand(h[i, j] - sp.conjugate(h[j, i])))
                if diff != 0:
                    bad_pairs.append((i, j, str(diff)))
        if bad_pairs:
            i, j, diff = bad_pairs[0]
            bad("S6", f"H(k) is not Hermitian: H[{i},{j}] - H[{j},{i}]^* = {diff} != 0 "
                      f"(Hermitian matrices: sigma_y is Hermitian, so k_y*sigma_y is fine; "
                      f"i*k_y*sigma_y is not)")
    except Exception as exc:
        bad("S6", f"H(k) cannot be assembled: {exc}")

    lat = spec.get("lattice") or {}
    if int(lat.get("dims", 0)) not in (1, 2, 3):
        bad("S7", "lattice.dims must be 1, 2 or 3")
    if not lat.get("mapping"):
        bad("S7", "lattice.mapping is not declared (list 4 must be an assertion)")
    if not lat.get("a"):
        bad("S7", "lattice.a is not declared")
    mp = lat.get("mapping") if isinstance(lat.get("mapping"), dict) else {}
    dp = mp.get("declared_powers") or {}
    if not dp:
        bad("S7", "lattice.mapping.declared_powers is empty: the momentum order is an "
                  "assertion (gate B1 compares it with the compiled model)")
    else:
        tg = spec.get("targets") or {}
        dims = int(lat.get("dims", 0) or 0)
        tr = str(tg.get("transport_axis", "x"))
        rest = tg.get("transverse_axes")
        rest = list(rest) if rest else [k for k in ("x", "y", "z") if k != tr][:max(0, dims - 1)]
        for ax in [tr] + [str(k) for k in rest]:
            if ax not in dp:
                bad("S7", f"lattice.mapping.declared_powers.{ax} missing: the device axes are "
                          f"{[tr] + [str(k) for k in rest]} (transport first)")

    sym = spec.get("symmetry") or {}
    for key in ("time_reversal", "inversion", "spin_rotation"):
        if key not in sym:
            bad("S8", f"symmetry.{key} not declared (declare broken=true/false + mechanism)")
        elif "broken" not in sym[key] or not sym[key].get("mechanism"):
            bad("S8", f"symmetry.{key} needs broken:bool and mechanism")
    pred = sym.get("predicted") or {}
    if pred.get("beta") not in (1, 2, 4):
        bad("S8", "symmetry.predicted.beta must be 1, 2 or 4")
    if int(pred.get("s", 0)) < 1:
        bad("S8", "symmetry.predicted.s must be >= 1")
    if int(pred.get("k_channels", 0)) < 1:
        bad("S8", "symmetry.predicted.k_channels must be >= 1")
    if not pred.get("basis"):
        bad("S8", "symmetry.predicted.basis is empty: it must state why this class")

    fields = spec.get("fields") or {}
    for key in ("zeeman", "exchange", "orbital_B", "sublattice_bias", "strain"):
        if key not in fields:
            bad("S9", f"fields.{key} not declared; a field that is 'zero' must be written as zero")
    # A field that cannot reach H(k) is worse than a missing field: it looks declared.
    # h_symbolic() merges whatever has an `expr`; everything else must be a form this
    # code actually applies (Peierls flux).  Anything left over is a silent no-op -> FAIL.
    for key, field in fields.items():
        if not isinstance(field, dict):
            bad("S9", f"fields.{key} must be a mapping ({{expr: ...}} or {{value, unit}})")
            continue
        if field.get("expr") or key == "orbital_B":
            continue
        if key == "strain":
            d = [abs(float(field.get(k, 0) or 0)) for k in ("dM0", "dM1")]
            if any(d):
                bad("S9", "fields.strain.dM0/dM1 changes no matrix element: there is no generic "
                          "M0/M1 to shift. Write the strain as an explicit term with its own "
                          "parameter (terms: {expr: 'dM0*eye'}, params.dM0) so that it reaches "
                          "H(k) and can be scanned")
            continue
        bad("S9", f"fields.{key} has no `expr` and no value form this code applies: it would be "
                  f"silently ignored (write {{expr: '...'}} to put it into H(k))")
    try:
        flux = flux_per_plaquette(spec)
    except SystemExit as exc:
        bad("S9", str(exc))
        flux = 0.0
    if flux:
        lat = spec.get("lattice") or {}
        if int(lat.get("dims", 0) or 0) < 2:
            bad("S9", "orbital_B != 0 needs dims >= 2: the Peierls phase uses a transverse "
                      "coordinate (Landau gauge A = (-B*y, 0), B along z)")
        if (spec.get("targets") or {}).get("transport_axis", "x") != "x":
            bad("S9", "orbital_B != 0 is implemented for transport along x only "
                      "(gauge A = (-B*y,0)); rotate the model instead")

    tgt = spec.get("targets") or {}
    ta = tgt.get("transport_axis", "x")
    tx = tgt.get("transverse_axes")
    nd = int((spec.get("lattice") or {}).get("dims", 0) or 0)
    if tx is not None:
        names = [str(k) for k in tx]
        if len(names) != max(0, nd - 1):
            bad("S10", f"targets.transverse_axes={names} must list dims-1={max(0, nd - 1)} axes")
        if ta in names or any(k not in ("x", "y", "z") for k in names):
            bad("S10", f"targets.transverse_axes={names} repeats the transport axis or is not x/y/z")
    elif nd < 3:
        bad("S10", f"lattice.dims={nd} but targets.transverse_axes is unset: the device would "
                   f"guess which axis is transverse (R1: no guessing)")
    geo = tgt.get("geometry") or {}
    for k in ("label", "L", "W"):
        if k not in geo:
            bad("S10", f"targets.geometry.{k} missing")
    if tgt.get("transport_axis") not in ("x", "y", "z"):
        bad("S10", "targets.transport_axis must be x/y/z")
    if "EF" not in (tgt.get("energies") or {}):
        bad("S10", "targets.energies.EF missing")
    w = tgt.get("w_grid") or []
    if len(w) < 4 or sorted(w) != w or min(w) != 0:
        bad("S10", "targets.w_grid must be sorted, start at 0 and have >=4 points")
    if int((tgt.get("ensemble") or {}).get("nconf", 0)) < 50:
        bad("S10", "targets.ensemble.nconf must be >= 50 (a curve is an ensemble, not a sample)")

    # ---- leads: a different material for the contacts is a different claim
    cfg = leads_cfg(spec)
    if cfg["mode"] not in ("same", "separate"):
        bad("S11", f"targets.leads.mode={cfg['mode']!r} not in same|separate")
    if cfg["coupling"] not in ("device", "lead", "mean"):
        bad("S11", f"targets.leads.coupling={cfg['coupling']!r} not in device|lead|mean "
                   f"(the interface bond is a choice; it has to be written down)")
    if cfg["mode"] == "separate":
        lead = load_lead(spec)
        if lead is None:
            bad("S11", f"targets.leads.mode=separate but spec/{cfg['file']} is missing")
        else:
            out.extend(validate_lead(lead, spec))
            try:
                compile_lead_check(lead)
            except SystemExit as exc:
                bad("S11", f"leads.yaml does not compile: {exc}")
        if not cfg["EF_explicit"]:
            inc("S11", "targets.leads.EF unset: the lead is evaluated at the centre's EF, "
                        "i.e. no contact potential step (write EF explicitly to say so)")
    return out


def compile_lead_check(lead: dict) -> None:
    """Compile the lead model in-process (rotations, dead axes, Hermiticity).

    Kept here (not in model.py) so that S11 can report a *spec* problem instead of
    letting the user meet a stack trace at build time.  `model.py` then compiles it
    for real -- same code, so a pass here is not a second implementation.
    """
    from common import Ctx
    import model as M
    M.compile_model(lead, Ctx(lead.get("_root")), write=False)


def summary(problems) -> tuple[str, list[str]]:
    fails = [m for s, c, m in problems if s == FAIL]
    incs = [m for s, c, m in problems if s == INCOMPLETE]
    if fails:
        return FAIL, fails + incs
    if incs:
        return INCOMPLETE, incs
    return PASS, []
