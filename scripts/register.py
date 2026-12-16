"""Freeze the pre-registered numbers before the first solve (R4/R5/R5b/R6/R8).

What gets frozen, and why each one is frozen *here* rather than trusted:

  spec/anchors.json    paper numerical values and algorithmic identities only;
                       pure analytic/RMT controls belong in theory_controls.json.
                       Values are copied into the hash chain, so editing afterwards
                       cannot move the goalposts
  spec/plateau.json    the disorder window and the expected plateau, registered
                       before the sweep (a window chosen after seeing the data is
                       not a prediction)
  spec/decisions.json  every ambiguity resolved by the agent, with the option
                       that was chosen; the chain makes later edits visible
  spec/budget.json     the CPU-hour promise (R6)
  spec/thresholds.json the comparison tolerances: loosening one *after* seeing the
                       number is the cheapest way to fake agreement, so the file is
                       frozen with the anchors
  symmetry.predicted   (beta, s, k) from spec/model.yaml: the RMT class that
                       predict.py will be tested against

Re-running is allowed only while no result exists (a second registration would
mean the numbers were chosen with the data in hand).
"""
from __future__ import annotations

import os
import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse

import ledger
import spec as S
from common import Ctx, FAIL, PASS, jdump, jload, sha_file

# metrics that anchors_check.py can actually measure; kept in one place so a typo
# in anchors.json is caught at registration, not after the run
from anchors_check import METRICS as _M           # noqa: E402
from checks import PRODUCTION
from consistency import plateau_problems
METRICS = set(_M) | {"gap", "G_over_gN", "dos", "band_edge", "other"}
EVIDENCE = ("quote", "page", "eq", "table", "locator")


def _check_anchor(a: dict, problems: list[str], claims: set | None = None) -> None:
    aid = a.get("id", "?")
    if a.get("metric") not in METRICS:
        problems.append(f"anchor {aid}: metric={a.get('metric')!r} not in {sorted(METRICS)}")
    if not isinstance(a.get("expect"), (int, float)):
        problems.append(f"anchor {aid}: expect must be a number (got {a.get('expect')!r})")
    tol = (a.get("tolerance") or {}).get("rel")
    if not isinstance(tol, (int, float)) or tol <= 0:
        problems.append(f"anchor {aid}: tolerance.rel must be a positive number")
    if not a.get("source"):
        problems.append(f"anchor {aid}: no source (R8: an unciteable number is not evidence)")
    cond = a.get("conditions") or {}
    if "W" not in cond and "EF" not in cond:
        problems.append(f"anchor {aid}: conditions must pin at least one of W, EF")
    # An EF-sweep fluctuation is only defined once the energy/range is fixed.  Pinning
    # just W leaves the operation's other half open (R10), so require it explicitly.
    if str(a.get("metric", "")).startswith("delta_G_ef_sweep") \
            and not any(k in cond for k in ("EF", "EF_range", "ef_range")):
        problems.append(f"anchor {aid}: an EF-sweep metric must pin the energy/range "
                        f"(`conditions.EF` or `EF_range`), not only W (R10)")
    # R9: an anchor must say where it comes from.  Only kind=paper is a claim of the
    # paper; theories (RMT/GOE) and method identities are controls and must not be
    # presented as paper expectations (that is how 0.3651 was mis-read as a paper value).
    kind = a.get("kind")
    if kind == "theory":
        problems.append(f"anchor {aid}: pure theory/RMT expectations cannot be registered "
                        "as CASE anchors; move it to spec/theory_controls.json. "
                        "Paper numerical values require kind=paper with quote/locator "
                        "or figure extraction evidence.")
    elif kind not in ("paper", "algorithmic"):
        problems.append(f"anchor {aid}: kind must be paper|algorithmic for registered "
                        f"CASE anchors; got {kind!r}")
    a.setdefault("role", "prediction")
    if a.get("role") not in ("prediction", "falsifier"):
        problems.append(f"anchor {aid}: role must be prediction|falsifier")
    if kind == "paper":
        for k in ("quote", "locator", "from_claim"):
            if not a.get(k):
                problems.append(f"anchor {aid}: kind=paper needs {k} (R9)")
        q = a.get("quote") or ""
        if "..." in q or "\u2026" in q:
            problems.append(f"anchor {aid}: quote contains an ellipsis -- a quote must be "
                            f"one verbatim passage, not a splice of two (R9)")
        if claims is not None and a.get("from_claim") not in claims:
            problems.append(f"anchor {aid}: from_claim={a.get('from_claim')!r} is not an id in "
                            f"spec/extracted.json (R9)")
    if a.get("definition") is not None and not isinstance(a.get("definition"), str):
        problems.append(f"anchor {aid}: definition must be a string (R10)")


