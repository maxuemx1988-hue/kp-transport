"""Machine-readable task scope; never infer completion from a diagnostic subset."""
from __future__ import annotations

from pathlib import Path
import json
import re

from common import Ctx, FAIL, INCOMPLETE, PASS, jload, sha_file
import ledger

MODE_GATES = {
    'derivation': ['C1', 'C2', 'C3', 'C4', 'B1', 'B2', 'B3', 'C3b', 'H1'],
    'solver_validation': ['C1', 'C2', 'C3', 'C4', 'B1', 'B2', 'B3', 'C3b', 'H1', 'K1', 'K1b', 'K2', 'Q1'],
    'conductance_curve': ['C1', 'C2', 'C3', 'C4', 'B1', 'B2', 'B3', 'C3b', 'H1', 'K1', 'K1b', 'K2', 'E1', 'E2', 'E3'],
    'ucf': ['C1', 'C2', 'C3', 'C4', 'B1', 'B2', 'B3', 'C3b', 'H1', 'K1', 'K1b', 'K2', 'E1', 'E2', 'E3', 'A1', 'A2', 'A3', 'A4', 'T1', 'T2', 'T3', 'R2', 'R3', 'T4'],
}


MODE_FILES = {
    'derivation': ['build/model.json', 'results/principal_layer.json'],
    'solver_validation': ['build/model.json', 'results/principal_layer.json', 'results/clean.json'],
    'conductance_curve': ['build/model.json', 'results/principal_layer.json', 'results/clean.json', 'results/ensemble.json', 'results/scaling.json', 'figures/G_vs_W.png', 'figures/scaling.png'],
    'ucf': ['build/model.json', 'results/principal_layer.json', 'results/ensemble.json', 'results/stats.json', 'results/scaling.json', 'figures/dG_vs_W.png', 'figures/scaling.png'],
}
OUTPUT_GATES = ['P1', 'P2', 'P3', 'P4', 'P6', 'P7', 'D1', 'D2', 'F1', 'F2', 'F3', 'F4', 'F5', 'W1']
BASE_FILES = ['reports/REPORT.md', 'reports/numbers.json', 'reports/gates.json', 'reports/figures.json', 'reports/figure_check.json']


# Metrics that are measurements of conductance fluctuations (the skill's core
# deliverable).  A paper anchor on one of these is a promise to measure UCF.
UCF_METRICS = {'delta_G', 'variance_G', 'G_mean_min', 'best_beta',
               'delta_G_ef_sweep_clean', 'delta_G_ef_sweep_mean',
               'delta_G_ef_sweep_ptp', 'delta_G_ef_sweep_ensemble'}
# Modes that actually run a disorder ensemble / fluctuation statistic.
MEASURING_MODES = {'conductance_curve', 'ucf'}


def measuring_inputs(ctx, task):
    """A measuring task must declare the physics its ensemble/average depends on.

    Hash freezing already stops a silent change; this stops a silent *omission*:
    a conductance/fluctuation CASE whose model never names the disorder sweep,
    the ensemble size/seed, the disorder distribution or the lead treatment.
    """
    if not isinstance(task, dict) or task.get('mode') not in MEASURING_MODES:
        return []
    import spec as S
    t = (S.load(ctx.root) or {}).get('targets') or {}
    errors = []
    if not (isinstance(t.get('w_grid'), list) and t['w_grid']):
        errors.append('measuring task requires targets.w_grid (the disorder sweep)')
    ens = t.get('ensemble') or {}
    if not isinstance(ens.get('nconf'), int) or ens.get('nconf', 0) <= 0:
        errors.append('measuring task requires targets.ensemble.nconf')
    if ens.get('seed') is None:
        errors.append('measuring task requires targets.ensemble.seed (reproducible realizations)')
    if not (t.get('disorder') or {}).get('kind'):
        errors.append('measuring task requires targets.disorder.kind')
    if not (t.get('leads') or {}).get('mode'):
        errors.append('measuring task requires targets.leads.mode (same|separate)')
    return errors

