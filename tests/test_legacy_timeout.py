import subprocess
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
from common import Ctx,jload,jdump
from init import scaffold
import pipeline,ledger


def test_legacy_runtime_passes_timeout_and_records_terminal_state(tmp_path,monkeypatch):
    c=scaffold(tmp_path);task=jload(c.spec('task.json'));task.update(status='ready',model_routing={'required':True,'pdf_required':False});task['assurance'].update(runtime=False,records=False,statistics=False);jdump(c.spec('task.json'),task)
    for phase in ('source','design'):
        ledger.append(c,'model_decision',dict(phase=phase,model='fixture',primary='fixture',decision=dict(action='proceed'),evidence_hashes={}))
    decision=ledger.append(c,'model_decision',dict(phase='build',model='fixture',primary='fixture',decision=dict(action='proceed'),evidence_hashes={}))
    monkeypatch.setattr(pipeline,'require_prior_decisions',lambda *a:None)
    monkeypatch.setattr(pipeline,'authorize',lambda *a:None);monkeypatch.setattr(pipeline,'stamp',lambda *a:{})
    seen={}
    def timeout(argv,**kwargs):
        seen.update(kwargs)
        raise subprocess.TimeoutExpired(argv,kwargs['timeout'],output=b'partial stdout',stderr=b'partial stderr')
    monkeypatch.setattr(pipeline.subprocess,'run',timeout)
    event=pipeline.execute(c,'build',decision['n'],timeout=17)
    assert seen['timeout']==17 and event['timed_out'] is True and event['returncode']==-15
    record=jload(c.root/event['artifact_file'])
    assert record['timed_out'] is True and 'partial' in record['stdout'] and 'partial' in record['stderr']
    assert ledger.last(c,'model_execution')['timed_out'] is True
