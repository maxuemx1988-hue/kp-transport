"""Independent merge regressions: authorization, account ownership and process contention."""
import math
import multiprocessing as mp
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import budget_reservations as B, pipeline, ledger, fullflow, device, design_screen
from common import jload,jdump
from init import scaffold


def contender(path,ident,barrier,result):
    barrier.wait(timeout=20)
    try:B.reserve(path,ident,60,ident)
    except ValueError as e:result.put(str(e))
    else:result.put('ok')


def test_process_contention(tmp_path):
    path=tmp_path/'account.json';B.initialize(path,100)
    ctx=mp.get_context('spawn');barrier=ctx.Barrier(2);result=ctx.Queue()
    children=[ctx.Process(target=contender,args=(path,name,barrier,result)) for name in ['A','B']]
    for p in children:p.start()
    for p in children:p.join(35);assert p.exitcode==0
    assert sorted(result.get(timeout=5) for _ in children)==['ok','shared budget exhausted']
    assert len(jload(path)['reservations'])==1


@pytest.mark.parametrize('x',[float('nan'),float('inf'),-1,True])
def test_nonfinite_or_invalid_account(tmp_path,x):
    path=tmp_path/'account.json'
    with pytest.raises(ValueError):B.initialize(path,x)
    B.initialize(path,100)
    with pytest.raises(ValueError):B.reserve(path,'r',x,'branch')
    assert not jload(path)['reservations']


@pytest.mark.parametrize('runtime',[True,False])
def test_conflict_never_releases_sibling(tmp_path,monkeypatch,runtime):
    c=scaffold(tmp_path/'case');path=tmp_path/'budget-reservations.json';B.initialize(path,100)
    B.reserve(path,'r',60,'prior-case');before=path.read_bytes()
    t=jload(c.spec('task.json'));t['model_routing']['budget_root']=str(tmp_path);t['assurance']['runtime']=runtime
    t['study']['screening']=dict(schema=1,reservation_id='r',account_file=str(path));jdump(c.spec('task.json'),t)
    with pytest.raises(ValueError):pipeline.execute(c,'register',99)
    assert path.read_bytes()==before
    monkeypatch.setattr(pipeline,'require_prior_decisions',lambda *a:None)
    monkeypatch.setattr(pipeline,'authorize',lambda *a:None)
    with pytest.raises(ValueError,match='identity'):pipeline.execute(c,'register',99)
    for action in [B.commit,B.release]:
        with pytest.raises(ValueError,match='owner'):action(path,'r',owner='other')
    assert path.read_bytes()==before


def test_schema2_forbid_even_when_allowed(tmp_path,monkeypatch):
    c=scaffold(tmp_path/'case');t=jload(c.spec('task.json'));t['status']='ready';t['model_routing']['model2_rerun']['allowed_root']=str(tmp_path)
    jdump(c.spec('task.json'),t);ledger.append(c,'task_end',{'reason':'fixture'})
    monkeypatch.setenv('KP_FULLFLOW_FORBID_NEW_CASE','1')
    with pytest.raises(ValueError,match='forbid'):fullflow.prepare(c)
    assert not (tmp_path/'case-model2-rerun').exists()
    monkeypatch.delenv('KP_FULLFLOW_FORBID_NEW_CASE');t['model_routing']['model2_rerun']['allowed_root']='.';jdump(c.spec('task.json'),t)
    with pytest.raises(ValueError,match='absolute'):fullflow.prepare(c)


def test_protocol_conflict():
    with pytest.raises(ValueError,match='strength_axis'):device.make_disorder('scalar',1,None,disorder_cfg={'strength_axis':'K0_exact_finite'})
    with pytest.raises(ValueError,match='strength_axis'):device.make_disorder('atomic_gaussian_k0',1,None,disorder_cfg={})
