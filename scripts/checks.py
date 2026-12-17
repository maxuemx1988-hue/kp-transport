"""The gate registry: every claim this skill makes is one function here.

A gate never raises.  It returns a status so that "not yet checked" (INCOMPLETE),
"cannot be checked here" (NOT_APPLICABLE / BLOCKED_ENV) and "checked and wrong"
(FAIL) stay distinguishable.  Collapsing those three into one "ok=False" is how
reproducibility tools end up lying.

Each gate names the rule it enforces:
  C1..C4  the four checklists of the plan (basis / H0 / fields+symmetry / lattice)
  R1..R8  the red lines (no case, coach-only reference, three gates, anchors
          first, decisions immutable, degeneracy from the paper, budget first,
          numbers not hand-written, citations are not evidence)
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import json
import re
from dataclasses import dataclass

import numpy as np

import ledger
import spec as S
from common import (BLOCKED, Ctx, FAIL, INCOMPLETE, NA, PASS, jload, sha_file)

STAGES = ("spec", "register", "build", "layers", "symmetry", "wire", "clean", "ensemble", "stats", "predict", "report")

# Ledger kinds that are physics claims.  "result" (clean limit, T(E) sweep) is not
# one: T = g*N_modes is an identity of the solver, so it cannot bias an anchor and
# must not be able to freeze the registration (R4 would lose its meaning).
PRODUCTION = ("ensemble", "stats", "predict")


@dataclass
class Gate:
    code: str
    title: str
    stage: str
    rule: str
    fn: object

    def run(self, ctx):
        try:
            return self.fn(ctx)
        except SystemExit as exc:
            return FAIL, str(exc), {}
        except Exception as exc:  # a crashing gate is a failing gate, not a silent pass
            return FAIL, f"{type(exc).__name__}: {exc}", {}


GATES: list[Gate] = []


def gate(code, title, stage, rule=""):
    def deco(fn):
        GATES.append(Gate(code, title, stage, rule, fn))
        return fn
    return deco


def reached(ctx) -> str:
    """Highest stage for which the artefacts exist."""
    if not (ctx.spec("model.yaml").exists() and ctx.spec("thresholds.json").exists()):
        return "none"
    st = "spec"
    if ledger.first(ctx, "anchors"):
        st = "register"
    if (ctx.build_dir / "model.json").exists():
        st = "build"
    if (ctx.results_dir / "principal_layer.json").exists():
        st = "layers"
    if (ctx.results_dir / "symmetry.json").exists():
        st = "symmetry"
    if (ctx.results_dir / "wire.json").exists():
        st = "wire"
    if (ctx.results_dir / "clean.json").exists():
        st = "clean"
    ens = jload(ctx.results_dir / "ensemble.json")
    if ens and ens.get("w") and all(all(v is not None for v in ens["G"][f"{w:.6f}"]) for w in ens["w"]):
        st = "ensemble"
    if (ctx.results_dir / "stats.json").exists():
        st = "stats"
    if (ctx.results_dir / "predict.json").exists() or (ctx.results_dir / "wigner.json").exists():
        st = "predict"
    if (ctx.reports_dir / "REPORT.md").exists():
        st = "report"
    return st


def _spec_problems(ctx, codes):
    sp = S.load(ctx.root)
    probs = S.validate_spec(sp)
    mine = [p for p in probs if p[1] in codes]
    fails = [m for s, c, m in mine if s == FAIL]
    incs = [m for s, c, m in mine if s == INCOMPLETE]
    if fails:
        return FAIL, "; ".join(fails), {"codes": sorted({c for s, c, m in mine if s == FAIL})}
    if incs:
        return INCOMPLETE, "; ".join(incs), {"codes": sorted({c for s, c, m in mine if s == INCOMPLETE})}
    return PASS, "", {"codes": sorted(codes)}


# ------------------------------------------------------------------ process
@gate("D1", "task contract is explicit, consistent and frozen", "spec", "R1")
def d1(ctx):
    import task_contract
    return task_contract.gate(ctx)


@gate('D2', 'model-1 full-flow decisions and configured PDF image-OCR are recorded', 'spec', 'R1')
def d2(ctx):
    import pipeline
    return pipeline.gate(ctx)


@gate("P1", "CASE exists: spec/ is the only entry point (R1)", "spec", "R1")
def p1(ctx):
    return PASS, str(ctx.root), {}


@gate("P2", "ledger hash chain verifies (history was not rewritten)", "spec", "R5")
def p2(ctx):
    ok, bad = ledger.verify(ctx)
    return (PASS if ok else FAIL), ("; ".join(bad) if bad else ""), {"n": len(ledger.entries(ctx))}


@gate("P3", "anchors were registered before the first result (R4)", "clean", "R4")
def p3(ctx):
    ents = ledger.entries(ctx)
    res = [e for e in ents if e["kind"] in PRODUCTION]
    # the registration that counts is the last one before the first production number
    a = None
    for e in ents:
        if res and e["n"] >= res[0]["n"]:
            break
        if e["kind"] == "anchors":
            a = e
    if not a:
        return FAIL, "no anchors entry in the ledger before the first result: register.py was not run", {}
    # Frozen window bytes matter even before production; a later edit must not
    # silently change what T1 tests. This cannot detect metadata wrong at freeze
    # time; the independent G3 cross-file check handles that case.
    for name, key in (("anchors.json", "anchors_sha"), ("plateau.json", "plateau_sha")):
        if not ctx.spec(name).is_file() or sha_file(ctx.spec(name)) != a.get(key):
            return FAIL, f"spec/{name} changed or missing after registration; use a fresh CASE", {}
    if 'sizes_sha' in a and sha_file(ctx.spec('sizes.json')) != a['sizes_sha']:
        return FAIL, 'spec/sizes.json changed after registration; use a fresh CASE', {}
    if ((jload(ctx.spec('sizes.json'), {}) or {}).get('paper_source_claim') or
            (jload(ctx.spec('sizes.json'), {}) or {}).get('source_claim')):
        frozen = (a.get('input_artifacts') or {}).get('spec/extracted.json')
        if not frozen or sha_file(ctx.spec('extracted.json')) != frozen:
            return FAIL, 'paper size extraction changed or was not frozen before production', {}
    if not res:
        return PASS, "registered, no production number yet", {"ledger_n": a["n"]}
    return PASS, f"anchors n={a['n']} < first result n={res[0]['n']}", {"ledger_n": a["n"]}


@gate("P4", "decisions are immutable once written (R5)", "register", "R5")
def p4(ctx):
    a = ledger.first(ctx, "anchors")
    now = sha_file(ctx.spec("decisions.json"))
    if not a:
        return INCOMPLETE, "register.py has not run", {}
    if now == a.get("decisions_sha"):
        return PASS, "", {}
    later = [e for e in ledger.entries(ctx) if e["kind"] == "decision"
             and e.get("decisions_sha") == now]
    if later:
        return PASS, f"amended by a recorded decision at n={later[-1]['n']}", {}
    return FAIL, "spec/decisions.json differs from the registered copy without a ledger entry", {}


@gate("P7", "comparison tolerances are the registered ones (R6)", "register", "R6")
def p7(ctx):
    a = ledger.last(ctx, "anchors")   # a --force re-registration is the current one
    if not a:
        return INCOMPLETE, "register.py has not run", {}
    now = sha_file(ctx.spec("thresholds.json"))
    if now == a.get("thresholds_sha"):
        return PASS, "spec/thresholds.json is byte-identical to the registered copy", {}
    later = [e for e in ledger.entries(ctx) if e["kind"] == "decision"
             and e.get("thresholds_sha") == now]
    if later:
        return PASS, (f"amended at n={later[-1]['n']}: "
                      f"{str(later[-1].get('reason'))[:70]}"), {}
    return FAIL, ("spec/thresholds.json changed after registration without a recorded "
                  "amendment: loosening a tolerance after seeing the number is not a "
                  "result (R6)"), {}


@gate("P5", "budget was registered before the ensemble (R6)", "ensemble", "R6")
def p5(ctx):
    a = ledger.first(ctx, "anchors")
    ens = ledger.last(ctx, "ensemble")
    if not a:
        return INCOMPLETE, "register.py has not run", {}
    if not ens:
        return INCOMPLETE, "no ensemble yet", {}
    if not a.get("budget_total_cpuh"):
        return FAIL, "no total_cpuh was registered before the run", {}
    proj = ens.get("projected_cpuh")
    if proj is None:
        return INCOMPLETE, "ensemble entry recorded no projected cost", {}
    cap = float(a["budget_total_cpuh"])
    return (PASS if proj <= cap else FAIL), f"projected {proj:.3g} <= cap {cap:.3g} CPU-h", {}


@gate("P6", "code/model/thresholds unchanged since the last number (R7)", "clean", "R7")
def p6(ctx):
    hard = ledger.stale(ctx)
    soft = [x for x in ledger.stale(ctx, hard_only=False) if x not in hard]
    detail = "; ".join(hard)
    if soft and not hard:
        detail = "numbers still valid; non-physics code changed (" + "; ".join(soft) + ")"
    elif soft:
        detail += " | also non-physics: " + "; ".join(soft)
    return (PASS if not hard else FAIL), detail, {"hard": hard, "soft": soft}


# ---------------------------------------------------------------- checklists
@gate("A1", "every registered anchor was compared to a measurement", "stats", "R4")
def a1(ctx):
    d = jload(ctx.results_dir / "anchors.json")
    if not d:
        return INCOMPLETE, "results/anchors.json missing: run scripts/anchors_check.py", {}
    inc = [r["id"] for r in d["rows"] if r["status"] == INCOMPLETE]
    return (PASS if not inc else INCOMPLETE), \
        (f"{d['n_agree']} agree, {d['n_disagree']} disagree" if not inc
         else f"not comparable: {inc}"), {"status": d["status"]}


@gate("A2", "no anchor of the paper is violated (controls are reported separately)", "stats", "R4")
def a2(ctx):
    d = jload(ctx.results_dir / "anchors.json")
    if not d:
        return INCOMPLETE, "no anchors comparison yet", {}
    rows = d["rows"]
    # Only kind=paper anchors are claims of the paper.  A theory control (RMT/GOE) or
    # an algorithmic identity that is violated is a finding about the model, not a
    # disagreement with the paper, and must not be reported as one (R9).
    bad = [f"{r['id']}: {r['measured']:.4f} vs {r['expect']} ({r.get('detail','')})"
           for r in rows if r["status"] == FAIL and r.get("kind", "paper") == "paper"]
    ctrl = [f"{r['id']} ({r.get('kind')}, {'falsified as predicted' if r.get('falsified_as_predicted') else 'failed'})"
            for r in rows if r["status"] == FAIL and r.get("kind", "paper") != "paper"]
    detail = ("; ".join(bad) if bad
              else f"paper anchors {d.get('paper_agree', '?')}/{d.get('n_paper', '?')} agree")
    if ctrl:
        detail += f" | controls (not paper claims): {ctrl}"
    return (PASS if not bad else FAIL), detail, {}


@gate("A3", "anchors carry a checkable provenance: kind, and a verbatim quote for paper (R9)",
      "register", "R9")
def a3(ctx):
    anc = jload(ctx.spec("anchors.json")) or {}
    items = anc.get("items") or []
    if not items:
        return INCOMPLETE, "spec/anchors.json has no items", {}
    ext = {i.get("claim") for i in
           (jload(ctx.spec("extracted.json"), {}) or {}).get("items", [])}
    bad = []
    for a in items:
        k = a.get("kind")
        if k not in ("paper", "theory", "algorithmic"):
            bad.append(f"{a.get('id')}: kind={k!r}")
            continue
        if k == "paper":
            q = a.get("quote") or ""
            if not (a.get("locator") and a.get("from_claim")):
                bad.append(f"{a.get('id')}: paper anchor missing locator/from_claim")
            elif "..." in q or "\u2026" in q:
                bad.append(f"{a.get('id')}: quote is a splice of two passages")
            elif a.get("from_claim") not in ext:
                bad.append(f"{a.get('id')}: from_claim={a.get('from_claim')!r} not in extracted.json")
    npap = sum(a.get("kind") == "paper" for a in items)
    return (PASS if not bad else FAIL), ("; ".join(bad) if bad else
            f"{len(items)} anchors typed, {npap} of them claims of the paper"), {}


def _first_nm_after(word, text):
    m = re.search(word + r"\b[^0-9]{0,40}?(\d+(?:\.\d+)?)\s*nm", text or "", re.I)
    return float(m.group(1)) if m else None


def _cell_a(a, i):
    """lattice.a may be a scalar (cubic) or a per-axis list."""
    if isinstance(a, (int, float)):
        return float(a)
    try:
        return float(a[i])
    except (TypeError, IndexError, KeyError):
        return None


@gate("A4", "each anchor's declared operation is the one that was measured (R10)",
      "stats", "R10")
def a4(ctx):
    d = jload(ctx.results_dir / "anchors.json")
    if not d:
        return INCOMPLETE, "no anchors comparison yet", {}
    mm = d.get("definition_mismatch") or []
    return (PASS if not mm else FAIL), (("operation mismatches reported as NA: " + ", ".join(mm))
            if mm else "every anchor names the operation its metric measures"), {}


@gate("G1", "the device is the geometry the CASE claims to reproduce, or an exemption is registered (R5)",
      "register", "R5")
def g1(ctx):
    """A declared device can still be the wrong device.

    If the CASE says it reproduces a paper, the paper's own geometry (extracted into
    spec/extracted.json with a verbatim quote) is a number this CASE makes a claim
    about.  A silent narrower/wider ribbon is exactly the kind of undeclared choice
    R5 forbids: the width sets the number of modes, so it changes the answer.
    """
    spec = S.load(ctx.root)
    src = (spec.get("meta") or {}).get("source") or {}
    if src.get('kind')=='paper' and not __import__('study').paper_comparison(ctx):
        return NA,'model origin is paper; this study does not claim its finite device geometry',{}
    if src.get("kind") != "paper":
        return NA, "source.kind != paper: no paper geometry to reproduce", {}
    items = (jload(ctx.spec("extracted.json"), {}) or {}).get("items") or []
    geo = [i for i in items
           if "nm" in (str(i.get("value", "")) + str(i.get("quote", "")))]
    blob = " ".join(str(i.get("quote", "")) + " " + str(i.get("value", "")) for i in geo)
    paper_w = _first_nm_after("width", blob)
    paper_l = _first_nm_after("length", blob)
    if paper_w is None and paper_l is None:
        return NA, "no width/length in nm recorded in spec/extracted.json", {}
    tgt = (spec.get("targets") or {}).get("geometry") or {}
    axes = (spec.get("targets") or {}).get("transverse_axes") or []
    a = (spec.get("lattice") or {}).get("a") or []
    ai = {"x": 0, "y": 1, "z": 2}.get(str(axes[0]), 1) if axes else 1
    dev = {}
    try:
        shape=__import__('study').physical_shape(spec)
        unit=str((spec.get('meta') or {}).get('units',{}).get('length','Angstrom')).lower()
        to_nm={'angstrom':.1,'a':.1,'å':.1,'nm':1.,'pm':.001}.get(unit)
        if to_nm is None:return INCOMPLETE,'length unit has no registered nm conversion',{}
        dev={'length':shape['physical_lengths'][0]*to_nm,'width':shape['physical_lengths'][1]*to_nm}
    except (ValueError,KeyError,IndexError,TypeError) as exc:
        return INCOMPLETE,'physical geometry mapping unavailable: '+str(exc),{}
    if not dev:
        return NA, "device geometry has no usable L/W against the lattice", {}
    tol = 0.05
    bad = [f"{name}: device {dev[name]:.2f} nm vs paper {pap:.3f} nm"
           for name, pap in (("width", paper_w), ("length", paper_l))
           if pap is not None and name in dev and abs(dev[name] - pap) / pap > tol]
    if not bad:
        return PASS, ("device " + ", ".join(f"{k}={v:.2f} nm" for k, v in dev.items())
                      + f" matches the paper's geometry"), {}
    dec = (jload(ctx.spec("decisions.json"), {}) or {}).get("items") or []
    ex = [d for d in dec if re.search(r"geom|width|\u5bbd|\u51e0\u4f55",
                                      str(d.get("id", "")) + str(d.get("question", "")), re.I)]
    if ex:
        return PASS, (f"exempted by decision {ex[0].get('id')} "
                      f"(chosen={ex[0].get('chosen')}): " + "; ".join(bad)), {"exemption": ex[0].get("id")}
    return FAIL, ("device is not the paper's geometry and no decision exempts it: "
                  + "; ".join(bad)), {}


@gate("G2", "L and W preserve the paper's aspect ratio: scaled by one factor, not one side",
      "register", "R5")
def g2(ctx):
    """G1 checks the device matches the paper's size; G2 checks it matches its SHAPE.

    Changing only one dimension is not a smaller copy of the same device: it changes
    L/W, which changes the regime (the mode count goes as W; edge-vs-bulk scattering
    depends on L/W).  A device must either take the paper's L and W, or scale both by
    one factor.  The exemption is narrower than G1's on purpose: a decision that only
    talks about width does NOT exempt an aspect-ratio change.
    """
    spec = S.load(ctx.root)
    src = (spec.get("meta") or {}).get("source") or {}
    if src.get('kind')=='paper' and not __import__('study').paper_comparison(ctx):
        return NA,'model origin is paper; physical study shape is independently specified',{}
    if src.get("kind") != "paper":
        return NA, "source.kind != paper: no paper shape to preserve", {}
    items = (jload(ctx.spec("extracted.json"), {}) or {}).get("items") or []
    geo = [i for i in items
           if "nm" in (str(i.get("value", "")) + str(i.get("quote", "")))]
    blob = " ".join(str(i.get("quote", "")) + " " + str(i.get("value", "")) for i in geo)
    paper_w = _first_nm_after("width", blob)
    paper_l = _first_nm_after("length", blob)
    if paper_w is None or paper_l is None:
        return NA, "paper needs BOTH length and width in nm to check the aspect ratio", {}
    tgt = (spec.get("targets") or {}).get("geometry") or {}
    a = (spec.get("lattice") or {}).get("a") or []
    axes = (spec.get("targets") or {}).get("transverse_axes") or []
    ai = {"x": 0, "y": 1, "z": 2}.get(str(axes[0]), 1) if axes else 1
    try:
        shape=__import__('study').physical_shape(spec)
        unit=str((spec.get('meta') or {}).get('units',{}).get('length','Angstrom')).lower()
        to_nm={'angstrom':.1,'a':.1,'å':.1,'nm':1.,'pm':.001}.get(unit)
        if to_nm is None:return INCOMPLETE,'length unit has no registered nm conversion',{}
        dev_l,dev_w=[x*to_nm for x in shape['physical_lengths'][:2]]
    except (ValueError,KeyError,IndexError,TypeError) as exc:
        return INCOMPLETE,'physical geometry mapping unavailable: '+str(exc),{}
    f_l, f_w = dev_l / paper_l, dev_w / paper_w
    diff = abs(f_l - f_w) / max(abs(f_l), abs(f_w), 1e-9)
    if diff <= 0.05:
        if abs(f_l - 1.0) <= 0.02:
            return PASS, f"device is the paper's size (Lx{f_l:.3f}, Wx{f_w:.3f})", {}
        return PASS, f"L and W scaled by one factor (Lx{f_l:.3f}, Wx{f_w:.3f})", {}
    dec = (jload(ctx.spec("decisions.json"), {}) or {}).get("items") or []
    ex = [d for d in dec
          if re.search(r"aspect|ratio|\u6bd4\u4f8b|L/W|\u7f29\u653e",
                       str(d.get("id", "")) + str(d.get("question", "")), re.I)]
    if ex:
        return PASS, (f"exempted by decision {ex[0].get('id')}: Lx{f_l:.3f} != Wx{f_w:.3f}"), \
            {"exemption": ex[0].get("id")}
    return FAIL, (f"L and W not scaled by one factor: Lx{f_l:.3f}, Wx{f_w:.3f} "
                  f"(device L/W={dev_l / dev_w:.3f} vs paper {paper_l / paper_w:.3f})"), {}


@gate("G3", "plateau metadata and mandatory internal fixed-aspect size ladder match the active device",
      "register", "R5")
def g3(ctx):
    """Validate the model-based ladder before registration; paper evidence is separate."""
    from consistency import plateau_problems
    import size_protocol
    spec = S.load(ctx.root)
    plateau = jload(ctx.spec("plateau.json"), {}) or {}
    problems = plateau_problems(spec, plateau)
    task = __import__('task_contract').load(ctx) or {}
    measuring = task.get('mode') in __import__('task_contract').MEASURING_MODES
    sizes = jload(ctx.spec('sizes.json'), {}) or {}
    if measuring or sizes.get('rungs') or sizes.get('protocol'):
        problems.extend(size_protocol.problems(ctx, sizes))
    if problems:
        return FAIL, '; '.join(problems), {'cross_file_problems': problems}
    if not measuring:
        return PASS, 'size ladder not required for model-only task', {}
    rungs = sizes.get('rungs') or []
    return PASS, f"{len(rungs)} internal fixed-aspect rung(s), paper comparison={('registered' if sizes.get('paper_curves') else 'not registered')}", {}


@gate("C1", "checklist 1: basis space, spinor order, degeneracy g", "spec", "C1")
def c1(ctx):
    return _spec_problems(ctx, {"S1", "S2", "S3"})


@gate("C2", "checklist 2: clean H0(k) terms, units, sources, Hermiticity", "spec", "C2")
def c2(ctx):
    return _spec_problems(ctx, {"S4", "S5", "S6"})


@gate("C3", "checklist 3: T/P breaking, fields, RMT class declared", "spec", "C3")
def c3(ctx):
    return _spec_problems(ctx, {"S8", "S9"})


@gate("C4", "checklist 4: lattice map, geometry, targets", "spec", "C4")
def c4(ctx):
    return _spec_problems(ctx, {"S7", "S10"})


@gate("C3b", "the declared symmetry class is the class H(k) actually has", "symmetry", "C3")
def c3b(ctx):
    d = jload(ctx.results_dir / "symmetry.json")
    if not d:
        return INCOMPLETE, "results/symmetry.json missing: run scripts/symmetry_check.py", {}
    if d["status"] != PASS:
        return FAIL, "; ".join(d.get("problems", [])) or "declared class inconsistent", {}
    return PASS, f"beta={d['beta_computed']} from the operators found " \
                 f"(TRS: {[t['op'] for t in d['trs']] or 'none'}, " \
                 f"P: {[i['op'] for i in d['inversion']] or 'none'})", {}


# -------------------------------------------------------------------- build
@gate("B1", "compiled model matches the current spec", "build", "C2")
def b1(ctx):
    m = jload(ctx.build_dir / "model.json")
    if not m:
        return INCOMPLETE, "build/model.json missing: run scripts/model.py --root .", {}
    want = S.spec_sha(S.load(ctx.root))
    if m.get("spec_sha256") != want:
        return FAIL, f"model.json was built from a different spec ({m.get('spec_sha256')[:12]})", {}
    sp = S.load(ctx.root)
    kp = m.get("checks", {}).get("k_powers", {})
    decl = ((sp.get("lattice") or {}).get("mapping") or {}).get("declared_powers") or {}
    bad = {k: (decl.get(k), v) for k, v in kp.items() if k in decl and int(decl[k]) != int(v)}
    if bad:
        return FAIL, f"declared_powers disagrees with the discretised model: {bad}", {"k_powers": kp}
    want_axes = [str((sp.get("targets") or {}).get("transport_axis", "x"))] + \
        [str(k) for k in ((sp.get("targets") or {}).get("transverse_axes") or [])]
    got_axes = [str(k) for k in (m.get("axes") or [])]
    if want_axes != got_axes:
        return FAIL, (f"model.json transports along {got_axes} but the spec says {want_axes}: "
                      f"the device axes are not the spec's axes (rebuild with scripts/model.py)"), \
            {"axes": got_axes, "want": want_axes}
    return PASS, (f"dim={m['dim']} dims={m['dims']} axes={'-'.join(got_axes)} "
                  f"max_range={m['checks']['max_range']}"), {}


@gate("B2", "T_R = T_-R^dagger and block structure is exact", "build", "C2")
def b2(ctx):
    m = jload(ctx.build_dir / "model.json")
    if not m:
        return INCOMPLETE, "no model.json", {}
    h = float(m["checks"]["hermitian_T"])
    th = jload(ctx.spec("thresholds.json"), {})
    lim = float(th.get("model_herm", 1e-9))
    return (PASS if h <= lim else FAIL), f"max|T_R - T_-R^dag| = {h:.2e} (limit {lim:g})", {"hermitian_T": h}


@gate("B3", "lattice model reproduces H(k) in the continuum limit", "build", "C4")
def b3(ctx):
    m = jload(ctx.build_dir / "model.json")
    if not m:
        return INCOMPLETE, "no model.json", {}
    rel = float(m["checks"]["continuum"]["max_rel"])
    th = jload(ctx.spec("thresholds.json"), {})
    lim = float(th.get("continuum_rel", 2e-2))
    return (PASS if rel <= lim else FAIL), f"max_rel = {rel:.2e} (limit {lim:g})", {"continuum_rel": rel}


@gate("H1", "principal layer H00/H01 is reconstructed and QEP-compatible", "layers", "C4")
def principal_layer_gate(ctx):
    import principal_layer
    return principal_layer.gate(ctx)


@gate("B4", "quasi-1D wire: subband edges and the conductance staircase agree (T = g*N)",
      "wire", "R3")
def _b4(ctx):
    import wire
    return wire.gate(ctx)


@gate("K3", "the conductance staircase is quantised in units of g (the mode quantum)",
      "wire", "R3")
def k3(ctx):
    """A ribbon carries whole modes; a paper's "single mode" is one such step.

    If a paper quotes a plateau in units of 4e^2/h (spin x sublattice) while the
    tool measures in e^2/h with the sublattice explicit, the two differ by a known
    factor.  This gate makes the mode quantum a number, not a sentence: every
    plateau of the clean staircase must be an integer multiple of g within the
    registered wire tolerance.
    """
    d = jload(ctx.results_dir / "wire.json")
    if not d:
        return INCOMPLETE, "results/wire.json missing: run scripts/wire.py --root .", {}
    sp = S.load(ctx.root)
    if S.leads_cfg(sp)['mode'] == 'separate' and not (((sp.get('basis') or {}).get('factors') or {}).get('nambu')):
        import wire
        status, detail, _ = wire.gate(ctx)
        if status != PASS:
            return status, detail, {}
    if not d.get("applicable", True):
        return NA, d.get("reason") or "wire check does not apply to this CASE", {}
    g = float((sp.get("basis", {}).get("degeneracy") or {}).get("g", 1))
    th = jload(ctx.spec("thresholds.json"), {}) or {}
    tol = float(th.get("wire_step_rel", 0.01))
    G = np.asarray(d.get("G") or [], dtype=float)
    if G.size == 0:
        T = np.asarray(d.get("T") or [], dtype=float)
        G = g * T
    if G.size == 0:
        return INCOMPLETE, "wire.json has no G staircase", {}
    vals = G[np.abs(G) > 1e-6]
    if vals.size == 0:
        return FAIL, "the staircase has no open channels", {}
    q = vals / g
    dev = float(np.max(np.abs(q - np.round(q))))
    if dev <= tol:
        return PASS, (f"staircase quantum = g = {g:g} e^2/h; max deviation from an "
                      f"integer multiple {dev:.2e} <= {tol:g}"), {"quantum_e2h": g}
    return FAIL, (f"staircase is not an integer multiple of g={g:g} e^2/h: "
                  f"max deviation {dev:.3e} > {tol:g}"), {"quantum_e2h": g}


# -------------------------------------------------------------------- clean
@gate("K1", "clean limit: T = g * N_modes (Landauer, exact)", "clean", "R3")
def k1(ctx):
    d = jload(ctx.results_dir / "clean.json")
    if not d:
        return INCOMPLETE, "results/clean.json missing: run scripts/solve.py clean", {}
    if d.get("lead"):
        return NA, ("the lead is a different material, so T = N_modes is not an identity: "
                    "the contact transmits min(N_lead, N_device) minus its contact "
                    "resistance. K1b (bound + independent backend) certifies this CASE."), \
            {"lead": d["lead"]}
    bad = [(r["E"], r["T_over_gN"]) for r in d["rows"] if r["verdict"] != PASS]
    return (PASS if not bad else FAIL), \
        ("all rows T/(gN)=1 within tolerance" if not bad else f"rows off: {bad}"), \
        {"rows": len(d["rows"])}


@gate("K1b", "a contact transmits no more than min(N_lead, N_device), and the backend agrees",
      "clean", "R3")
def k1b(ctx):
    """The certificate that replaces K1 when the lead is not the centre's material.

    With a mismatched lead the clean device cannot be its own reference: T is no longer
    an integer.  What survives is (a) the physics bound T <= min(N_L, N_D) -- an
    over-unity transmission means broken self-energy assembly or a wrong mode count --
    and (b) an independent solver's signature, which is now mandatory rather than
    optional (Q1 defaults to optional).
    """
    d = jload(ctx.results_dir / "clean.json")
    if not d:
        return INCOMPLETE, "results/clean.json missing", {}
    lead = d.get("lead")
    if not lead:
        return NA, "leads.mode=same: the identity K1 applies instead", {}
    th = jload(ctx.spec("thresholds.json"), {})
    tol = float(th.get("modecount_rel", 2e-3))
    bad = []
    for r in d["rows"]:
        tm, bound = r.get("T_model"), r.get("n_modes_bound")
        if bound is None or bound <= 0:
            bad.append((r["E"], "no mode bound recorded"))
        elif not (0.0 < float(tm) <= float(bound) * (1.0 + tol)):
            bad.append((r["E"], tm, bound))
        elif r.get("verdict") != PASS:
            bad.append((r["E"], "row verdict FAIL"))
    if bad:
        return FAIL, f"rows violate T <= min(N_lead, N_device): {bad}", {}
    b = jload(ctx.results_dir / "backend.json")
    if not b:
        return FAIL, ("results/backend.json missing: with a separate lead the independent "
                      "backend is mandatory (run scripts/kwant_backend.py)"), {}
    if b.get("status") == BLOCKED:
        return BLOCKED, b.get("detail", "kwant unavailable"), {}
    import reference_evidence
    errors = reference_evidence.gate(ctx, b)
    if errors:
        return FAIL, '; '.join(errors), {}
    rel = b.get("rel_diff")
    lim = float(th.get("backend_rel", 1e-5))
    if rel is None:
        return FAIL, "backend ran but recorded no comparison", {}
    return (PASS if rel <= lim else FAIL), \
        f"T <= min(N_lead,N_device) in every row; backend rel diff {rel:.2e} (limit {lim:g})", \
        {"rel": rel}


@gate("K2", "mode count is stable under a finer k-grid and away from band edges", "clean", "R3")
def k2(ctx):
    d = jload(ctx.results_dir / "clean.json")
    if not d:
        return INCOMPLETE, "results/clean.json missing", {}
    th = jload(ctx.spec("thresholds.json"), {})
    floor = float(th.get("margin_floor", 1e-6))
    bad = [(r["E"], r["n_modes"], r["n_modes_fine"], r["margin_E"])
           for r in d["rows"] if not r["stable"] or r["margin_E"] <= floor]
    return (PASS if not bad else FAIL), ("" if not bad else f"unstable rows: {bad}"), {}


@gate("Q1", "independent backend (Kwant) agrees with the RGF solver", "clean", "R3")
def q1(ctx):
    d = jload(ctx.results_dir / "backend.json")
    if not d:
        return INCOMPLETE, "results/backend.json missing: run scripts/kwant_backend.py", {}
    if d.get("status") == BLOCKED:
        return BLOCKED, d.get("detail", "kwant unavailable"), {}
    import reference_evidence
    errors = reference_evidence.gate(ctx, d)
    if errors:
        return FAIL, '; '.join(errors), {}
    rel = d.get("rel_diff")
    th = jload(ctx.spec("thresholds.json"), {})
    lim = float(th.get("backend_rel", 1e-6))
    if rel is None:
        return INCOMPLETE, "backend ran but recorded no comparison", {}
    return (PASS if rel <= lim else FAIL), f"rel diff {rel:.2e} (limit {lim:g})", {"rel": rel}


# ---------------------------------------------------------------- ensemble
@gate("E1", "the ensemble is an ensemble (nconf >= nconf_min)", "ensemble", "R3")
def e1(ctx):
    d = jload(ctx.results_dir / "ensemble.json")
    if not d:
        return INCOMPLETE, "results/ensemble.json missing: run scripts/ensemble.py", {}
    import assurance
    if assurance.enabled(ctx,"records"):
        __import__("ensemble_records").verify(ctx,d)
    th = jload(ctx.spec("thresholds.json"), {})
    n_min = int(th.get("nconf_min", 50))
    ns = {w: sum(v is not None for v in d["G"][f"{float(w):.6f}"]) for w in d["w"]}
    bad = {w: n for w, n in ns.items() if n < n_min}
    return (PASS if not bad else FAIL), (f"nconf={min(ns.values())} (min {n_min})" if not bad
                                         else f"too few configurations at W={bad}"), {"nconf": ns}


@gate("E2", "every realization has a recorded, reproducible seed", "ensemble", "R7")
def e2(ctx):
    d = jload(ctx.results_dir / "ensemble.json")
    if not d:
        return INCOMPLETE, "no ensemble", {}
    miss = [w for w in d["w"] if len(d.get("seeds", {}).get(f"{float(w):.6f}", [])) != d["nconf"]]
    if miss:
        return FAIL, f"seeds missing for W={miss}", {}
    return PASS, f"seed_base={d['seed_base']}, {d['nconf']} per W", {}


@gate("E3", "measured cost stayed inside the registered budget (R6)", "ensemble", "R6")
def e3(ctx):
    ensembles = ledger.of(ctx, "ensemble")
    a = ledger.first(ctx, "anchors")
    if not ensembles or not a:
        return INCOMPLETE, "no ensemble/anchors entry", {}
    # A CASE may resume or recompute several ensemble artifacts. R6 covers the
    # cumulative work of the CASE, not only its last checkpoint.
    meas = ledger.ensemble_wall_s(ctx) / 3600.0
    cap = float(a.get("budget_total_cpuh") or 0.0)
    factor = float(a.get("budget_cap_factor") or 2.0)
    if cap <= 0:
        return INCOMPLETE, "no cap registered", {}
    return (PASS if meas <= cap * factor else FAIL), \
        (f"cumulative worker time {meas:.3g} CPU-h over {len(ensembles)} ensemble event(s) "
         f"vs cap {cap:.3g} x factor {factor:g}"), {}


# ------------------------------------------------------------------- stats
@gate("T1", "the registered window is flat in Delta G (legacy) or Var(G) (UCF platform)", "stats", "C3")
def t1(ctx):
    d = jload(ctx.results_dir / "stats.json")
    if not d:
        return INCOMPLETE, "results/stats.json missing: run scripts/stats.py plateau", {}
    try:
        __import__('uncertainty').verify(ctx,d)
    except (ValueError,TypeError,KeyError,OSError) as exc:
        return FAIL, str(exc), {}
    v = d["plateau"]["verdicts"]["flat"]
    if __import__('study').platform(ctx):
        raw=jload(ctx.results_dir/'ensemble.json')
        item=(jload(ctx.spec('plateau.json'),{}).get('items') or [{}])[0]
        values=np.asarray([np.var(raw['G'][f'{float(w):.6f}'],ddof=1) for w in item['w']])
        mean=float(values.mean());spread=float(np.ptp(values)/mean) if mean>0 else float('inf')
        threshold=float(__import__('study').policy(ctx)['acceptance']['variance_flat_rel'])
        expected=PASS if spread<=threshold else FAIL
        if d['plateau'].get('variance_spread_rel')!=spread or v!=expected:return FAIL,'stored variance flatness differs from raw samples/frozen tolerance',{}
        return expected, f"window Var(G) spread/mean = {spread:.3f}", {}
    return v, f"spread/mean = {d['plateau']['delta_spread_rel']:.3f}", {}


@gate('U1', 'UCF platform variance estimate meets frozen flatness and sampling-precision criteria', 'stats', 'C3')
def u1(ctx):
    if not __import__('study').platform(ctx):
        return NA, 'not a variance-platform study', {}
    d=jload(ctx.results_dir/'stats.json',{}) or {}
    p=d.get('platform') or {}
    if not p:return INCOMPLETE,'Var(G) bootstrap summary missing',{}
    data=jload(ctx.results_dir/'ensemble.json',{}) or {}
    import uncertainty
    cfg=uncertainty.config(ctx)
    item=(jload(ctx.spec('plateau.json'),{}).get('items') or [{}])[0]
    expected=uncertainty.summarize(data,cfg,item.get('w') or [],(item.get('expect') or {}).get('delta_G'))
    if expected!=(d.get('uncertainty') or {}):
        return FAIL,'stored bootstrap statistics differ from raw ensemble',{}
    window=list(map(float,item.get('w') or []))
    values=[float(np.var(data['G'][f'{w:.6f}'],ddof=1)) for w in window]
    mean=float(np.mean(values));spread=(max(values)-min(values))/mean if mean>0 else float('inf')
    ci=expected['window']['variance_mean_interval'];half=(ci[1]-ci[0])/(2*mean) if mean>0 else float('inf')
    policy=__import__('study').policy(ctx) or {};acc=policy.get('acceptance') or {}
    evidence=__import__('regime').evaluate(ctx,data,window)
    regime=evidence['status']==PASS
    selection=__import__('window_selection').verify(ctx,data)
    if evidence!=d.get('regime') or selection!=d.get('window_selection'):
        return FAIL,'stored regime/window evidence differs from source recomputation',{}
    if selection['status']!=PASS:return selection['status'],selection['reason'],selection
    ok=bool(spread<=float(acc['variance_flat_rel']) and ci[0]>0 and half<=float(acc['max_variance_ci_rel']) and regime)
    if p.get('variance_mean')!=mean or p.get('variance_mean_interval')!=ci or p.get('variance_spread_rel')!=spread or p.get('acceptance')!=('PASS' if ok else 'FAIL'):
        return FAIL,'platform summary differs from source-recomputed variance/regime criteria',{}
    if evidence['status']==INCOMPLETE:return INCOMPLETE,evidence['reason'],evidence
    verdict=p.get('acceptance')
    return (PASS if verdict=='PASS' else FAIL), \
        f"mean Var(G)={mean} (e²/h)²; relative CI half-width={half}; flatness={spread}; diffusive-range={regime}",p


@gate('W2','held-out webpage validation case was executed and compared posthoc without feeding results into model inputs','report','R10')
def w2(ctx):
    return __import__('web_validation').verify_result(ctx)

@gate("T2", "the window is in a registered diffusive regime, not merely G>1", "stats", "C3")
def t2(ctx):
    d = jload(ctx.results_dir / "stats.json")
    if not d:
        return INCOMPLETE, "no stats", {}
    p = d["plateau"]
    win = [round(float(w), 6) for w in (d.get("window") or [])]
    means = [r["mean"] for r in d.get("per_w", []) if round(float(r["W"]), 6) in win]
    hi = max(means) if means else float("nan")
    ext = (jload(ctx.spec("extracted.json"), {}) or {}).get("items") or []
    blob = " ".join(str(i.get("quote", "")) + " " + str(i.get("value", "")) for i in ext
                    if "nm" in (str(i.get("value", "")) + str(i.get("quote", ""))))
    pw, pl = _first_nm_after("width", blob), _first_nm_after("length", blob)
    paper = (f"; the paper's ribbon is L/W={pl / pw:.2f}"
             if (pw and pl) else "; the paper's geometry is not in extracted.json")
    if __import__('study').platform(ctx):
        data=jload(ctx.results_dir/'ensemble.json',{}) or {}
        evidence=__import__('regime').evaluate(ctx,data,d.get('window') or [])
        if d.get('regime')!=evidence:return FAIL,'regime evidence differs from raw source recomputation',{}
        return evidence['status'],evidence['reason'],evidence
    return p["verdicts"]["diffusive"], \
        f"<G> in window: min={p['mean_G_min']:.2f}, max={hi:.2f} " \
        f"(diffusive needs 1 << <G> << g*N/2){paper}", {}


@gate("T3", "Delta G agrees with the registered theory/RMT expectation (paper claims are A1-A2)", "stats", "R4")
def t3(ctx):
    d = jload(ctx.results_dir / "stats.json")
    if not d:
        return INCOMPLETE, "no stats", {}
    v = d["plateau"]["verdicts"]["rmt"]
    return v, f"<dG>={d['plateau']['delta_mean']:.4f} expect={d['plateau']['expect']} " \
              f"rel={d['plateau']['rel_err']}", {}


@gate("T4", "model-internal registered observable converges on a fixed-shape size ladder", "stats", "C3")
def t4(ctx):
    d = jload(ctx.results_dir / 'scaling.json', {}) or {}
    if not d:
        return INCOMPLETE, 'results/scaling.json missing: run stats.py sizes', {}
    import size_protocol
    sz = jload(ctx.spec('sizes.json'), {}) or {}
    errors = size_protocol.problems(ctx, sz)
    if errors:
        return FAIL, '; '.join(errors), {}
    if d.get('protocol_schema') != size_protocol.INTERNAL_SCHEMA or d.get('protocol') != 'internal_fixed_aspect':
        return INCOMPLETE, 'scaling evidence is not from the internal fixed-aspect protocol', {}
    if d.get('sizes_sha') != sha_file(ctx.spec('sizes.json')):
        return INCOMPLETE, 'scaling evidence is stale; recompute with frozen internal ladder', {}
    if d.get('model_sha') != sha_file(ctx.build_dir / 'model.json') or d.get('thresholds_sha') != sha_file(ctx.spec('thresholds.json')):
        return INCOMPLETE, 'size statistics use stale model or thresholds', {}
    rows = [r for r in d.get('rows', []) if 'internal' in r.get('roles', [r.get('role')]) ]
    initial_count = int(sz.get('initial_rungs', 4))
    if len(rows) < initial_count or len(rows) > len(sz.get('rungs', [])):
        return INCOMPLETE, 'adaptive size study lacks the initial geometries or exceeds the registered schedule', {}
    if d.get('computed_internal_rungs') != len(rows):
        return FAIL, 'adaptive size count differs from source rows', {}
    from consistency import dimensions
    spec = S.load(ctx.root)
    expected_n = int(spec['targets']['ensemble']['nconf'])
    datasets = []
    for row, rung in zip(rows, sz['rungs']):
        path = (ctx.root / row.get('ensemble_file', '')).resolve()
        if ctx.root not in path.parents or not path.is_file() or sha_file(path) != row.get('ensemble_sha'):
            return FAIL, 'size ensemble missing or changed: ' + row.get('label', '?'), {}
        data = jload(path)
        if row.get('label') != rung['label'] or data.get('nconf') != expected_n or dimensions(data.get('geometry')) != dimensions(rung):
            return FAIL, 'size ensemble does not match registered geometry/sample count', {}
        from common import compatible_physics_sha
        if (data.get('model_sha') != sha_file(ctx.build_dir / 'model.json') or
                not compatible_physics_sha(data) or
                data.get('EF') != spec['targets']['energies']['EF'] or
                data.get('g') != spec['basis']['degeneracy']['g']):
            return FAIL, 'size ensemble physics/model/EF/degeneracy does not match active inputs', {}
        import ensemble
        for wi, w in enumerate(sz['w']):
            if data.get('seeds', {}).get(f'{float(w):.6f}') != ensemble.seeds_for(int(spec['targets']['ensemble']['seed']), wi, expected_n):
                return FAIL, 'size ensemble seed sequence does not match registered paired configurations', {}
        if any(len(data.get('G', {}).get(f'{float(w):.6f}', [])) != expected_n or
               any(x is None for x in data.get('G', {}).get(f'{float(w):.6f}', []))
               for w in sz.get('w', [])):
            return INCOMPLETE, 'size ensemble does not cover all registered disorder samples', {}
        import assurance
        if assurance.enabled(ctx,'records'):
            __import__('ensemble_records').verify(ctx,data)
        datasets.append(data)
    thresholds = jload(ctx.spec('thresholds.json'), {}) or {}
    try:
        metric='variance_G' if __import__('study').platform(ctx) else 'delta_G'
        acc=(__import__('study').policy(ctx) or {}).get('acceptance') or {}
        limit=float(acc.get('size_variance_rel',.1)) if metric=='variance_G' else float(thresholds['size_rel'])
        absolute=float(acc.get('size_variance_abs',.0001)) if metric=='variance_G' else float(thresholds.get('size_abs',0.0))
        result = size_protocol.convergence(datasets, sz, limit,
                                          size_abs=absolute,metric=metric)
    except (ValueError, KeyError, TypeError) as exc:
        return FAIL, 'invalid size samples: ' + str(exc), {}
    if result != d.get('internal_convergence') or bool(d.get('converged')) != result['converged']:
        return FAIL, 'stored convergence differs from independently recomputed raw-ensemble bootstrap', {}
    stop_reason = d.get('stop_reason')
    if result['converged']:
        if stop_reason != 'converged':
            return FAIL, 'adaptive run converged but its stop reason is inconsistent', result
        return PASS, 'source-checked adaptive fixed-aspect convergence PASS', result
    if len(rows) < len(sz['rungs']) and stop_reason != 'budget_exhausted':
        return INCOMPLETE, 'T4 has not converged; next registered size rung was not run', result
    if stop_reason not in ('budget_exhausted', 'maximum_registered_size_reached'):
        return FAIL, 'unconverged adaptive study has invalid stop reason', result
    return FAIL, 'T4 did not converge before ' + stop_reason, result


@gate('T5', 'computed Delta G(W) agrees with same-size paper numerical curves', 'stats', 'R4')
def t5(ctx):
    sz = jload(ctx.spec('sizes.json'), {}) or {}
    if not sz.get('paper_curves'):
        if sz.get('paper_source_claim') or sz.get('paper_rungs'):
            return INCOMPLETE, 'paper geometry comparison was requested but source-backed numerical curves are absent', {}
        return NA, 'no source-backed same-size paper numerical curves; internal T4 is independent', {}
    d = jload(ctx.results_dir / 'scaling.json', {}) or {}
    if not d or d.get('protocol_schema') != __import__('size_protocol').INTERNAL_SCHEMA:
        return INCOMPLETE, 'paper numerical curve comparison not produced', {}
    import size_protocol
    errors = size_protocol.paper_problems(ctx, sz)
    if errors or d.get('sizes_sha') != sha_file(ctx.spec('sizes.json')):
        return FAIL, '; '.join(errors) or 'sizes input changed after scaling', {}
    import stats
    from consistency import dimensions
    raw_rows = []
    for curve in sz['paper_curves']:
        row = next((r for r in d.get('rows', []) if r.get('label') == curve['label']), None)
        if not row:
            return INCOMPLETE, 'missing computed paper geometry: ' + curve['label'], {}
        path = (ctx.root / row.get('ensemble_file', '')).resolve()
        if ctx.root not in path.parents or not path.is_file() or sha_file(path) != row.get('ensemble_sha'):
            return FAIL, 'paper comparison ensemble missing or changed', {}
        data = jload(path)
        rung = next((r for r in sz.get('paper_rungs', []) if r['label'] == curve['label']), None)
        if rung is None or dimensions(data.get('geometry')) != dimensions(rung):
            return FAIL, 'paper comparison geometry differs from extracted source', {}
        raw_rows.append({'label':curve['label'], 'per_w':stats.per_w(data)})
    expected = size_protocol.compare_paper(sz, raw_rows)
    if expected != d.get('paper_curve'):
        return FAIL, 'stored paper comparison differs from independently recomputed residuals', {}
    return expected['status'], 'same-size paper comparison: ' + expected['status'], expected


# ----------------------------------------------------------------- predict
@gate("R2", "UCF magnitude matches RMT (2/(15 beta)) or is N/A by regime", "predict", "C3")
def r2(ctx):
    d = jload(ctx.results_dir / "predict.json")
    if not d:
        if (__import__('study').platform(ctx) and not ((__import__('study').policy(ctx) or {}).get('theory') or {}).get('required')):
            return NA,'quasi-1D theory comparison is not requested by this variance-platform study',{}
        return INCOMPLETE, "results/predict.json missing: run scripts/predict.py rmt", {}
    f = d.get("flags") or {}
    pa = f.get("paper_aspect_L_over_W")
    note = (f" | device L/W={f.get('aspect_L_over_W'):.2f}, paper L/W={pa:.2f}"
            if isinstance(pa, (int, float)) else
            f" | device L/W={f.get('aspect_L_over_W', float('nan')):.2f}, paper L/W n/a")
    return d["verdict"], f"beta={d['beta']} pred={d['prediction']['rms']:.4f} " \
                         f"meas={d['measured_delta_G']:.4f} rel={d['rel_err']:.3f}{note}", {}


@gate("R3", "the measured symmetry class is the declared one (P(S) check)", "predict", "C3")
def r3(ctx):
    d = jload(ctx.results_dir / "wigner.json")
    if not d:
        if (__import__('study').platform(ctx) and not ((__import__('study').policy(ctx) or {}).get('theory') or {}).get('required')):
            return NA,'level-spacing diagnostic not requested by this variance-platform study',{}
        return INCOMPLETE, "results/wigner.json missing: run scripts/predict.py wd", {}
    return (PASS if d["best_beta"] == d["declared_beta"] else FAIL), \
        f"KS={d['ks']} best={d['best_beta']} declared={d['declared_beta']}", {}


@gate("S1", "a paper anchor on the EF-sweep operation is backed by the gated ef_sweep script",
      "predict", "R10")
def _s1(ctx):
    import ef_sweep
    return ef_sweep.gate(ctx)


# ------------------------------------------------------------------ report
@gate("F4", "iteration archive is complete and its evidence is intact", "report", "R7")
def f4(ctx):
    import iterate
    return iterate.archive_status(ctx)


@gate("F1", "every number in REPORT.md came from a results file (R7)", "report", "R7")
def f1(ctx):
    import provenance
    errors = getattr(ctx, "_run_all_provenance_errors", None)
    if errors is None:
        errors = provenance.verify(ctx)
        if getattr(ctx, "_run_all_gate_statuses", None) is not None:
            ctx._run_all_provenance_errors = errors
    return (FAIL if errors else PASS), "; ".join(errors), {"errors": errors}


def _legacy_f1(ctx):
    """Historical text-only checker, retained for reference; never used by F1."""
    nums = jload(ctx.reports_dir / "numbers.json")
    if not nums:
        return INCOMPLETE, "reports/numbers.json missing: run scripts/report.py", {}
    rep = (ctx.reports_dir / "REPORT.md")
    if not rep.exists():
        return INCOMPLETE, "reports/REPORT.md missing", {}
    import re
    text = rep.read_text(encoding="utf-8")
    # machine-generated tables (gate details, provenance lists) are stripped: their
    # numbers come from files, not from the author; the check is about the prose.
    text = re.sub(r"<!--gate-table.*?<!--/gate-table-->", "", text, flags=re.S)
    # a number token, scientific notation included, so that "4.0e-04" is compared
    # as one token and not as the substring "4.0"
    present = set(re.findall(r"-?\d+\.\d+(?:[eE][-+]?\d+)?", text))
    tok = re.compile(r"-?\d+\.\d+(?:[eE][-+]?\d+)?")
    known = set()
    for item in nums.get("numbers", []):
        known.add(item["text"])
        if item["value"] is None:      # a quoted string (a DOI, a label): its own tokens
            known.update(tok.findall(item["text"]))
    vals = [item["value"] for item in nums.get("numbers", []) if item["value"] is not None]
    for tok in list(present - known):
        try:                                  # the report may round differently
            if any(abs(float(tok) - v) <= 1e-9 + 5e-3 * abs(v) for v in vals):
                known.add(tok)
        except ValueError:
            pass
    missing = sorted(present - known)
    return (PASS if not missing else FAIL), \
        ("" if not missing else f"{len(missing)} numbers in REPORT.md have no source: {missing[:6]}"), \
        {"n_numbers": len(known)}


@gate("W1", "pilot numbers are never quoted as production numbers", "report", "R4")
def w1(ctx):
    nums = jload(ctx.reports_dir / "numbers.json") or {}
    rep = ctx.reports_dir / "REPORT.md"
    pil = [n for n in nums.get("numbers", []) if "pilot" in str(n.get("source", ""))]
    if not pil:
        return PASS, "no pilot-sourced number in the report", {}
    if not rep.exists():
        return INCOMPLETE, "pilot numbers recorded but no report yet", {}
    txt = rep.read_text(encoding="utf-8").lower()
    return (PASS if "pilot" in txt else FAIL), \
        f"{len(pil)} pilot-sourced numbers; report {'labels' if 'pilot' in txt else 'does not label'} the pilot", {}


@gate("F2", "no gate was silently skipped in the report", "report", "R2")
def f2(ctx):
    rep = ctx.reports_dir / "REPORT.md"
    if not rep.exists():
        return INCOMPLETE, "no report", {}
    text = rep.read_text(encoding="utf-8")
    present = set(re.findall(r"^\|\s*([A-Z]\d[bB]?)\s*\|", text, re.M))
    want = {g.code for g in GATES}
    missing, extra = sorted(want - present), sorted(present - want)
    if missing or extra:
        return FAIL, f"report gate table missing {missing} extra {extra}", {}
    snapshot = jload(ctx.reports_dir / "gates.json", {}) or {}
    stored = {g["code"]: g["status"] for g in snapshot.get("gates", [])}
    rendered = dict(re.findall(r"^\|\s*([A-Z]\d[bB]?)\s*\|[^|]*\|\s*([A-Z_]+)\s*\|", text, re.M))
    if rendered != stored:
        return FAIL, "rendered gate statuses differ from stored snapshot", {}
    memo = getattr(ctx, "_run_all_gate_statuses", None)
    changed = [g.code for g in GATES if g.code != "F2" and
               g.stage in STAGES[:STAGES.index(reached(ctx)) + 1] and
               stored.get(g.code) != (memo[g.code] if isinstance(memo, dict) and g.code in memo else g.run(ctx)[0])]
    if changed:
        return FAIL, "gate snapshot stale: " + ", ".join(changed), {}
    return PASS, f"all {len(want)} gates and current statuses listed", {}


@gate('F5', 'report output is complete: current standard images exist and are embedded', 'report', 'R7')
def f5(ctx):
    report_path = ctx.reports_dir / 'REPORT.md'
    if not report_path.exists():
        return INCOMPLETE, 'reports/REPORT.md missing', {}
    import plots
    delivery = plots.check_figures(ctx)
    if delivery['status'] != PASS:
        return FAIL, '; '.join(delivery['errors']), delivery
    text = report_path.read_text(encoding='utf-8')
    missing = [i['file'] for i in delivery['items'] if i['status'] == PASS and
               f'(../figures/{i["file"]})' not in text]
    if missing:
        return FAIL, 'images not embedded in report: ' + ', '.join(missing), delivery
    if delivery['missing_data']:
        return INCOMPLETE, 'requested images need computation: ' + ', '.join(delivery['missing_data']), delivery
    return PASS, 'current source-backed figures verified and embedded; optional absences explicit', delivery


@gate("F3", "the report cites the ledger entries behind its figures", "report", "R7")
def f3(ctx):
    rep = ctx.reports_dir / "REPORT.md"
    if not rep.exists():
        return INCOMPLETE, "no report", {}
    import provenance
    errors = getattr(ctx, "_run_all_provenance_errors", None)
    if errors is None:
        errors = provenance.verify(ctx)
        if getattr(ctx, "_run_all_gate_statuses", None) is not None:
            ctx._run_all_provenance_errors = errors
    return (FAIL if errors else PASS), ("; ".join(errors) if errors else "all numeric occurrences bind exact fields and sealed ledger events"), {}


@gate("M1", "Fermi surface / DOS preview: EF is inside a band, DOS is current", "clean", "C4")
def _m1(ctx):
    import fermi
    return fermi.gate(ctx)


@gate("L1", "localization length: L/xi is small enough that the plateau is a metal", "clean", "C3")
def _l1(ctx):
    import localization
    return localization.gate(ctx)


@gate("X1", "every declared scan axis was measured with >= nconf_min configs", "predict", "C3")
def _x1(ctx):
    import scan
    return scan.gate(ctx)


@gate("V1", "BdG: channel-resolved Andreev conductance with a unitary S-matrix", "clean", "C3")
def _v1(ctx):
    import andreev
    return andreev.gate(ctx)


def run_all(ctx, stage=None):
    stage = stage or reached(ctx)
    si = STAGES.index(stage) if stage in STAGES else -1
    rows = []
    memo = {}
    ctx._run_all_gate_statuses = memo
    try:
        # Evaluate F2 after all other gates so that F1/F3/F5 are already in `memo`
        # and are not evaluated twice during a full report audit.
        ordered = [g for g in GATES if g.code != "F2"] + [g for g in GATES if g.code == "F2"]
        by_code = {}
        for g in ordered:
            gi = STAGES.index(g.stage)
            if gi > si:
                # "not reached" is INCOMPLETE, never NA: NA means "checked, not applicable",
                # and admitting an unchecked stage was exactly the hole this closes.
                by_code[g.code] = {"code": g.code, "title": g.title, "stage": g.stage, "rule": g.rule,
                                   "status": INCOMPLETE,
                                   "detail": f"not reached (stage {g.stage} > {stage})"}
                continue
            status, detail, ev = g.run(ctx)
            memo[g.code] = status
            by_code[g.code] = {"code": g.code, "title": g.title, "stage": g.stage, "rule": g.rule,
                               "status": status, "detail": detail, "evidence": ev}
        rows = [by_code[g.code] for g in GATES]
    finally:
        ctx._run_all_gate_statuses = None
        ctx._run_all_provenance_errors = None
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"stage": stage, "gates": rows, "counts": counts}