# A negation that *denies* the fluctuation claim, e.g. "No UCF plateau or Delta_G value
# is claimed".  It must sit before the metric word and must not cross a clause break, so
# "...universality claim (T2/R2 NA); the claim is the paper's plateau" is not a denial.
NEGATION_DENIES_UCF = re.compile(
    r'(no|not|without|never|\u4e0d\u542b|\u4e0d\u58f0\u79f0|\u4e0d\u8dd1|\u4e0d\u7ed9|\u65e0)[^.;\n]{0,30}?'
    r'(ucf|delta[_ ]?g|\u03b4g|plateau|\u5e73\u53f0|\u6da8\u843d|fluctuation)', re.I)


# Modes that do not run a disorder ensemble: they cannot measure a fluctuation claim.
MODEL_ONLY_MODES = {'derivation', 'solver_validation'}

# Compatibility hints for older extracted.json records without kind/metric.
# New records should classify transport claims explicitly.
TRANSPORT_CLAIM_HINTS = ('plateau', 'delta_g', 'delta g', 'conductance', 'ucf',
                         'fluctuation', '\u6da8\u843d', '\u5e73\u53f0')

def _transport_claims(ctx):
    """Read structured claim metadata, with a legacy quote/value fallback."""
    claims = (jload(ctx.spec('extracted.json'), {}) or {}).get('items') or []
    hits = []
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        kind = str(claim.get('kind', '')).lower()
        metric = str(claim.get('metric', '')).lower()
        operation = str(claim.get('operation', '')).lower()
        hay = ' '.join(str(claim.get(k, '')).lower() for k in ('claim', 'quote', 'value'))
        structured = (kind in {'transport', 'transport_fluctuation', 'conductance', 'fluctuation', 'ucf'}
                     or metric in {m.lower() for m in UCF_METRICS}
                     or operation.startswith('delta_g'))
        legacy = (not kind and (any(h in hay for h in TRANSPORT_CLAIM_HINTS)
                                or bool(re.search(r'[δΔ]\s*g', hay, re.I))))
        if structured or legacy:
            hits.append({"id": str(claim.get('claim', '')),
                         "kind": kind, "metric": metric,
                         "operation": operation})
    return hits


def _valid_deferred_target(ctx, value):
    if not isinstance(value, str) or not value.strip():
        return False
    target = Path(value)
    if target.is_absolute() or '..' in target.parts:
        return False
    # References resolve from the containing project root (or standalone CASE),
    # so sibling branches can use cases/<branch> without '..' traversal.
    base = next((p for p in (ctx.root, *ctx.root.parents)
                 if (p / 'project.json').is_file()), ctx.root)
    root = (base / target).resolve()
    if base not in root.parents or root == ctx.root or not (root / 'spec' / 'task.json').is_file():
        return False
    try:
        target_task = jload(root / 'spec' / 'task.json', {}) or {}
    except (OSError, ValueError):
        return False
    return (target_task.get('schema') == 1 and target_task.get('status') == 'ready'
            and target_task.get('mode') in MEASURING_MODES)


def paper_scope_conflicts(ctx, task=None):
    """A model-only task on a paper with a transport result must say where it is measured.

    Blocking only a registered paper anchor is not enough: a contract can avoid the
    anchor and still ship a `derivation` of a conductance/fluctuation paper.  The
    source's own claim list (`spec/extracted.json`) already enumerates the transport
    result, so a model-only mode must carry `deferred_to` naming an existing,
    ready measuring CASE within the project. The report displays the reference.
    """
    task = load(ctx) if task is None else task
    if not isinstance(task, dict) or task.get('mode') not in MODEL_ONLY_MODES:
        return []
    import spec as S
    src = ((S.load(ctx.root) or {}).get('meta') or {}).get('source') or {}
    if src.get('kind') != 'paper' or not __import__('study').paper_comparison(ctx):
        return []
    hits = _transport_claims(ctx)
    if not hits:
        return []
    deferred = task.get('deferred_to')
    if _valid_deferred_target(ctx, deferred):
        return []
    ids = ', '.join(h['id'] for h in hits)
    return ['model-only task on a paper whose extracted claims include a transport result '
            + '(' + ids + '): set deferred_to to an existing measuring CASE, '
            'or use conductance_curve/ucf']


def load(ctx):
    return jload(ctx.spec('task.json'))


