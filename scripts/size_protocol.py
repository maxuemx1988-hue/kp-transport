"""Paper-derived finite-size protocols and same-geometry numerical curve comparisons.

No guessed ladder or theoretical reference line may substitute for paper data.
Dimensions in extracted.json are unit-cell counts in named paper coordinates.
"""
from __future__ import annotations

import argparse
import math
import re
from pathlib import Path

from common import Ctx, PASS, FAIL, INCOMPLETE, jload, jdump, sha_file
import spec as S
from consistency import dimensions

DEFINITION = 'delta_G.disorder_ensemble_fixed_EF'


def extract_equal_axis_series(text, page, claim_id):
    """Recognize an explicit equal-axis numeric series in a PDF text layer.

    This extracts literal text only. Figure-only or differently written series
    need verified OCR/structured transcription; no inferred sizes are generated.
    """
    compact = re.sub(r'\s+', ' ', text)
    pattern = r'(?P<axes>L[xyz](?:\s*=\s*L[xyz])+)\s*=\s*(?P<nums>\d+(?:\s*,\s*\d+){2,}(?:\s*,?\s*and\s*\d+)?)'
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
        raise ValueError('sizes.source_claim must identify one extracted paper size series')
    claim = matches[0]
    if not claim.get('quote') or not claim.get('locator') or not claim.get('size_series'):
        raise ValueError('paper size series needs quote, locator and size_series')
    if '...' in claim['quote'] or '…' in claim['quote']:
        raise ValueError('paper size quote must be a complete verbatim passage, not a splice')
    if claim.get('size_unit') != 'cells':
        raise ValueError('size_unit must be cells; convert physical lengths with documented lattice constants first')
    axes = [spec['targets']['transport_axis']] + spec['targets']['transverse_axes']
    rungs = []
    for size in claim['size_series']:
        if not isinstance(size, dict) or any(type(size.get(a)) is not int or size[a] <= 0 for a in axes):
            raise ValueError('paper size_series must specify positive integer cell counts for every device axis')
        L, widths = size[axes[0]], [size[a] for a in axes[1:]]
        rungs.append({'label': f'L{L}W' + 'x'.join(map(str, widths)), 'L': L,
                      'W': widths[0] if len(widths) == 1 else widths,
                      'paper_dimensions': size})
    return sorted(rungs, key=lambda r: r['L'])


def problems(ctx, sizes=None):
    sizes = jload(ctx.spec('sizes.json'), {}) if sizes is None else sizes
    sizes = sizes or {}
    if not sizes.get('rungs') and not sizes.get('source_claim'):
        return []
    errors = []
    try:
        sp = S.load(ctx.root)
        expected = paper_rungs(sp, jload(ctx.spec('extracted.json'), {}) or {}, sizes.get('source_claim'))
        actual = sizes.get('rungs') or []
        if len(expected) < 3:
            errors.append('paper supplies fewer than three sizes: convergence is not established')
        if [dimensions(r) for r in actual] != [dimensions(r) for r in expected]:
            errors.append('registered rungs must equal the complete paper-extracted size series in increasing order')
        seen = set()
        base = dimensions(sp['targets']['geometry'])
        ratios = tuple(base[0] / w for w in base[1])
        for rung in expected:
            L, widths = dimensions(rung)
            if L in seen:
                errors.append('paper size series contains duplicate longitudinal sizes')
            seen.add(L)
            if len(widths) != len(ratios) or any(not math.isclose(L/w, ratio, rel_tol=1e-10)
                                               for w, ratio in zip(widths, ratios)):
                errors.append('paper size series changes aspect ratio relative to the device')
        # At fixed lattice constants, equal cell-count ratios imply equal physical
        # aspect ratios; anisotropic lattice constants need not equal one another.
    except (ValueError, KeyError, TypeError) as exc:
        errors.append(str(exc))
    curves = sizes.get('paper_curves') or []
    labels = {r.get('label') for r in sizes.get('rungs', []) if isinstance(r, dict)}
    if not curves:
        errors.append('paper numerical delta_G(W) curves are required for size reproduction')
    if {c.get('label') for c in curves} != labels:
        errors.append('paper numerical curve evidence must cover every registered size')
    for curve in curves:
        if curve.get('label') not in labels:
            errors.append('paper curve label must name a registered geometry')
        source = curve.get('source') or {}
        if source.get('kind') not in ('paper_digitization', 'paper_numerical_data'):
            errors.append('paper curve must be numerical data/digitization, not an analytic line')
        if not source.get('locator'):
            errors.append('paper curve requires page/figure locator')
        artifacts = source.get('artifacts') or []
        if not artifacts:
            errors.append('paper curve needs source artifacts with hashes')
        for artifact in artifacts:
            path = (ctx.root / artifact.get('path', '')).resolve()
            if ctx.root not in path.parents or not path.is_file() or sha_file(path) != artifact.get('sha256'):
                errors.append('paper curve artifact missing/outside CASE/hash mismatch')
        if curve.get('definition') != DEFINITION or curve.get('unit') != 'e2/h':
            errors.append('paper curve operation/unit must be fixed-EF ensemble delta_G in e2/h')
        tol = curve.get('tolerance') or {}
        if not tol.get('basis') or not any(float(tol.get(k, 0)) > 0 for k in ('abs', 'rel')):
            errors.append('paper curve needs preregistered tolerance with a source-based error rationale')
        points = curve.get('points') or []
        if len({p.get('W') for p in points}) != len(points):
            errors.append('paper curve contains duplicate disorder coordinates')
        if len(points) < 3:
            errors.append('paper curve requires at least three source-backed numerical points')
        grid = sizes.get('w') or []
        for point in points:
            try:
                w, delta = float(point['W']), float(point['delta_G'])
                if not math.isfinite(w) or not math.isfinite(delta) or delta < 0:
                    raise ValueError
                if not any(math.isclose(w, float(x), abs_tol=1e-9) for x in grid):
                    errors.append('paper curve W point missing from registered size sweep')
            except (KeyError, TypeError, ValueError):
                errors.append('paper curve points must be finite W/delta_G pairs')
    return errors


