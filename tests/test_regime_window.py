"""Nontrivial scientific counterexamples for exploration and diffusive applicability."""
import copy
import sys
from pathlib import Path
import numpy as np
import pytest
import yaml
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
from common import jload,jdump,sha_file,physics_sha
from init import scaffold
import regime
import window_selection as W
import study

CFG={'schema':1,'method':'iid_percentile_bootstrap','resamples':1000,'seed':54,'confidence':.95}
RULE={'min_points':3,'variance_flat_rel':.1,'min_mean_G':2,'max_mean_G':20}


def exploration():
    a=np.tile([-1.,1.],100)
    return {'w':[1.,2.,3.,4.],'G':{f'{w:.6f}':(10+a*(1 if w<4 else 2)).tolist() for w in (1.,2.,3.,4.)},
      'seeds':{f'{w:.6f}':list(range(200)) for w in (1.,2.,3.,4.)},'model_sha':'H',
      'EF':.8,'g':1,'geometry':{'L':40,'W':[32]},'disorder':'scalar','solver':{'eta':0}}


def test_exploration_selects_from_its_own_data_with_frozen_deterministic_rule(tmp_path):
    d=exploration()
    assert W.select(d,RULE)==[1.,2.,3.]
    changed=copy.deepcopy(d);changed['G']['2.000000']=(np.arange(200)*20).tolist()
    with pytest.raises(ValueError,match='no exploration window'):W.select(changed,RULE)
    ctx=scaffold(tmp_path);task=jload(ctx.spec('task.json'));task['study']['window_selection']={'kind':'independent_exploration','rule':RULE}
    jdump(ctx.spec('task.json'),task)
    import ledger
    source_case=scaffold(tmp_path/'exploration')
    src=source_case.results_dir/'ensemble.json';jdump(src,d)
    with pytest.raises(ValueError,match='producer event'):W.prepare(ctx,src,RULE)
    ledger.append(source_case,'ensemble',{'file':'results/ensemble.json','complete':True,'sha_ensemble':sha_file(src)})
    W.prepare(ctx,src,RULE)
    confirmation=copy.deepcopy(d)
    assert W.verify(ctx,confirmation)['status']=='FAIL' # seed reuse
    confirmation['seeds']={k:[x+1000 for x in v] for k,v in d['seeds'].items()}
    assert W.verify(ctx,confirmation)['status']=='INCOMPLETE' # not registered
    import ledger
    ledger.append(ctx,'anchors',{'input_artifacts':{'spec/window-selection.json':sha_file(ctx.spec('window-selection.json'))}})
    assert W.verify(ctx,confirmation)['status']=='PASS'
    receipt=jload(ctx.spec('window-selection.json'));receipt['window']=[2.,3.,4.];jdump(ctx.spec('window-selection.json'),receipt)
    assert W.verify(ctx,confirmation)['status']=='FAIL'


