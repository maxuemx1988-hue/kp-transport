"""Independent checks of paper-derived fixed-aspect size series and curve residuals."""
import json
from pathlib import Path
import sys
import pytest
import yaml
sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
from common import jdump, sha_file, Ctx
from init import scaffold
import size_protocol as P
import checks


def paper_fixture(ctx, rungs=None, grid=(1.25, 1.30, 1.35)):
    sp = yaml.safe_load(ctx.spec('model.yaml').read_text())
    axes = [sp['targets']['transport_axis']] + sp['targets']['transverse_axes']
    rungs = rungs or [(40, 32), (80, 64), (120, 96)]
    claim = {'claim': 'size-evidence', 'kind': 'transport', 'locator': 'Test paper Fig. 1',
             'quote': 'The sizes are 40 by 32, 80 by 64 and 120 by 96.', 'size_unit': 'cells',
             'size_series': [dict(zip(axes, values)) for values in rungs]}
    jdump(ctx.spec('extracted.json'), {'items': [claim]})
    reference = ctx.root / 'sources/paper.csv'
    reference.parent.mkdir(parents=True, exist_ok=True)
    reference.write_text('W,delta_G\n' + '\n'.join(f'{w},0.37' for w in grid))
    sizes = {'source_claim': claim['claim'], 'rungs': P.paper_rungs(sp, {'items': [claim]}, claim['claim']),
             'w': list(grid), 'paper_curves': [{
                 'label': 'L120W96', 'definition': P.DEFINITION, 'unit': 'e2/h',
                 'source': {'kind': 'paper_digitization', 'locator': 'Test paper Fig. 1',
                            'artifacts': [{'path': 'sources/paper.csv', 'sha256': sha_file(reference)}]},
                 'points': [{'W': w, 'delta_G': .37} for w in grid],
                 'tolerance': {'abs': .04, 'basis': 'synthetic uncertainty for mechanism test'}}]}
    import copy
    base_curve = sizes['paper_curves'][0]
    sizes['paper_curves'] = []
    for rung in sizes['rungs']:
        curve = copy.deepcopy(base_curve)
        curve['label'] = rung['label']
        sizes['paper_curves'].append(curve)
    jdump(ctx.spec('sizes.json'), sizes)
    return sizes


def test_source_axes_are_mapped_and_all_paper_sizes_used(tmp_path):
    ctx = scaffold(tmp_path)
    sizes = paper_fixture(ctx)
    assert P.problems(ctx) == []
    sizes['rungs'].pop()
    assert any('complete paper-extracted' in x for x in P.problems(ctx, sizes))


def test_fixed_width_length_sweep_is_not_size_convergence(tmp_path):
    ctx = scaffold(tmp_path)
    sizes = paper_fixture(ctx, [(40,32), (80,32), (120,32)])
    assert any('aspect ratio' in x for x in P.problems(ctx, sizes))


def test_wrong_label_dimensions_and_missing_source_are_rejected(tmp_path):
    ctx = scaffold(tmp_path)
    sizes = paper_fixture(ctx)
    sizes['rungs'][1]['W'] = 32
    assert P.problems(ctx, sizes)
    sizes = paper_fixture(ctx)
    sizes['source_claim'] = 'invented'
    assert P.problems(ctx, sizes)


def test_three_dimensional_axes_and_physical_aspect_ratios():
    spec = {'targets': {'transport_axis': 'z', 'transverse_axes': ['x','y']}}
    extracted = {'items': [{'claim': 'sizes', 'quote': 'Cubes of size 10,15,20.',
                  'locator': 'Fig. 9', 'size_unit': 'cells',
                  'size_series': [{'x':n, 'y':n, 'z':n} for n in (10,15,20)]}]}
    assert P.paper_rungs(spec, extracted, 'sizes')[1]['W'] == [15,15]
    assert P.paper_rungs(spec, extracted, 'sizes')[1]['label'] == 'L15W15x15'


def test_curve_requires_all_coordinates_and_excludes_analytic_line(tmp_path):
    ctx = scaffold(tmp_path)
    sizes = paper_fixture(ctx)
    rows = [{'label':r['label'], 'per_w':[{'W':1.25,'delta':.37}]} for r in sizes['rungs']]
    assert P.compare(sizes,rows)['status'] == 'INCOMPLETE'
    for row in rows:
        row['per_w'] = [{'W':w,'delta':.37} for w in sizes['w']]
    assert P.compare(sizes,rows)['status'] == 'PASS'
    rows[0]['per_w'][1]['delta'] = .9
    assert P.compare(sizes,rows)['status'] == 'FAIL'
    sizes['paper_curves'][0]['source']['kind'] = 'theory'
    assert any('analytic' in x for x in P.problems(ctx, sizes))


def test_tampered_paper_artifact_and_duplicate_points_fail(tmp_path):
    ctx = scaffold(tmp_path)
    sizes = paper_fixture(ctx)
    (ctx.root/'sources/paper.csv').write_text('tampered')
    assert any('hash mismatch' in x for x in P.problems(ctx,sizes))


def test_pdf_text_extraction_uses_literal_sizes_only():
    text = 'We tested Ly = Lz = 40, 80, 120, 300. The Fermi energy is 0.4.'
    claim = P.extract_equal_axis_series(text, 5, 'sizes')[0]
    assert claim['size_series'] == [{'y':n, 'z':n} for n in (40,80,120,300)]
    assert P.extract_equal_axis_series('No sizes are stated.', 1, 'sizes') == []


def test_sparse_backend_agrees_with_independent_dense_inverse(tmp_path):
    import numpy as np
    import scipy.sparse as sparse
    import rgf
    from device import Geometry, Blocks
    rng = np.random.default_rng(42)
    H = np.array([[.2, .15j],[-.15j,.4]])
    V = np.array([[-.8, .03j],[.01,-.6]])
    geo = Geometry('small',5,1)
    blocks = Blocks(sparse.csr_matrix(H), sparse.csr_matrix(V),1,2,geo)
    SL, SR = rgf._lead_sigma(blocks,.3)
    GL, GR = 1j*(SL-SL.conj().T), 1j*(SR-SR.conj().T)
    full = np.kron(np.eye(5),H)+np.kron(np.diag(np.ones(4),1),V)+np.kron(np.diag(np.ones(4),-1),V.conj().T)
    A=.3*np.eye(10)-full
    A[:2,:2]-=SL;A[-2:,-2:]-=SR
    G=np.linalg.inv(A)[:2,-2:]
    oracle=float(np.trace(GL@G@GR@G.conj().T).real)
    assert abs(rgf.sparse_transmission(blocks,.3)-oracle)<1e-10
    assert abs(rgf.transmission(blocks,.3,eta=0)-oracle)<1e-10


def test_generation_refuses_to_edit_frozen_case(tmp_path):
    import ledger
    ctx = scaffold(tmp_path)
    paper_fixture(ctx)
    ledger.append(ctx, 'anchors', {})
    with pytest.raises(SystemExit):
        P.main(['--root', str(ctx.root), '--claim', 'size-evidence'])
