import json
import os
import sys
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
from common import Ctx,jdump,jload
from init import scaffold
import pipeline,model_call,ledger,budget_reservations


def routed(tmp):
    c=scaffold(tmp);task=jload(c.spec('task.json'));task.update(status='ready',model_routing={'required':True,'schema':2,'pdf_required':False,'model2_rerun':{'enabled':True,'allowed_root':str(Path(tmp).resolve().parent)}});task['assurance'].update(runtime=False,records=False,statistics=False);jdump(c.spec('task.json'),task);return c

def approvals(c):
    ledger.append(c,'model_decision',dict(phase='source',model='m1',primary='m1',decision=dict(action='proceed'),evidence_hashes={}))
    ledger.append(c,'model_decision',dict(phase='design',model='m1',primary='m1',decision=dict(action='proceed'),evidence_hashes={}))
    return ledger.append(c,'model_decision',dict(phase='build',model='m1',primary='m1',decision=dict(action='proceed'),evidence_hashes={}))

def test_private_state_absolute_override_and_mode(tmp_path,monkeypatch):
    c=routed(tmp_path/'case');root=tmp_path/'private'
    monkeypatch.setenv('KP_PRIVATE_ROOT',str(root));p=pipeline.private_dir(c)
    assert p.parent==root and p.stat().st_mode&0o777==0o700
    assert pipeline.private_dir(Ctx(scaffold(tmp_path/'case2').root))!=p
    monkeypatch.setenv('KP_PRIVATE_ROOT','relative')
    with pytest.raises(ValueError,match='absolute'):pipeline.private_dir(c)

def test_normalized_schema_pins_all_basis_fields(tmp_path):
    c=scaffold(tmp_path);sp=__import__('spec').load(c.root);b=sp['basis']
    assert all(k in b for k in ('order','factors','spinor_meaning','tensor','dim','degeneracy'))
    factors=json.loads(json.dumps(b['factors']));factors['spin']=not factors['spin']
    assert factors!=b['factors']

def test_shared_account_persists_idempotent_retry_and_refuses_competing_spend(tmp_path):
    p=tmp_path/'shared.json';B=budget_reservations
    assert B.reserve(p,'case/branch',60,'owner',cap=100)['state']=='reserved'
    assert B.reserve(p,'case/branch',60,'owner')['state']=='reserved'
    with pytest.raises(ValueError,match='identity'):B.reserve(p,'case/branch',61,'owner')
    def contender(i):
        try:B.reserve(p,'other-'+str(i),45,'worker-'+str(i));return 'reserved'
        except ValueError:return 'refused'
    with ThreadPoolExecutor(2) as pool:out=list(pool.map(contender,(1,2)))
    assert out.count('reserved')==0
    assert B.commit(p,'case/branch')['state']=='committed'
    with pytest.raises(ValueError,match='transition'):B.release(p,'case/branch')
    B.reserve(p,'temporary',10,'temp')
    assert B.release(p,'temporary')['state']=='released'
    assert B.reserve(p,'other',40,'new')['state']=='reserved'

def test_model2_scope_checked_before_any_creation(tmp_path,monkeypatch):
    c=routed(tmp_path/'authorized'/'case')
    import fullflow
    monkeypatch.setattr(fullflow,'configured',lambda _:True)
    monkeypatch.setattr(fullflow,'measurements',lambda _:{'available':False,'reason':'missing'})
    ledger.append(c,'task_end',{'reason':'fixture'})
    target=c.root.parent/(c.root.name+'-model2-rerun')
    with pytest.raises(ValueError,match='runtime and frozen'):
        fullflow.prepare(c,allowed_roots=[tmp_path/'other'])
    assert not target.exists()
    child=fullflow.prepare(c,allowed_roots=[c.root.parent])
    assert child.root==target and ledger.verify(c)[0] and ledger.verify(child)[0]