def regime_case(tmp_path):
    ctx=scaffold(tmp_path)
    sp=yaml.safe_load(ctx.spec('model.yaml').read_text());sp['targets']['geometry']={'label':'L40W32','L':40,'W':32,'transverse_bc':'open'}
    ctx.spec('model.yaml').write_text(yaml.safe_dump(sp))
    task=jload(ctx.spec('task.json'));task.update(status='ready',mode='ucf',model_routing={'required':False})
    task['assurance']={'schema':1,'statistics':True,'records':False}
    task['study']={'schema':1,'objective':'ucf_platform','geometry':{'mode':'explicit'},'observable':'variance_G','paper_comparison':False,
      'window_selection':{'kind':'preregistered','basis':'synthetic fixed window'},
      'acceptance':{'min_mean_G':5,'max_clean_fraction':.25,'variance_flat_rel':.25,
        'max_variance_ci_rel':.2,'size_variance_rel':.1,'size_variance_abs':.0001},
      'regime':{'method':'ohmic_length','resistance_residual_rel':.1,'max_ell_over_L':.2,
        'ensembles':[{'L':n,'file':f'results/ensemble_regime_L{n}.json'} for n in (20,30,40)]}}
    jdump(ctx.spec('task.json'),task);th=jload(ctx.spec('thresholds.json'));th['statistics']=CFG;jdump(ctx.spec('thresholds.json'),th)
    jdump(ctx.build_dir/'model.json',{'synthetic_identity_only':True})
    grid=[1.25,1.30,1.35];a=np.tile([-1.,1.],200)
    proto={'w':grid,'EF':.8,'g':1,'disorder':'scalar','solver':{'eta':0.},'seed_base':100,
        'nconf':400,'seeds':{f'{w:.6f}':list(range(400)) for w in grid},
        'model_sha':sha_file(ctx.build_dir/'model.json'),'physics_sha':physics_sha(),
        'geometry':{'L':40,'W':[32],'transverse_bc':'open','dims':2,'label':'L40W32'}}
    data=copy.deepcopy(proto);data['G']={f'{w:.6f}':(1/(.01+.002*40)+.2*a).tolist() for w in grid}
    for n in (20,30,40):
        d=copy.deepcopy(proto);d['geometry']['L']=n;d['geometry']['label']=f'regime_L{n}'
        d['G']={f'{w:.6f}':(1/(.01+.002*n)+.2*a).tolist() for w in grid}
        jdump(ctx.results_dir/f'ensemble_regime_L{n}.json',d)
        seal(ctx,n)
    jdump(ctx.results_dir/'ensemble.json',data)
    jdump(ctx.results_dir/'clean.json',{'model_sha':data['model_sha'],'geometry':data['geometry'],
        'rows':[{'E':.8,'gN':100}]})
    pl=jload(ctx.spec('plateau.json'));pl['items'][0]['w']=grid;pl['items'][0]['expect']={};jdump(ctx.spec('plateau.json'),pl)
    return ctx,data,grid


def seal(ctx,n):
    import ledger
    name=f'results/ensemble_regime_L{n}.json'
    ledger.append(ctx,'ensemble',{'file':name,'complete':True,'sha_ensemble':sha_file(ctx.root/name)})


def test_diffusive_evidence_distinguishes_ohmic_ballistic_and_localized(tmp_path):
    ctx,data,grid=regime_case(tmp_path)
    result=regime.evaluate(ctx,data,grid)
    assert result['status']=='PASS',result
    assert all(q['slope_interval'][0]>0 and q['ell_over_L_upper']<.2 for q in result['ohmic_checks'])
    # G above one and below the channel bound is insufficient when all lengths
    # remain ballistic, even though the variance is perfectly flat.
    for n in (20,30,40):
        p=ctx.results_dir/f'ensemble_regime_L{n}.json';d=jload(p)
        d['G']={k:(10+np.tile([-.2,.2],200)).tolist() for k in d['G']};jdump(p,d);seal(ctx,n)
    assert regime.evaluate(ctx,data,grid)['status']=='FAIL'
    # An exponential resistance can pass conductance bounds but fails Ohm's law.
    for n in (20,30,40):
        p=ctx.results_dir/f'ensemble_regime_L{n}.json';d=jload(p)
        d['G']={k:np.full(400,20*np.exp(-n/12)).tolist() for k in d['G']};jdump(p,d);seal(ctx,n)
    assert regime.evaluate(ctx,data,grid)['status']=='FAIL'


def test_missing_and_forged_evidence_never_passes(tmp_path):
    ctx,data,grid=regime_case(tmp_path)
    import stats,checks
    status,out=stats.plateau(ctx,data)
    assert status=='PASS'
    assert checks.u1(ctx)[0]=='PASS'
    assert checks.t1(ctx)[0]=='PASS' and checks.t2(ctx)[0]=='PASS'
    out['platform']['variance_mean']*=2;jdump(ctx.results_dir/'stats.json',out)
    assert checks.u1(ctx)[0]=='FAIL'
    _,out=stats.plateau(ctx,data)
    p=ctx.results_dir/'ensemble_regime_L20.json';d=jload(p);d['physics_sha']='forged';jdump(p,d)
    assert checks.t2(ctx)[0]=='FAIL'
    p.unlink()
    assert regime.evaluate(ctx,data,grid)['status']=='INCOMPLETE'