def paper_ucf_anchors(ctx):
    items = (jload(ctx.spec('anchors.json'), {}) or {}).get('items') or []
    return [a for a in items if isinstance(a, dict) and a.get('kind') == 'paper'
            and a.get('metric') in UCF_METRICS]


def _preregistration_conflicts(ctx, task):
    """A contract may not register the paper's UCF claim and then refuse to measure it.

    Preregistering a `kind=paper` fluctuation anchor (or the plateau window that
    goes with it) while choosing a model-only mode silently drops the source
    paper's headline result: the anchor is never compared and the CASE can still
    report COMPLETE.  That is the anti-pattern this check forbids.
    """
    papers = paper_ucf_anchors(ctx)
    if not papers or (__import__('study').platform(ctx) and not __import__('study').paper_comparison(ctx)):
        return []
    errors = []
    ids = ', '.join(str(a.get('id')) for a in papers)
    if task.get('mode') not in MEASURING_MODES:
        errors.append('registered paper UCF anchor(s) ' + ids + ' but task mode '
                      + str(task.get('mode')) + ' cannot measure them: use '
                      'conductance_curve/ucf, or keep the paper anchor in a fresh CASE')
    text = ' '.join(str(x) for x in (task.get('excluded') or []))
    if NEGATION_DENIES_UCF.search(text):
        errors.append('excluded text denies UCF/Delta_G while a paper UCF anchor '
                      + ids + ' is registered (contradictory contract)')
    return errors


def safe_artifact(name):
    return (isinstance(name, str) and bool(name) and not Path(name).is_absolute()
            and '..' not in Path(name).parts and Path(name).parts[0] in {'reports', 'results', 'figures', 'build'})


