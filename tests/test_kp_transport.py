"""Controller regression tests use isolated protocol stubs, never provider traffic."""
import json,sys,time
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import kp_transport as K
from common import jload
from init import scaffold
@pytest.fixture
def ctx(tmp_path):return scaffold(tmp_path/'case')
def args(until='report'):
 return SimpleNamespace(until=until,wall_hours=24.,phase_timeout=30.,context=None,config=Path('unused'),max_tokens=1024)
@pytest.fixture
def harness(ctx,monkeypatch):
 done={};approvals=set();calls=[];reviews=[]
 monkeypatch.setattr(K,'preflight',lambda _:[])
 monkeypatch.setattr(K,'phases',lambda _:['source','design','register','build','ensemble','stats','report'])
 monkeypatch.setattr(K.pipeline,'pdf_required',lambda _:False)
 monkeypatch.setattr(K,'artifacts',lambda _,phase:done.get(phase))
 monkeypatch.setattr(K,'approved',lambda _,phase:{'n':10,'decision':{'action':'proceed'}} if phase in approvals else None)
 def checkpoint(_,phase,**kw):
  reviews.append(phase);approvals.add(phase)
  return {'n':len(reviews),'decision':{'action':'proceed'}}
 def execute(_,phase,n,timeout):
  calls.append(phase);done[phase]={'returncode':0,'outputs':{}};return done[phase]
 monkeypatch.setattr(K.pipeline,'checkpoint',checkpoint)
 monkeypatch.setattr(K,'execute',execute)
 monkeypatch.setattr(K,'final_audits',lambda _:dict(admission={'accepted':True},completion={'accepted':True}))
 return done,approvals,calls,reviews

def test_complete_requires_both_audits(ctx,harness):
 done,approvals,calls,reviews=harness
 assert K.run(ctx,args())['state']=='COMPLETE'
 assert calls==['register','build','ensemble','stats','report']
 before=list(calls)
 assert K.run(ctx,args())['state']=='COMPLETE'
 assert calls==before
@pytest.mark.parametrize('key',['admission','completion'])
def test_gate_refusal_is_not_complete(ctx,harness,monkeypatch,key):
 r={'admission':{'accepted':True},'completion':{'accepted':True}};r[key]['accepted']=False
 monkeypatch.setattr(K,'final_audits',lambda _:r)
 assert K.run(ctx,args())['state']=='REPORT_REJECTED'
def test_empty_success_does_not_advance(ctx,harness,monkeypatch):
 done,ap,calls,reviews=harness
 def empty(_,phase,n,timeout):
  if phase!='ensemble':done[phase]={'returncode':0}
  return {'returncode':0}
 monkeypatch.setattr(K,'execute',empty)
 out=K.run(ctx,args())
 assert out['state']=='EXECUTION_FAILED' and out['phase']=='ensemble'
 assert 'stats' not in reviews

def test_interrupted_stage_resumes_without_redo(ctx,harness,monkeypatch):
 done,ap,calls,reviews=harness;original=K.execute
 def crash(c,phase,n,timeout):
  if phase=='ensemble':raise OSError('interrupted')
  return original(c,phase,n,timeout)
 monkeypatch.setattr(K,'execute',crash)
 with pytest.raises(OSError):K.run(ctx,args())
 first=jload(K.state_path(ctx))['started_at'];snapshot=list(calls)
 monkeypatch.setattr(K,'execute',original)
 assert K.run(ctx,args())['state']=='COMPLETE'
 assert calls[:len(snapshot)]==snapshot
 assert calls.count('build')==1 and calls.count('register')==1
 assert jload(K.state_path(ctx))['started_at']==first

def test_input_block_precedes_model_request(ctx,harness,monkeypatch):
 monkeypatch.setattr(K,'preflight',lambda _:['missing input'])
 assert K.run(ctx,args())['state']=='BLOCKED_INPUT'
 assert not harness[3]
def test_source_revision_stops_without_compilation(ctx,harness,monkeypatch):
 monkeypatch.setattr(K.pipeline,'checkpoint',lambda *a,**kw:{'n':1,'decision':{'action':'revise','reason':'source unresolved'}})
 assert K.run(ctx,args())['state']=='REVIEW_REQUIRED'
 assert not harness[2]
def test_verified_prefix_is_read_only_while_producer_runs(ctx,harness):
 assert K.run(ctx,args('stats'))['state']=='TARGET_REACHED'
 before=K.state_path(ctx).read_bytes();calls=list(harness[2])
 with K.run_control.lease(ctx.root):
  out=K.run(ctx,args('stats'))
  assert out['read_only'] and out['state']=='TARGET_REACHED'
  assert K.run(ctx,args())['state']=='BUSY'
 assert K.state_path(ctx).read_bytes()==before and harness[2]==calls

def test_detached_duplicate_is_refused(ctx):
 with K.run_control.lease(ctx.root,'workflow'):assert K.background(ctx,args())['state']=='BUSY'
def test_status_does_not_create_lock_files(ctx):
 paths=list((ctx.runs_dir/'locks').glob('*'));K.status(ctx)
 assert paths==list((ctx.runs_dir/'locks').glob('*'))
def test_deadline_is_not_reset(ctx,harness):
 K.record(ctx,'INTERRUPTED',started_at=time.time()-25*3600)
 assert K.run(ctx,args())['state']=='INTERRUPTED' and not harness[3]
def test_partial_target_never_claims_task_complete(ctx,harness):
 assert K.run(ctx,args('ensemble'))['state']=='TARGET_REACHED'
 assert 'report' not in harness[2]
def test_missing_root_returns_structured_failure(tmp_path,capsys):
 assert K.main(['status','--root',str(tmp_path/'missing'),'--json'])==4
 assert json.loads(capsys.readouterr().out)['state']=='BLOCKED_INPUT'
def test_broken_ledger_cannot_pass_cached_prefix(ctx,harness,monkeypatch):
 assert K.run(ctx,args('stats'))['state']=='TARGET_REACHED'
 monkeypatch.setattr(K.ledger,'verify',lambda *a:(False,['tampered']))
 with pytest.raises(ValueError,match='ledger integrity'):
  K.run(ctx,args('stats'))


def test_physics_change_is_not_relabelled(ctx,monkeypatch):
 monkeypatch.setattr(K.ledger,'first',lambda *a:{'n':0});monkeypatch.setattr(K.ledger,'stale',lambda *a,**kw:['solver changed'])
 assert 'physics changed' in K.preflight(ctx)[0]
