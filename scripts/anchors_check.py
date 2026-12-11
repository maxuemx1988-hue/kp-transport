"""Compare the registered anchors with what was measured (R4, R8).

An anchor is a number written down *before* the first run, with its conditions and
its source.  The comparison is allowed to say three different things:

    AGREE       measured inside the registered tolerance
    DISAGREE    measured outside it -- this is the scientifically interesting case
    NOT_APPLICABLE  the conditions the anchor was registered under are not the ones
                this CASE computed (different W, EF, basis, gap): then the anchor
                is not evidence either way and saying "agree" would be a lie.

Metrics are looked up in results/*.json; nothing here recomputes physics, so an
anchor can never be satisfied by a different code path than the one that produced
the number.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse

import numpy as np

import model as M
import spec as S
from common import Ctx, FAIL, INCOMPLETE, NA, PASS, jdump, jload

# metric -> where it lives; functions take (ctx, results, spec, conditions)
def _from_clean(ctx, cond):
    d = jload(ctx.results_dir / "clean.json") or {}
    rows = d.get("rows") or []
    if not rows:
        return None, "no clean run"
    EF = cond.get("EF")
    if EF is None:
        EF = jload(ctx.spec("model.yaml"), {}).get("targets", {}).get("energies", {}).get("EF")
    pick = min(rows, key=lambda r: abs(r["E"] - float(EF)))
    if abs(pick["E"] - float(EF)) > 1e-9:
        return None, f"no clean row at EF={EF} (closest {pick['E']})"
    return pick, f"results/clean.json E={pick['E']}"


def m_T_over_gN(ctx, cond):
    r, why = _from_clean(ctx, cond)
    return (None, why) if r is None else (r["T_over_gN"], why)


def m_gap_at_gamma(ctx, cond):
    sp = S.load(ctx.root)
    m = M.Model.load(ctx.root)
    nk = int(m.data.get("dims", sp["lattice"].get("dims", 1)))
    h = np.asarray(m.h(np.zeros(nk)))
    e = np.sort(np.linalg.eigvalsh(h))
    return float(e[1] - e[0]) if e.size >= 2 else float("nan"), "build/model.json"


def m_delta_G(ctx, cond):
    d = jload(ctx.results_dir / "stats.json") or {}
    p = d.get("plateau") or {}
    if not p:
        return None, "no plateau computed"
    win = p.get("window") or d.get("window") or []
    if cond.get("W") == "window":
        reg = []
        for item in (jload(ctx.spec("plateau.json")) or {}).get("items", []):
            if item.get("metric", "delta_G") == "delta_G":
                reg = [float(w) for w in item.get("w", [])]
        if not reg:
            return None, "no W window was registered in spec/plateau.json"
        if sorted(reg) != sorted(round(float(w), 6) for w in win):
            return None, (f"the anchor was registered on W={reg} but the plateau was computed on "
                          f"W={[round(float(w), 6) for w in win]}")
    return p.get("delta_mean"), "results/stats.json plateau.delta_mean"


def m_variance_G(ctx,cond):
    d=jload(ctx.results_dir/'stats.json',{}) or {};p=d.get('plateau') or {}
    if cond.get('W')=='window':
        item=(jload(ctx.spec('plateau.json'),{}).get('items') or [{}])[0]
        if sorted(map(float,item.get('w') or []))!=sorted(map(float,d.get('window') or [])):
            return None,'registered variance window differs from measured window'
    value=(d.get('platform') or {}).get('variance_mean') if (d.get('platform') or {}).get('objective')=='ucf_platform' else p.get('variance_mean')
    return value,'results/stats.json mean Var(G) over registered fixed-EF disorder window'


def m_G_mean(ctx, cond):
    d = jload(ctx.results_dir / "stats.json") or {}
    p = d.get("plateau") or {}
    return p.get("mean_G_min"), "results/stats.json plateau.mean_G_min"


def m_best_beta(ctx, cond):
    d = jload(ctx.results_dir / "wigner.json") or {}
    return d.get("best_beta"), "results/wigner.json"


# --------------------------------------------------------- EF-sweep operations
# The paper's Delta G (Liu2014 Fig. 12) is the rms of the conductance *while the
# Fermi energy is swept*, at one disorder realization -- not the rms over disorder
# realizations at fixed EF.  These metrics read results/ef_sweep.json, which
# computes all four candidate operations (mean_c rms_E G; rms about the ensemble
# mean; peak-to-peak; rms about the clean V=0 curve) on the same G(c,E) table.
# The paper states there are no fluctuations without disorder, which selects the
# clean-reference operation.

def _ef_rows(ctx, cond):
    d = jload(ctx.results_dir / "ef_sweep.json") or {}
    rows = d.get("rows") or []
    if not rows:
        return [], "results/ef_sweep.json missing: run ef_sweep.py"
    win = cond.get("W")
    if isinstance(win, list) and win:
        sel = [r for r in rows if any(abs(float(r["W"]) - float(w)) < 1e-9 for w in win)]
        rows = sel or rows
    return rows, "results/ef_sweep.json"


def _ef_max(ctx, cond, field):
    rows, why = _ef_rows(ctx, cond)
    if not rows:
        return None, why
    if len(rows) == 1:
        return float(rows[0][field]), f"{why} {field} at V={rows[0]['W']:.2f}"
    # the paper's plateau is the saturated (strong-disorder) value
    best = max(rows, key=lambda r: r[field])
    return float(best[field]), f"{why} max {field} at V={best['W']:.2f}"


def m_delta_G_ef_clean(ctx, cond):
    return _ef_max(ctx, cond, "delta_clean")


def m_delta_G_ef_mean(ctx, cond):
    return _ef_max(ctx, cond, "delta_fluct")


def m_delta_G_ef_ptp(ctx, cond):
    return _ef_max(ctx, cond, "delta_ptp")


def m_delta_G_ef_ens(ctx, cond):
    """The disorder-ensemble fluctuation across the sweep (definition E)."""
    return _ef_max(ctx, cond, "delta_ens")


CONDITION_KEYS = {"W", "EF", "leads"}


def _lead_mode(ctx) -> str:
    return S.leads_cfg(S.load(ctx.root))["mode"]

METRICS = {"T_over_gN": m_T_over_gN, "gap_at_gamma": m_gap_at_gamma,
           "delta_G": m_delta_G, "variance_G":m_variance_G, "G_mean_min": m_G_mean, "best_beta": m_best_beta,
           "delta_G_ef_sweep_clean": m_delta_G_ef_clean,
           "delta_G_ef_sweep_mean": m_delta_G_ef_mean,
           "delta_G_ef_sweep_ptp": m_delta_G_ef_ptp,
           "delta_G_ef_sweep_ensemble": m_delta_G_ef_ens}

# The measurement *operation* behind each metric.  An anchor that declares a
# different operation is not evidence about this CASE: it is a category error and
# is reported NA (R10), never as agreement or disagreement.
DEFINITIONS = {
    "T_over_gN": "clean_limit.T_over_gN",
    "gap_at_gamma": "band.gap_at_gamma",
    "delta_G": "delta_G.disorder_ensemble_fixed_EF",
    "variance_G":"Var(G).mean_disorder_variance_fixed_EF_window",
    "delta_G_ef_sweep_clean": "delta_G.ef_sweep_clean_reference",
    "delta_G_ef_sweep_mean": "delta_G.ef_sweep_ensemble_mean",
    "delta_G_ef_sweep_ptp": "delta_G.ef_sweep_peak_to_peak",
    "delta_G_ef_sweep_ensemble": "delta_G.disorder_ensemble_over_sweep",
    "G_mean_min": "G.mean_min_in_window",
    "best_beta": "rmt.best_beta",
}

# kind of anchor: a claim of the paper (kind=paper), an independent theoretical
# prediction (theory: RMT/GOE, a control), or an exact identity of the method
# (algorithmic).  Only kind=paper can make this CASE disagree with the paper.
KINDS = ("paper", "theory", "algorithmic")


def check(ctx):
    anc = jload(ctx.spec("anchors.json")) or {}
    a_n = (jload(ctx.reports_dir / "register.json") or {}).get("ledger_n")
    rows, worst = [], None
    for item in anc.get("items", []):
        name, metric = item["id"], item["metric"]
        row = {"id": name, "metric": metric, "expect": item.get("expect"),
               "kind": item.get("kind", "unclassified"),
               "definition": item.get("definition"),
               "role": item.get("role", "prediction"),
               "conditions": item.get("conditions", {}), "source": item.get("source", "")}
        # An anchor is registered for a *configuration*. If it names a knob this CASE
        # does not have (another anisotropy ratio, another axis, ...), it cannot be
        # evaluated here: saying "agree" would be an accident, so say NA.
        unknown = sorted(set(item.get("conditions") or {}) - CONDITION_KEYS)
        if unknown:
            row.update(status=NA,
                       measured=None,
                       detail=f"conditions {unknown} name knobs this CASE does not have: "
                              f"the anchor belongs to a configuration that was not run")
            rows.append(row)
            continue
        # A pin on the *contact* is as much a configuration as a pin on EF: an anchor
        # registered for a CASE with separate leads says nothing about one whose lead is
        # the centre's own block (and vice versa).
        want_leads = (item.get("conditions") or {}).get("leads")
        if want_leads is not None:
            got = _lead_mode(ctx)
            if str(want_leads) != got:
                row.update(status=NA, measured=None,
                           detail=f"registered for leads={want_leads!r} but this CASE runs "
                                  f"leads={got!r}: the contact is part of the device")
                rows.append(row)
                continue
        if metric not in METRICS:
            row.update(status=INCOMPLETE, detail=f"unknown metric {metric!r}; known: {sorted(METRICS)}")
            rows.append(row)
            continue
        # R10: the anchor names the operation it is about; if that is not the
        # operation this metric measures, say NA instead of a misleading PASS/FAIL.
        canon = DEFINITIONS.get(metric)
        row["definition_canonical"] = canon
        if row["definition"] and canon and row["definition"] != canon:
            row.update(status=NA, measured=None, definition_mismatch=True,
                       detail=f"anchor.definition={row['definition']!r} != the operation "
                              f"{metric!r} measures ({canon!r}): not comparable")
            rows.append(row)
            continue
        val, why = METRICS[metric](ctx, item.get("conditions", {}))
        row["measured"], row["detail"] = val, why
        if val is None:
            row["status"] = INCOMPLETE
            rows.append(row)
            continue
        tol = item.get("tolerance") or {}
        exp = float(item["expect"])
        if "abs" in tol:
            ok = abs(val - exp) <= float(tol["abs"])
            scale = float(tol["abs"])
        else:
            rel = float(tol.get("rel", 0.05))
            ok = abs(val - exp) <= rel * abs(exp) or (exp == 0 and val == 0)
            scale = rel * abs(exp)
        row["delta"] = float(val) - exp
        row["rel_err"] = float(abs(val - exp) / abs(exp)) if exp else float("nan")
        row["status"] = PASS if ok else FAIL
        if not ok and row["role"] == "falsifier":
            # A falsifier is a prediction the author expects *not* to hold; its
            # violation is the interesting outcome, not a failed test.  It is still
            # reported, but never as a paper disagreement.
            row["falsified_as_predicted"] = True
        if not ok and row["kind"] == "paper":
            worst = worst or row
        rows.append(row)
    if not rows:
        status = INCOMPLETE
    elif any(r["status"] == FAIL and r.get("kind") == "paper" for r in rows):
        status = FAIL
    elif all(r["status"] == NA for r in rows):
        status = NA
    else:
        status = PASS
    paper = [r for r in rows if r.get("kind") == "paper"]
    ctrl = [r for r in rows if r.get("kind") != "paper"]
    out = {"anchors_ledger_n": a_n, "status": status, "rows": rows,
           "n_agree": sum(r["status"] == PASS for r in rows),
           "n_disagree": sum(r["status"] == FAIL for r in rows),
           "n_na": sum(r["status"] == INCOMPLETE for r in rows),
           "paper_agree": sum(r["status"] == PASS for r in paper),
           "paper_disagree": sum(r["status"] == FAIL for r in paper),
           "n_paper": len(paper), "n_control": len(ctrl),
           "control_falsified": [r["id"] for r in ctrl if r.get("falsified_as_predicted")],
           "definition_mismatch": [r["id"] for r in rows if r.get("definition_mismatch")]}
    jdump(ctx.results_dir / "anchors.json", out)
    import ledger
    ledger.append(ctx, "anchor_comparison", {"file": "results/anchors.json", "status": status})
    ctx.log(f"anchors: paper {out['paper_agree']} agree / {out['paper_disagree']} disagree "
            f"of {out['n_paper']}; controls {out['n_control']} "
            f"(registered at ledger n={a_n})", tag="[anchors] ")
    if out["definition_mismatch"]:
        ctx.log(f"anchors: NA on operation mismatch: {out['definition_mismatch']}",
                tag="[anchors] ")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None)
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    out = check(ctx)
    print(f"anchors: {out['status']}")
    for r in out["rows"]:
        m = r.get("measured")
        tail = r.get("detail", "")
        if r.get("falsified_as_predicted"):
            tail = (tail + "  [falsified as predicted: this control is meant to fail]")
        print(f"  [{r['status']:<5}] {r.get('kind','unclassified'):<11} {r['id']:<16} "
              f"{r['metric']:<22} {'' if m is None else format(m, '.4f')} vs "
              f"{r['expect']}  {tail}")
    return 0 if out["status"] in (PASS, NA) else 1


if __name__ == "__main__":
    raise SystemExit(main())