def validate(ctx, task=None):
    task = load(ctx) if task is None else task
    if not isinstance(task, dict):
        return ['missing spec/task.json: define task scope before registration']
    errors = []
    if task.get('schema') != 1 or task.get('mode') not in MODE_GATES:
        errors.append('task needs schema=1 and a supported mode')
    for key in ('request', 'objective', 'scope_basis'):
        if not isinstance(task.get(key), str) or not task[key].strip():
            errors.append('task needs nonempty ' + key)
    if task.get('status') != 'ready':
        errors.append('task is a draft: reconcile requested scope before registration')
    coverage = task.get('coverage')
    if not isinstance(coverage, list) or not coverage:
        errors.append('task needs nonempty coverage (named parameter/geometry conditions)')
    else:
        import spec as S
        sp = S.load(ctx.root)
        seen = set()
        for item in coverage:
            if not isinstance(item, dict) or not item.get('id') or item.get('id') in seen:
                errors.append('coverage ids must be nonempty and unique')
                continue
            seen.add(item['id'])
            conditions = item.get('conditions')
            if not isinstance(conditions, list) or not conditions:
                errors.append('coverage ' + item['id'] + ' needs explicit conditions')
                continue
            for cond in conditions:
                try:
                    path, expected = cond['path'], cond['equals']
                    if not isinstance(path, list) or not path or path[0] not in {'targets', 'hamiltonian', 'basis', 'lattice'}:
                        raise ValueError
                    actual = sp
                    for part in path:
                        actual = actual[part]
                    if actual != expected:
                        errors.append('coverage condition differs from model.yaml: ' + item['id'] + ' ' + str(path))
                except (KeyError, TypeError, IndexError, ValueError):
                    errors.append('invalid coverage condition: ' + item['id'])
    required_paths = {('targets', 'energies'), ('hamiltonian', 'params')}
    if not __import__('study').platform(ctx):
        required_paths.add(('targets','geometry'))
    for item in coverage if isinstance(coverage, list) else []:
        if isinstance(item, dict):
            declared = {tuple(c.get('path', [])) for c in item.get('conditions', []) if isinstance(c, dict) and isinstance(c.get('path'), list)}
            if not required_paths <= declared:
                errors.append('coverage must pin ' + ', '.join('.'.join(p) for p in sorted(required_paths)) + ': ' + str(item.get('id')))
    for key in ('deliverables', 'excluded'):
        if not isinstance(task.get(key), list):
            errors.append('task needs ' + key + ' list')
    for name in task.get('deliverables', []) if isinstance(task.get('deliverables'), list) else []:
        if not safe_artifact(name):
            errors.append('invalid deliverable path: ' + str(name))
    if task.get('model_routing') is not None:
        route=task['model_routing']
        if not isinstance(route,dict):errors.append('model_routing must be an object')
        else:
            if route.get('schema') not in (None,2):errors.append('model_routing.schema must be 2')
            if route.get('schema')==2 and isinstance(route.get('model2_rerun'),dict) and route['model2_rerun'].get('enabled'):
                raw_root=(route.get('model2_rerun') or {}).get('allowed_root')
                if not isinstance(raw_root,str) or not raw_root or not Path(raw_root).is_absolute():
                    errors.append('model2_rerun.allowed_root must be a frozen absolute path')
                else:
                    allowed=Path(raw_root).resolve();case_root=ctx.root.resolve()
                    target=case_root.parent/(case_root.name+'-model2-rerun')
                    if not (case_root==allowed or allowed in case_root.parents) or not (target==allowed or allowed in target.parents):
                        errors.append('model2 takeover CASE lies outside allowed_root')
            if route.get('decision_role','model1') not in ('model1','model2'):errors.append('model_routing.decision_role must be model1 or model2')
            takeover=route.get('model2_rerun')
            if takeover is not None:
                if not isinstance(takeover,dict) or type(takeover.get('enabled')) is not bool:
                    errors.append('model_routing.model2_rerun.enabled must be boolean')
                elif takeover['enabled'] and route.get('decision_role','model1')!='model1':
                    errors.append('model2 takeover is only enabled for an original model1 CASE; model2 CASEs cannot recurse')
            if route.get('decision_role','model1')=='model2' and not jload(ctx.spec('rerun-origin.json'),{}):
                errors.append('model2 decision role requires a source-backed fullflow rerun origin')
    if task.get('assurance') is not None:
        assurance=task['assurance']
        if not isinstance(assurance,dict) or assurance.get('schema')!=1:
            errors.append('assurance needs schema=1')
        else:
            for key in ('diagnostics','references',*[k for k in ('runtime','records','statistics') if k in assurance]):
                if type(assurance.get(key)) is not bool:
                    errors.append('assurance.'+key+' must be an explicit boolean')
    if isinstance(task.get('assurance'),dict) and task['assurance'].get('statistics') is True:
        try:
            __import__('uncertainty').validate_config((jload(ctx.spec('thresholds.json'),{}) or {}).get('statistics'))
        except ValueError as exc:
            errors.append(str(exc))
    screening=(task.get('study') or {}).get('screening')
    if screening is not None:
        route=task.get('model_routing') or {};budget_root=route.get('budget_root')
        if not isinstance(screening,dict) or screening.get('schema')!=1:
            errors.append('study.screening needs schema=1')
            return errors
        if not isinstance(budget_root,str) or not budget_root or not Path(budget_root).is_absolute():
            errors.append('screened study needs an absolute model_routing.budget_root')
        elif not isinstance(screening.get('account_file'),str) or not Path(screening['account_file']).is_absolute() or Path(screening['account_file']).resolve()!=Path(budget_root).resolve()/'budget-reservations.json':
            errors.append('screening account must be budget_root/budget-reservations.json')
        if not isinstance(screening.get('reservation_id'),str) or not screening.get('reservation_id'):
            errors.append('screening needs a stable reservation_id')
    import study
    errors.extend(study.validate(ctx,task))
    mode = task.get('mode')
    if mode in MEASURING_MODES:
        sizes = jload(ctx.spec('sizes.json'), {}) or {}
        if sizes.get('protocol') != 'internal_fixed_aspect' or len(sizes.get('rungs', [])) < 4:
            errors.append('measuring task requires >=4 preregistered internal_fixed_aspect size rungs')
        else:
            import size_protocol
            errors.extend(size_protocol.problems(ctx, sizes))
        if not (jload(ctx.spec('plateau.json'), {}) or {}).get('items'):
            errors.append('measuring task requires a registered plateau window')
    errors.extend(_preregistration_conflicts(ctx, task))
    if (task.get('study') or {}).get('objective')=='ucf_platform' and not (task.get('study') or {}).get('paper_comparison',False) and paper_ucf_anchors(ctx):
        errors.append('paper UCF anchors conflict with study.paper_comparison=false; remove only by creating a fresh explicitly scoped CASE, never silently ignore anchors')
    errors.extend(paper_scope_conflicts(ctx, task))
    errors.extend(measuring_inputs(ctx, task))
    errors.extend(__import__('web_validation').config_errors(task))
    if task.get('deferred_to'):
        if task.get('mode') not in MODEL_ONLY_MODES:
            errors.append('deferred_to is only valid for derivation/solver_validation tasks')
        elif not _valid_deferred_target(ctx, task['deferred_to']):
            errors.append('deferred_to must reference an existing ready measuring CASE within the project')
    return errors


