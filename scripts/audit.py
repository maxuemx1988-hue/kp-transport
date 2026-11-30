"""Run the gates, write the ledger-level verdict, and admit or refuse a stage.

    python3 scripts/audit.py                 # run everything, print the table
    python3 scripts/audit.py --target clean  # may we produce a clean number?
    python3 scripts/audit.py --next          # what is the one next action?

Admission rule (deliberately strict, R3): every gate belonging to a *strictly
earlier* stage must be PASS or NOT_APPLICABLE.  INCOMPLETE blocks (we did not
finish the check), FAIL blocks, BLOCKED_ENV blocks unless the gate is optional
(today only the second backend Q1).  A gate may not be "assumed fine".
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import json

import checks
import ledger
from common import BLOCKED, FAIL, INCOMPLETE, NA, PASS, Ctx, jdump, jload

OPTIONAL = {"Q1", "K1b"}          # a second opinion is optional -- unless the lead is a contact, then K1b says so itself
NEXT = {
    "none": "python3 scripts/init.py --into .",
    "spec": "python3 scripts/model.py --root .   # compile, then re-audit",
    "register": "python3 scripts/register.py --root .",
    "build": "python3 scripts/wire.py --root .",
    "wire": "python3 scripts/solve.py clean --root .",
    "clean": "python3 scripts/ensemble.py --root .",
    "ensemble": "python3 scripts/stats.py plateau --root .",
    "stats": "python3 scripts/predict.py rmt --root .   (and: predict.py wd)",
    "predict": "python3 scripts/report.py --root .",
    "report": "done: reports/REPORT.md",
}


def table(res: dict) -> str:
    width = max(len(g["title"]) for g in res["gates"])
    lines = [f"stage: {res['stage']}", ""]
    for g in res["gates"]:
        mark = {"PASS": "PASS", "FAIL": "FAIL", "INCOMPLETE": "....", "NOT_APPLICABLE": "NA  ",
                "BLOCKED_ENV": "ENV!"}[g["status"]]
        lines.append(f"  [{mark}] {g['code']:<3} {g['title']:<{width}}  {g.get('detail','')[:90]}")
    c = res["counts"]
    blocked = any(g["status"] in (FAIL, INCOMPLETE, BLOCKED) and
                  checks.STAGES.index(g["stage"]) <= checks.STAGES.index(res["stage"])
                  for g in res["gates"])
    next_hint = "python3 scripts/next.py --root . (iteration diagnosis)" if blocked else NEXT.get(res["stage"], "?")
    lines += ["", "  " + ", ".join(f"{k}={v}" for k, v in sorted(c.items())),
              f"  next: {next_hint}"]
    return "\n".join(lines)


def admit(res: dict, target: str) -> tuple[bool, list[str]]:
    if target not in checks.STAGES:
        return False, [f"unknown stage {target!r}; choose from {checks.STAGES}"]
    ti = checks.STAGES.index(target)
    bad = []
    for g in res["gates"]:
        gi = checks.STAGES.index(g["stage"])
        if gi >= ti and not (target == "report" and g["code"] == "F4"):
            continue
        if g["status"] in (PASS, NA):
            continue
        if g["status"] == BLOCKED and g["code"] in OPTIONAL:
            continue
        bad.append(f"{g['code']} {g['status']}: {g['title']} -- {g.get('detail','')[:120]}")
    return not bad, bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None)
    ap.add_argument("--target", "--target-stage", dest="target", default=None,
                    help="stage to be admitted to (e.g. clean, ensemble, report)")
    ap.add_argument("--next", action="store_true", help="print the single next action")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    res = checks.run_all(ctx)
    # gates.json is owned by report.py: it is the snapshot the report was built from,
    # so F2 can tell a hand-edited report from a stale one.  audit only reads it.
    if a.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif a.next:
        import next as next_script
        print(next_script.next_action(ctx)[2])
    else:
        print(table(res))
    if a.target:
        ok, bad = admit(res, a.target)
        if ok:
            print(f"\nADMIT {a.target}")
            return 0
        print(f"\nREFUSE {a.target}:\n  " + "\n  ".join(bad))
        return 1
    return 0 if res["counts"].get(FAIL, 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
