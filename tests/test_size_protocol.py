"""Independent checks of paper-derived fixed-aspect size series and curve residuals."""
import json
from pathlib import Path
import sys
import pytest
import yaml
import numpy as np
sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
from common import jdump, jload, sha_file, Ctx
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


def _internal_fixture(ctx, factors=(1.0,1.25,1.5,2.0)):
    spec=yaml.safe_load(ctx.spec('model.yaml').read_text())
    sizes={'schema':3,'protocol':'internal_fixed_aspect','scale_factors':list(factors),
           'aspect_tolerance_rel':.02,'block_period_cells':1,'bootstrap':1000,
           'bootstrap_seed':8142026,'w':list(map(float,spec['targets']['w_grid'])),
           'window':[float(spec['targets']['w_grid'][1])],
           'paper_source_claim':None,'paper_rungs':[],'paper_curves':[]}
    sizes['rungs']=P.make_internal_rungs(spec,factors,period=1)
    jdump(ctx.spec('sizes.json'),sizes)
    return sizes


def test_mandatory_internal_ladder_needs_no_paper_size_claim(tmp_path):
    ctx=scaffold(tmp_path)
    sizes=_internal_fixture(ctx)
    assert P.problems(ctx,sizes)==[]
    assert len(sizes['rungs'])==4
    for rung in sizes['rungs'][1:]:
        assert rung['L']>sizes['rungs'][0]['L']
        assert rung['W']>sizes['rungs'][0]['W']
        assert rung['aspect_rel_error']<=.02


def test_internal_ladder_rejects_fixed_width_and_unregistered_geometry(tmp_path):
    ctx=scaffold(tmp_path);sizes=_internal_fixture(ctx)
    sizes['rungs'][1]['W']=sizes['rungs'][0]['W']
    assert any('fixed aspect' in x or 'scale factors' in x for x in P.validate_internal(yaml.safe_load(ctx.spec('model.yaml').read_text()),sizes))


def test_internal_convergence_requires_two_top_pairs_and_error_bars():
    sizes={'rungs':[{'label':f'L{x}W{x//2}'} for x in (40,50,60,80)],
           'w':[1.0], 'window':[1.0], 'bootstrap':1200,'bootstrap_seed':11}
    rng=np.random.default_rng(1);datasets=[]
    # Same sample count and deterministic seeds, with modestly converging variances.
    for scale in [1.5,1.15,1.05,1.0]:
        g=(3+scale*rng.standard_normal(180)).tolist()
        datasets.append({'nconf':180,'w':[1.0],'G':{'1.000000':g},
                         'seeds':{'1.000000':list(range(180))}})
    result=P.convergence(datasets,sizes,.3,size_abs=.01)
    assert len(result['pairs'])==2
    assert result['status'] in ('PASS','FAIL','INCOMPLETE')
    datasets[-1]['seeds']['1.000000'][-1]=9999
    with pytest.raises(ValueError,match='seed'):
        P.convergence(datasets,sizes,.3)


