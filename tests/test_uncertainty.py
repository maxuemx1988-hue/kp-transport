"""Distribution-aware intervals, fixed streams, peak grids and raw recomputation."""
import sys
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import uncertainty as U
import stats
import checks
from common import jdump,jload
from init import scaffold

CFG={'schema':1,'method':'iid_percentile_bootstrap','resamples':1000,'seed':54,'confidence':.95}

def dataset(arrays):
    w=[float(i+1) for i in range(len(arrays))]
    return {'w':w,'G':{f'{v:.6f}':a.tolist() for v,a in zip(w,arrays)}}

def test_sampling_is_reproducible_and_heavy_tails_are_visible():
    rng=np.random.default_rng(16);a=rng.normal(10,1,400);b=rng.lognormal(1,1,400);data=dataset([a,b])
    one=U.summarize(data,CFG,[1.,2.],1)
    assert one==U.summarize(data,CFG,[1.,2.],1)
    assert one['rows'][0]['delta_interval'][0]<1<one['rows'][0]['delta_interval'][1]
    assert one['rows'][1]['excess_kurtosis']>one['rows'][0]['excess_kurtosis']+2
    assert one['rows'][1]['delta_bootstrap_sem']>one['rows'][0]['delta_bootstrap_sem']
    assert one['rows'][0]['variance_ratio_interval']==one['rows'][0]['variance_interval']
    data['G']['1.000000'][0]+=8
    assert one!=U.summarize(data,CFG,[1.,2.],1)

def test_window_variance_interval_is_distinct_from_squared_mean_delta():
    a=np.tile([-1.,1.],200);b=np.tile([-3.,3.],200)
    out=U.summarize(dataset([a,b]),CFG,[1.,2.])
    observed=(np.var(a,ddof=1)+np.var(b,ddof=1))/2
    delta_mean=(np.std(a,ddof=1)+np.std(b,ddof=1))/2
    lo,hi=out['window']['variance_mean_interval']
    assert abs((lo+hi)/2-observed)<.1 and hi-lo>0
    assert not np.isclose(observed,delta_mean**2)
    assert out['window']['variance_mean_bootstrap_sem']>0

def test_peak_is_discrete_and_reports_boundary_or_ties():
    base=np.tile([-1.,1.],100)
    middle=U.summarize(dataset([base,3*base,base]),CFG,[1,2,3])
    assert middle['peak']['sampled_argmax']==2.;assert middle['peak']['neighbor_bracket']==[1.,3.]
    assert middle['peak']['boundary_limited'] is False and middle['peak']['bootstrap_grid_support']==[2.]
    end=U.summarize(dataset([base,2*base,3*base]),CFG,[1,2,3]);assert end['peak']['boundary_limited'] is True
    tied=U.summarize(dataset([np.ones(50)]*3),CFG,[1,2,3])
    assert tied['peak']['sampled_ties']==[1,2,3]
    assert np.allclose(tied['peak']['bootstrap_argmax_probability'],[1/3]*3)

def test_gaussian_variance_interval_has_reasonable_repeated_sample_coverage():
    rng=np.random.default_rng(450);covered=0
    for i in range(50):
        out=U.summarize(dataset([rng.normal(5,2,160)]),dict(CFG,seed=i),[1])
        lo,hi=out['rows'][0]['variance_interval'];covered+=lo<4<hi
    assert 40<=covered<=50

def test_invalid_or_incomplete_samples_are_rejected():
    with pytest.raises(ValueError):U.validate_config(dict(CFG,resamples=10))
    with pytest.raises(ValueError):U.summarize(dataset([np.array([np.nan,1])]),CFG,[1])
    with pytest.raises(ValueError):U.summarize(dataset([np.ones(10)]),CFG,[2])

def test_window_delta_sem_is_not_conductance_mean_sem():
    rows=[dict(W=1.,mean=4.,delta=2.,sem=.2,n=100)]
    assert stats._window_avg(rows,[1.])['delta_sem']==pytest.approx(2/np.sqrt(198))

