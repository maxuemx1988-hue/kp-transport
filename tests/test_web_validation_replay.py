"""Small real solver replay; oracle values never feed the current CASE solver."""
import copy
import json
from pathlib import Path
import sys
import numpy as np
import pytest
import yaml
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
from common import jdump,jload,sha_file,sha_obj
from init import scaffold
import ledger, model, spec as S, ensemble, stats, fullflow, pipeline, checks
import web_inputs
import web_validation as W
from test_web_validation import html


@pytest.fixture
def ready(tmp_path,monkeypatch,request):
    ctx=scaffold(tmp_path/'case')
    task=jload(ctx.spec('task.json'))
    task['status']='ready'
    task['study']['geometry']['mode']='explicit'
    task['model_routing']={'required':False,'pdf_required':False}
    task['assurance']={'schema':1,'diagnostics':False,'references':False,'runtime':False,'records':True,'statistics':False}
    task['study']['web_validation'].update(enabled=True,nconf=8,max_cases=12)
    task['study']['web_validation'].update(getattr(request,'param',{}).get('policy',{}))
    jdump(ctx.spec('task.json'),task)
    sp=yaml.safe_load(ctx.spec('model.yaml').read_text())
    sp['targets']['geometry']={'label':'base','L':4,'W':2,'transverse_bc':'open'}
    sp['targets']['w_grid']=[.1,.2]
    sp['targets']['ensemble'].update(nconf=8,seed=120)
    sp['targets']['solver']={'eta':1e-8,'backend':'rgf'}
    ctx.spec('model.yaml').write_text(yaml.safe_dump(sp,sort_keys=False))
    snapshot={'dataset_version':'fixture-v1','items':[{'entry_id':'fixture','url':W.PREFIX+'fixture',
        'page_sha256':'0'*64,'inputs_sha256':'1'*64,'input_parameters':[],
        'hamiltonian':'Fixture model input text. No held-out numbers.'}]}
    jdump(tmp_path/'input.json',snapshot)
    web_inputs.record(ctx,tmp_path/'input.json')
    budget=jload(ctx.spec('budget.json'));budget['estimate'].update(cpuh_per_config=.001,total_cpuh=100)
    # Tiny cap is applied after the base has been generated in this fixture,
    # before a fresh registered identity is frozen for validation.
    jdump(ctx.spec('budget.json'),budget)
    model.compile_model(S.load(ctx.root),ctx)
    # Real trusted numerical producer, with its raw sample records and seals.
    if 'budget_cap' in getattr(request,'param',{}):
        budget['estimate']['total_cpuh']=request.param['budget_cap'];jdump(ctx.spec('budget.json'),budget)
    ledger.append(ctx,'anchors',{'task_sha':sha_file(ctx.spec('task.json')),'budget_sha':sha_file(ctx.spec('budget.json'))})
    assert ensemble.run(ctx,jobs=1)[0]=='PASS'
    raw=jload(ctx.results_dir/'ensemble.json')
    jdump(ctx.results_dir/'stats.json',{'per_w':stats.per_w(raw),'sha_ensemble':sha_file(ctx.results_dir/'ensemble.json')})
    ledger.append(ctx,'stats',{'file':'results/stats.json'})
    assert fullflow.measurements(ctx)['available']
    api={'dataset_version':'fixture-v1','schema_version':'fixture-1','items':[{'entry_id':'fixture',
        'execution_protocol':{'shape':{'dims':2,'transport_axis':'x','boundary':'open','fixed_axes':[]},
                              'reported_evidence':{'nconf':1000}}}]}
    calls=[]
    def request(url,api=False):
        calls.append(url)
        return json.dumps(api_data).encode() if api else html()
    api_data=api
    monkeypatch.setattr(W,'_request',request)
    # Keep the real solver but avoid spawning worker processes for tiny matrices.
    original=W.E.run
    monkeypatch.setattr(W.E,'run',lambda ctx,**kw:original(ctx,jobs=1,**kw))
    return ctx,calls