def _freeze(dec, pl, items, sp, budget, ctx):
    return {
        "task_sha": sha_file(ctx.spec("task.json")) if ctx.spec("task.json").exists() else "",
        "anchors_sha": sha_file(ctx.spec("anchors.json")),
        "plateau_sha": sha_file(ctx.spec("plateau.json")),
        "sizes_sha": sha_file(ctx.spec('sizes.json')),
        "decisions_sha": sha_file(ctx.spec("decisions.json")),
        "budget_sha": sha_file(ctx.spec("budget.json")),
        "theory_controls_sha": (sha_file(ctx.spec("theory_controls.json"))
                                if ctx.spec("theory_controls.json").exists() else ""),
        "thresholds_sha": sha_file(ctx.spec("thresholds.json")),
        "leads_yaml_sha": (sha_file(ctx.spec("leads.yaml"))
                           if ctx.spec("leads.yaml").exists() else ""),
        "anchors": [{k: a.get(k) for k in ("id", "metric", "kind", "role", "definition",
                                            "conditions", "expect", "source")}
                    for a in items],
        "plateau": [{"id": it.get("id"), "w": it["w"], "expect": it.get("expect")} for it in pl],
        "predicted": sp["symmetry"]["predicted"],
        "budget_total_cpuh": budget["estimate"]["total_cpuh"],
        "budget_cap_factor": float((budget.get("caps") or {}).get("factor") or 2.0),
        "n_decisions": len(dec.get("items") or []),
    }


def amend(ctx, reason, force=False):
    """Record a *visible* change to decisions.json / thresholds.json (R5b).

    The goalposts (anchors, plateau window, budget) may not move: if one of those
    changed, the only honest move is a fresh CASE, so this refuses. Everything that
    is allowed here lands in the hash chain with the reason that was given.
    """
    sp = S.load(ctx.root)
    e0 = ledger.first(ctx, "anchors")
    if not e0:
        raise SystemExit("register: FAIL\n  nothing registered yet: run register.py first")
    if not reason or len(reason.strip()) < 10:
        raise SystemExit("register: FAIL\n  --amend needs --reason '...' (why was the "
                         "tolerance/decision changed? R5b)")
    now = _freeze(jload(ctx.spec("decisions.json"), {}) or {},
                  (jload(ctx.spec("plateau.json"), {}) or {}).get("items") or [],
                  (jload(ctx.spec("anchors.json"), {}) or {}).get("items") or [],
                  sp, jload(ctx.spec("budget.json"), {}) or {}, ctx)
    moved = [k for k in ("anchors_sha", "plateau_sha", "budget_sha", "task_sha", "theory_controls_sha", "sizes_sha")
             if now[k] != e0.get(k)]
    if moved:
        raise SystemExit("register: FAIL\n  " + ", ".join(moved) + " changed: anchors, the "
                         "plateau window and the budget cannot be amended, only a fresh "
                         "CASE can (R4)")
    payload = {"decisions_sha": now["decisions_sha"], "thresholds_sha": now["thresholds_sha"],
               "theory_controls_sha": now.get("theory_controls_sha", ""),
               "reason": reason.strip(), "amends_n": e0["n"],
               "input_artifacts": {"spec/decisions.json": now["decisions_sha"],
                                   "spec/thresholds.json": now["thresholds_sha"]}}
    e = ledger.append(ctx, "decision", payload)
    ctx.log(f"amended decisions={now['decisions_sha'][:12]} thresholds="
            f"{now['thresholds_sha'][:12]} at ledger n={e['n']}: {reason.strip()[:80]}",
            tag="[register] ")
    jdump(ctx.reports_dir / "register.json",
          {"status": PASS, "ledger_n": e0["n"], "amended_at": e["n"],
           "anchors": len(now["anchors"]), "plateau": len(now["plateau"])})
    return PASS, payload


