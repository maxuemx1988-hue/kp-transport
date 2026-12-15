import subprocess
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
from init import scaffold
from common import jdump,jload
import pipeline,ledger,budget_reservations

def prepare(tmp_path,branch):
 c=scaffold(tmp_path/('case-'+branch));account=tmp_path/'budget-reservations.json';budget_reservations.initialize(account,100)
 task=jload(c.spec('task.json'));task.update(status='ready',model_routing={'required':True,'pdf_required':False,'schema':2,'budget_root':str(tmp_path),'model2_rerun':{'enabled':False}});task['assurance'].update(runtime=False,records=False,statistics=False)
 task['study']['screening']={'schema':1,'reservation_id':branch,'account_file':str(account)};jdump(c.spec('task.json'),task)
 budget=jload(c.spec('budget.json'));budget['estimate']['total_cpuh']=10;budget['caps']['factor']=1;jdump(c.spec('budget.json'),budget)
 decision=ledger.append(c,'model_decision',dict(phase='register',model='fixture',primary='fixture',decision={'action':'proceed'}))
 return c,account,decision

def route(monkeypatch):
 monkeypatch.setattr(pipeline,'require_prior_decisions',lambda *a:None);monkeypatch.setattr(pipeline,'authorize',lambda *a:None);monkeypatch.setattr(pipeline,'stamp',lambda *a:{})

def test_register_reservation_is_held_during_run_and_released_on_refusal(tmp_path,monkeypatch):
 c,account,decision=prepare(tmp_path,'candidate-1');route(monkeypatch);states=[]
 def run(argv,**kwargs):
  states.append(jload(account)['reservations']['candidate-1']['state'])
  return subprocess.CompletedProcess(argv,1,'refuse','')
 monkeypatch.setattr(pipeline.subprocess,'run',run)
 result=pipeline.execute(c,'register',decision['n'])
 assert result['returncode']==1 and states==['reserved']
 assert jload(account)['reservations']['candidate-1']['state']=='released'

def test_successful_register_commits_shared_reservation(tmp_path,monkeypatch):
 c,account,decision=prepare(tmp_path,'candidate-2');route(monkeypatch)
 monkeypatch.setattr(pipeline.subprocess,'run',lambda argv,**kw:subprocess.CompletedProcess(argv,0,'ok',''))
 result=pipeline.execute(c,'register',decision['n'])
 assert result['returncode']==0 and jload(account)['reservations']['candidate-2']['state']=='committed'