def test_real_replay_uses_independent_seeds_preserves_base_and_audits_offline(ready,monkeypatch):
    ctx,calls=ready
    before={str(p.relative_to(ctx.root)):p.read_bytes() for folder in ('spec','build') for p in (ctx.root/folder).rglob('*') if p.is_file()}
    main=(ctx.results_dir/'ensemble.json').read_bytes()
    result=W.run(ctx)
    assert result['execution']=='COMPLETED'
    assert result['evaluation']['coverage']=={'listed':2,'executed':2,'comparable':0,'agreed':0}
    assert result['evaluation']['agreement']=='NOT_COMPARABLE'
    plan=jload(ctx.root/W.PLAN)
    assert [c['EF'] for c in plan['cases']]==[.8,.9]
    assert [c['geometry']['L'] for c in plan['cases']]==[4,6]
    base_seeds={s for a in jload(ctx.results_dir/'ensemble.json')['seeds'].values() for s in a}
    for item in result['ensembles'].values():
        replay=jload(ctx.root/item['file'])
        assert not base_seeds & {s for a in replay['seeds'].values() for s in a}
        assert replay['nconf']==8  # reported paper count is separate evidence
    assert (ctx.results_dir/'ensemble.json').read_bytes()==main
    assert all((ctx.root/name).read_bytes()==value for name,value in before.items())
    assert len(calls)==2
    monkeypatch.setattr(W,'_request',lambda *a,**k:pytest.fail('audit attempted network I/O'))
    assert W.verify_result(ctx)[0]=='PASS'
    assert W.verify_result(ctx)[2]['evaluation']==result['evaluation']
    # A mutable summary cannot launder a changed raw sample through an old seal.
    item=next(iter(result['ensembles'].values()));raw=jload(ctx.root/item['file'])
    raw['G']['0.100000'][0]+=1
    jdump(ctx.root/item['file'],raw)
    assert W.verify_result(ctx)[0]=='FAIL'


def test_resume_reuses_immutable_samples_and_numeric_summaries_cannot_be_forged(ready):
    ctx,_=ready
    one=W.run(ctx)
    digests={k:v['sha256'] for k,v in one['ensembles'].items()}
    two=W.run(ctx)
    assert {k:v['sha256'] for k,v in two['ensembles'].items()}==digests
    two['evaluation']['cases'][0]['rows'][0]['local']=999
    jdump(ctx.root/W.RESULT,two)
    ledger.append(ctx,'web_validation',{'file':W.RESULT})
    assert W.verify_result(ctx)[0]=='FAIL'


def test_no_web_fetch_before_complete_measurements(ready,monkeypatch):
    ctx,calls=ready
    (ctx.results_dir/'stats.json').unlink()
    with pytest.raises(ValueError,match='not ready'):W.prepare_plan(ctx)
    assert calls==[]


@pytest.mark.parametrize('mode,enabled,expected',[('derivation',True,False),('solver_validation',True,False),
    ('ucf',False,False),('ucf',True,True),('conductance_curve',True,True)])
def test_task_modes_and_enabled_flag_share_one_applicability_rule(ready,mode,enabled,expected):
    ctx,_=ready
    task=jload(ctx.spec('task.json'));task['mode']=mode;task['study']['web_validation']['enabled']=enabled
    jdump(ctx.spec('task.json'),task)
    assert W.policy(ctx)[1] is expected
    if not expected:
        assert checks.w2(ctx)[0]=='NOT_APPLICABLE'
        assert 'web_validate' not in fullflow.planned_phases(ctx)


def test_missing_size_is_explicit_coverage_not_fake_execution(ready,monkeypatch):
    ctx,_=ready
    raw=html().replace(b'system_size',b'unknown_size')
    api=json.dumps({'dataset_version':'fixture-v1','items':[{'entry_id':'fixture',
        'execution_protocol':{'shape':{'transport_axis':'x','boundary':'open'}}}]}).encode()
    monkeypatch.setattr(W,'_request',lambda url,api=False: api_raw if api else raw)
    api_raw=api
    out=W.run(ctx)
    assert out['evaluation']['coverage']['executed']==0
    assert all(c['reason']=='structured system_size missing' for c in out['evaluation']['cases'])
    assert W.verify_result(ctx)[0]=='INCOMPLETE'


def test_budget_caps_do_not_expand_for_web_replays(ready):
    ctx,_=ready
    # Spend the original cap with an auditable invocation instead of expanding
    # or rewriting the registered budget after seeing validation results.
    ledger.append(ctx,'ensemble',{'label':'prior-expense','run_wall_s':720000.,'wall_s':720000.})
    out=W.run(ctx)
    assert out['execution']=='BUDGET_EXHAUSTED' and out['ensembles']=={}
    assert W.verify_result(ctx)[0]=='INCOMPLETE'


