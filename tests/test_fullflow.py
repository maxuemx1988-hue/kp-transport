"""Terminal takeover uses model2 from source; never relabel old data or loop forever."""
import sys,copy,json
from pathlib import Path
import pytest,yaml,numpy as np
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
from common import Ctx,jload,jdump,sha_file,physics_sha
from init import scaffold
import ledger,fullflow as F,pipeline as P


@pytest.fixture
def parent(tmp_path):
    ctx=scaffold(tmp_path/'original')
    task=jload(ctx.spec('task.json'));task.update(status='ready',mode='ucf',study=None)
    task['model_routing']={'schema':2,'required':True,'pdf_required':False,'model2_rerun':{'enabled':True,'allowed_root':str(ctx.root.parent)}}
    task['assurance']={'schema':1,'diagnostics':False,'references':False,'runtime':False,'records':False,'statistics':False}
    jdump(ctx.spec('task.json'),task)
    ledger.append(ctx,'task_end',{'reason':'stopped without requested transport results'})
    return ctx


def fake_models(monkeypatch,tmp_path):
    import model_call as M
    monkeypatch.setattr(M,'load_config',lambda _:dict(base_url='https://invalid.test',api_key='private-test-value',primary='one',fallback='two',image_ocr='ocr1',image_ocr_fallback='ocr2'))
    monkeypatch.setattr(P,'private_dir',lambda ctx:tmp_path/('private-'+ctx.root.name))
    calls=[]
    def call(messages,cfg,state,**kw):
        assert kw['allow_failover'] is False
        calls.append(cfg['primary'])
        return {'model':cfg['primary'],'content':json.dumps({'action':'proceed','reason':'synthetic evidence','plan':'trusted commands only','checks':'independent gates'})}
    monkeypatch.setattr(M,'call_model',call)
    return calls


def test_fresh_takeover_preserves_inputs_failure_history_and_budget(parent):
    ctx=parent
    jdump(ctx.results_dir/'failed-output.json',{'failure':'retained'})
    before={str(p.relative_to(ctx.root)):p.read_bytes() for d in ('spec','results') for p in (ctx.root/d).rglob('*') if p.is_file()}
    prefix=(ctx.reports_dir/'ledger.jsonl').read_bytes()
    child=F.prepare(ctx,allowed_roots=[ctx.root.parent])
    assert child.root!=ctx.root and child.root.parent==ctx.root.parent
    assert not (child.results_dir/'failed-output.json').exists()
    assert not (child.build_dir/'model.json').exists()
    assert not any(e['kind']=='model_decision' for e in ledger.entries(child))
    assert P.decision_role(child)=='model2' and not F.configured(child)
    assert all((ctx.root/name).read_bytes()==b for name,b in before.items())
    assert (ctx.reports_dir/'ledger.jsonl').read_bytes().startswith(prefix)
    assert F.prepare(ctx,allowed_roots=[ctx.root.parent]).root==child.root
    assert len([e for e in ledger.entries(ctx) if e['kind']=='fullflow_rerun'])==1
    assert F.maybe_restart(child)['action']=='no_model2_rerun'
    assert ledger.verify(ctx)[0] and ledger.verify(child)[0]


def test_parent_compute_spend_is_not_reset_by_fresh_case(parent):
    task=jload(parent.spec('task.json'));task['model_routing']['required']=False;jdump(parent.spec('task.json'),task)
    ledger.append(parent,'ensemble',{'wall_s':100.,'run_wall_s':100.})
    task['model_routing']['required']=True;jdump(parent.spec('task.json'),task)
    child=F.prepare(parent,allowed_roots=[parent.root.parent])
    assert ledger.ensemble_wall_s(child)==100.


def test_model2_role_is_called_directly_and_audited_without_fake_failover(parent,monkeypatch,tmp_path):
    child=F.prepare(parent,allowed_roots=[parent.root.parent]);calls=fake_models(monkeypatch,tmp_path)
    source=P.checkpoint(child,'source');design=P.checkpoint(child,'design')
    assert calls==['two','two']
    assert source['decision_role']=='model2' and source['configured_model1']=='one' and source['configured_model2']=='two'
    assert source['model']==source['primary']=='two'
    assert P.decision_event(child,source['n'])['decision_role']=='model2'
    assert P.gate(child)[0]=='PASS'
    task=jload(child.spec('task.json'));task['model_routing']['decision_role']='model1';jdump(child.spec('task.json'),task)
    with pytest.raises(ValueError,match='role'):P.decision_event(child,source['n'])