def compare(sizes, rows):
    comparisons = []
    for curve in sizes.get('paper_curves', []):
        row = next((r for r in rows if r['label'] == curve['label']), None)
        got = {round(float(p['W']), 9): p for p in (row or {}).get('per_w', [])}
        points = []
        missing = []
        tolerance = curve['tolerance']
        for point in curve['points']:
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
    overall = INCOMPLETE if not comparisons or any(c['status'] == INCOMPLETE for c in comparisons) else (
        FAIL if any(c['status'] == FAIL for c in comparisons) else PASS)
    return {'status': overall, 'curves': comparisons,
            'reason': 'same geometry and same disorder coordinates; missing evidence never passes'}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', required=True)
    ap.add_argument('--claim', required=True, help='extracted.json claim containing size_series')
    ap.add_argument('--pdf', type=Path, help='extract literal equal-axis size series from one PDF page')
    ap.add_argument('--page', type=int, help='1-indexed PDF page for --pdf')
    args = ap.parse_args(argv)
    ctx = Ctx(args.root)
    import ledger
    if ledger.first(ctx, 'anchors'):
        ap.error('sizes are frozen: generate in a fresh CASE, never rewrite registered inputs')
    if args.pdf:
        if not args.page or args.page < 1:
            ap.error('--pdf requires a positive --page')
        import pymupdf
        with pymupdf.open(args.pdf) as pdf:
            records = extract_equal_axis_series(pdf[args.page - 1].get_text(), args.page, args.claim)
        if not records:
            ap.error('no explicit equal-axis size series found; use verified page/figure OCR')
        extracted = jload(ctx.spec('extracted.json'), {}) or {}
        ids = {c.get('claim') for c in extracted.get('items', [])}
        if any(c['claim'] in ids for c in records):
            ap.error('extracted claim id already exists; preserve evidence rather than overwriting')
        extracted.setdefault('items', []).extend(records)
        jdump(ctx.spec('extracted.json'), extracted)
        print('Extracted size evidence:', ', '.join(c['claim'] for c in records))
        return
    sizes = jload(ctx.spec('sizes.json'), {}) or {}
    sizes.update(source_claim=args.claim, rungs=paper_rungs(S.load(ctx.root),
                 jload(ctx.spec('extracted.json'), {}), args.claim))
    jdump(ctx.spec('sizes.json'), sizes)
    print('Generated complete paper size ladder; fill paper_curves/w before registration.')


if __name__ == '__main__':
    main()