def test_interval_width_and_energy_units_map_to_solver_full_width(ready):
    ctx,_=ready;sp=S.load(ctx.root)
    protocol={'shape':{'transport_axis':'x','boundary':'open','fixed_axes':[]}}
    c=W.source.parse(html(),False)[0]
    c['metadata']=c['metadata'].replace('U[-W/2,W/2]','U[-W,W]').replace('eV','meV')
    p=W._case_plan(ctx,c,protocol,8,sp)
    assert p['status']=='PLANNED'
    assert p['EF']==pytest.approx(.0008)
    assert p['w']==pytest.approx([.0002,.0004])


@pytest.mark.parametrize('ready',[{'policy':{'agreement_required':True}}],indirect=True)
def test_zero_reference_has_finite_absolute_margin_and_required_agreement_blocks(ready,monkeypatch):
    ctx,_=ready
    monkeypatch.setattr(W,'_binding',lambda *a:True)  # Separate binding identity is tested below.
    out=W.run(ctx)
    assert out['evaluation']['agreement']=='DISAGREE'
    zero=out['evaluation']['cases'][0]['rows'][0]
    assert zero['relative_residual'] is None and np.isfinite(zero['margin'])
    assert W.verify_result(ctx)[0]=='FAIL'
    assert W.iteration_evidence(ctx)['affected_gate']=='W2'


def test_physical_binding_requires_exact_descriptor_and_current_identity(ready):
    ctx,_=ready;case=W.source.parse(html(),False)[0]
    digest=sha_obj(W.source.domain(case));sp=S.load(ctx.root)
    identity={'params':S.parameters(sp),'basis':sp['basis'],'leads':S.leads_cfg(sp),
              'disorder':sp['targets']['disorder'],'transport_axis':sp['targets']['transport_axis'],'fields':sp.get('fields')}
    assert not W._binding(ctx,case,digest)
    task=jload(ctx.spec('task.json'))
    task['study']['web_validation']['bindings']={'first':{'basis':'fixture input-side reviewed protocol',
        'descriptor_sha256':digest,'physics_identity_sha256':sha_obj(identity)}}
    jdump(ctx.spec('task.json'),task)
    assert W._binding(ctx,case,digest)
    assert not W._binding(ctx,case,'0'*64)


def test_missing_plan_audit_is_readonly_and_never_fetches(ready,monkeypatch):
    ctx,_=ready
    W.run(ctx)
    (ctx.root/W.PLAN).unlink()
    prefix=(ctx.reports_dir/'ledger.jsonl').read_bytes()
    monkeypatch.setattr(W,'_request',lambda *a,**kw:pytest.fail('audit fetched missing evidence'))
    assert W.verify_result(ctx)[0]=='FAIL'
    assert (ctx.reports_dir/'ledger.jsonl').read_bytes()==prefix
    assert not (ctx.root/W.PLAN).exists()


def test_missing_reference_metric_prevents_strict_agreement(ready,monkeypatch):
    ctx,_=ready
    monkeypatch.setattr(W,'_binding',lambda *a:True)
    raw=html().replace(b'<td>0.3</td>',b'<td>NaN</td>',1)
    original=W._request
    monkeypatch.setattr(W,'_request',lambda url,api=False:original(url,api=True) if api else raw)
    result=W.run(ctx)
    rows=result['evaluation']['cases'][0]['rows']
    assert any(r.get('reason')=='declared reference metric is missing or nonfinite' for r in rows)
    assert result['evaluation']['cases'][0]['comparison']!='AGREE'


def test_legacy_child_policy_is_not_retroactively_required():
    assert W.config_errors({'study':{'web_validation':{'enabled':False}}})==[]
    assert W.config_errors({'study':{'web_validation':{'enabled':True}}})==[]
    assert W.config_errors({'study':{'web_validation':{'schema':1,'nconf':1}}})==[]
    assert W.config_errors({'study':{'web_validation':{'schema':1,'enabled':True,'nconf':1}}})