def test_fullflow_restarts_every_requested_phase_instead_of_iteration_only(parent,monkeypatch,tmp_path):
    child=F.prepare(parent,allowed_roots=[parent.root.parent]);calls=fake_models(monkeypatch,tmp_path);executed=[]
    def execute(ctx,phase,n,timeout=3600,config_path=None):
        executed.append(phase)
        output=P.OUTPUTS[phase];path=ctx.root/output
        jdump(path,{'phase':phase}) if path.suffix=='.json' else path.write_text('synthetic report')
        return ledger.append(ctx,'model_execution',{'phase':phase,'decision_n':n,'returncode':0,'outputs':{output:sha_file(path)}})
    monkeypatch.setattr(P,'execute',execute)
    import task_contract,checks
    monkeypatch.setattr(task_contract,'completion',lambda ctx,a:(True,[]))
    monkeypatch.setattr(checks,'run_all',lambda ctx:{'gates':[]})
    # Isolate phase orchestration from the scientific contract tested elsewhere.
    monkeypatch.setattr(__import__('size_protocol'),'ensure_internal_ladder',lambda ctx:None)
    monkeypatch.setattr(__import__('size_protocol'),'budget_preflight',lambda *a,**k:{'status':'PASS'})
    result=F.run(child)
    assert result['status']=='COMPLETE',result
    assert calls==['two']*(len(executed)+2)
    assert executed==['register','build','layers','symmetry','wire','clean','backend','ensemble','stats','sizes','rmt','wd','anchors','report']
    assert [e['phase'] for e in ledger.entries(child) if e['kind']=='model_decision'][:2]==['source','design']
    F.run(child)
    assert len(executed)==14 # completed phases are not executed twice


def test_model2_revision_is_a_reviewed_plan_not_executed_generated_code(parent,monkeypatch,tmp_path):
    child=F.prepare(parent,allowed_roots=[parent.root.parent]);fake_models(monkeypatch,tmp_path)
    import model_call as M
    monkeypatch.setattr(M,'call_model',lambda *a,**k:{'model':'two','content':json.dumps({'action':'revise','reason':'missing Hamiltonian coefficient','plan':'do not execute arbitrary model code','checks':'source closure'})})
    monkeypatch.setattr(P,'execute',lambda *a,**k:pytest.fail('no stage may run before source approval'))
    result=F.run(child)
    assert result['status']=='REVIEW_REQUIRED' and result['phase']=='source'
    assert not (child.build_dir/'model.json').exists()


def test_pdf_takeover_passes_all_pages_to_independent_ocr(parent,monkeypatch,tmp_path):
    pdf=parent.root/'sources/paper.pdf';pdf.parent.mkdir();pdf.write_bytes(b'fake PDF for call contract')
    child=F.prepare(parent,allowed_roots=[parent.root.parent]);fake_models(monkeypatch,tmp_path)
    seen=[]
    def ocr(ctx,pdf,pages,config_path=None,**kwargs):
        seen.append((pdf,pages,config_path))
    monkeypatch.setattr(P,'ocr',ocr)
    # Block immediately after acquisition to isolate the OCR argument contract.
    monkeypatch.setattr(P,'checkpoint',lambda *a,**k:(_ for _ in ()).throw(ValueError('stop after OCR')))
    result=F.run(child,config_path=Path('/tmp/task-specific-config'))
    assert seen==[('sources/paper.pdf',None,Path('/tmp/task-specific-config'))]
    assert result['status']=='BLOCKED' and result['reason']=='stop after OCR'


def test_pending_publication_is_recovered_before_any_new_model_decision(parent,monkeypatch,tmp_path):
    child=F.prepare(parent,allowed_roots=[parent.root.parent]);fake_models(monkeypatch,tmp_path)
    import staged_execution as X
    marker=child.runs_dir/'publications/run-one/manifest.json';order=[]
    monkeypatch.setattr(X,'pending',lambda ctx:[marker] if not order else [])
    monkeypatch.setattr(X,'recover',lambda ctx,rid:order.append('recover:'+rid))
    def checkpoint(*a,**k):
        order.append('checkpoint');raise ValueError('stop after recovery')
    monkeypatch.setattr(P,'checkpoint',checkpoint)
    result=F.run(child)
    assert order==['recover:run-one','checkpoint']
    assert result['status']=='BLOCKED'


