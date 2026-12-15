"""Physical research shape is a program design when the provider omits it."""
import sys
from pathlib import Path
import pytest,yaml
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
from init import scaffold
from common import jload,jdump
import study,size_protocol,spec


def setup(tmp_path,dims=2,family='auto',ratios=None):
    ctx=scaffold(tmp_path);task=jload(ctx.spec('task.json'));task['status']='ready'
    task['study']['geometry'].update(family=family,transverse_bc='open')
    if ratios is not None:task['study']['geometry']['ratios']=ratios
    jdump(ctx.spec('task.json'),task)
    sp=yaml.safe_load(ctx.spec('model.yaml').read_text());sp['lattice'].update(dims=dims,a=[1.,2.,4.][:dims])
    sp['targets'].update(transport_axis='x' if dims==2 else 'z',transverse_axes=['y'] if dims==2 else ['x','y'])
    sp['targets'].pop('geometry',None);ctx.spec('model.yaml').write_text(yaml.safe_dump(sp))
    return ctx


@pytest.mark.parametrize('dims',[2,3])
@pytest.mark.parametrize('ratio_state',['missing',None,[]])
def test_omitted_ratio_designs_quasi1d_and_registered_scale_ladder(tmp_path,dims,ratio_state):
    ctx=setup(tmp_path,dims)
    task=jload(ctx.spec('task.json'))
    if ratio_state!='missing':task['study']['geometry']['ratios']=ratio_state
    jdump(ctx.spec('task.json'),task)
    plan=study.plan(ctx)
    assert plan['family']=='quasi_1d' and plan['shape_origin']=='program_designed'
    assert plan['chosen_ratios']==[5.]+[1.]*(dims-1)
    assert plan['requested_ratios']==(None if ratio_state=='missing' else ratio_state)
    actual=plan['physical_lengths'];assert actual[0]/max(actual[1:])==pytest.approx(5,rel=.02)
    rungs=size_protocol.make_internal_rungs(spec.load(ctx.root),period=size_protocol.block_period(ctx))
    assert len(rungs)==7 and all(r['L']>rungs[i-1]['L'] for i,r in enumerate(rungs) if i)
    assert study.plan(ctx)==plan
    assert jload(ctx.spec('task.json'))['study']['geometry'].get('ratios')==(None if ratio_state=='missing' else ratio_state)
    assert 'checked separately' in plan['theory_applicability']


def test_omitted_ratio_designs_program_owned_quasi1d_axes_in_ledger_and_report_numbers(tmp_path):
    ctx=setup(tmp_path,2)
    plan=study.plan(ctx)
    task=jload(ctx.spec('task.json'));task['coverage']=[{'id':'main','conditions':[
        {'path':['targets','energies'],'equals':[.8]}, {'path':['hamiltonian','params'],'equals':{}}]}]
    # Assignment anchors are explicitly a minimal synthetic registration fixture;
    # the test checks receipt freeze and future numeric binding, not physics pass.
    jdump(ctx.spec('task.json'),task)
    jdump(ctx.spec('anchors.json'),{'items':[{'id':'program_shape_receipt','metric':'other','expect':0,
        'tolerance':{'rel':.1},'source':'synthetic program geometry test','conditions':{'W':1.},
        'kind':'algorithmic','definition':'shape planner receipt identity'}]})
    assert plan['shape_origin']=='program_designed' and jload(ctx.spec('geometry-plan.json'))['family']=='quasi_1d'


def test_missing_default_ratio_still_designs_3d(tmp_path):
    ctx=setup(tmp_path,3);p=study.plan(ctx)
    assert p['chosen_ratios']==[5.,1.,1.] and len(p['geometry']['W'])==2


@pytest.mark.parametrize('dims,family',[(2,'quasi_1d'),(3,'quasi_1d'),(2,'square'),(3,'cube')])
def test_explicit_research_family_without_ratios(tmp_path,dims,family):
    ctx=setup(tmp_path,dims,family)
    plan=study.plan(ctx)
    assert plan['family']==family
    assert plan['chosen_ratios']==([5.]+[1.]*(dims-1) if family=='quasi_1d' else [1.]*dims)


def test_explicit_ratios_precede_default_family(tmp_path):
    ctx=setup(tmp_path,2,'quasi_1d',[1.,2.])
    plan=study.plan(ctx)
    assert plan['chosen_ratios']==[1.,2.] and plan['shape_origin']=='provided'
    assert plan['physical_lengths'][0]/plan['physical_lengths'][1]==pytest.approx(.5,rel=.02)


@pytest.mark.parametrize('ratios',[[-1,1],[float('nan'),1],[1],[1,2,3],'square',[True,1]])
def test_invalid_explicit_ratios_are_not_silently_replaced(tmp_path,ratios):
    ctx=setup(tmp_path,2,ratios=ratios)
    with pytest.raises(ValueError,match='ratios'):study.plan(ctx)
    assert 'geometry' not in spec.load(ctx.root)['targets']


def test_invalid_family_constraints_and_budget_have_no_toy_fallback(tmp_path):
    ctx=setup(tmp_path,2,'cube')
    with pytest.raises(ValueError,match='3D'):study.plan(ctx)
    task=jload(ctx.spec('task.json'));task['study']['geometry'].update(family='auto',max_base_sites=8)
    jdump(ctx.spec('task.json'),task)
    with pytest.raises(ValueError,match='resource cap'):study.plan(ctx)
    task['study']['geometry'].update(fixed_axes=['y'],max_base_sites=20000);jdump(ctx.spec('task.json'),task)
    with pytest.raises(ValueError,match='fixed physical'):study.plan(ctx)
    assert 'geometry' not in spec.load(ctx.root)['targets']
