import json,sys
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import audit,task_contract,checks
from common import Ctx,jdump,jload
from init import scaffold


def test_cli_json_terminal_verdict_is_single_document(monkeypatch,tmp_path,capsys):
    res={'stage':'report','gates':[dict(code='T4',stage='stats',title='size',detail='refused',status='FAIL')],'counts':{'FAIL':1}}
    monkeypatch.setattr(audit,'Ctx',lambda _:SimpleNamespace(require_spec=lambda:object()))
    monkeypatch.setattr(audit.checks,'run_all',lambda _:res)
    monkeypatch.setattr(task_contract,'completion',lambda *a:(False,['T4 refusal']))
    assert audit.main(['--root',str(tmp_path),'--json','--target','report'])==1
    data=json.loads(capsys.readouterr().out);assert data['admission']['accepted'] is False
    assert data['admission']['reasons']
    assert audit.main(['--root',str(tmp_path),'--json','--complete-task'])==1
    data=json.loads(capsys.readouterr().out);assert data['completion']['accepted'] is False
    assert audit.main(['--root',str(tmp_path),'--json'])==1
    assert json.loads(capsys.readouterr().out)==res

def test_text_cli_unchanged(monkeypatch,tmp_path,capsys):
    res={'stage':'report','gates':[dict(code='F1',stage='report',title='n',detail='bad',status='FAIL')],'counts':{'FAIL':1}}
    monkeypatch.setattr(audit,'Ctx',lambda _:SimpleNamespace(require_spec=lambda:object()));monkeypatch.setattr(checks,'run_all',lambda _:res)
    assert audit.main(['--root',str(tmp_path),'--target','report'])==1
    assert 'REFUSE report' in capsys.readouterr().out

def test_model2_scope_contract_fails_before_creation(tmp_path):
    c=scaffold(tmp_path/'case');task=jload(c.spec('task.json'));task.update(status='ready')
    task['model_routing'].update(schema=2,model2_rerun=dict(enabled=True,allowed_root=str(tmp_path/'different')))
    jdump(c.spec('task.json'),task)
    errors=task_contract.validate(c,task)
    assert any('allowed_root' in x for x in errors)
    assert not (c.root.parent/(c.root.name+'-model2-rerun')).exists()
