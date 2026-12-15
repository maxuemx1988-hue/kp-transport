import sys,copy
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
from common import jload,jdump
from init import scaffold
import design_screen as D,study,spec,feasibility,pipeline,ensemble


def setup(tmp_path):
    c=scaffold(tmp_path);sp=spec.load(c.root);task=jload(c.spec('task.json'));task['status']='ready'
    sp['meta']['source']['doi']='fixture';sp['meta']['title']='synthetic fixture'
    cfg=dict(schema=1,source_pins=D.canonical(sp),source_locator='fixture',max_sites=2000,
             candidates=[dict(L=40,W=32,EF=.8,projected_cpuh=1)],
             account=dict(hard_cap_cpuh=200,spent_cpuh=50,reserve_cpuh=10,committed_cpuh=20))
    task['study']['screening']=cfg;jdump(c.spec('task.json'),task)
    return c,sp,task,cfg


def test_candidate_order_and_budget(tmp_path):
    c,sp,t,cfg=setup(tmp_path);cfg['free']=['EF'];cfg['freedom_basis']='test'
    cfg['candidates'].insert(0,dict(L=40,W=32,EF=.7,projected_cpuh=121))
    x=D.search(c,sp,cfg,t['study']['acceptance']);assert x['available_cpuh']==120
    assert [v['status'] for v in x['options']]==['OVER_BUDGET','EMPTY_RANGE'] and x['selected'] is None
    assert D.search(c,sp,cfg,dict(min_mean_G=1,max_clean_fraction=.25))['selected']['capacity']==9
    assert sp['targets']['energies']['EF']==.8


def test_pins_template_and_anchor(tmp_path):
    c,sp,t,cfg=setup(tmp_path)
    assert D.check_contract(sp,t,cfg)['dim']==2
    with pytest.raises(ValueError,match='template'):D.check_contract(spec.load(c.root),t,cfg)
    for k in ['units','basis','basis_factors','spinor_meaning','operators','tensor','params','axes','g','dim','terms','hoppings','crystal_geometry','fields']:
        wrong=copy.deepcopy(cfg);wrong['source_pins'][k]=['incompatible']
        with pytest.raises(ValueError,match=k):D.check_contract(sp,t,wrong)
    cfg['anchors']=[dict(metric='T_over_gN',definition='T_over_gN.clean_ballistic')]
    with pytest.raises(ValueError,match='anchor'):D.check_contract(sp,t,cfg)
    cfg['anchors'][0]['definition']='clean_limit.T_over_gN';D.check_contract(sp,t,cfg)


def test_no_unauthorized_change(tmp_path):
    c,sp,t,cfg=setup(tmp_path)
    for k in ('EF','W','L'):
        wrong=copy.deepcopy(cfg);wrong['candidates'][0][k]+=1
        with pytest.raises(ValueError,match='fixed'):D.search(c,sp,wrong,t['study']['acceptance'])
    with pytest.raises(ValueError):D.remaining(dict(cfg['account'],spent_cpuh=180))
    with pytest.raises(ValueError):D.remaining(dict(cfg['account'],spent_cpuh=float('nan')))


def test_no_approval_or_unsealed_no_production(tmp_path):
    c,sp,t,cfg=setup(tmp_path)
    with pytest.raises(ValueError,match='approve source'):D.prepare(c)
    with pytest.raises(ValueError,match='receipt'):D.verify_registration(c,sp)
    with pytest.raises(ValueError,match='unfrozen'):ensemble._run(c)
    assert not (c.results_dir/'ensemble.json').exists()


def test_reuse_planned_only_for_new_contract(tmp_path):
    c,sp,t,cfg=setup(tmp_path);schedule=study.plan_regime(c)
    assert schedule['ensembles'][-1]['file']=='results/ensemble.json'
    p=study.policy(c);assert not any('path' in e for e in study.protocol_errors(p,40))
    assert any('path' in e for e in study.protocol_errors(p,20))
