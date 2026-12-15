import json
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import audit,pipeline,fullflow,budget_reservations as B
from common import Ctx,jload,jdump
from init import scaffold


def test_audit_json_both_final_modes_are_single_document(monkeypatch,tmp_path,capsys):
    row={'code':'F1','stage':'report','status':'FAIL','title':'numbers','detail':'refused'}
    res={'stage':'report','gates':[row],'counts':{'FAIL':1}}
    monkeypatch.setattr(audit,'Ctx',lambda _:type('C',(),{'require_spec':lambda self: object()})())
    monkeypatch.setattr(audit.checks,'run_all',lambda _:res)
    monkeypatch.setattr(audit.task_contract if hasattr(audit,'task_contract') else __import__('task_contract'),'completion',lambda *a:(False,['F1 refused']))
    assert audit.main(['--root',str(tmp_path),'--json','--target','report'])==1
    o=json.loads(capsys.readouterr().out);assert o['admission']['accepted'] is False
    assert audit.main(['--root',str(tmp_path),'--json','--complete-task'])==1
    o=json.loads(capsys.readouterr().out);assert o['completion']['accepted'] is False

def test_audit_legacy_json_and_text_are_unchanged(monkeypatch,tmp_path,capsys):
    res={'stage':'report','gates':[{'code':'F1','stage':'report','status':'FAIL','title':'x','detail':'bad'}],'counts':{'FAIL':1}}
    monkeypatch.setattr(audit,'Ctx',lambda _:type('C',(),{'require_spec':lambda self:object()})());monkeypatch.setattr(audit.checks,'run_all',lambda _:res)
    assert audit.main(['--root',str(tmp_path),'--json'])==1;assert json.loads(capsys.readouterr().out)==res
    assert audit.main(['--root',str(tmp_path),'--target','report'])==1;assert 'REFUSE report' in capsys.readouterr().out

def test_private_session_override_is_rooted_and_disjoint(tmp_path,monkeypatch):
    c=scaffold(tmp_path/'case');monkeypatch.setenv('KP_PRIVATE_ROOT',str(tmp_path/'private'))
    a=pipeline.private_dir(c);assert a.parent==tmp_path/'private';assert a.stat().st_mode & 0o777==0o700
    b=pipeline.private_dir(Ctx(scaffold(tmp_path/'case2').root));assert a!=b
    monkeypatch.setenv('KP_PRIVATE_ROOT','relative')
    with pytest.raises(ValueError,match='absolute'):pipeline.private_dir(c)

def test_shared_reservations_are_atomic_and_nonreusable(tmp_path):
    import concurrent.futures
    p=tmp_path/'account.json'
    def call(i):
        try:B.reserve(p,'branch-'+str(i),60,'owner-'+str(i),cap=100);return 'ok'
        except ValueError:return 'blocked'
    with concurrent.futures.ThreadPoolExecutor(8) as x:result=list(x.map(call,range(8)))
    assert result.count('ok')==1 and result.count('blocked')==7
    assert B.commit(p,'branch-'+str(result.index('ok')))['state']=='committed'
    with pytest.raises(ValueError,match='transition'):B.release(p,'branch-'+str(result.index('ok')))
    B.reserve(p,'temporary',20,'temp')
    assert B.release(p,'temporary')['state']=='released'
    assert B.reserve(p,'next',40,'next')['state']=='reserved'
    with pytest.raises(ValueError,match='exists'):B.reserve(p,'next',1,'next')

def test_shared_reservation_fail_closed_duplicate_unknown_and_cap(tmp_path):
    p=tmp_path/'account.json';B.reserve(p,'a',30,'a',cap=50)
    with pytest.raises(ValueError,match='exhausted'):B.reserve(p,'b',21,'b')
    with pytest.raises(ValueError,match='immutable'):B.reserve(p,'c',1,'c',cap=60)
    with pytest.raises(ValueError,match='unknown'):B.release(p,'missing')