def test_production_statistics_recomputes_source_backed_uncertainty(tmp_path):
    ctx=scaffold(tmp_path);task=jload(ctx.spec('task.json'),{});    task.update(status='ready',assurance={'schema':1,'diagnostics':False,'references':False,'runtime':False,'records':False,'statistics':True},model_routing={'required':False});jdump(ctx.spec('task.json'),task)
    th=jload(ctx.spec('thresholds.json'));th['statistics']=CFG;jdump(ctx.spec('thresholds.json'),th)
    from test_flows import _ensemble
    data=_ensemble([(1.25,3.,.37,150),(1.30,2.8,.36,150),(1.35,2.,.37,150)])
    jdump(ctx.results_dir/'ensemble.json',data);_,out=stats.plateau(ctx,data);U.verify(ctx,out)
    assert checks.t1(ctx)[0]=='PASS';assert out['plateau']['statistical']['gaussian_approximation'] is False
    out['uncertainty']['rows'][0]['delta_interval'][0]=0;jdump(ctx.results_dir/'stats.json',out)
    assert checks.t1(ctx)[0]=='FAIL'

def test_platform_gate_recomputes_variance_acceptance_from_raw_samples(tmp_path):
    from test_flows import _ensemble
    ctx=scaffold(tmp_path)
    pl=jload(ctx.spec('plateau.json'));pl['items'][0]['w']=[1.25,1.30,1.35];pl['items'][0]['expect']={'delta_G':.4};jdump(ctx.spec('plateau.json'),pl)
    task=jload(ctx.spec('task.json'));task['mode']='ucf';task['model_routing']={'required':False}
    task['study']={'schema':1,'objective':'ucf_platform','observable':'variance_G','paper_comparison':False,
      'geometry':{'mode':'explicit'},'acceptance':{'min_mean_G':1.,'max_clean_fraction':.5,
      'max_variance_ci_rel':.2,'variance_flat_rel':.25,'size_variance_rel':.1,'size_variance_abs':.0001}}
    task['study']['window_selection']={'kind':'preregistered','basis':'fixed synthetic confirmation window'}
    task['assurance']={'schema':1,'diagnostics':False,'references':False,'runtime':False,'records':False,'statistics':True};task['status']='ready';jdump(ctx.spec('task.json'),task)
    th=jload(ctx.spec('thresholds.json'));th['statistics']=CFG;jdump(ctx.spec('thresholds.json'),th)
    d=_ensemble([(1.25,4.,.4,200),(1.30,4.,.4,200),(1.35,4.,.4,200)])
    jdump(ctx.results_dir/'ensemble.json',d);jdump(ctx.results_dir/'clean.json',{'rows':[{'gN':20}]})
    _,out=stats.plateau(ctx,d);assert out['platform']['variance_is_not_square_of_mean_delta']
    assert checks.u1(ctx)[0]=='INCOMPLETE'
    out['platform']['variance_mean']+=10;jdump(ctx.results_dir/'stats.json',out)
    assert checks.u1(ctx)[0]=='FAIL'


def test_platform_must_have_bootstrap_statistics_to_be_acceptance_eligible():
    from study import validate
    from types import SimpleNamespace
    task={'mode':'ucf','study':{'schema':1,'objective':'ucf_platform','observable':'variance_G','paper_comparison':False,
      'geometry':{'mode':'auto','ratios':[2.,1.],'transverse_bc':'open'},'acceptance':{'min_mean_G':1.,'max_clean_fraction':.5,
      'max_variance_ci_rel':.2,'variance_flat_rel':.25,'size_variance_rel':.1,'size_variance_abs':.0001},
      'window_selection':{'kind':'preregistered','basis':'fixed synthetic window'},
      'regime':{'method':'ohmic_length','ensembles':[{'L':n,'file':f'results/ensemble_regime_L{n}.json'} for n in (20,30,40)],
                'resistance_residual_rel':.1,'max_ell_over_L':.2}},
      'assurance':{'statistics':True}}
    ctx=SimpleNamespace(spec=lambda n:Path('/tmp/nonexistent'))
    assert validate(ctx,task)==[]
    task['assurance']={'schema':1,'statistics':False}
    assert any('statistics assurance' in e for e in validate(ctx,task))


def test_geometry_auto_initial_size_optional_but_ratios_mandatory(tmp_path):
    from common import jdump,jload
    import study
    ctx=scaffold(tmp_path)
    task=jload(ctx.spec('task.json'));task['status']='ready';task['study']={'schema':1,'objective':'ucf_platform','observable':'variance_G',
        'paper_comparison':False,'geometry':{'mode':'auto','ratios':[]},'acceptance':{'min_mean_G':1.,'max_clean_fraction':.5,
      'max_variance_ci_rel':.2,'variance_flat_rel':.25,'size_variance_rel':.1,'size_variance_abs':.0001}}
    jdump(ctx.spec('task.json'),task)
    with pytest.raises(ValueError,match='physical ratios'):study.plan(ctx)
