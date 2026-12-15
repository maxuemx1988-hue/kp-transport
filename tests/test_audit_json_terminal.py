"""Machine-readable final audits keep the refusal in the JSON object."""
from pathlib import Path
import json
import sys
from types import SimpleNamespace
import pytest
sys.path.insert(0, str(Path(__file__).parents[1]/'scripts'))
import audit
import task_contract


def invoke(monkeypatch,tmp_path,capsys,flags,status='FAIL'):
    row=dict(code='F1',stage='report',title='numeric provenance',detail='retained refusal',status=status)
    result=dict(stage='report',gates=[row],counts={status:1})
    monkeypatch.setattr(audit,'Ctx',lambda _:SimpleNamespace(require_spec=lambda:object()))
    monkeypatch.setattr(audit.checks,'run_all',lambda _:result)
    monkeypatch.setattr(task_contract,'completion',lambda *_:(status=='PASS',[] if status=='PASS' else ['F1 refused']))
    rc=audit.main(['--root',str(tmp_path),'--no-write',*flags])
    return rc,capsys.readouterr().out


@pytest.mark.parametrize('flags,key',[(['--target','report'],'admission'),(['--complete-task'],'completion')])
@pytest.mark.parametrize('status',['FAIL','PASS'])
def test_json_final_is_one_object(monkeypatch,tmp_path,capsys,flags,key,status):
    rc,text=invoke(monkeypatch,tmp_path,capsys,['--json',*flags],status)
    obj=json.loads(text)
    assert rc==(0 if status=='PASS' else 1)
    assert obj[key]['accepted']==(status=='PASS')
    assert obj['gates'][0]['status']==status


def test_plain_json_legacy_schema(monkeypatch,tmp_path,capsys):
    rc,text=invoke(monkeypatch,tmp_path,capsys,['--json'])
    assert json.loads(text)['counts']=={'FAIL':1}
    assert 'admission' not in json.loads(text) and rc==1


def test_text_mode_compatible(monkeypatch,tmp_path,capsys):
    rc,text=invoke(monkeypatch,tmp_path,capsys,['--target','report'])
    assert 'REFUSE report' in text and rc==1


def test_refusal_remains_machine_visible(monkeypatch,tmp_path,capsys):
    rc,text=invoke(monkeypatch,tmp_path,capsys,['--json','--target','report'])
    assert rc==1 and json.loads(text)['admission']['reasons']