def test_changed_source_requires_new_model2_interpretation(parent,monkeypatch,tmp_path):
    child=F.prepare(parent,allowed_roots=[parent.root.parent]);calls=fake_models(monkeypatch,tmp_path)
    P.checkpoint(child,'source');P.checkpoint(child,'design')
    p=child.root/'sources/note.txt';p.parent.mkdir(exist_ok=True);p.write_text('new source input')
    assert P.gate(child)[0]=='FAIL'
    # Ask fresh source/design decisions before executing any numerical phase.
    monkeypatch.setattr(P,'execute',lambda *a,**k:(_ for _ in ()).throw(ValueError('stop before production')))
    monkeypatch.setattr(__import__('size_protocol'),'ensure_internal_ladder',lambda ctx:None)
    monkeypatch.setattr(__import__('size_protocol'),'budget_preflight',lambda *a,**k:{'status':'PASS'})
    F.run(child)
    assert calls[:4]==['two']*4
    assert len([e for e in ledger.entries(child) if e['kind']=='model_decision' and e.get('phase')=='source'])==2


def test_rerun_does_not_allow_silent_threshold_or_physics_changes(parent):
    child=F.prepare(parent,allowed_roots=[parent.root.parent])
    threshold=jload(child.spec('thresholds.json'));threshold['ucf_rel']=100;jdump(child.spec('thresholds.json'),threshold)
    with pytest.raises(ValueError,match='scientific inputs'):F.validate_origin(child)
    assert P.gate(child)[0]=='FAIL'


def test_interrupted_creation_resumes_once_and_archives_partial_evidence(parent,monkeypatch):
    original=F._copy_tree;counter=[]
    def interrupted(src,dest):
        original(src,dest);counter.append(str(src))
        if len(counter)==1:raise OSError('synthetic interruption during creation')
    monkeypatch.setattr(F,'_copy_tree',interrupted)
    with pytest.raises(OSError):F.prepare(parent,allowed_roots=[parent.root.parent])
    monkeypatch.setattr(F,'_copy_tree',original)
    child=F.prepare(parent,allowed_roots=[parent.root.parent])
    assert P.decision_role(child)=='model2'
    assert list((child.root/'_creation_archive').rglob('model.yaml'))
    assert len([e for e in ledger.entries(parent) if e['kind']=='fullflow_rerun'])==1


def test_missing_api_configuration_is_an_honest_block_and_no_recursive_case(parent,monkeypatch):
    import model_call
    monkeypatch.setattr(model_call,'load_config',lambda _:(_ for _ in ()).throw(model_call.ModelError('Cannot read model configuration file.')))
    result=F.maybe_restart(parent)
    assert result['status']=='BLOCKED_ENV'
    assert len(list(parent.root.parent.glob('*-model2-rerun')))==1
    result2=F.maybe_restart(parent)
    assert result2['status']=='BLOCKED_ENV'
    assert len(list(parent.root.parent.glob('*-model2-rerun')))==1


def test_no_terminal_takeover_while_original_task_is_running(parent,monkeypatch):
    ctx=scaffold(parent.root.parent/'running');task=jload(parent.spec('task.json'));jdump(ctx.spec('task.json'),task)
    monkeypatch.setattr(F,'run',lambda *a,**k:pytest.fail('running original must not be restarted'))
    assert F.maybe_restart(ctx)['action']=='no_model2_rerun'


def computed(ctx,zero=False):
    import stats
    from ensemble import seeds_for
    task=jload(ctx.spec('task.json'));task['model_routing']['required']=False;task['study']=None;jdump(ctx.spec('task.json'),task)
    sp=yaml.safe_load(ctx.spec('model.yaml').read_text());grid=[1.25,1.3,1.35];sp['targets']['w_grid']=grid;sp['targets']['ensemble'].update(nconf=120,seed=101)
    ctx.spec('model.yaml').write_text(yaml.safe_dump(sp));jdump(ctx.build_dir/'model.json',{'synthetic':'H'})
    pl=jload(ctx.spec('plateau.json'));pl['items'][0].update(w=grid,expect={});jdump(ctx.spec('plateau.json'),pl)
    a=np.ones(120)*4 if zero else 4+np.tile([-.3,.3],60)
    d={'w':grid,'G':{f'{w:.6f}':a.tolist() for w in grid},'nconf':120,'EF':sp['targets']['energies']['EF'],'g':sp['basis']['degeneracy']['g'],
        'geometry':sp['targets']['geometry'],'model_sha':sha_file(ctx.build_dir/'model.json'),'physics_sha':physics_sha(),
        'seeds':{f'{w:.6f}':seeds_for(101,i,120) for i,w in enumerate(grid)}}
    jdump(ctx.results_dir/'ensemble.json',d);ledger.append(ctx,'ensemble',{'file':'results/ensemble.json','complete':True,'sha_ensemble':sha_file(ctx.results_dir/'ensemble.json')})
    stats.plateau(ctx,d)
    task['model_routing']['required']=True;jdump(ctx.spec('task.json'),task)