def gate(ctx):
    task = load(ctx)
    if task is None:
        return INCOMPLETE, 'legacy/missing task contract; do not silently assign a new scope', {}
    errors = validate(ctx, task)
    if errors:
        return FAIL, '; '.join(errors), {}
    event = ledger.first(ctx, 'anchors')
    if event:
        if not event.get('task_sha'):
            return INCOMPLETE, 'contract not preregistered: use a new CASE, not a retrospective scope', {}
        if event['task_sha'] != sha_file(ctx.spec('task.json')):
            return FAIL, 'task contract changed after registration; use a new CASE', {}
    return PASS, 'explicit task scope and coverage validated', {'mode': task['mode']}


def completion(ctx, audit):
    status, why, _ = gate(ctx)
    if status != PASS:
        return False, [why]
    task = load(ctx)
    if not ledger.first(ctx, 'anchors'):
        return False, ['task must be registered before completion']
    mode_gates=list(MODE_GATES[task['mode']])
    if task['mode']=='ucf' and __import__('study').platform(ctx):
        mode_gates=[g for g in mode_gates if g not in {'A1','A2','A3','A4','T3','R2','R3'}]
    required = set(mode_gates + OUTPUT_GATES)
    if task['mode']=='ucf' and __import__('study').platform(ctx):
        required.add('U1')
        required.add('P5')
    # A measuring task that registers a numeric plateau expectation is making a
    # fluctuation claim, so it must show the window is flat (T1) -- whatever mode
    # it chose and whether or not the source is a paper.  A registered paper
    # fluctuation anchor must in addition actually be compared (A1-A4).  These are
    # added as PASS gates: a vacuous NA does not satisfy them.
    extra = set()
    if __import__('web_validation').policy(ctx)[1]:
        required.add('W2')
    if task['mode'] in MEASURING_MODES:
        window = (jload(ctx.spec('plateau.json'), {}) or {}).get('items') or []
        if any(isinstance(i, dict) and (i.get('expect') or {}).get('delta_G') is not None
               for i in window):
            extra.add('T1')
    if paper_ucf_anchors(ctx) and not (task['mode']=='ucf' and __import__('study').platform(ctx) and not __import__('study').paper_comparison(ctx)):
        extra |= {'A1', 'A2', 'A3', 'A4'}
    if task['mode']=='ucf' and __import__('study').platform(ctx):
        required -= {'T3','R2','R3','A1','A2','A3','A4'}
        extra |= {'T1','T2','T4','U1'}
        theory=(task.get('study') or {}).get('theory') or {}
        if theory.get('required'):extra|={'R2','R3'}
    if task['mode'] in MEASURING_MODES:
        extra |= {'G3', 'T4'}
        sizes = jload(ctx.spec('sizes.json'), {}) or {}
        if sizes.get('paper_source_claim') or sizes.get('paper_curves'):
            extra.add('T5')
    import spec as S
    sp = S.load(ctx.root)
    if ((sp.get('targets') or {}).get('wire') or {}).get('enabled', True) and not (
            ((sp.get('basis') or {}).get('factors') or {}).get('nambu')):
        extra |= {'B4', 'K3'}
    required |= extra
    rows = {g['code']: g for g in audit['gates']}
    errors = []
    # Scientific conditions requested by a mode need PASS, not vacuous NA.
    positive = ({'H1', 'T1', 'T2', 'T4', 'R2', 'R3', 'E1', 'E2', 'E3', 'Q1', 'U1'} & set(mode_gates)) | extra
    for code in sorted(required):
        row = rows.get(code)
        if row is None or row['status'] not in ({PASS} if code in positive else {PASS, 'NOT_APPLICABLE'}):
            errors.append(code + ': ' + (row['status'] if row else 'missing gate'))
    size_files = (['reports/size_budget_preflight.json'] if task['mode'] in MEASURING_MODES else [])
    required_files=set(BASE_FILES + MODE_FILES[task['mode']] + task['deliverables'] + size_files)
    if __import__('web_validation').policy(ctx)[1]:
        required_files.add('results/web-validation.json')
    if task['mode']=='ucf' and __import__('study').platform(ctx):
        required_files.add('figures/varG_vs_W.png')
    for name in required_files:
        p = ctx.root / name
        if not p.is_file() or not p.stat().st_size:
            errors.append('missing deliverable: ' + name)
    return not errors, errors


