"""Held-out validation stage: plan -> trusted local ensembles -> compare -> offline audit.

Runs only AFTER the current CASE has complete producer-sealed measurements. The
original model and spec remain immutable. Pages are inert data, never code.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import math
import re
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
import numpy as np
import device as D
import ensemble as E
import ledger
import spec as S
import stats
import study
import web_validation_source as source
from common import Ctx, PASS, FAIL, INCOMPLETE, NA, BLOCKED, jload, jdump, sha_file, sha_obj, physics_sha, compatible_physics_sha

HOST = '10.200.69.244:31037'
PREFIX = 'http://' + HOST + '/validation/'
PLAN = 'results/web-validation-plan.json'
RESULT = 'results/web-validation.json'
PAGE = 'results/web_validation/detail.html'
API = 'results/web_validation/protocol.json'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _request(url, api=False):
    parsed = urlparse(url)
    valid = parsed.path == '/api/validation' if api else parsed.path.startswith('/validation/')
    if parsed.scheme != 'http' or parsed.netloc != HOST or not valid or parsed.query or parsed.fragment:
        raise ValueError('validation URL outside fixed endpoint')
    with build_opener(NoRedirect()).open(Request(url, headers={'User-Agent': 'kp-transport-validation'}), timeout=30) as response:
        raw = response.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError('validation response exceeds size bound')
    return raw


def _has_web_reference_group(ctx, route):
    if (route.get('acquisition') or {}).get('mode') != 'structured_web':
        return False
    snap_path = ctx.root / 'sources/web-inputs-only.json'
    receipt_path = ctx.root / 'sources/web-input-receipt.json'
    if not snap_path.is_file() or not receipt_path.is_file():
        return False
    snap = jload(snap_path, {}) or {}
    items = snap.get('items') if isinstance(snap, dict) else None
    if not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict):
        return False
    item = items[0]
    return bool(item.get('entry_id') and str(item.get('url') or '').startswith(PREFIX))


def policy(ctx):
    task = jload(ctx.spec('task.json'), {}) or {}
    cfg = (task.get('study') or {}).get('web_validation') or {}
    if not isinstance(cfg, dict):
        return {}, False
    route = task.get('model_routing') or {}
    applicable = (task.get('mode') in ('ucf', 'conductance_curve') and
                  cfg.get('schema') == 1 and cfg.get('enabled', False) is True and
                  _has_web_reference_group(ctx, route))
    return cfg, applicable


def config_errors(task):
    cfg = (task.get('study') or {}).get('web_validation')
    if cfg is None or isinstance(cfg, dict) and 'schema' not in cfg:
        return []  # Registered legacy tasks are never retroactively widened.
    if not isinstance(cfg, dict) or cfg.get('schema') != 1:
        return ['web_validation requires schema=1']
    if cfg.get('enabled', False) is False:
        return []
    errors = []
    for key, default in (('enabled', False), ('agreement_required', False)):
        if type(cfg.get(key, default)) is not bool:
            errors.append('web_validation.' + key + ' must be boolean')
    for key, default in (('tolerance_rel', .3), ('tolerance_abs', .01)):
        value = cfg.get(key, default)
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            errors.append('web_validation.' + key + ' must be finite and nonnegative')
    for key, default in (('max_cases', 16), ('max_replay_sites', 500000), ('max_samples', 1000000)):
        if type(cfg.get(key, default)) is not int or cfg.get(key, default) < 1:
            errors.append('web_validation.' + key + ' must be a positive integer')
    if 'nconf' in cfg and (type(cfg['nconf']) is not int or cfg['nconf'] < 2):
        errors.append('web_validation.nconf must be a fixed integer >=2')
    if not isinstance(cfg.get('bindings', {}), dict):
        errors.append('web_validation.bindings must be an object')
    return errors


def _seal(ctx, name, kind):
    digest = sha_file(ctx.root / name)
    events = [e for e in ledger.entries(ctx) if e['kind'] == kind and
              e.get('artifact_file') == name and e.get('artifact_sha256') == digest]
    if not events:
        raise ValueError('producer seal missing or stale: ' + name)
    return events[-1]


def _base(ctx):
    import fullflow
    readiness = fullflow.measurements(ctx)
    if not readiness['available']:
        raise ValueError('current conductance/statistics not ready: ' + readiness['reason'])
    sp = S.load(ctx.root)
    registration = ledger.first(ctx, 'anchors')
    if not registration:
        raise ValueError('validation requires a registered CASE')
    for name, key in (('task.json','task_sha'), ('budget.json','budget_sha'), ('model.yaml','sha_model')):
        if registration.get(key) != sha_file(ctx.spec(name)):
            raise ValueError('validation input changed after registration: ' + name)
    __import__('web_inputs').verify_receipt(ctx)
    _seal(ctx, 'results/stats.json', 'stats')
    return {'model_sha256': sha_file(ctx.build_dir / 'model.json'), 'physics_sha256': physics_sha(),
            'spec_sha256': S.spec_sha(sp), 'task_sha256': sha_file(ctx.spec('task.json')),
            'base_ensemble_sha256': sha_file(ctx.results_dir / 'ensemble.json'),
            'base_stats_sha256': sha_file(ctx.results_dir / 'stats.json'),
            'validation_code_sha256': sha_obj({name: sha_file(Path(__file__).parent/name)
                for name in ('web_validation.py','web_validation_source.py')}),
            'thresholds_sha256': sha_file(ctx.spec('thresholds.json')),
            'budget_sha256': sha_file(ctx.spec('budget.json')),
            'input_snapshot_sha256': sha_file(ctx.root/'sources/web-inputs-only.json'),
            'input_receipt_sha256': sha_file(ctx.root/'sources/web-input-receipt.json'),
            'EF': sp['targets']['energies']['EF'], 'g': sp['basis']['degeneracy']['g'],
            'disorder': sp['targets']['disorder'], 'leads': S.leads_cfg(sp)}


def _protocol(raw, entry):
    payload = json.loads(raw)
    item = next((x for x in payload.get('items', []) if x.get('entry_id') == entry), None)
    if item is None:
        raise ValueError('entry absent from validation API')
    ep = item.get('execution_protocol') or {}
    shape = ep.get('shape') or {}
    reported = ep.get('reported_evidence') or {}
    return {'entry_id': entry, 'dataset_version': payload.get('dataset_version'),
            'schema_version': payload.get('schema_version'),
            'shape': {k: shape.get(k) for k in ('dims', 'transport_axis', 'boundary', 'fixed_axes')},
            'reported_nconf': reported.get('nconf') if type(reported.get('nconf')) is int else None}


def _energy_scale(unit, sp):
    native = str(sp['meta']['units']['energy']).lower()
    values = {'ev': 1., 'mev': .001, 'uev': .000001}
    unit = str(unit or '').strip().lower()
    if unit == native and unit:
        return 1.
    if unit in values and native in values:
        return values[unit] / values[native]
    if unit == 't' and 't' in sp['hamiltonian']['params']:
        p = sp['hamiltonian']['params']['t']
        if p.get('unit', '').lower() == native:
            return float(p['value'])
    return None


def _uniform(text):
    t = re.sub(r'\s', '', str(text or '').lower()).replace('uniform', 'u')
    if re.search(r'u\[-([a-z]+)/2,\1/2\]', t):
        return 2
    return 1 if re.search(r'u\[-([a-z]+),\1\]', t) else None


def _geometry(case, protocol, sp, label):
    study.cell_lengths(sp)  # Nonorthogonal boundaries need an explicit projection adapter.
    size = case.get('system_size')
    if not isinstance(size, dict):
        raise ValueError('structured system_size missing')
    axes = [sp['targets']['transport_axis']] + list(sp['targets'].get('transverse_axes') or [])
    shape = protocol['shape']
    if shape.get('transport_axis') != axes[0]:
        raise ValueError('validation transport direction requires an explicit physical axis mapping')
    if shape.get('boundary') not in ('open', 'periodic'):
        raise ValueError('validation boundary is not explicit')
    extents = {}
    for k, v in size.items():
        match = re.fullmatch(r'L_?([xyz])', k)
        if match and source.number(v) is not None:
            extents[match[1]] = float(v)
    if not extents and 'cubic' in str(size.get('geometry', '')).lower() and source.number(size.get('L')):
        extents = {a: float(size['L']) for a in axes}
    for fixed in shape.get('fixed_axes') or []:
        match = re.fullmatch(r'L([xyz])=([0-9.]+)', str(fixed).replace(' ', ''))
        if not match:
            raise ValueError('fixed layer/axis needs a verified mapping to current model')
        a, n = match[1], float(match[2])
        if a in extents and extents[a] != n:
            raise ValueError('validation size contradicts fixed extent')
        extents[a] = n
    if set(extents) != set(axes):
        raise ValueError('validation size does not specify every model axis')
    size_unit = str(size.get('unit', '')).lower()
    if size_unit in ('lattice sites', 'sites', 'cells', 'model unit'):
        counts = [extents[a] for a in axes]
    else:
        to_nm = {'nm': 1., 'angstrom': .1, 'a': .1, 'å': .1, 'pm': .001}
        current = str(sp['meta']['units']['length']).lower()
        if size_unit not in to_nm or current not in to_nm:
            raise ValueError('physical-size units cannot be converted')
        cell = study.cell_lengths(sp)
        counts = [extents[a] * to_nm[size_unit] / (cell[a] * to_nm[current]) for a in axes]
    if any(n < 1 or abs(n-round(n)) > 1e-6 for n in counts):
        raise ValueError('validation extents cannot be exactly represented on current lattice')
    counts = list(map(lambda n: int(round(n)), counts))
    if counts[0] % __import__('size_protocol').block_period(__import__('common').Ctx(sp['_root'])):
        raise ValueError('validation length violates principal-layer period')
    return D.Geometry(label, counts[0], counts[1:], shape['boundary'], len(axes), S.flux_per_plaquette(sp)).to_json()


def _binding(ctx, case, descriptor_sha):
    """A reviewed input-side binding supplies evidence of branch/contact equivalence.

    It does not override page values or the model. Without it local replays are
    diagnostic only; they can never report numerical validation agreement.
    """
    cfg, _ = policy(ctx)
    binding = (cfg.get('bindings') or {}).get(case['case_id']) or {}
    sp = S.load(ctx.root)
    identity = {'params': S.parameters(sp), 'basis': sp['basis'], 'leads': S.leads_cfg(sp),
                'disorder': sp['targets']['disorder'], 'transport_axis': sp['targets']['transport_axis'],
                'fields': sp.get('fields')}
    return bool(binding.get('basis') and binding.get('descriptor_sha256') == descriptor_sha and
                binding.get('physics_identity_sha256') == sha_obj(identity))


def _case_plan(ctx, case, protocol, n, sp):
    cfg, _ = policy(ctx)
    descriptor_sha = sha_obj(source.domain(case))
    record = {'case_id': case['case_id'], 'descriptor_sha256': descriptor_sha,
              'status': 'NOT_COMPARABLE', 'reason': None}
    try:
        if case['issues']:
            raise ValueError('; '.join(case['issues']))
        if case['axis'] != 'W':
            raise ValueError('axis ' + str(case['axis']) + ' requires a dedicated observable/control adapter')
        label = 'webval_' + hashlib.sha256(case['case_id'].encode()).hexdigest()[:16]
        geometry = _geometry(case, protocol, sp, label)
        if math.prod([geometry['L']] + geometry['W']) > cfg.get('max_replay_sites', 500000):
            raise ValueError('validation geometry exceeds registered replay site cap')
        metadata = case['metadata']
        notes = next((x for x in metadata.splitlines() if x.lower().startswith('notes:')), '')
        matches = re.findall(r'(?:EF|E_F)\s*=\s*([-+]?[0-9]+(?:\.[0-9]+)?)\s*(meV|eV|t)?', notes)
        if len(matches) != 1 or not matches[0][1]:
            raise ValueError('case needs one explicit EF with energy units in its protocol notes')
        ef_unit = _energy_scale(matches[0][1], sp)
        if ef_unit is None:
            raise ValueError('validation EF unit cannot be converted')
        ef = float(matches[0][0]) * ef_unit
        # Preserve current lead/contact semantics: same-lead energy follows EF,
        # separate-lead doping remains fixed by the compiled model.
        fluxes = re.findall(r'(?:phi|Φ)\s*=\s*([^,; ]+)', notes)
        if fluxes or re.search(r'\bbeta\s*=', notes, re.I):
            raise ValueError('magnetic/symmetry branches need a dedicated verified field adapter')
        width = re.search(r'W\s*单位\s*[:：]\s*([^）\n]+)', metadata)
        wscale = _energy_scale(width[1], sp) if width else None
        if wscale is None:
            raise ValueError('validation disorder W unit is absent or not convertible')
        interval = re.search(r'W\s*定义\s*[:：]\s*([^（\n]+)', metadata)
        ref_div = _uniform(interval[1] if interval else '')
        case_div = _uniform(sp['targets']['disorder'].get('distribution'))
        # device.make_disorder scalar has exactly uniform[-W/2,W/2] semantics.
        if ref_div is None or case_div != 2 or sp['targets']['disorder'].get('kind') != 'scalar':
            raise ValueError('only explicitly matched scalar full-width uniform disorder is supported')
        scale = wscale * 2. / ref_div
        grid = [float(p['x']) * scale for p in case['points']]
        if not grid or any(w < 0 for w in grid) or len({f'{w:.6f}' for w in grid}) != len(grid):
            raise ValueError('invalid/colliding validation disorder grid')
        seed = int(hashlib.sha256((str(sp['targets']['ensemble']['seed']) + case['case_id']).encode()).hexdigest()[:8], 16)
        used = {x for v in jload(ctx.results_dir/'ensemble.json')['seeds'].values() for x in v}
        while used & {x for i in range(len(grid)) for x in E.seeds_for(seed, i, n)}:
            seed = (seed+1) % 2**32
        record.update(status='PLANNED', geometry=geometry, EF=ef, w=grid, W_scale=scale,
                      label=label, nconf=n, seed_base=seed, comparable=_binding(ctx, case, descriptor_sha),
                      reason=None if _binding(ctx, case, descriptor_sha) else
                      'branch/contact/disorder/basis equivalence not independently bound; local diagnostic only')
    except (ValueError, KeyError, TypeError) as exc:
        record['reason'] = str(exc)
    return record


def _estimate(ctx, cases):
    sp = S.load(ctx.root)
    base = D.geometry_from_spec(sp)
    budget = jload(ctx.spec('budget.json'), {})
    per = float(budget['estimate']['cpuh_per_config'])
    total = float(budget['estimate']['total_cpuh']) * float(budget.get('caps', {}).get('factor', 2))
    projected = 0.
    for c in cases:
        if c['status'] != 'PLANNED':
            continue
        g = c['geometry']
        factor = (g['L']/base.L) * (math.prod(g['W'])/max(base.n_transverse, 1))**3
        filename = 'results/ensemble_' + c['label'] + '.json'
        if (ctx.root/filename).is_file():
            _sample(ctx, c, filename)
            continue
        required = c['nconf'] * len(c['w'])
        import assurance
        if assurance.enabled(ctx,'records'):
            geo = D.Geometry(g['label'],g['L'],g['W'],g['transverse_bc'],g['dims'],g.get('flux',0))
            identity = E.sample_identity(ctx,geo,c['EF'],c['label'],c['w'],c['nconf'],c['seed_base'])
            required -= len(E.cached_samples(ctx,identity))
        projected += per * factor * max(0,required)
    spent = ledger.ensemble_wall_s(ctx)/3600
    return {'projected_hours': projected, 'spent_hours': spent, 'cap_hours': total,
            'status': PASS if per > 0 and total > 0 and (projected == 0 or spent+projected <= total) else INCOMPLETE}


def prepare_plan(ctx):
    cfg, applicable = policy(ctx)
    if not applicable:
        return None
    problems = config_errors(jload(ctx.spec('task.json'), {}))
    if problems:
        raise ValueError('; '.join(problems))
    base = _base(ctx)  # No webpage answers are accessed before current measurements.
    path = ctx.root / PLAN
    if path.is_file():
        plan = jload(path)
        _seal(ctx, PLAN, 'web_validation_plan')
        if plan['base'] != base:
            raise ValueError('validation plan is stale against current CASE')
        return plan
    __import__('web_inputs').verify_receipt(ctx)
    snap = jload(ctx.root/'sources/web-inputs-only.json')
    item = snap['items'][0]
    if item['url'] != PREFIX + item['entry_id']:
        raise ValueError('validation URL does not identify selected input entry')
    raw = _request(item['url'])
    api = _request('http://'+HOST+'/api/validation', api=True)
    protocol = _protocol(api, item['entry_id'])
    if protocol['dataset_version'] != snap['dataset_version']:
        raise ValueError('validation dataset version differs from frozen input; use a fresh CASE')
    descriptors = source.parse(raw, include_results=False)
    n = cfg.get('nconf', int(S.load(ctx.root)['targets']['ensemble']['nconf']))
    if type(n) is not int or n < 2:
        raise ValueError('validation nconf must be a fixed integer >=2')
    cases = [_case_plan(ctx, c, protocol, n, S.load(ctx.root)) for c in descriptors]
    samples = sum(c.get('nconf', 0)*len(c.get('w', [])) for c in cases)
    if len(cases) > cfg.get('max_cases', 16) or samples > cfg.get('max_samples', 1000000):
        raise ValueError('validation case/sample cap exceeded; no replay launched')
    (ctx.root/PAGE).parent.mkdir(parents=True, exist_ok=True)
    (ctx.root/PAGE).write_bytes(raw)
    # Save only the whitelisted protocol; a raw API containing review/answers is
    # hashed but never passed as a source/design input.
    jdump(ctx.root/API, protocol)
    plan = {'schema': 1, 'entry_id': item['entry_id'], 'url': item['url'], 'base': base,
            'dataset_version': protocol['dataset_version'], 'protocol': protocol,
            'policy_sha256': sha_obj(cfg), 'page_sha256': sha_file(ctx.root/PAGE),
            'protocol_sha256': sha_file(ctx.root/API), 'cases': cases, 'case_count': len(cases),
            'budget': _estimate(ctx, cases), 'stage': 'post_measurement',
            'source_scope': 'held-out geometry/control metadata only; no ordinate values in solver plan'}
    jdump(path, plan)
    ledger.append(ctx, 'web_validation_plan', {'file': PLAN, 'base_stats_sha256': base['base_stats_sha256']})
    return plan


def _replay(ctx, case):
    g = case['geometry']
    geo = D.Geometry(g['label'], g['L'], g['W'], g['transverse_bc'], g['dims'], g.get('flux', 0))
    filename = 'results/ensemble_' + case['label'] + '.json'
    if (ctx.root/filename).is_file():
        _sample(ctx, case, filename)
        return filename
    status, data = E.run(ctx, w_list=case['w'], nconf=case['nconf'], label=case['label'],
                         geometry=geo, seed_base=case['seed_base'], energy=case['EF'])
    if status != PASS:
        raise ValueError('local validation ensemble incomplete: ' + case['case_id'])
    return 'results/ensemble_' + case['label'] + '.json'


def _sample(ctx, case, filename):
    path = (ctx.root/filename).resolve()
    if ctx.root not in path.parents:
        raise ValueError('validation ensemble escaped CASE')
    __import__('sample_evidence').verify(path, ctx.reports_dir/'ledger.jsonl', filename)
    d = jload(path)
    if (d.get('model_sha') != sha_file(ctx.build_dir/'model.json') or not compatible_physics_sha(d)
            or d.get('EF') != case['EF'] or d.get('seed_base') != case['seed_base']
            or d.get('geometry') != case['geometry'] or d.get('nconf') != case['nconf'] or d.get('w') != case['w']):
        raise ValueError('local validation sample identity differs from approved case')
    import assurance
    if assurance.enabled(ctx, 'records'):
        __import__('ensemble_records').verify(ctx, d)
    for i, w in enumerate(case['w']):
        arr = d['G'][f'{w:.6f}']
        if len(arr) != case['nconf'] or not np.isfinite(arr).all():
            raise ValueError('validation samples incomplete/nonfinite')
        if d['seeds'][f'{w:.6f}'] != E.seeds_for(case['seed_base'], i, case['nconf']):
            raise ValueError('validation seeds differ from approved schedule')
    return d


def _comparison(ctx, plan, ensembles):
    cfg, _ = policy(ctx)
    references = {c['case_id']: c for c in source.parse((ctx.root/PAGE).read_bytes(), include_results=True)}
    result_cases = []
    for case in plan['cases']:
        if case['status'] != 'PLANNED':
            result_cases.append({'case_id': case['case_id'], 'execution': 'NOT_EXECUTED',
                                 'comparison': 'NOT_COMPARABLE', 'reason': case['reason'], 'rows': []})
            continue
        filename = ensembles[case['label']]
        data = _sample(ctx, case, filename)
        per = stats.per_w(data)
        import uncertainty
        bootstrap_cfg = (jload(ctx.spec('thresholds.json'), {}).get('statistics') or {
            'schema': 1, 'method': 'iid_percentile_bootstrap', 'resamples': 1000,
            'seed': 8142026, 'confidence': .95})
        intervals = uncertainty.summarize(data, bootstrap_cfg, data['w'])['rows']
        ref = references[case['case_id']]
        rows = []
        for point, observed, interval in zip(ref['points'], per, intervals):
            for metric, field, scale_field in (('mean_G', 'mean', 'amplitude_scale'),
                                               ('delta_G', 'delta', 'amplitude_scale'),
                                               ('variance_G', 'var', 'variance_scale')):
                if metric not in ref['metrics']:
                    continue
                if point.get(metric) is None:
                    rows.append({'W': point['x'], 'metric': metric, 'status': 'NOT_COMPARABLE',
                                 'reason': 'declared reference metric is missing or nonfinite'})
                    continue
                factor = point.get(scale_field)
                if factor is None:
                    rows.append({'W': point['x'], 'metric': metric, 'status': 'NOT_COMPARABLE',
                                 'reason': 'explicit reference unit missing or unsupported'})
                    continue
                expected, actual = point[metric]*factor, observed[field]
                if metric in ('delta_G', 'variance_G') and expected < 0:
                    rows.append({'W': point['x'], 'metric': metric, 'status': 'NOT_COMPARABLE',
                                 'reason': 'reference fluctuation/variance is negative'})
                    continue
                residual = actual-expected
                margin = cfg.get('tolerance_abs', .01)+cfg.get('tolerance_rel', .3)*abs(expected)
                status = PASS if abs(residual) <= margin else FAIL
                rows.append({'W': point['x'], 'W_local': observed['W'], 'metric': metric,
                             'units': '(e²/h)²' if metric == 'variance_G' else 'e²/h',
                             'reference': expected, 'local': actual, 'residual': residual,
                             'local_interval': interval[{'mean': 'mean_interval', 'delta': 'delta_interval', 'var': 'variance_interval'}[field]],
                             'confidence': bootstrap_cfg['confidence'], 'nconf': case['nconf'],
                             'relative_residual': abs(residual/expected) if expected else None,
                             'margin': margin, 'within_tolerance': status,
                             'status': status if case['comparable'] and not ref['issues'] else 'NOT_COMPARABLE',
                             'reason': None if case['comparable'] else case['reason']})
        eligible = [r for r in rows if r['status'] in (PASS, FAIL)]
        complete = bool(rows) and all(r['status'] in (PASS, FAIL) for r in rows)
        comparison = ('DISAGREE' if any(r['status'] == FAIL for r in eligible) else
                      'AGREE' if complete and eligible else 'NOT_COMPARABLE')
        result_cases.append({'case_id': case['case_id'], 'execution': 'EXECUTED',
                             'ensemble_file': filename, 'ensemble_sha256': sha_file(ctx.root/filename),
                             'comparison': comparison, 'reason': case['reason'], 'rows': rows,
                             'issues': ref['issues'], 'precision_note': 'sample variance; reference digitization and sampling errors may be unreported'})
    all_agree = bool(result_cases) and all(c['comparison'] == 'AGREE' for c in result_cases)
    agreement = 'AGREE' if all_agree else ('DISAGREE' if any(c['comparison'] == 'DISAGREE' for c in result_cases) else 'NOT_COMPARABLE')
    return {'agreement': agreement, 'cases': result_cases, 'coverage': {
        'listed': plan['case_count'], 'executed': sum(c['execution'] == 'EXECUTED' for c in result_cases),
        'comparable': sum(c['comparison'] in ('AGREE', 'DISAGREE') for c in result_cases),
        'agreed': sum(c['comparison'] == 'AGREE' for c in result_cases)},
        'tolerances': {'rel': cfg.get('tolerance_rel', .3), 'abs': cfg.get('tolerance_abs', .01)},
        'limits': ['Agreement means registered point-estimate tolerance, not a statistical equivalence test.',
                   'Unreported reference sampling/digitization error is not quantified.',
                   'Unknown physical branch/contact equivalence is diagnostic only.',
                   'Changing the model or fitting to these held-out curves requires a new study.']}


def _publish(ctx, plan, execution, evaluation, local, reason=None, timing=None):
    result = {'schema': 1, 'stage': 'web_validate', 'entry_id': plan['entry_id'],
              'dataset_version': plan['dataset_version'], 'base': plan['base'],
              'plan_sha256': sha_file(ctx.root/PLAN), 'page_sha256': plan['page_sha256'],
              'execution': execution, 'reason': reason, 'evaluation': evaluation,
              'ensembles': {k: {'file': v, 'sha256': sha_file(ctx.root/v)} for k, v in local.items()},
              'semantics': 'trusted local validation replay, not an official remote execution receipt'}
    jdump(ctx.root/RESULT, result)
    overhead = max(0., time.monotonic()-timing[0]-(ledger.ensemble_wall_s(ctx, weighted=False)-timing[1])) if timing else 0.
    ledger.append(ctx, 'web_validation', {'file': RESULT, 'execution': execution, 'run_overhead_s': overhead,
                  'agreement': (evaluation or {}).get('agreement'), 'plan_sha256': result['plan_sha256']})
    return result


def run(ctx):
    _, active = policy(ctx)
    if not active:
        return {'execution': 'NOT_REQUESTED', 'reason': 'no webpage reference group provided or web validation disabled'}
    timing = (time.monotonic(), ledger.ensemble_wall_s(ctx, weighted=False))
    plan = prepare_plan(ctx)
    if _base(ctx) != plan['base']:
        raise ValueError('validation plan is stale')
    if not plan['cases']:
        return _publish(ctx, plan, 'SKIPPED_NO_WEB_CASES',
                        {'agreement': 'NOT_APPLICABLE', 'cases': [],
                         'coverage': {'listed': 0, 'executed': 0, 'comparable': 0, 'agreed': 0},
                         'tolerances': {}, 'limits': ['No webpage validation reference cases provided; module skipped.']},
                        {}, 'no webpage validation reference cases provided', timing)
    if _estimate(ctx, plan['cases'])['status'] != PASS:
        return _publish(ctx, plan, 'BUDGET_EXHAUSTED', None, {}, 'registered remaining budget insufficient', timing)
    local = {}
    for c in plan['cases']:
        if c['status'] == 'PLANNED':
            local[c['label']] = _replay(ctx, c)
    evaluation = _comparison(ctx, plan, local)
    return _publish(ctx, plan, 'COMPLETED', evaluation, local, timing=timing)


def verify_result(ctx):
    cfg, active = policy(ctx)
    if not active:
        return NA, 'web validation skipped (disabled or no webpage reference group provided)', {}
    path = ctx.root/RESULT
    if not path.is_file():
        return INCOMPLETE, 'web_validate not yet executed', {}
    result = jload(path)
    try:
        _seal(ctx, RESULT, 'web_validation')
        if not (ctx.root/PLAN).is_file():
            raise ValueError('sealed validation plan missing; offline audit cannot regenerate it')
        plan = prepare_plan(ctx)  # The existing sealed plan path performs no I/O to the network.
        if (result.get('schema') != 1 or result.get('base') != _base(ctx)
                or result.get('plan_sha256') != sha_file(ctx.root/PLAN)
                or sha_file(ctx.root/PAGE) != plan['page_sha256']
                or sha_file(ctx.root/API) != plan['protocol_sha256']):
            raise ValueError('validation evidence hashes/base identity differ')
        if result.get('execution') == 'SKIPPED_NO_WEB_CASES' and plan['case_count'] == 0:
            return NA, 'no webpage validation reference cases provided; skipped', result
        if result.get('execution') != 'COMPLETED':
            return INCOMPLETE, 'validation replay stopped: ' + str(result.get('reason')), result
        local = {}
        for k, item in result['ensembles'].items():
            if sha_file(ctx.root/item['file']) != item['sha256']:
                raise ValueError('validation ensemble changed')
            local[k] = item['file']
        expected = {c['label'] for c in plan['cases'] if c['status'] == 'PLANNED'}
        if set(local) != expected:
            raise ValueError('validation replay coverage incomplete')
        evaluation = _comparison(ctx, plan, local)
        if evaluation != result['evaluation']:
            raise ValueError('validation residual/coverage summary differs from raw samples')
        if evaluation['coverage']['executed'] == 0:
            return INCOMPLETE, 'no executable webpage case; missing protocols are listed explicitly', result
        if cfg.get('agreement_required', False) and evaluation['agreement'] != 'AGREE':
            return FAIL, 'held-out validation agreement required; ' + evaluation['agreement'], result
        if evaluation['agreement'] == 'DISAGREE' and unresolved(ctx, sha_file(path)):
            return INCOMPLETE, 'validation mismatch awaits bounded diagnosis and an explicit stop reason', result
        return PASS, 'validation execution/check completed; numerical agreement=' + evaluation['agreement'], result
    except (ValueError, TypeError, KeyError, OSError) as exc:
        return FAIL, str(exc), {}


def unresolved(ctx, digest):
    entries = ledger.entries(ctx)
    starts = [e for e in entries if e['kind'] == 'iteration_start' and e.get('web_validation_sha256') == digest]
    links = [e for e in entries if e['kind'] == 'iteration_validation_link' and e.get('web_validation_sha256') == digest]
    for association in starts + links:
        session_n = association.get('session_n', association['n'])
        boundary = association['n']
        next_start = min([e['n'] for e in entries if e['kind']=='iteration_start' and e['n']>session_n] or [len(entries)])
        ends = [e for e in entries if e['kind']=='iteration_end' and e.get('begin_n',-1)>boundary and e['n']<next_start]
        stops = [e for e in entries if e['kind']=='iteration_stop' and boundary<e['n']<next_start]
        if stops and (any(e['n']<stops[-1]['n'] for e in ends) or stops[-1].get('reason')=='budget_exhausted'):
            __import__('iterate').verify(ctx)
            return False
    return True


def iteration_evidence(ctx):
    """An explicit mismatch trigger even when agreement is optional, without fitting data."""
    path = ctx.root/RESULT
    if not path.is_file():
        return None
    result = jload(path)
    if (result.get('evaluation') or {}).get('agreement') != 'DISAGREE' or not unresolved(ctx, sha_file(path)):
        return None
    status, _, verified = verify_result(ctx)
    if not verified:
        return None
    return {'affected_gate': 'W2', 'result_sha256': sha_file(path),
            'problem': 'Held-out validation mismatch; preserve physical inputs and thresholds.',
            'scope': 'Test parser, units, estimator and solver consistency independently before any correction.',
            'prohibited': 'No parameter fitting, new window, relaxed threshold or repeated seed selection.'}


def main(argv=None):
    import pipeline
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', default=None)
    args = ap.parse_args(argv)
    ctx = Ctx(args.root).require_spec()
    pipeline.guard(ctx, 'web_validate')
    result = run(ctx)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get('execution') in ('COMPLETED', 'NOT_REQUESTED', 'SKIPPED_NO_WEB_CASES') else 1


if __name__ == '__main__':
    raise SystemExit(main())