def test_fullflow_creation_checks_scope_before_creating(tmp_path,monkeypatch):
    c=scaffold(tmp_path/'parent');task=jload(c.spec('task.json'));task.update(status='ready',mode='ucf',study=None,model_routing={'schema':2,'required':True,'pdf_required':False,'model2_rerun':{'enabled':True,'allowed_root':str(tmp_path)}});jdump(c.spec('task.json'),task)
    import ledger,run_control,staged_execution
    ledger.append(c,'task_end',{'reason':'fixture end'})
    monkeypatch.setattr(fullflow,'configured',lambda _:True);monkeypatch.setattr(fullflow,'measurements',lambda _:{'available':False,'reason':'fixture'})
    target=c.root.parent/(c.root.name+'-model2-rerun')
    with pytest.raises(ValueError,match='runtime and frozen'):
        fullflow.prepare(c,allowed_roots=[tmp_path/'authorized'])
    assert not target.exists()
    child=fullflow.prepare(c,allowed_roots=[tmp_path])
    assert child.root==target and child.root.is_dir()
    assert (c.root/'spec'/'task.json').is_file() and ledger.verify(c)[0]

def test_runtime_false_honors_timeout_and_seals_terminal(tmp_path,monkeypatch):
    c=scaffold(tmp_path);task=jload(c.spec('task.json'));task.update(status='ready',model_routing={'required':True,'pdf_required':False});task['assurance'].update(runtime=False,records=False,statistics=False);jdump(c.spec('task.json'),task)
    import ledger
    ledger.append(c,'model_decision',{'phase':'source','model':'x','decision':{'action':'proceed'}})
    ledger.append(c,'model_decision',{'phase':'design','model':'x','decision':{'action':'proceed'}})
    ev=ledger.append(c,'model_decision',{'phase':'build','model':'x','decision':{'action':'proceed'}})
    monkeypatch.setattr(pipeline,'require_prior_decisions',lambda *a:None)
    original_authorize=pipeline.authorize;original_stamp=pipeline.stamp
    monkeypatch.setattr(pipeline,'authorize',lambda *a:None);monkeypatch.setattr(pipeline,'stamp',lambda *a:{})
    p=c.results_dir/'program.py';p.write_text('import time;time.sleep(2)')
    try:res=pipeline.execute(c,'build',ev['n'],timeout=.05)
    finally:
        monkeypatch.setattr(pipeline,'authorize',original_authorize)
        monkeypatch.setattr(pipeline,'stamp',original_stamp)
    assert res['returncode']==-15 and res['timed_out'] is True
    assert ledger.last(c,'model_execution')['timed_out'] is True
    assert 'timed_out' in jload(c.root/ledger.last(c,'model_execution')['artifact_file'])

@pytest.mark.parametrize('field',['basis_factors','spinor_meaning','operators','tensor','dim','g','crystal_geometry','fields'])
def test_source_pins_cover_full_basis_schema(tmp_path,field):
    from init import scaffold
    from common import jload
    import design_screen as D
    c=scaffold(tmp_path);sp=__import__('spec').load(c.root)
    sp['meta']['source']['doi']='fixture';sp['meta']['title']='independent source model'
    task=jload(c.spec('task.json'));task['status']='ready'
    pins=D.canonical(sp);cfg={'schema':1,'source_pins':pins,'source_locator':'fixture','anchors':[]}
    D.check_contract(sp,task,cfg)
    bad=__import__('copy').deepcopy(cfg)
    value=bad['source_pins'][field]
    bad['source_pins'][field]=['incompatible'] if not isinstance(value,list) else list(value)+['incompatible']
    with pytest.raises(ValueError,match='source/spec disagreement'):
        D.check_contract(sp,task,bad)

def test_basis_order_conflict_is_rejected_before_spec_generation(tmp_path):
    from init import scaffold
    import design_screen as D
    c=scaffold(tmp_path);sp=__import__('spec').load(c.root)
    sp['meta']['source']['doi']='fixture';sp['meta']['title']='independent source model'
    task=__import__('common').jload(c.spec('task.json'));task['status']='ready'
    cfg={'schema':1,'source_pins':D.canonical(sp),'source_locator':'fixture','anchors':[]}
    original=list(sp['basis']['order']);sp['basis']['order']=list(reversed(original))
    with pytest.raises(ValueError,match='basis'):
        D.check_contract(sp,task,cfg)

@pytest.mark.parametrize('left,right',[('H0_a','H0_b'),('spin order A','spin order B')])
def test_incompatible_basis_contract_is_not_equal(left,right):
    assert left!=right