def project_contract(root, *, register=False):
    """Freeze/check the requested CASE set; no retrospective project completion."""
    ctx = Ctx(root)
    path = ctx.root / 'project.json'
    data = jload(path)
    errors = []
    chain_ok, chain_errors = ledger.verify(ctx)
    if not chain_ok:
        errors.extend('project ledger: ' + e for e in chain_errors)
    if not isinstance(data, dict) or data.get('schema') != 1 or data.get('status') != 'ready':
        return False, ['missing ready schema-1 project.json']
    for key in ('request', 'objective', 'scope_basis'):
        if not isinstance(data.get(key), str) or not data[key].strip():
            errors.append('project needs ' + key)
    cases = data.get('cases')
    if not isinstance(cases, list) or not cases:
        return False, errors + ['project needs named CASE coverage']
    ids, roots, case_hashes = set(), set(), {}
    for item in cases:
        if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not item['id'] or item['id'] in ids:
            errors.append('project CASE ids must be unique')
            continue
        ids.add(item['id'])
        rel = item.get('root')
        if not isinstance(rel, str) or not rel or Path(rel).is_absolute() or '..' in Path(rel).parts:
            errors.append('CASE root must stay inside project')
            continue
        case = (ctx.root / rel).resolve()
        if ctx.root not in case.parents or case in roots:
            errors.append('CASE root duplicated or outside project')
            continue
        roots.add(case)
        cctx = Ctx(case)
        if not cctx.spec('model.yaml').is_file():
            errors.append('missing CASE ' + rel)
            continue
        errors.extend(rel + ': ' + e for e in validate(cctx))
        if cctx.spec('task.json').exists():
            case_hashes[rel] = sha_file(cctx.spec('task.json'))
    events = ledger.entries(ctx)
    frozen = next((e for e in events if e['kind'] == 'project_contract'), None)
    if register:
        if frozen:
            errors.append('project already registered; scope changes need a new project')
        for case in roots:
            if ledger.first(Ctx(case), 'anchors'):
                errors.append('project scope must precede CASE registration: ' + str(case.relative_to(ctx.root)))
        if not errors:
            ledger.append(ctx, 'project_contract', {'project_sha256': sha_file(path), 'case_task_sha256': case_hashes})
    else:
        if not frozen:
            errors.append('project scope not preregistered')
        elif frozen.get('project_sha256') != sha_file(path) or frozen.get('case_task_sha256') != case_hashes:
            errors.append('project scope/CASE set changed after registration')
        if not errors:
            import checks
            for case in roots:
                ok, bad = completion(Ctx(case), checks.run_all(Ctx(case)))
                errors.extend(str(case.relative_to(ctx.root)) + ': ' + e for e in bad)
            if not (ctx.root / 'REPORT.md').is_file():
                errors.append('missing project REPORT.md')
    return not errors, errors


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project', required=True, help='project root with ready project.json')
    ap.add_argument('--register-project', action='store_true')
    args = ap.parse_args()
    ok, errors = project_contract(args.project, register=args.register_project)
    print(json.dumps({'status': 'PASS' if ok else 'FAIL', 'errors': errors}, indent=2))
    raise SystemExit(0 if ok else 1)