def register(ctx, force=False):
    # Refuse an unapproved routed invocation before any generated input/freeze.
    __import__('pipeline').guard(ctx,'register')
    if __import__('pipeline').decision_role(ctx)=='model2':__import__('fullflow').validate_origin(ctx)
    sp = S.load(ctx.root)
    problems: list[str] = []
    import task_contract, study
    task = task_contract.load(ctx) or {}
    if study.platform(ctx):
        try:
            study.plan(ctx)
            study.plan_regime(ctx)
            sp=S.load(ctx.root)
        except (ValueError,OSError) as exc:
            problems.append('physical-shape geometry preflight: ' + str(exc))
    if task.get('mode') in task_contract.MEASURING_MODES:
        import size_protocol
        try:
            size_protocol.ensure_internal_ladder(ctx)
        except ValueError as exc:
            problems.append('mandatory internal size-ladder preflight: ' + str(exc))
    problems.extend(task_contract.validate(ctx))
    import pipeline
    if pipeline.enabled(ctx):
        try:
            pipeline.require_prior_decisions(ctx, 'register')
            if pipeline.pdf_required(ctx) and not pipeline.ocr_complete(ctx):
                problems.append('PDF image-OCR page coverage incomplete before registration')
        except ValueError as exc:
            problems.append(str(exc))
    if ledger.first(ctx, "anchors"):
        problems.append("already registered: use a new CASE for scope changes")
    status, msgs = S.summary(S.validate_spec(sp))
    problems += [f"model.yaml: {m}" for m in msgs]

    theory = jload(ctx.spec("theory_controls.json"), {}) or {}
    for control in theory.get("items") or []:
        if control.get("kind") != "theory":
            problems.append(f"theory control {control.get('id', '?')}: kind must be theory")
        if not isinstance(control.get("expect"), (int, float)):
            problems.append(f"theory control {control.get('id', '?')}: expect must be numeric")
        if not control.get("source") or not control.get("derivation"):
            problems.append(f"theory control {control.get('id', '?')}: source and derivation are required")
    anchors = jload(ctx.spec("anchors.json"), {}) or {}
    items = anchors.get("items") or []
    if not items:
        problems.append("anchors.json: no items (a model with no anchor is a model with no test)")
    claims = {i.get("claim") for i in (jload(ctx.spec("extracted.json"), {}) or {}).get("items", [])}
    for a in items:
        _check_anchor(a, problems, claims)

    plateau = jload(ctx.spec("plateau.json"), {}) or {}
    pl = plateau.get("items") or []
    if not pl and (task_contract.load(ctx) or {}).get("mode") == "ucf":
        problems.append("plateau.json: no items for ucf task")
    problems.extend(plateau_problems(sp, plateau))
    import size_protocol
    problems.extend(size_protocol.problems(ctx))
    task = task_contract.load(ctx) or {}
    if task.get('mode') in task_contract.MEASURING_MODES:
        sizes = jload(ctx.spec('sizes.json'), {}) or {}
        try:
            projection = size_protocol.budget_preflight(ctx, sizes, remaining_only=False)
            if projection['status'] != PASS:
                problems.extend(projection.get('reasons') or ['full size-ladder budget projection failed'])
            else:
                jdump(ctx.reports_dir / 'size_budget_preflight.json', projection)
        except (KeyError, TypeError, ValueError) as exc:
            problems.append('size-ladder budget projection: ' + str(exc))
    for it in pl:
        if not it.get("basis"):
            problems.append(f"plateau {it.get('id')}: no basis (why this window?)")

    dec = jload(ctx.spec("decisions.json"), {}) or {}
    for d in dec.get("items", []):
        if d.get("chosen") not in (d.get("options") or []):
            problems.append(f"decision {d.get('id')}: chosen={d.get('chosen')!r} is not one of "
                            f"the listed options")
        if not d.get("why"):
            problems.append(f"decision {d.get('id')}: no why")

    budget = jload(ctx.spec("budget.json"), {}) or {}
    if 'entry_hard_cap_cpuh' in budget:
        import math
        cap=budget['entry_hard_cap_cpuh']
        estimate=(budget.get('estimate') or {}).get('total_cpuh')
        factor=(budget.get('caps') or {}).get('factor',2.)
        if (not all(type(v) in (float,int) and math.isfinite(v) and v>0 for v in (cap,estimate,factor))
                or estimate*factor>cap):
            problems.append('budget.json: estimate times factor exceeds entry cap or is invalid')
    if not (budget.get("estimate") or {}).get("total_cpuh"):
        problems.append("budget.json: estimate.total_cpuh is not registered (R6)")

    hdr = ledger.entries(ctx)
    production = [e for e in hdr if e["kind"] in PRODUCTION]
    pilots = [e for e in hdr if e["kind"] == "pilot"]
    if production and not force:
        problems.append("production results already exist in the ledger: anchors would be "
                        "registered after the data (R4). Start a fresh CASE if the model changed.")

    if problems:
        jdump(ctx.reports_dir / "register.json", {"status": FAIL, "problems": problems})
        raise SystemExit("register: FAIL\n  " + "\n  ".join(problems))

    if __import__('feasibility').active(ctx):
        __import__('design_screen').verify_registration(ctx,sp)
    payload = _freeze(dec, pl, items, sp, budget, ctx)
    payload["after_pilot"] = bool(pilots)
    payload["input_artifacts"] = {str(p.relative_to(ctx.root)): sha_file(p)
                                  for p in sorted(ctx.spec_dir.glob("*")) if p.is_file()}
    e = ledger.append(ctx, "anchors", payload)
    jdump(ctx.reports_dir / "register.json",
          {"status": PASS, "ledger_n": e["n"], "anchors": len(items), "plateau": len(pl)})
    ctx.log(f"registered {len(items)} anchors, {len(pl)} plateau window(s), "
            f"{len(dec.get('items', []))} decisions at ledger n={e['n']}", tag="[register] ")
    return PASS, payload


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None)
    ap.add_argument("--force", action="store_true",
                    help="re-register (only legitimate before any result exists)")
    ap.add_argument("--amend", action="store_true",
                    help="record a visible change to decisions.json/thresholds.json")
    ap.add_argument("--reason", default="", help="why the amendment is legitimate (R5b)")
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    if a.amend:
        amend(ctx, a.reason, a.force)
        print("register: PASS (amended)")
        return 0
    register(ctx, a.force)
    print("register: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
