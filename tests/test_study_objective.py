import sys
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import size_protocol as S
import study


def samples(scale=1):
    w=[1.,2.]
    a=np.tile([-1.,1.],100)*scale
    return {'nconf':len(a),'w':w,'G':{f'{x:.6f}':a.tolist() for x in w},
            'seeds':{f'{x:.6f}':list(range(len(a))) for x in w}}


def test_variance_is_the_size_convergence_observable_not_squared_mean_delta():
    ds=[samples(1) for _ in range(4)]
    result=S.convergence(ds,{'rungs':[{'label':str(i)} for i in range(4)],
        'w':[1.,2.],'window':[1.,2.],'bootstrap':1000,'bootstrap_seed':3},
        .1,size_abs=.0001,metric='variance_G')
    assert result['metric']=='variance_G'
    assert result['converged']
    changed=[samples(s) for s in (1,1,1.2,1.2)]
    delta=S.convergence(changed,{'rungs':[{'label':str(i)} for i in range(4)],
        'w':[1.,2.],'window':[1.,2.],'bootstrap':1000,'bootstrap_seed':3},
        .1,size_abs=.0001,metric='variance_G')
    assert delta['metric']=='variance_G'
    assert not delta['converged']


def test_auto_geometry_chooses_unstated_shape_and_designs_3d(tmp_path):
    import yaml
    from init import scaffold
    from common import jdump,jload
    ctx=scaffold(tmp_path)
    task=jload(ctx.spec('task.json'));task['status']='ready';task['study']={'schema':1,'objective':'ucf_platform',
        'observable':'variance_G','paper_comparison':False,'geometry':{'mode':'auto','ratios':[],'transverse_bc':'open'}}
    jdump(ctx.spec('task.json'),task)
    selected=study.plan(ctx)
    assert selected['shape_origin']=='program_designed'
    assert selected['chosen_ratios']==[5.,1.]
    task['study']['geometry']['ratios']=[2.,1.]
    jdump(ctx.spec('task.json'),task)
    sp=yaml.safe_load(ctx.spec('model.yaml').read_text());sp['lattice']['dims']=3
    sp['lattice']['a']=[1.,1.,1.];sp['targets']['transport_axis']='x';sp['targets']['transverse_axes']=['y','z']
    yaml.safe_dump(sp,ctx.spec('model.yaml').open('w'),sort_keys=False)
    task['study']['geometry']['ratios']=[2.,1.,1.]
    jdump(ctx.spec('task.json'),task)
    planned=study.plan(ctx)
    assert len(planned['geometry']['W'])==2
    assert planned['geometry']['L']>planned['geometry']['W'][0]


def test_geometry_shape_uses_physical_lattice_lengths_not_cell_counts():
    sp={'lattice':{'dims':2,'a':[2.,1.]},'targets':{'transport_axis':'x','transverse_axes':['y'],
        'geometry':{'L':40,'W':40}}}
    q=study.physical_shape(sp)
    assert q['physical_lengths']==[80.,40.]
    assert q['ratios']==[2.,1.]


def test_scalar_theory_cannot_silently_ignore_block_multiplicity():
    import predict
    with pytest.raises(ValueError,match='covariance'):predict.ucf(1,s_deg=2)
    with pytest.raises(ValueError,match='covariance'):predict.ucf(1,k_channels=2)
    assert predict.ucf(1)['var']==pytest.approx(2/15)


def test_theory_scales_deterministic_g_and_registered_block_covariance(tmp_path):
    from test_flows import _ws_with_window
    import predict,yaml
    ctx=_ws_with_window(tmp_path)
    from common import jdump,jload
    sp=yaml.safe_load(ctx.spec('model.yaml').read_text())
    sp['targets']['geometry'].update(L=200,W=20)
    sp['basis']['degeneracy']['g']=2
    sp['symmetry']['predicted'].update(s=2,k_channels=1,
        block_covariance={'variance_factor':3.,'source':'synthetic independent blocks',
                          'derivation':'sum of three independent equal block variances'})
    ctx.spec('model.yaml').write_text(yaml.safe_dump(sp))
    target=np.sqrt((2/15)*3*4)
    jdump(ctx.results_dir/'stats.json',{'plot':'deltaG_vs_G','window':[1.25,1.3,1.35],
        'plateau':{'delta_mean':target,'mean_G_min':10},
        'per_w':[{'W':w,'n':500} for w in (1.25,1.3,1.35)]})
    status,out=predict.rmt(ctx)
    assert status=='PASS'
    assert out['prediction']['var']==pytest.approx((2/15)*3*4)
    assert out['rel_err']==pytest.approx(0.)
    del sp['symmetry']['predicted']['block_covariance']
    ctx.spec('model.yaml').write_text(yaml.safe_dump(sp))
    assert predict.rmt(ctx)[0]=='NOT_APPLICABLE'


