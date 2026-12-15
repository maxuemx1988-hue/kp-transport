"""Run the gates, write the ledger-level verdict, and admit or refuse a stage.

    python3 scripts/audit.py                 # run everything, print the table
    python3 scripts/audit.py --target clean  # may we produce a clean number?
    python3 scripts/audit.py --next          # what is the one next action?

Stage entry checks strictly earlier stages. Final --target report checks every
stage including all report outputs. --complete-task uses the frozen task scope.
INCOMPLETE/FAIL block; full-pipeline optional backend environment exceptions do
not turn a required solver-validation task into success.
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
    "build": "python3 scripts/principal_layer.py --root .",
    "layers": "python3 scripts/symmetry_check.py --root .",
    "symmetry": "python3 scripts/wire.py --root .",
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


def admit(res: dict, target: str, *, final: bool | None = None) -> tuple[bool, list[str]]:
    """Entry checks preceding stages; report is final by default, checks all gates."""
    if target not in checks.STAGES:
        return False, [f"unknown stage {target!r}; choose from {checks.STAGES}"]
    ti = checks.STAGES.index(target)
    final = target == 'report' if final is None else final
    bad = []
    for g in res["gates"]:
        gi = checks.STAGES.index(g["stage"])
        if gi > ti or (gi == ti and not final):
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
    ap.add_argument('--entry', action='store_true', help='check entry to --target (earlier stages only)')
    ap.add_argument('--complete-task', action='store_true', help='final acceptance against frozen task contract')
    ap.add_argument("--next", action="store_true", help="print the single next action")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--auto", action="store_true",
                    help="after the gate table, run iterate.auto (may call the configured "
                         "model once) and print its bounded action")
    a = ap.parse_args(argv)
    if a.entry and (not a.target or a.complete_task):
        ap.error('--entry requires --target and cannot combine with --complete-task')
    if a.auto and (a.target or a.complete_task or a.next):
        ap.error('--auto cannot combine with --target, --complete-task or --next')
    ctx = Ctx(a.root).require_spec()
    res = checks.run_all(ctx)
    # gates.json is owned by report.py: it is the snapshot the report was built from,
    # so F2 can tell a hand-edited report from a stale one.  audit only reads it.
    if a.auto:
        import iterate
        out = iterate.auto(ctx)
        if a.json:
            print(json.dumps({"audit": res, "auto": out}, ensure_ascii=False, indent=2))
        else:
            print(table(res))
            print(json.dumps(out, ensure_ascii=False, indent=2))
        return iterate.auto_exit_code(out)
    if a.json:
        # Final CLI verdicts belong in the same document. Preserve the legacy
        # schema for plain --json while --target/--complete-task always emit one
        # JSON object and keep refusal status machine-readable.
        output = dict(res)
        if a.complete_task:
            import task_contract
            ok, bad = task_contract.completion(ctx, res)
            output['completion'] = {'accepted': ok, 'reasons': bad}
            print(json.dumps(output, indent=2, ensure_ascii=False))
            return 0 if ok else 1
        if a.target:
            ok, bad = admit(res, a.target, final=False if a.entry else None)
            output['admission'] = {'target': a.target, 'accepted': ok, 'reasons': bad}
            print(json.dumps(output, indent=2, ensure_ascii=False))
            return 0 if ok else 1
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res['counts'].get(FAIL, 0) == 0 else 1
    if a.next:
        import next as next_script
        print(next_script.next_action(ctx)[2])
        return 0
    if a.complete_task:
        import task_contract
        ok, bad = task_contract.completion(ctx, res)
        print(('COMPLETE task' if ok else 'INCOMPLETE task:\n  ' + '\n  '.join(bad)))
        return 0 if ok else 1
    if a.target:
        ok, bad = admit(res, a.target, final=False if a.entry else None)
        if ok:
            print(f"\nADMIT {a.target}")
            return 0
        print(f"\nREFUSE {a.target}:\n  " + "\n  ".join(bad))
        return 1
    print(table(res))
    return 0 if res["counts"].get(FAIL, 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