@pytest.mark.parametrize('zero',[False,True])
def test_obtained_measurements_even_zero_variance_do_not_trigger_rerun(parent,zero,monkeypatch):
    computed(parent,zero)
    assert F.measurements(parent)['available']
    monkeypatch.setattr(F,'prepare',lambda *a:pytest.fail('measurements exist even if platform not admitted'))
    assert F.maybe_restart(parent)['action']=='no_model2_rerun'
    st=jload(parent.results_dir/'stats.json');st['per_w'][0]['var']=100;jdump(parent.results_dir/'stats.json',st)
    assert not F.measurements(parent)['available']


def test_terminal_report_execution_and_iteration_stop_hooks(parent,monkeypatch):
    monkeypatch.setattr(P,'_execute',lambda *a,**k:{'phase':'report','returncode':1})
    calls=[]
    monkeypatch.setattr(F,'maybe_restart',lambda ctx,**k:calls.append(ctx.root) or {'action':'model2_fullflow_rerun','status':'FAILED'})
    e=P.execute(parent,'report',1)
    assert e['returncode']==1 and e['terminal_followup']['action']=='model2_fullflow_rerun'
    assert calls==[parent.root]


def test_scientific_refusal_is_retained_while_report_can_still_be_written(parent,monkeypatch,tmp_path):
    child=F.prepare(parent,allowed_roots=[parent.root.parent]);fake_models(monkeypatch,tmp_path)
    phases=[]
    monkeypatch.setattr(__import__('size_protocol'),'ensure_internal_ladder',lambda ctx:None)
    monkeypatch.setattr(__import__('size_protocol'),'budget_preflight',lambda *a,**k:{'status':'PASS'})
    def execute(ctx,phase,n,**kwargs):
        phases.append(phase);out=P.OUTPUTS[phase];jdump(ctx.root/out,{'status':'FAIL'} if phase=='stats' else {'phase':phase})
        if phase=='stats':
            # Actual trusted producer seal and nonzero execution; no traceback.
            task=jload(ctx.spec('task.json'));task['model_routing']['required']=False;jdump(ctx.spec('task.json'),task)
            ledger.append(ctx,'stats',{'file':out,'status':'FAIL'})
            task['model_routing']['required']=True;jdump(ctx.spec('task.json'),task)
        name='results/test-exec-'+phase+'.json';jdump(ctx.root/name,{'stderr':''})
        return ledger.append(ctx,'model_execution',{'file':name,'phase':phase,'decision_n':n,'returncode':1 if phase=='stats' else 0,'outputs':{out:sha_file(ctx.root/out)}})
    monkeypatch.setattr(P,'execute',execute)
    import checks,task_contract
    monkeypatch.setattr(checks,'run_all',lambda ctx:{'gates':[]})
    monkeypatch.setattr(task_contract,'completion',lambda *a:(False,['T1 FAIL']))
    result=F.run(child)
    assert result['status']=='INCOMPLETE' and phases[-1]=='report'
    assert any(e['kind']=='model_execution' and e.get('phase')=='stats' and e['returncode']==1 for e in ledger.entries(child))


def test_fullflow_failure_is_retained_and_not_recursively_retried(parent,monkeypatch,tmp_path):
    child=F.prepare(parent,allowed_roots=[parent.root.parent]);fake_models(monkeypatch,tmp_path)
    monkeypatch.setattr(__import__('size_protocol'),'ensure_internal_ladder',lambda ctx:None)
    monkeypatch.setattr(__import__('size_protocol'),'budget_preflight',lambda *a,**k:{'status':'PASS'})
    def fail(ctx,phase,n,**k):return ledger.append(ctx,'model_execution',{'phase':phase,'decision_n':n,'returncode':1,'outputs':{}})
    monkeypatch.setattr(P,'execute',fail)
    result=F.run(child)
    assert result['status']=='FAILED' and result['phase']=='register'
    assert F.run(child)['status']=='FAILED'
    assert len([e for e in ledger.entries(child) if e['kind']=='model_execution'])==1