def test_web_validation_optional_and_skipped_when_no_web_reference_group(ready,monkeypatch,tmp_path):
    import task_contract
    ctx,calls=ready
    # 1. Default template has web_validation disabled (optional by default)
    fresh=scaffold(tmp_path/'fresh')
    assert jload(fresh.spec('task.json'))['study']['web_validation']['enabled'] is False
    # 2. Even if enabled=True in task.json, if no web reference snapshot/receipt is provided,
    # policy(ctx)[1] is False and the module is skipped directly with W2=NOT_APPLICABLE.
    (ctx.root/'sources/web-inputs-only.json').unlink()
    assert W.policy(ctx)[1] is False
    assert checks.w2(ctx)[0]=='NOT_APPLICABLE'
    assert 'web_validate' not in fullflow.planned_phases(ctx)
    assert W.run(ctx)['execution']=='NOT_REQUESTED'
    assert calls==[]


def test_mismatch_automatically_opens_bounded_review_without_parameter_fitting(ready,monkeypatch,tmp_path):
    import iterate,model_call,task_contract
    ctx,_=ready
    monkeypatch.setattr(W,'_binding',lambda *a:True)
    out=W.run(ctx)
    assert out['evaluation']['agreement']=='DISAGREE'
    frozen={p.name:p.read_bytes() for p in ctx.spec_dir.iterdir() if p.is_file()}
    monkeypatch.setattr(iterate,'_audit',lambda _:{'stage':'report','counts':{},'gates':[]})
    monkeypatch.setattr(task_contract,'completion',lambda *a:(True,[]))
    monkeypatch.setattr(pipeline,'_execute',lambda *a,**k:{'returncode':0})
    monkeypatch.setattr(model_call,'load_config',lambda _:{'base_url':'https://invalid.example',
        'api_key':'fixture-private','primary':'one','fallback':'two','timeout':1,'max_tokens':200})
    calls=[]
    def proposal(messages,*a,**kw):
        payload=json.loads(messages[-1]['content']);calls.append(payload)
        assert payload['evidence']['web_validation_diagnosis']['scope'].startswith('Test parser')
        assert 'reference' not in payload['evidence']['web_validation_diagnosis']
        return {'model':'one','content':json.dumps({'problem':'validation mismatch',
            'hypothesis':'either unit parser or finite sampling', 'expected_effect':'independent solver agrees or disagrees',
            'discriminator':'compare dense and sparse solvers at a fixed sample',
            'scope':'software diagnosis only','rollback':'preserve all physical inputs'})}
    monkeypatch.setattr(model_call,'call_model',proposal)
    original_auto=iterate.auto
    monkeypatch.setattr(iterate,'auto',lambda ctx,config_path=None:original_auto(ctx,work_root=tmp_path/'private'))
    event=pipeline.execute(ctx,'web_validate',0)
    assert event['validation_followup']['action']=='proposal_archived'
    assert len(calls)==1
    assert iterate.state(ctx)['start']['max_rounds']==3
    assert iterate.state(ctx)['pending']
    assert all((ctx.spec_dir/name).read_bytes()==raw for name,raw in frozen.items())
    # Pending and stopped evidence cannot initiate an unbounded new session.
    assert iterate.auto(ctx)['model_called'] is False


def test_restored_immutable_records_charge_only_missing_configurations(ready):
    ctx,_=ready
    result=W.run(ctx)
    plan=jload(ctx.root/W.PLAN)
    import staged_execution,ensemble_records
    # Simulate stage recovery: aggregate JSON/seals were not promoted, but
    # immutable records were recovered into the next execution stage.
    baseline=W._estimate(ctx,plan['cases'])
    for item in result['ensembles'].values():
        (ctx.root/item['file']).unlink()
    assert W._estimate(ctx,plan['cases'])['projected_hours']==0
    case=plan['cases'][0];g=case['geometry']
    geo=W.D.Geometry(g['label'],g['L'],g['W'],g['transverse_bc'],g['dims'],g['flux'])
    identity=ensemble.sample_identity(ctx,geo,case['EF'],case['label'],case['w'],case['nconf'],case['seed_base'])
    samples=ensemble.cached_samples(ctx,identity)
    assert len(samples)==case['nconf']*len(case['w'])
    generation=sha_obj({'schema':1,'identity':identity})
    (ctx.runs_dir/'ensembles'/generation/'samples'/'0-0.json').unlink()
    projection=W._estimate(ctx,plan['cases'])
    assert 0 < projection['projected_hours'] < .001*case['nconf']*len(case['w'])
    restored=W.run(ctx)
    assert restored['ensembles']
    assert W.verify_result(ctx)[0]=='PASS'


