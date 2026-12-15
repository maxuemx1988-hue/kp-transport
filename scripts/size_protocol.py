"""Pre-registered fixed-aspect internal size convergence and optional paper comparison.

Internal finite-size convergence is generated from the active model/device, not
inferred from a paper. Paper dimensions and numerical curves are separate
optional evidence and can never substitute for the internal convergence study.
"""
from __future__ import annotations

import argparse
import math
import re
from pathlib import Path

import numpy as np

from common import Ctx, PASS, FAIL, INCOMPLETE, NA, jload, jdump, sha_file
import spec as S
from consistency import dimensions

DEFINITION = 'delta_G.disorder_ensemble_fixed_EF'
INTERNAL_SCHEMA = 3
DEFAULT_FACTORS = (1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0)
DEFAULT_BOOTSTRAP = 2000


def block_period(ctx):
    cert = jload(ctx.results_dir / 'principal_layer.json', {}) or {}
    if cert.get('block_period_cells'):
        return int(cert['block_period_cells'])
    model = jload(ctx.build_dir / 'model.json', {}) or {}
    crystal = model.get('crystal_geometry') or {}
    p = int(crystal.get('principal_period_cells', 1))
    for hop in model.get('hoppings') or []:
        R = hop.get('R') or []
        if R:
            p = max(p, abs(int(R[0])))
    axes = model.get('axes') or ['x']
    transport_index = 0  # compiled monomial exponents are stored in device-axis order
    for term in model.get('monomials') or []:
        powers = term.get('e') or []
        if len(powers) > transport_index:
            order = int(powers[transport_index])
            if order:
                p = max(p, order if order % 2 else order // 2)
    if model:
        return max(1,p)
    # Generation is required before registration/build, so derive the period from
    # the declared model rather than assuming one cell. Explicit hoppings are in
    # canonical x/y/z coordinates; polynomial sine-cosine maps have range ceil(n/2).
    import yaml
    raw=yaml.safe_load(ctx.spec('model.yaml').read_text()) or {}
    crystal_spec=((raw.get('lattice') or {}).get('crystal') or {})
    p=max(p,int(crystal_spec.get('principal_period_cells',1)))
    axes=[raw.get('targets',{}).get('transport_axis','x')]+raw.get('targets',{}).get('transverse_axes',[])
    tx=axes[0] if axes else 'x'; axis_i={'x':0,'y':1,'z':2}.get(tx,0)
    for hop in (raw.get('hamiltonian') or {}).get('hoppings') or []:
        R=hop.get('R') or []
        if axis_i<len(R):p=max(p,abs(int(R[axis_i])))
    powers=((raw.get('lattice') or {}).get('mapping') or {}).get('declared_powers') or {}
    if isinstance(powers,dict):
        p=max([p]+[(int(v) if int(v)%2 else int(v)//2)
                   for k,v in powers.items() if k in (tx,'x'+tx) and int(v)>0])
    return max(1,p)


def make_internal_rungs(spec, factors=DEFAULT_FACTORS, period=1,
                        aspect_tolerance_rel=0.02):
    """Uniformly scale every device axis; record integerization/aspect errors."""
    base = dimensions(spec['targets']['geometry'])
    if not base:
        raise ValueError('active targets.geometry must provide integer L/W')
    L0, W0 = base
    factors = [float(x) for x in factors]
    if (len(factors) < 4 or factors[0] != 1.0
            or any(not math.isfinite(x) or x <= 0 for x in factors)
            or any(b <= a for a, b in zip(factors, factors[1:]))):
        raise ValueError('scale_factors must be strictly increasing, start at 1.0, and contain at least four values')
    if not (0 <= aspect_tolerance_rel <= 0.05):
        raise ValueError('aspect_tolerance_rel must be between 0 and 0.05')
    p = max(1, int(period))
    ratios = [L0 / w for w in W0]
    rungs = []
    for index, factor in enumerate(factors):
        if index == 0:
            L, widths = L0, list(W0)
        else:
            widths = [max(1, int(math.floor(w * factor + 0.5))) for w in W0]
            raw_L = L0 * factor
            q0 = int(math.floor(raw_L / p))
            candidates = {max(p, (q0 + q) * p) for q in range(-3, 5)}
            L = min(candidates, key=lambda q: (
                max(abs(q / w - ratio) / ratio for w, ratio in zip(widths, ratios)),
                abs(q - raw_L)))
        errors = [abs(L / w - ratio) / ratio for w, ratio in zip(widths, ratios)]
        worst = max(errors, default=0.0)
        if worst > aspect_tolerance_rel:
            raise ValueError(f'factor {factor:g} cannot preserve aspect within {aspect_tolerance_rel:g}; relative errors={errors}')
        label = f'L{L}W' + 'x'.join(map(str, widths))
        if rungs:
            prev=dimensions(rungs[-1])
            if L<=prev[0] or any(w<=pw for w,pw in zip(widths,prev[1])):
                raise ValueError('scale factors must increase every integerized geometry dimension')
        if any(r['label'] == label for r in rungs):
            raise ValueError('scale factors collapse to duplicate integer geometries')
        rungs.append({'label': label, 'L': L,
                      'W': widths[0] if len(widths) == 1 else widths,
                      'scale_factor': factor, 'aspect_rel_error': worst,
                      'role': 'internal'})
    return rungs


def validate_internal(spec, sizes, actual_period=None):
    errors = []
    rungs = sizes.get('rungs') or []
    if sizes.get('schema') != INTERNAL_SCHEMA or sizes.get('protocol') != 'internal_fixed_aspect':
        errors.append(f'sizes must use schema={INTERNAL_SCHEMA}, protocol=internal_fixed_aspect')
    initial_count = int(sizes.get('initial_rungs', 4))
    if initial_count < 4 or initial_count > len(rungs):
        errors.append('initial_rungs must be 4 through the complete preregistered size schedule')
    max_factor = float(sizes.get('max_scale_factor', rungs[-1].get('scale_factor', 0) if rungs else 0))
    if rungs and float(rungs[-1].get('scale_factor', 0)) != max_factor:
        errors.append('size schedule does not reach the preregistered max_scale_factor')
    try:
        base = dimensions(spec['targets']['geometry'])
        ratios = [base[0] / w for w in base[1]]
        period = int(sizes.get('block_period_cells', 1))
        if actual_period is not None and period != int(actual_period):
            errors.append(f'registered block period {period} differs from model period {actual_period}')
        tol = float(sizes.get('aspect_tolerance_rel', 0.02))
        factors, seen, previous = [], set(), None
        for rung in rungs:
            d = dimensions(rung)
            if not d:
                errors.append('each internal rung needs explicit integer L and W')
                continue
            L, widths = d
            expected_label = f'L{L}W' + 'x'.join(map(str, widths))
            if rung.get('role') != 'internal':
                errors.append(f'{expected_label}: rung role must be internal')
            if rung.get('label') != expected_label:
                errors.append(f'{expected_label}: label must encode exact geometry')
            if L % period:
                errors.append(f'{expected_label}: L must be a multiple of block period {period}')
            if len(widths) != len(ratios) or any(
                    not math.isclose(L / w, ratio, rel_tol=tol, abs_tol=1e-12)
                    for w, ratio in zip(widths, ratios)):
                errors.append(f'{expected_label}: geometry violates fixed aspect tolerance {tol:g}')
            if d in seen:
                errors.append('duplicate internal geometry rung')
            if previous and (L <= previous[0] or any(w <= p0 for w, p0 in zip(widths, previous[1]))):
                errors.append('every rung must increase length and every transverse width')
            seen.add(d)
            previous = d
            try:
                factors.append(float(rung['scale_factor']))
            except (KeyError, TypeError, ValueError):
                errors.append(f'{expected_label}: missing numeric scale_factor')
        if factors and (any(x <= 0 for x in factors) or any(b <= a for a, b in zip(factors, factors[1:]))):
            errors.append('scale_factors must be positive and strictly increasing')
        if rungs and dimensions(rungs[0]) != base:
            errors.append('first internal rung must equal the active registered geometry')
        if factors and factors[0] != 1.0:
            errors.append('first scale_factor must be exactly 1.0')
        policy = sizes.get('extension_policy', {'kind':'predeclared_geometric'})
        if policy.get('kind') != 'predeclared_geometric':
            errors.append('extension_policy must be predeclared_geometric')
        if 'extension_policy' in sizes and policy.get('factors') != factors[initial_count:]:
            errors.append('registered extension factors must match the remaining rung schedule')
        if 'max_rungs' in sizes and sizes['max_rungs'] != len(rungs):
            errors.append('max_rungs must equal the preregistered schedule length')
        expected = make_internal_rungs(spec, sizes.get('scale_factors', []), period, tol)
        if [(r['L'], dimensions(r)[1], r['scale_factor']) for r in rungs] != [
                (r['L'], dimensions(r)[1], r['scale_factor']) for r in expected]:
            errors.append('registered rung dimensions do not match the declared scale factors')
    except (TypeError, ValueError, KeyError, ZeroDivisionError) as exc:
        errors.append(f'invalid internal size protocol: {exc}')
    w = sizes.get('w') or []
    grid = (spec.get('targets') or {}).get('w_grid') or []
    if len(set(map(float, w))) != len(w):
        errors.append('sizes.w contains duplicate disorder strengths')
    if set(map(float, w)) != set(map(float, grid)):
        errors.append('sizes.w must cover exactly the frozen targets.w_grid at every rung')
    window = sizes.get('window') or []
    if not window or len(set(map(float, window))) != len(window) or not set(map(float, window)) <= set(map(float, w)):
        errors.append('sizes.window must be nonempty, unique, and contained in sizes.w')
    if not (0 <= float(sizes.get('aspect_tolerance_rel', .02)) <= .05):
        errors.append('aspect tolerance must be in [0, 0.05]')
    if int(sizes.get('bootstrap', 0)) < 1000:
        errors.append('bootstrap must register at least 1000 resamples')
    if not isinstance(sizes.get('bootstrap_seed'), int):
        errors.append('bootstrap_seed must be a preregistered integer')
    return errors


def extract_equal_axis_series(text, page, claim_id):
    """Conservatively extract only explicit equal-axis numeric series from text."""
    compact = re.sub(r'\s+', ' ', text)
    pattern = (r'(?P<axes>L[xyz](?:\s*=\s*L[xyz])+)'
               r'\s*=\s*(?P<nums>\d+(?:\s*,\s*\d+){2,}(?:\s*,?\s*and\s*\d+)?)')
    records = []
    for match in re.finditer(pattern, compact):
        axes = re.findall(r'L([xyz])', match['axes'])
        nums = list(map(int, re.findall(r'\d+', match['nums'])))
        records.append({'claim': claim_id + '-' + str(len(records)), 'kind': 'transport',
                        'locator': f'PDF page {page}', 'quote': match[0], 'size_unit': 'cells',
                        'size_series': [dict.fromkeys(axes, n) for n in nums]})
    return records


def paper_rungs(spec, extracted, source_claim):
    matches = [c for c in extracted.get('items', []) if c.get('claim') == source_claim]
    if len(matches) != 1:
        raise ValueError('paper_source_claim must identify one extracted paper size series')
    claim = matches[0]
    if not claim.get('quote') or not claim.get('locator') or not claim.get('size_series'):
        raise ValueError('paper size series needs quote, locator and size_series')
    if '...' in claim['quote'] or '…' in claim['quote']:
        raise ValueError('paper size quote must be complete and verbatim')
    if claim.get('size_unit') != 'cells':
        raise ValueError('paper size series must use documented cell units')
    axes = [spec['targets']['transport_axis']] + spec['targets']['transverse_axes']
    out = []
    for row in claim['size_series']:
        if not isinstance(row, dict) or any(type(row.get(a)) is not int or row[a] <= 0 for a in axes):
            raise ValueError('paper sizes must give positive integer cells for every device axis')
        L, widths = row[axes[0]], [row[a] for a in axes[1:]]
        out.append({'label': f'L{L}W' + 'x'.join(map(str, widths)), 'L': L,
                    'W': widths[0] if len(widths) == 1 else widths,
                    'role': 'paper', 'paper_dimensions': row})
    return sorted(out, key=lambda x: x['L'])


def paper_problems(ctx, sizes):
    claim = sizes.get('paper_source_claim') or sizes.get('source_claim')
    curves = sizes.get('paper_curves') or []
    if not claim and not curves:
        return []
    errors = []
    labels = set()
    if claim:
        try:
            rungs = paper_rungs(S.load(ctx.root), jload(ctx.spec('extracted.json'), {}) or {}, claim)
            labels = {r['label'] for r in rungs}
            if len(rungs) < 3:
                errors.append('paper size series has fewer than three geometries')
        except (ValueError, KeyError, TypeError) as exc:
            errors.append(str(exc))
    if curves and not claim:
        errors.append('paper curves require paper_source_claim and extracted geometry evidence')
    if not curves:
        # Geometry-only source evidence is useful context, but does not invalidate
        # the independent internal ladder; only a requested curve comparison is incomplete.
        return errors
    seen = set()
    for curve in curves:
        label = curve.get('label')
        if label not in labels:
            errors.append('paper curve label must match an extracted paper geometry')
        if label in seen:
            errors.append('duplicate paper curve label')
        seen.add(label)
        source = curve.get('source') or {}
        if source.get('kind') not in ('paper_digitization', 'paper_numerical_data'):
            errors.append('paper curve must be numerical data/digitization, not an analytic line or theory')
        if not source.get('locator') or not source.get('artifacts'):
            errors.append('paper curve needs locator and source artifacts')
        for artifact in source.get('artifacts') or []:
            path = (ctx.root / artifact.get('path', '')).resolve()
            if ctx.root not in path.parents or not path.is_file() or sha_file(path) != artifact.get('sha256'):
                errors.append('paper curve artifact missing/outside CASE/hash mismatch')
        if curve.get('definition') != DEFINITION or curve.get('unit') != 'e2/h':
            errors.append('paper comparison operation/unit mismatch')
        tolerance = curve.get('tolerance') or {}
        if not tolerance.get('basis') or not any(float(tolerance.get(k, 0)) > 0 for k in ('abs', 'rel')):
            errors.append('paper comparison tolerance needs a source-based rationale')
        points = curve.get('points') or []
        if len(points) < 3 or len({p.get('W') for p in points}) != len(points):
            errors.append('paper curve requires at least three unique numerical points')
        for point in points:
            try:
                w, value = float(point['W']), float(point['delta_G'])
                if not any(math.isclose(w, float(x), rel_tol=0, abs_tol=1e-9) for x in (sizes.get('w') or [])):
                    errors.append('paper curve disorder point is absent from preregistered sizes.w')
                if not math.isfinite(w) or not math.isfinite(value) or value < 0:
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                errors.append('paper curve points must be finite W/delta_G values')
    if labels and seen != labels:
        errors.append('paper numerical curves must cover every extracted paper geometry')
    return errors


def problems(ctx, sizes=None):
    sizes = (jload(ctx.spec('sizes.json'), {}) or {}) if sizes is None else (sizes or {})
    errors = []
    if not sizes.get('rungs') and not sizes.get('protocol'):
        # Model-only tasks need no ensemble. Measuring task validation requires the ladder.
        return []
    if sizes.get('protocol') == 'internal_fixed_aspect':
        errors.extend(validate_internal(S.load(ctx.root), sizes, block_period(ctx)))
    elif sizes.get('rungs') and sizes.get('source_claim'):
        # Read-only compatibility for historical paper-backed CASEs. New measuring
        # task registration separately requires the schema-3 internal protocol.
        try:
            expected = paper_rungs(S.load(ctx.root), jload(ctx.spec('extracted.json'), {}) or {}, sizes['source_claim'])
            if len(expected) < 3:
                errors.append('paper size series has fewer than three geometries')
            if [dimensions(x) for x in sizes['rungs']] != [dimensions(x) for x in expected]:
                errors.append('registered rungs must equal the complete paper-extracted size series in increasing order')
            from consistency import dimensions as dims
            base=dims(S.load(ctx.root)['targets']['geometry'])
            ratios=[base[0]/w for w in base[1]]
            for rung in expected:
                L,Ws=dims(rung)
                if len(Ws)!=len(ratios) or any(not math.isclose(L/w,r,rel_tol=.02) for w,r in zip(Ws,ratios)):
                    errors.append('paper size series changes physical aspect ratio')
        except (ValueError,KeyError,TypeError) as exc:
            errors.append(str(exc))
    elif sizes.get('rungs') and sizes.get('source_claim'):
        # Legacy paper-rung consistency is audited independently; existing CASEs
        # are not silently migrated to the mandatory schema-3 internal protocol.
        try:
            expected = paper_rungs(S.load(ctx.root), jload(ctx.spec('extracted.json'), {}) or {}, sizes['source_claim'])
            if len(expected) < 3 or [dimensions(x) for x in sizes['rungs']] != [dimensions(x) for x in expected]:
                errors.append('legacy paper rungs do not match the complete paper size series')
            base = dimensions(S.load(ctx.root)['targets']['geometry'])
            ratios = [base[0]/w for w in base[1]]
            for rung in expected:
                L, widths = dimensions(rung)
                if len(widths) != len(ratios) or any(not math.isclose(L/w, q, rel_tol=.02) for w,q in zip(widths,ratios)):
                    errors.append('legacy paper size series changes physical aspect ratio')
        except (ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
            errors.append('legacy paper size series invalid: ' + str(exc))
    elif sizes.get('rungs'):
        errors.append('legacy size rungs need a validated paper size series or the preregistered internal_fixed_aspect protocol')
    else:
        errors.append('mandatory internal fixed-aspect size ladder is missing')
    errors.extend(paper_problems(ctx, sizes))
    return errors


def budget_preflight(ctx, sizes, remaining_only=False):
    """Conservatively project the unrun size ladder before any size production starts."""
    import ledger
    sp=S.load(ctx.root);budget=jload(ctx.spec('budget.json'),{}) or {}
    est=budget.get('estimate') or {};cap=float((budget.get('caps') or {}).get('factor') or 2.0)
    per=float(est.get('cpuh_per_config') or 0.0);total=float(est.get('total_cpuh') or 0.0)
    if per<=0 or total<=0:return {'status':FAIL,'reasons':['budget must register positive cpuh_per_config and total_cpuh']}
    base=dimensions(sp['targets']['geometry']);L0,W0=base
    nconf=int(sp['targets']['ensemble']['nconf']);nw=len(sizes['w'])
    if not sizes.get('rungs'):
        return {'status':FAIL,'reasons':['mandatory internal size ladder missing']}
    base_label=sizes['rungs'][0]['label']
    geometries={r['label']:r for r in sizes['rungs']}
    for r in sizes.get('paper_rungs') or []:geometries.setdefault(r['label'],r)
    import study
    if study.platform(ctx):
        for ref in ((study.policy(ctx) or {}).get('regime') or {}).get('ensembles') or []:
            if int(ref['L'])==L0 and ref['file']=='results/ensemble.json':continue
            r={'label':'regime_L'+str(ref['L']),'L':int(ref['L']),'W':list(W0)}
            geometries[r['label']]=r
    factors=[]
    for label,r in geometries.items():
        L,Ws=dimensions(r)
        cross_ratio=(math.prod(Ws)/math.prod(W0))**3
        cost_factor=(L/L0)*cross_ratio
        if remaining_only and label==base_label:
            continue
        filename='ensemble.json' if label==base_label else (f'ensemble_{label}.json' if not label.startswith('regime_') else
            next(ref['file'].split('/')[-1] for ref in ((study.policy(ctx) or {}).get('regime') or {}).get('ensembles') or [] if int(ref['L'])==L))
        data=jload(ctx.results_dir/filename,{}) or {}
        completed=0
        if data:
            for w in sizes['w']:
                vals=data.get('G',{}).get(f'{float(w):.6f}',[])
                completed += sum(v is not None for v in vals)
        remaining=max(0,nconf*nw-completed) if remaining_only else nconf*nw
        factors.append({'label':label,'cost_factor':cost_factor,
                        'completed_configurations':completed,
                        'remaining_configurations':remaining,
                        'projected_hours':per*remaining*cost_factor})
    # Held-out protocols are opened only after measurement. Their replay must
    # fit the same remaining CASE budget (web_validation._estimate), never add
    # an unregistered allowance or import page answers during registration.
    projected=sum(x['projected_hours'] for x in factors)
    spent=ledger.ensemble_wall_s(ctx)/3600.0
    reasons=[]
    committed=spent if remaining_only or ledger.first(ctx,'fullflow_origin') else 0.
    if committed+projected>total*cap:
        prefix=f'spent {committed:.4g} h plus remaining size-ladder projection' if committed else 'full registered size-ladder projection'
        reasons.append(f"{prefix} {projected:.4g} h exceeds registered {total:.4g} x {cap:g}")
    return {'status':FAIL if reasons else PASS,'registered_cpuh_per_config':per,
            'total_cpuh':total,'cap_factor':cap,'spent_hours':spent,
            'projected_remaining_size_hours':projected,'geometry_cost_factors':factors,
            'nconf':nconf,'n_w':nw,'reasons':reasons,
            'basis':'conservative RGF estimate proportional to L * (transverse cross-section)^3; includes the base ensemble and all required/optional registered sizes before registration; pilot measurements may increase projection'}


def compare_paper(sizes, rows):
    curves = sizes.get('paper_curves') or []
    if not curves:
        status = INCOMPLETE if sizes.get('paper_source_claim') else NA
        return {'status': status, 'curves': [], 'reason': 'no source-backed paper numerical curves registered'}
    comparisons = []
    for curve in curves:
        row = next((r for r in rows if r.get('label') == curve['label']), None)
        got = {round(float(p['W']), 9): p for p in (row or {}).get('per_w', [])}
        points, missing = [], []
        tolerance = curve['tolerance']
        for point in curve.get('points', []):
            measured = got.get(round(float(point['W']), 9))
            if measured is None or measured.get('delta') is None:
                missing.append(point['W'])
                continue
            expected, actual = float(point['delta_G']), float(measured['delta'])
            limit = float(tolerance.get('abs', 0)) + float(tolerance.get('rel', 0)) * abs(expected)
            points.append({'W': point['W'], 'paper_delta_G': expected,
                           'computed_delta_G': actual, 'residual': actual - expected,
                           'tolerance_abs': limit, 'within_tolerance': abs(actual - expected) <= limit})
        status = INCOMPLETE if missing else PASS if points and all(p['within_tolerance'] for p in points) else FAIL
        comparisons.append({'label': curve['label'], 'status': status, 'points': points,
                            'missing_W': missing, 'source': curve['source'], 'tolerance': tolerance})
    overall = INCOMPLETE if any(c['status'] == INCOMPLETE for c in comparisons) else FAIL if any(c['status'] == FAIL for c in comparisons) else PASS
    return {'status': overall, 'curves': comparisons,
            'reason': 'same-geometry, same-disorder-coordinate paper comparison'}

# Backwards-compatible name for existing paper-protocol tests and archived scripts.
compare = compare_paper


def _delta(rows, window):
    lookup = {round(float(x['W']), 9): x for x in rows}
    values = [lookup.get(round(float(w), 9), {}).get('delta') for w in window]
    if not values or any(v is None for v in values):
        return None
    return float(np.mean(values))


def convergence(datasets, sizes, size_rel, n_boot=None, size_abs=0.01, metric='delta_G'):
    """Independent-bootstrap equivalence for adjacent size pairs and each W."""
    if metric not in ('delta_G','variance_G'):
        raise ValueError('size convergence metric must be delta_G or variance_G')
    reducer=np.std if metric=='delta_G' else np.var
    measure=lambda x: float(reducer(x,ddof=1))
    n_boot = int(n_boot or sizes.get('bootstrap', DEFAULT_BOOTSTRAP))
    schedule = sizes['rungs']
    rungs = schedule[:len(datasets)]
    grid = [float(w) for w in sizes['w']]
    window = [float(w) for w in (sizes.get('window') or [])]
    if not window:
        raise ValueError('registered sizes.window must be nonempty')
    if len(datasets) < 4 or len(datasets) > len(schedule):
        raise ValueError('internal convergence needs at least four and at most the registered rung count')
    if len(datasets) < len(schedule):
        # An adaptive run is valid: the caller stopped after convergence or budget.
        schedule = schedule[:len(datasets)]
    rungs = schedule[:len(datasets)]
    per_rung = []
    for rung, data in zip(rungs, datasets):
        if data.get('nconf', 0) < 2:
            raise ValueError(f'{rung["label"]}: at least two configurations are required')
        if [round(float(x), 9) for x in data.get('w', [])] != [round(x, 9) for x in grid]:
            raise ValueError(f'{rung["label"]}: disorder grid differs from frozen sizes.w')
        per_rung.append({round(float(w), 9): np.asarray(data['G'][f'{w:.6f}'], dtype=float) for w in grid})
    n = min(len(next(iter(x.values()))) for x in per_rung)
    if any(any(len(arr) != n or not np.isfinite(arr).all() for arr in rung.values()) for rung in per_rung):
        raise ValueError('incomplete or non-finite ensemble samples in size ladder')
    seeds = [d.get('seeds', {}) for d in datasets]
    for w in grid:
        key = f'{w:.6f}'
        expected_seeds = datasets[0].get('seeds', {}).get(key, [])
        if len(expected_seeds) != n or len(set(expected_seeds)) != n:
            raise ValueError(f'{key}: seed list is missing, duplicated, or not aligned to configurations')
        if any(d.get('seeds', {}).get(key) != expected_seeds for d in datasets[1:]):
            raise ValueError('size rung seed lists differ; matched-seed resampling is invalid')
    wkeys = [round(w, 9) for w in window]
    if any(k not in per_rung[0] for k in wkeys):
        raise ValueError('convergence window is not contained in sizes.w')
    pairs = []
    observed_failures = []
    # Compare both largest adjacent pairs, not just the last pair; this reduces
    # false convergence caused by one accidental crossing of noisy estimates.
    pair_indices = list(range(max(0, len(rungs) - 3), len(rungs) - 1))
    seed = int(sizes.get('bootstrap_seed', 8142026))
    for pair_no, i in enumerate(pair_indices):
        left, right = per_rung[i], per_rung[i+1]
        point_rows = []
        point_flags = []
        for wi, wk in enumerate(wkeys):
            a, b = left[wk], right[wk]
            observed_a, observed_b = measure(a),measure(b)
            rel = abs(observed_a-observed_b)/max(observed_a, observed_b, 1e-12)
            # Reuse deterministic seeds across geometries for reproducibility, but
            # do not presume disorder samples are physically paired after changing
            # the device size. Bootstrap the two geometry ensembles independently.
            rng_a = np.random.default_rng(seed + pair_no*100003 + wi)
            rng_b = np.random.default_rng(seed + pair_no*100003 + wi + 50001)
            idx_a = rng_a.integers(0, n, size=(n_boot, n))
            idx_b = rng_b.integers(0, n, size=(n_boot, n))
            boot_a = reducer(a[idx_a],axis=1,ddof=1)
            boot_b = reducer(b[idx_b],axis=1,ddof=1)
            diffs = boot_b - boot_a
            ci = [float(x) for x in np.quantile(diffs, [0.025, 0.975])]
            scale = max(observed_a, observed_b, 1e-12)
            ci_rel = max(abs(ci[0]), abs(ci[1])) / scale
            margin = float(size_abs) + size_rel * max(observed_a, observed_b)
            observed_ok = abs(observed_a - observed_b) <= margin
            ok = observed_ok and max(abs(ci[0]), abs(ci[1])) <= margin
            observed_failures.append(not observed_ok)
            point_flags.append(ok)
            point_rows.append({'W': float(window[wi]), 'delta_left': observed_a,
                               'delta_right': observed_b, 'relative_difference': rel,
                               'paired_bootstrap_difference_95': ci,
                               'ci_max_relative_difference': ci_rel,
                               'equivalence_margin_abs': margin,
                               'observed_within_margin': bool(observed_ok),
                               'converged': bool(ok)})
        # For the window mean, resample configuration indices jointly across W
        # to preserve the registered cross-W covariance within each geometry.
        boot_left = np.zeros(n_boot); boot_right = np.zeros(n_boot)
        obs_left=[];obs_right=[]
        rng_a=np.random.default_rng(seed+pair_no*100003+50000)
        rng_b=np.random.default_rng(seed+pair_no*100003+100001)
        idx_a=rng_a.integers(0,n,size=(n_boot,n))
        idx_b=rng_b.integers(0,n,size=(n_boot,n))
        for wi,wk in enumerate(wkeys):
            a,b=left[wk],right[wk]
            obs_left.append(measure(a));obs_right.append(measure(b))
            boot_left += reducer(a[idx_a],axis=1,ddof=1)/len(wkeys)
            boot_right += reducer(b[idx_b],axis=1,ddof=1)/len(wkeys)
        ma,mb=float(np.mean(obs_left)),float(np.mean(obs_right))
        mean_rel=abs(ma-mb)/max(ma,mb,1e-12)
        diff_ci=[float(x) for x in np.quantile(boot_right-boot_left,[.025,.975])]
        ci_rel=max(abs(diff_ci[0]),abs(diff_ci[1]))/max(ma,mb,1e-12)
        margin=float(size_abs)+size_rel*max(ma,mb)
        observed_ok=abs(ma-mb)<=margin
        mean_ok=observed_ok and max(abs(diff_ci[0]),abs(diff_ci[1]))<=margin
        observed_failures.append(not observed_ok)
        pairs.append({'left':rungs[i]['label'],'right':rungs[i+1]['label'],
                      'window_delta_left':ma,'window_delta_right':mb,
                      'window_relative_difference':mean_rel,
                      'window_bootstrap_difference_95':diff_ci,
                      'window_ci_max_relative_difference':ci_rel,
                      'window_equivalence_margin_abs':margin,
                      'window_observed_within_margin':bool(observed_ok),
                      'window_converged':bool(mean_ok),'per_w':point_rows,
                      'per_w_converged':bool(all(point_flags)),
                      'converged':bool(mean_ok and all(point_flags))})
    if metric=='variance_G':
        for pair in pairs:
            pair['window_variance_left']=pair.pop('window_delta_left')
            pair['window_variance_right']=pair.pop('window_delta_right')
            for row in pair['per_w']:
                row['variance_left']=row.pop('delta_left');row['variance_right']=row.pop('delta_right')
    converged = len(pairs) == 2 and all(p['converged'] for p in pairs)
    status = PASS if converged else FAIL if any(observed_failures) else INCOMPLETE
    return {'status':status,'metric':metric,
            'criterion_rel':float(size_rel),'criterion_abs':float(size_abs),'confidence_level':.95,
            'bootstrap_method':'independent_geometry_resampling',
            'bootstrap_resamples':n_boot,'bootstrap_seed':seed,
            'pairs_required':2,'pairs':pairs,
            'converged':bool(converged),
            'window':window,'w':grid}


def ensure_internal_ladder(ctx, factors=DEFAULT_FACTORS, aspect_tolerance_rel=.02):
    """Deterministically generate the required ladder before registration.

    Returns a concise receipt. Existing explicit schema-3 inputs are validated,
    never overwritten; model-only tasks do not request or receive a ladder.
    """
    import task_contract
    task=task_contract.load(ctx) or {}
    if task.get('mode') not in task_contract.MEASURING_MODES:
        return None
    sizes=jload(ctx.spec('sizes.json'),{}) or {}
    if sizes.get('protocol')=='internal_fixed_aspect' and sizes.get('rungs'):
        errors=validate_internal(S.load(ctx.root),sizes,block_period(ctx))
        if errors:raise ValueError('invalid preregistered internal size ladder: '+'; '.join(errors))
        return {'generated':False,'protocol':'internal_fixed_aspect',
                'rungs':[r['label'] for r in sizes['rungs']],
                'sizes_sha256':sha_file(ctx.spec('sizes.json'))}
    if sizes.get('rungs') or sizes.get('paper_source_claim') or sizes.get('source_claim'):
        raise ValueError('measuring tasks need schema-3 internal size ladder; preserve paper evidence separately')
    import ledger
    if ledger.first(ctx, 'anchors'):
        raise ValueError('registered CASE is immutable; generate the adaptive ladder in a fresh CASE')
    spec=S.load(ctx.root)
    period=block_period(ctx)
    rungs=make_internal_rungs(spec,factors,period,aspect_tolerance_rel)
    plateau=jload(ctx.spec('plateau.json'),{}) or {}
    window=list(dict.fromkeys(float(w) for item in plateau.get('items',[]) for w in item.get('w',[])))
    if not window:
        raise ValueError('register plateau window before automatic size ladder generation')
    sizes.update({'schema':INTERNAL_SCHEMA,'protocol':'internal_fixed_aspect',
                  'rungs':rungs,'scale_factors':list(map(float,factors)),
                  'initial_rungs':min(4,len(rungs)),
                  'max_scale_factor':float(max(factors)),
                  'extension_policy':{'kind':'predeclared_geometric',
                                      'factors':[float(x) for x in factors[4:]],
                                      'continue_until':'two_largest_adjacent_pairs_pass_or_max_scale_or_budget'},
                  'max_rungs':len(rungs),
                  'aspect_tolerance_rel':float(aspect_tolerance_rel),
                  'block_period_cells':period,
                  'w':[float(w) for w in spec['targets'].get('w_grid',[])],
                  'window':window,'bootstrap':DEFAULT_BOOTSTRAP,
                  'bootstrap_seed':8142026,'paper_source_claim':None,
                  'paper_rungs':[],'paper_curves':[]})
    problems=validate_internal(spec,sizes,period)
    if problems:raise ValueError('auto-generated internal size ladder is invalid: '+'; '.join(problems))
    jdump(ctx.spec('sizes.json'),sizes)
    return {'generated':True,'protocol':'internal_fixed_aspect',
            'rungs':[r['label'] for r in rungs],
            'scale_factors':list(map(float,factors)),
            'sizes_sha256':sha_file(ctx.spec('sizes.json'))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', required=True)
    ap.add_argument('--generate-internal', action='store_true',
                    help='generate the mandatory model-based fixed-aspect ladder before registration')
    ap.add_argument('--factors', nargs='*', type=float, default=list(DEFAULT_FACTORS))
    ap.add_argument('--aspect-tolerance', type=float, default=.02)
    ap.add_argument('--claim', help='optional extracted paper size-series claim')
    ap.add_argument('--pdf', type=Path, help='extract literal size list from a PDF text layer')
    ap.add_argument('--page', type=int)
    args = ap.parse_args(argv)
    ctx = Ctx(args.root)
    import ledger
    if ledger.first(ctx, 'anchors'):
        ap.error('sizes are frozen after registration; use a fresh CASE')
    sizes = jload(ctx.spec('sizes.json'), {}) or {}
    if args.generate_internal:
        try:receipt=ensure_internal_ladder(ctx,args.factors,args.aspect_tolerance)
        except ValueError as exc:ap.error(str(exc))
        print('generated internal fixed-aspect ladder: '+', '.join(receipt['rungs']))
        return 0
    if args.pdf:
        if not args.page or args.page<1:ap.error('--pdf requires a positive --page')
        import pymupdf
        with pymupdf.open(args.pdf) as pdf:text=pdf[args.page-1].get_text()
        records=extract_equal_axis_series(text,args.page,args.claim or 'paper-size')
        if not records:ap.error('no literal equal-axis size list found; transcribe verified OCR instead')
        extracted=jload(ctx.spec('extracted.json'),{}) or {}
        ids={x.get('claim') for x in extracted.get('items',[])}
        if any(r['claim'] in ids for r in records):ap.error('claim id already exists; preserve source evidence')
        extracted.setdefault('items',[]).extend(records);jdump(ctx.spec('extracted.json'),extracted)
        print('extracted paper size claims: '+', '.join(r['claim'] for r in records))
        return 0
    if args.claim:
        try:paper=paper_rungs(S.load(ctx.root),jload(ctx.spec('extracted.json'),{}) or {},args.claim)
        except ValueError as exc:ap.error(str(exc))
        sizes['paper_source_claim']=args.claim;sizes['paper_rungs']=paper
        jdump(ctx.spec('sizes.json'),sizes)
        print('recorded optional paper size evidence separately from internal convergence')
        return 0
    ap.error('use --generate-internal for mandatory convergence, or --claim for optional paper geometry evidence')


if __name__ == '__main__':
    raise SystemExit(main())
