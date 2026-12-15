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
from common import BLOCKED, FAIL, INCOMPLETE, NA, PASS, Ctx, jload

CMD = {
    "none": "python3 {s}/scripts/init.py --into .",
    "spec": "python3 {s}/scripts/model.py --root .",
    "register": "python3 {s}/scripts/register.py --root .",
    "build": "python3 {s}/scripts/principal_layer.py --root .",
    "layers": "python3 {s}/scripts/symmetry_check.py --root .",
    "symmetry": "python3 {s}/scripts/wire.py --root .",
    "wire": "python3 {s}/scripts/solve.py clean --root .",
    "clean": "python3 {s}/scripts/ensemble.py --root .",
    "ensemble": "python3 {s}/scripts/stats.py plateau --root .",
    "stats": "python3 {s}/scripts/predict.py rmt --root .",
    "predict": "python3 {s}/scripts/report.py --root .",
    "report": "cat reports/REPORT.md",
}
# A red gate that has its own producing script: print that script, not the next stage.
GATE_CMD = {
    "G3": "python3 {s}/scripts/size_protocol.py --root . --generate-internal  # then register",
    "H1": "python3 {s}/scripts/principal_layer.py --root .",
    "B4": "python3 {s}/scripts/wire.py --root .",
    "M1": "python3 {s}/scripts/fermi.py --root .",
    "L1": "python3 {s}/scripts/localization.py --root .",
    "V1": "python3 {s}/scripts/andreev.py --root .",
    "X1": "python3 {s}/scripts/scan.py --root .",
}
HINT = {
    "spec": "fill the four checklists in spec/model.yaml; the four gates C1-C4 name what is missing",
    "build": "compile the paper model; then derive and certify its H00/H01 principal layer",
    "layers": "inspect the physical geometry, H00/H01 reconstruction, edge termination, and QEP coupling rank",
    "symmetry": "verify the declared symmetry class against the compiled Hamiltonian",
    "register": "the mandatory fixed-aspect size ladder was created during registration preflight; verify its frozen geometries and full-study budget before production (R4/R6)",
    "wire": "quasi-1D: subband edges and the quantised conductance staircase must agree (B4)",
    "clean": "the ensemble is the only producer of G; a curve is an ensemble, not a sample",
    "ensemble": "the plateau is judged inside the window registered in spec/plateau.json",
    "stats": "RMT is compared after the measurement, to the class declared in spec/model.yaml",
    "predict": "the report only re-prints numbers that exist in results/*.json",
}


def next_action(ctx):
    res = checks.run_all(ctx)
    stage = res["stage"]
    if stage == "report":
        import task_contract
        if task_contract.completion(ctx, res)[0]:
            from common import SKILL_DIR
            return stage, [], f"python3 {SKILL_DIR}/scripts/audit.py --root . --complete-task", "Frozen task requirements met; unrelated diagnostic gates are not scientific acceptance."
    red = [g for g in res["gates"]
           if checks.STAGES.index(g["stage"]) <= checks.STAGES.index(stage)
           and g["status"] in (FAIL, INCOMPLETE, BLOCKED)]
    from common import SKILL_DIR
    import pipeline
    if pipeline.enabled(ctx):
        import fullflow
        if fullflow.configured(ctx) and fullflow.ended(ctx) and not fullflow.measurements(ctx)['available']:
            return stage,red,f'python3 {SKILL_DIR}/scripts/fullflow.py --root .','Task ended without sealed conductance/fluctuation measurements: model2 restarts source/design and the complete trusted pipeline in a fresh CASE.'
        events = ledger.entries(ctx)
        if pipeline.pdf_required(ctx) and not pipeline.ocr_complete(ctx):
            pdfs = sorted((ctx.root / 'sources').rglob('*.pdf'))
            pdf = str(pdfs[0].relative_to(ctx.root)) if pdfs else 'sources/paper.pdf'
            import shlex
            return stage, red, f'python3 {SKILL_DIR}/scripts/pipeline.py --root . ocr --pdf {shlex.quote(pdf)}', 'Configured image OCR must cover the source PDF before model-1 interpretation.'
        for phase in ('source', 'design'):
            if not any(e['kind'] == 'model_decision' and e.get('phase') == phase
                       and e.get('decision', {}).get('action') == 'proceed' for e in events):
                return stage, red, f'python3 {SKILL_DIR}/scripts/pipeline.py --root . decide {phase}', 'Model 1 must interpret the source and design the model before numerical execution.'
        phases = ['register', 'build', 'layers', 'symmetry']
        import spec as S
        sp = S.load(ctx.root)
        if (sp['targets'].get('wire') or {}).get('enabled', True):
            phases.append('wire')
        import task_contract
        mode = (task_contract.load(ctx) or {}).get('mode')
        if mode != 'derivation':
            phases += ['clean', 'backend']
        if mode in task_contract.MEASURING_MODES:
            phases += ['ensemble']
            if __import__('study').platform(ctx):phases.append('regime')
            phases.append('stats')
            if (jload(ctx.spec('sizes.json'), {}) or {}).get('rungs'):
                phases.append('sizes')
            if mode == 'ucf' and not __import__('study').platform(ctx):
                phases += ['rmt', 'wd']
            elif mode == 'ucf' and ((task_contract.load(ctx).get('study') or {}).get('theory') or {}).get('required'):
                phases += ['rmt', 'wd']
            if __import__('web_validation').policy(ctx)[1]:
                phases.append('web_validate')
            phases.append('anchors')
        phases.append('report')
        for phase in phases:
            runs = [e for e in events if e['kind'] == 'model_execution' and e.get('phase') == phase]
            if runs:
                if runs[-1]['returncode'] != 0:
                    return stage, red, f'python3 {SKILL_DIR}/scripts/iterate.py --root . auto', 'Configured-model diagnosis required after a failed execution.'
                continue
            decisions = [e for e in events if e['kind'] == 'model_decision' and e.get('phase') == phase
                         and e.get('decision', {}).get('action') == 'proceed']
            if decisions:
                try:
                    pipeline.authorize(ctx, phase, decisions[-1]['n'])
                    return stage, red, f"python3 {SKILL_DIR}/scripts/pipeline.py --root . run {phase} --decision {decisions[-1]['n']}", 'Execute the fixed trusted stage approved by model 1.'
                except ValueError:
                    pass
            return stage, red, f'python3 {SKILL_DIR}/scripts/pipeline.py --root . decide {phase}', 'Ask model 1 for the phase decision; host executes and verifies only.'
    own = next((GATE_CMD[g["code"]] for g in red if g["code"] in GATE_CMD), None)
    cmd = (own or CMD.get(stage, "?")).format(s=SKILL_DIR)
    hint = HINT.get(stage, "")
    if red and (stage == "report" or any(g["status"] in (FAIL, BLOCKED) for g in red)):
        import iterate
        st = iterate.state(ctx)
        action = "auto"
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