def test_platform_report_confidence_is_bound_to_source_instead_of_literal_percent(tmp_path):
    ctx,data,grid=regime_case(tmp_path)
    import stats,report,provenance,ledger
    # Seal the input snapshot to isolate report bindings from deliberate missing
    # numerical/model gates in this synthetic fixture.
    ledger.append(ctx,'anchors',{'input_artifacts':{str(p.relative_to(ctx.root)):sha_file(p) for p in ctx.spec_dir.glob('*') if p.is_file()}})
    stats.plateau(ctx,data)
    report.build(ctx)
    errors=provenance.verify(ctx)
    assert not any('unregistered number outside' in e for e in errors),errors
    assert '95% sampling interval' not in (ctx.reports_dir/'REPORT.md').read_text()


def test_mean_resistance_is_not_reciprocal_of_mean_conductance(tmp_path):
    ctx,data,grid=regime_case(tmp_path)
    for n in (20,30,40):
        p=ctx.results_dir/f'ensemble_regime_L{n}.json';d=jload(p)
        # Paired resistance deviations average to zero at each length.
        expected=.01+.002*n
        r=expected*(1+np.tile([-.15,.15],200))
        d['G']={k:(1/r).tolist() for k in d['G']};jdump(p,d);seal(ctx,n)
    result=regime.evaluate(ctx,data,grid)
    assert result['status']=='PASS',result
    assert all(x['slope']==pytest.approx(.002) for x in result['ohmic_checks'])
    assert result['resistance_definition'].startswith('mean over realizations')


def test_budget_preregistration_includes_all_ohmic_diagnostics(tmp_path):
    ctx,data,grid=regime_case(tmp_path)
    import size_protocol as S,spec
    sp=spec.load(ctx.root)
    sz={'rungs':S.make_internal_rungs(sp),'w':grid}
    base=jload(ctx.spec('budget.json'));base['estimate']={'cpuh_per_config':.00001,'total_cpuh':10000}
    jdump(ctx.spec('budget.json'),base)
    result=S.budget_preflight(ctx,sz)
    labels=[x['label'] for x in result['geometry_cost_factors']]
    assert all(f'regime_L{n}' in labels for n in (20,30,40))
    assert result['status']=='PASS'


def test_regime_runner_uses_only_registered_lengths_and_trusted_producer(tmp_path,monkeypatch):
    ctx,data,grid=regime_case(tmp_path)
    import ledger,regime_run,ensemble
    ledger.append(ctx,'anchors',{})
    calls=[]
    def produce(ctx,**kw):
        calls.append((kw['label'],kw['geometry'].L,list(kw['geometry'].W)))
        # Existing synthetic source-sealed fixtures model the producer output.
        return 'PASS',jload(ctx.results_dir/f"ensemble_{kw['label']}.json")
    monkeypatch.setattr(ensemble,'run',produce)
    assert regime_run.run(ctx)=='PASS'
    assert calls==[(f'regime_L{n}',n,[32]) for n in (20,30,40)]
    assert ledger.entries(ctx)[-1]['kind']=='regime'


def test_geometry_planner_with_missing_absolute_size_and_anisotropic_3d_axes(tmp_path):
    ctx=scaffold(tmp_path);task=jload(ctx.spec('task.json'));task['status']='ready'
    task['study']['geometry'].update(mode='auto',ratios=[2,1,1],transverse_bc='open')
    jdump(ctx.spec('task.json'),task)
    sp=yaml.safe_load(ctx.spec('model.yaml').read_text());sp['lattice'].update(dims=3,a=[1.,2.,4.]);sp['targets'].update(transport_axis='z',transverse_axes=['x','y'])
    del sp['targets']['geometry'];ctx.spec('model.yaml').write_text(yaml.safe_dump(sp))
    shape=study.plan(ctx);g=shape['geometry']
    assert g['L']*4==2*g['W'][0] and g['W'][0]==g['W'][1]*2
    cfg=study.plan_regime(ctx)
    assert len(cfg['ensembles'])>=3
    assert all(x['L']<=g['L'] for x in cfg['ensembles'])