def test_zero_round_validation_stop_is_refused_and_existing_session_is_linked(ready,monkeypatch):
    import iterate
    ctx,_=ready
    monkeypatch.setattr(W,'_binding',lambda *a:True)
    W.run(ctx)
    monkeypatch.setattr(iterate,'_audit',lambda _:{'stage':'report','counts':{},'gates':[]})
    # Existing unrelated session gains a digest association without resetting limits.
    started=iterate.start(ctx)
    assert iterate.enter(ctx)['action']=='propose_or_stop'
    links=[e for e in ledger.entries(ctx) if e['kind']=='iteration_validation_link']
    assert len(links)==1 and links[0]['session_n']==started['n']
    note=ctx.root/'stop.json'
    jdump(note,dict(conclusion='stop',basis='fixture',remaining='mismatch',next_action='review'))
    with pytest.raises(ValueError,match='completed captured diagnosis'):
        iterate.stop(ctx,'cannot_attribute',note)
    assert W.verify_result(ctx)[0]=='INCOMPLETE'


def test_registered_budget_or_task_cannot_be_changed_for_replay(ready):
    ctx,_=ready
    budget=jload(ctx.spec('budget.json'));budget['estimate']['total_cpuh']*=2
    jdump(ctx.spec('budget.json'),budget)
    with pytest.raises(ValueError,match='changed after registration: budget'):
        W.prepare_plan(ctx)


def test_real_subprocess_stage_publishes_replay_seals_and_report_fields(ready,monkeypatch,tmp_path):
    import model_call,staged_execution,report,run_control
    ctx,_=ready
    monkeypatch.setattr(model_call,'load_config',lambda _:{'base_url':'https://invalid.example',
        'api_key':'private-fixture','primary':'one','fallback':'two','image_ocr':'ocr','image_ocr_fallback':'ocr2'})
    monkeypatch.setattr(pipeline,'private_dir',lambda ctx:tmp_path/'private')
    (tmp_path/'private').mkdir()
    monkeypatch.setattr(model_call,'call_model',lambda *a,**kw:{'model':'one','content':json.dumps({
        'action':'proceed','reason':'fixture','plan':'trusted scripts','checks':'sealed sample audit'})})
    pipeline.checkpoint(ctx,'source');pipeline.checkpoint(ctx,'design')
    decision=pipeline.checkpoint(ctx,'web_validate')
    prefix=(ctx.reports_dir/'ledger.jsonl').read_bytes()
    event=staged_execution.execute(ctx,'web_validate',decision['n'],pipeline.COMMANDS['web_validate'],timeout=60)
    assert event['returncode']==0
    assert (ctx.reports_dir/'ledger.jsonl').read_bytes().startswith(prefix)
    assert event['outputs']['results/web-validation.json']==sha_file(ctx.root/W.RESULT)
    assert not staged_execution.pending(ctx)
    assert W.verify_result(ctx)[0]=='PASS'
    result=jload(ctx.root/W.RESULT)
    assert all((ctx.root/item['file']).exists() for item in result['ensembles'].values())
    # Rendering follows the new result schema; obsolete JSON paths would fail P2.
    report.build(ctx)
    text=(ctx.reports_dir/'REPORT.md').read_text()
    assert 'Held-out webpage validation replay' in text


def test_repeated_diagnostic_clones_retain_records_without_self_recursion(ready,monkeypatch):
    import iterate
    from test_assurance import plan as diagnostic_plan
    ctx,_=ready
    W.run(ctx)
    monkeypatch.setattr(iterate,'_audit',lambda _:{'stage':'report','counts':{},'gates':[]})
    iterate.start(ctx);iterate.begin(ctx,diagnostic_plan(ctx))
    code="import sys; sys.path.insert(0,"+repr(str(Path(W.__file__).parent))+"); from common import Ctx; import web_validation as W; assert W.verify_result(Ctx())[0]=='PASS'"
    one=iterate.run_command(ctx,[sys.executable,'-c',code],diagnostic=True,timeout=30)
    two=iterate.run_command(ctx,[sys.executable,'-c',code],diagnostic=True,timeout=30)
    assert one['returncode']==two['returncode']==0
    assert iterate.verify(ctx)
    clone=ctx.root/two['execution_root']
    assert (clone/'runs/ensembles').exists()
    assert not (clone/two['execution_root']).exists()
    artifact=jload(ctx.root/two['artifact']['path'])
    assert not any(x.startswith('runs/diagnostics/') for x in artifact['output_hashes'])
