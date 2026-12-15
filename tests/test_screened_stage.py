"""Real staged registration in an isolated CASE; only the provider is synthetic."""
import json, sys
from pathlib import Path
import yaml
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import pipeline as P,model_call,design_screen,spec,ledger,budget_reservations as B
from init import scaffold
from common import jload,jdump


def test_screened_registration_publishes_before_commit(tmp_path,monkeypatch):
    ctx=scaffold(tmp_path/'case');account=tmp_path/'budget-reservations.json'
    B.initialize(account,100)
    sp=spec.load(ctx.root);sp.pop('_root',None)
    sp['meta']['source']['doi']='test-fixture';sp['meta']['title']='screened numerical fixture'
    ctx.spec('model.yaml').write_text(yaml.safe_dump(sp,allow_unicode=True))
    task=jload(ctx.spec('task.json'))
    task.update(status='ready',request='Synthetic screening fixture',objective='Validate reservation lifecycle',scope_basis='software only',coverage=[dict(id='one',conditions=[dict(path=[k,v],equals=sp[k][v]) for k,v in [('targets','geometry'),('targets','energies'),('hamiltonian','params')]])])
    task['model_routing'].update(pdf_required=False,budget_root=str(tmp_path),model2_rerun={'enabled':True,'allowed_root':str(tmp_path)})
    task['study']['geometry']={'mode':'explicit'}
    task['study']['acceptance']['min_mean_G']=1
    task['study']['window_selection']['basis']='software fixture only'
    task['study']['web_validation'].update(enabled=False,reason='synthetic')
    task['study']['screening']=dict(schema=1,source_pins=design_screen.canonical(sp),source_locator='test',max_sites=2000,
        candidates=[dict(L=40,W=32,EF=.8,projected_cpuh=1)],account=dict(hard_cap_cpuh=100,spent_cpuh=0,committed_cpuh=0,reserve_cpuh=0),account_file=str(account),reservation_id='r')
    jdump(ctx.spec('task.json'),task)
    jdump(ctx.spec('budget.json'),dict(estimate=dict(total_cpuh=20,cpuh_per_config=.000001),caps=dict(factor=1)))
    jdump(ctx.spec('plateau.json'),dict(items=[dict(w=[1.25,1.3,1.35],basis='synthetic')]))
    monkeypatch.setenv('KP_PRIVATE_ROOT',str(tmp_path/'private'))
    monkeypatch.setattr(model_call,'load_config',lambda _:dict(primary='one',fallback='two'))
    def reply(*args,**kwargs):
        assert not jload(account)['reservations']
        return dict(model='one',content=json.dumps(dict(action='proceed',reason='test',checks='test',plan='test')))
    monkeypatch.setattr(model_call,'call_model',reply)
    for phase in ('source','design','register'):e=P.checkpoint(ctx,phase)
    event=P.execute(ctx,'register',e['n'])
    assert event['returncode']==0,jload(ctx.root/event['artifact_file'])['stderr']
    assert ledger.first(ctx,'anchors') and ledger.verify(ctx)[0]
    assert jload(account)['reservations']['r']['state']=='committed'
    assert P.gate(ctx)[0]=='PASS'
    import fullflow
    ledger.append(ctx,'task_end',{'reason':'synthetic stopped parent'})
    child=fullflow.prepare(ctx)
    before=account.read_bytes()
    assert P._reserve_registration(child) is None
    assert account.read_bytes()==before
    with pytest.raises(ValueError,match='parent production closed'):
        P._execute(ctx,'ensemble',0)
    changed=jload(child.spec('task.json'));changed['study']['screening']['reservation_id']='other'
    jdump(child.spec('task.json'),changed)
    with pytest.raises(ValueError):P._reserve_registration(child)
    assert account.read_bytes()==before
