"""One step at a time: what to do next, and which gate is standing in the way.

    python3 scripts/next.py --root .

Prints exactly one command.  If a gate in the current stage is red, printing the
command that produces the *next* stage would be advice to ignore the red gate, so
the blocker is printed instead.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse

import checks
import ledger
from common import BLOCKED, FAIL, INCOMPLETE, NA, PASS, Ctx

CMD = {
    "none": "python3 {s}/scripts/init.py --into .",
    "spec": "python3 {s}/scripts/model.py --root .",
    "register": "python3 {s}/scripts/register.py --root .",
    "build": "python3 {s}/scripts/wire.py --root .",
    "wire": "python3 {s}/scripts/solve.py clean --root .",
    "clean": "python3 {s}/scripts/ensemble.py --root .",
    "ensemble": "python3 {s}/scripts/stats.py plateau --root .",
    "stats": "python3 {s}/scripts/predict.py rmt --root .",
    "predict": "python3 {s}/scripts/report.py --root .",
    "report": "cat reports/REPORT.md",
}
# A red gate that has its own producing script: print that script, not the next stage.
GATE_CMD = {
    "B4": "python3 {s}/scripts/wire.py --root .",
    "M1": "python3 {s}/scripts/fermi.py --root .",
    "L1": "python3 {s}/scripts/localization.py --root .",
    "V1": "python3 {s}/scripts/andreev.py --root .",
    "X1": "python3 {s}/scripts/scan.py --root .",
}
HINT = {
    "spec": "fill the four checklists in spec/model.yaml; the four gates C1-C4 name what is missing",
    "register": "register the anchors and the plateau window BEFORE producing numbers (R4)",
    "build": "clean limit T = g*N_modes must be exact, otherwise the solver is wrong",
    "wire": "quasi-1D: subband edges and the quantised conductance staircase must agree (B4)",
    "clean": "the ensemble is the only producer of G; a curve is an ensemble, not a sample",
    "ensemble": "the plateau is judged inside the window registered in spec/plateau.json",
    "stats": "RMT is compared after the measurement, to the class declared in spec/model.yaml",
    "predict": "the report only re-prints numbers that exist in results/*.json",
}


def next_action(ctx):
    res = checks.run_all(ctx)
    stage = res["stage"]
    red = [g for g in res["gates"]
           if checks.STAGES.index(g["stage"]) <= checks.STAGES.index(stage)
           and g["status"] in (FAIL, INCOMPLETE, BLOCKED)]
    from common import SKILL_DIR
    own = next((GATE_CMD[g["code"]] for g in red if g["code"] in GATE_CMD), None)
    cmd = (own or CMD.get(stage, "?")).format(s=SKILL_DIR)
    hint = HINT.get(stage, "")
    if red and (stage == "report" or any(g["status"] in (FAIL, BLOCKED) for g in red)):
        import iterate
        st = iterate.state(ctx)
        action = "status" if st else "start"
        cmd = f'python3 {SKILL_DIR}/scripts/iterate.py --root . {action}'
        if st and st["stopped"]:
            cmd = "cat reports/REPORT.md"
            hint = ("Iteration stopped: " + st["stopped"]["reason"] +
                    ". Report remaining evidence gaps; reopen only for a new authorized hypothesis/evidence.")
        else:
            hint = ("Read references/11-auto-iteration.md: diagnose and verify one hypothesis; "
                    "archive each round and the stop reason. No automatic solver retry is implied.")
    return stage, red, cmd, hint


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    stage, red, cmd, hint = next_action(ctx)
    if not a.quiet:
        print(f"stage: {stage}")
        if red:
            print(f"blockers ({len(red)}):")
            for g in red:
                print(f"  [{g['status']}] {g['code']} {g['title']}: {g.get('detail','')[:140]}")
        if hint:
            print(f"why: {hint}")
    print(cmd)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