def test_platform_completion_does_not_require_inapplicable_theory(tmp_path,monkeypatch):
    from init import scaffold
    from common import jdump,jload
    import task_contract as T,ledger
    ctx=scaffold(tmp_path)
    task=jload(ctx.spec('task.json'));task.update(status='ready',mode='ucf')
    task['study'].update(objective='ucf_platform',paper_comparison=False)
    jdump(ctx.spec('task.json'),task)
    # Isolate policy from scientific gates; this test establishes which real
    # gates must independently PASS, never a physics acceptance on fabricated data.
    monkeypatch.setattr(T,'gate',lambda ctx:('PASS','policy test only',{}))
    monkeypatch.setattr(ledger,'first',lambda ctx,kind:{'n':0})
    codes=set(sum(T.MODE_GATES.values(),[])+T.OUTPUT_GATES+['P5','G3','U1','B4','K3'])
    audit={'gates':[{'code':c,'status':'NOT_APPLICABLE' if c in ('R2','R3','T3') else 'PASS'} for c in codes]}
    files=T.BASE_FILES+T.MODE_FILES['ucf']+['reports/size_budget_preflight.json','figures/varG_vs_W.png']
    for f in files:
        p=ctx.root/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('test fixture')
    assert T.completion(ctx,audit)==(True,[])
    next(r for r in audit['gates'] if r['code']=='U1')['status']='INCOMPLETE'
    assert any('U1' in x for x in T.completion(ctx,audit)[1])


def test_missing_optional_theory_gates_are_explicitly_inapplicable(tmp_path):
    from init import scaffold
    from common import jdump,jload
    import checks
    ctx=scaffold(tmp_path);task=jload(ctx.spec('task.json'));task.update(status='ready',mode='ucf')
    jdump(ctx.spec('task.json'),task)
    assert checks.r2(ctx)[0]=='NOT_APPLICABLE'
    assert checks.r3(ctx)[0]=='NOT_APPLICABLE'
    task['study']['theory']={'required':True};jdump(ctx.spec('task.json'),task)
    assert checks.r2(ctx)[0]=='INCOMPLETE' and checks.r3(ctx)[0]=='INCOMPLETE'


def test_skew_crystal_shape_requires_an_explicit_projection_mapping():
    sp={'lattice':{'dims':2,'a':[1,1]},'targets':{'transport_axis':'x','transverse_axes':['y'],
        'geometry':{'L':40,'W':40}},'_crystal_geometry':{'axes':['x','y'],'vectors':[[1,0],[.5,1]]}}
    with pytest.raises(ValueError,match='non-orthogonal'):study.physical_shape(sp)


def test_new_shape_contract_registers_generated_geometry_and_seals_report_numbers(tmp_path):
    from init import scaffold
    from common import jdump,jload,sha_file
    from test_task_contract import ready
    import register,model,spec,ledger,report
    ctx=scaffold(tmp_path)
    task=ready(ctx,'ucf');task.update(request='Mean conductance and variance platform',objective='Var(G) plateau',excluded=[])
    task['assurance']['statistics']=True
    task['study']={'schema':1,'objective':'ucf_platform','observable':'variance_G','paper_comparison':False,
        'geometry':{'mode':'auto','ratios':[2,1],'transverse_bc':'open','min_cells':16},
        'window_selection':{'kind':'preregistered','basis':'synthetic fixture fixed before sampling'},
        'acceptance':{'min_mean_G':5,'max_clean_fraction':.25,'max_variance_ci_rel':.2,'variance_flat_rel':.25,
                      'size_variance_rel':.1,'size_variance_abs':.0001}}
    jdump(ctx.spec('task.json'),task)
    jdump(ctx.spec('sizes.json'),{'rungs':[]})
    pl=jload(ctx.spec('plateau.json'));pl['items'][0].update(w=[1.25,1.3,1.35],expect={},basis='fixed before synthetic run');jdump(ctx.spec('plateau.json'),pl)
    status,payload=register.register(ctx)
    assert status=='PASS'
    sp=spec.load(ctx.root);assert sp['targets']['geometry']['L']==2*sp['targets']['geometry']['W']
    assert ledger.first(ctx,'anchors')['input_artifacts']['spec/geometry-plan.json']==sha_file(ctx.spec('geometry-plan.json'))
    model.compile_model(sp,ctx)
    # Incomplete numerical output still has a renderable, correctly bound plan.
    report.build(ctx)
    numbers=jload(ctx.reports_dir/'numbers.json')
    assert any(x.get('source')=='spec/geometry-plan.json' and x.get('binding')=='sealed' for x in numbers['numbers'])


def test_platform_objective_requires_var_and_explicit_regime_limits():
    task={'mode':'ucf','study':{'schema':1,'objective':'ucf_platform','observable':'variance_G',
      'paper_comparison':False,'geometry':{'mode':'auto','ratios':[2,1],'transverse_bc':'open'},'acceptance':{
       'min_mean_G':1,'max_clean_fraction':.5,'max_variance_ci_rel':.2,
       'variance_flat_rel':.25,'size_variance_rel':.1,'size_variance_abs':.0001},
       'window_selection':{'kind':'preregistered','basis':'synthetic a priori window'},
       'regime':{'method':'ohmic_length','ensembles':[{'L':n,'file':f'results/ensemble_regime_L{n}.json'} for n in (20,30,40)],
                 'resistance_residual_rel':.1,'max_ell_over_L':.2}},'assurance':{'statistics':True}}
    class C:
        spec=lambda self,n:Path('/tmp/no-such-spec')
    assert study.validate(C(),task)==[]
    task['study']['observable']='delta_G'
    assert any('variance_G' in x for x in study.validate(C(),task))
    task['study']['observable']='variance_G';task['study']['acceptance']['max_clean_fraction']=1.2
    assert any('below one' in x for x in study.validate(C(),task))