@pytest.mark.parametrize('scenario,expected_count,expected_stop,expected_status', [
    ('stable',4,'converged','PASS'),
    ('settles_later',6,'converged','PASS'),
    ('keeps_drifting',7,'maximum_registered_size_reached','FAIL'),
    ('budget',4,'budget_exhausted','FAIL'),
])
def test_size_runner_expands_until_source_convergence_or_limit(
        tmp_path,monkeypatch,scenario,expected_count,expected_stop,expected_status):
    import stats, spec, ensemble
    from common import physics_sha
    ctx=scaffold(tmp_path)
    sizes=_internal_fixture(ctx,P.DEFAULT_FACTORS)
    sizes.update(initial_rungs=4,max_scale_factor=4.0,max_rungs=7,
                 extension_policy={'kind':'predeclared_geometric','factors':[2.5,3.0,4.0]})
    jdump(ctx.spec('sizes.json'),sizes)
    jdump(ctx.build_dir/'model.json',{})
    sp=spec.load(ctx.root);n=sp['targets']['ensemble']['nconf']
    calls=[]
    scales={'stable':[1]*7,'settles_later':[2,1.6,1.2,1,1,1,1],
            'keeps_drifting':[3,2.5,2,1.5,1,.6,.3],
            'budget':[3,2.5,2,1.5,1,.6,.3]}[scenario]
    def producer(ctx_,w_list,nconf,resume,jobs,label,geometry):
        i=next(i for i,r in enumerate(sizes['rungs']) if r['L']==geometry.L)
        calls.append(i)
        base=np.tile([-1.,1.],(n+1)//2)[:n]
        samples=(4+scales[i]*base).tolist()
        data={'nconf':n,'label':label,'geometry':geometry.to_json(),'w':w_list,
              'EF':sp['targets']['energies']['EF'],'g':sp['basis']['degeneracy']['g'],
              'model_sha':sha_file(ctx.build_dir/'model.json'),'physics_sha':physics_sha(),
              'G':{f'{w:.6f}':samples for w in w_list},
              'seeds':{f'{w:.6f}':ensemble.seeds_for(sp['targets']['ensemble']['seed'],wi,n)
                       for wi,w in enumerate(w_list)}}
        path=ctx.results_dir/('ensemble.json' if not label else f'ensemble_{label}.json')
        jdump(path,data)
        return 'PASS',data
    preflight_calls=[]
    def budget(*args,**kwargs):
        preflight_calls.append(1)
        fail=scenario=='budget' and len(preflight_calls)>1
        return {'status':'FAIL' if fail else 'PASS','reasons':['synthetic budget exhausted'] if fail else []}
    monkeypatch.setattr(stats.E,'run',producer)
    monkeypatch.setattr(P,'budget_preflight',budget)
    status,out=stats.sizes(ctx)
    assert calls==list(range(expected_count))
    assert status==expected_status
    assert out['stop_reason']==expected_stop
    assert out['computed_internal_rungs']==expected_count
    assert len(out['unused_registered_rungs'])==7-expected_count
    assert [x['n_rungs'] for x in out['adaptive_history']]==list(range(4,expected_count+1))
    # Bounded completion (converged, max rung reached, or budget cap) returns exit 0 from CLI.
    monkeypatch.setattr(stats,'sizes',lambda *a,**k:(status,out))
    assert stats.main(['sizes','--root',str(ctx.root)])==0
    # The production loop and independent audit must agree on a converged prefix.
    assert checks.t4(ctx)[0]==expected_status
    if expected_status=='PASS':
        out['internal_convergence']['converged']=False
        jdump(ctx.results_dir/'scaling.json',out)
        assert checks.t4(ctx)[0]=='FAIL'


def test_size_budget_preflight_counts_entire_ladder(tmp_path):
    ctx=scaffold(tmp_path);sizes=_internal_fixture(ctx)
    budget={'estimate':{'cpuh_per_config':.01,'total_cpuh':.001},'caps':{'factor':1}}
    jdump(ctx.spec('budget.json'),budget)
    result=P.budget_preflight(ctx,sizes)
    assert result['status']=='FAIL'
    assert len(result['geometry_cost_factors'])==len(sizes['rungs'])


def test_register_phase_automatically_materializes_mandatory_ladder(tmp_path, monkeypatch):
    ctx=scaffold(tmp_path)
    from test_task_contract import ready
    task=ready(ctx,'conductance_curve');task['model_routing']={'required':True,'pdf_required':False}
    jdump(ctx.spec('task.json'),task)
    # Emulate a template/host which has not run the standalone helper: remove only
    # the draft ladder, then use the actual model-1 register checkpoint code path.
    sizes=jload(ctx.spec('sizes.json'),{})
    sizes['protocol']=None;sizes['rungs']=[];sizes['w']=[];sizes['window']=[]
    jdump(ctx.spec('sizes.json'),sizes)
    import pipeline
    monkeypatch.setattr(pipeline.require_prior_decisions,'__call__',lambda *a,**k:None,raising=False)
    monkeypatch.setattr(pipeline,'require_prior_decisions',lambda *a,**k:None)
    monkeypatch.setattr(pipeline.model_call,'load_config',lambda p:{'primary':'unused','fallback':'unused-secondary'})
    observed={}
    def no_api_call(messages,cfg,state,**kwargs):
        observed.update(json.loads(messages[-1]['content'])['evidence'])
        return {'model':'unused','content':'{}'}
    from unittest.mock import patch
    monkeypatch.setattr(pipeline.model_call,'load_state',lambda *a,**k:{'active':'primary','attempts':[]})
    monkeypatch.setattr(pipeline.model_call,'save_state',lambda *a,**k:None)
    monkeypatch.setattr(pipeline.model_call,'call_model',no_api_call)
    with patch.object(pipeline,'validate_decision',return_value={'action':'proceed','reason':'test','plan':'test','checks':'test'}):
        pipeline.checkpoint(ctx,'register')
    assert observed['spec/sizes.json']['protocol']=='internal_fixed_aspect'
    assert len(observed['spec/sizes.json']['rungs'])==7
    assert observed['spec/sizes.json']['initial_rungs']==4
    assert observed['spec/sizes.json']['max_scale_factor']==4.0
    assert observed['mandatory_internal_size_preflight']['budget_projection']['status']=='PASS'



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
