import sys,os
from pathlib import Path
import pytest,yaml
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ensemble, ledger, model, spec, run_control, ensemble_records
from common import jdump,jload
from init import scaffold

def test_limits(monkeypatch):
    monkeypatch.setenv('JOBLIB_MULTIPROCESSING','0')
    assert ensemble.bounded_jobs(8,20)==1
    monkeypatch.setenv('JOBLIB_MULTIPROCESSING','1')
    assert [ensemble.bounded_jobs(i,10) for i in (1,3,8,None)]==[1,3,4,4]
    assert ensemble.bounded_jobs(None,2)==2
    for i in (-1,0,True):
        with pytest.raises(ValueError):ensemble.bounded_jobs(i,10)

def case(root):
    ctx=scaffold(root)
    task=jload(ctx.spec('task.json'))
    task.update(status='ready',model_routing={'required':False})
    task['assurance'].update(records=True,statistics=False)
    jdump(ctx.spec('task.json'),task)
    sp=yaml.safe_load(ctx.spec('model.yaml').read_text())
    sp['targets']['geometry']={'label':'L4W4','L':4,'W':4,'transverse_bc':'open'}
    sp['targets']['w_grid']=[.1,.2]
    sp['targets']['ensemble']['nconf']=8
    ctx.spec('model.yaml').write_text(yaml.safe_dump(sp))
    budget=jload(ctx.spec('budget.json'))
    budget['estimate'].update(cpuh_per_config=1,total_cpuh=20)
    jdump(ctx.spec('budget.json'),budget)
    model.compile_model(spec.load(ctx.root),ctx)
    return ctx

def test_serial_vs_four(tmp_path):
    if os.environ.get('JOBLIB_MULTIPROCESSING')=='0':
        import subprocess
        subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', __file__+'::test_serial_vs_four'],
                       env=dict(os.environ, JOBLIB_MULTIPROCESSING='1'),check=True,timeout=90)
        return
    import joblib
    assert joblib.effective_n_jobs(4)==4
    serial=case(tmp_path/'s');parallel=case(tmp_path/'p')
    a=ensemble.run(serial,jobs=1)[1];b=ensemble.run(parallel)[1]
    assert a['G']==b['G'] and a['seeds']==b['seeds']
    assert ensemble_records.verify(parallel,b)
    record=ledger.last(parallel,'ensemble')
    assert record['worker_limit']==4
    assert ledger.ensemble_wall_s(parallel)==record['run_wall_s']*4>0
    assert ledger.ensemble_wall_s(parallel,weighted=False)==record['run_wall_s']
    assert ensemble.run(parallel)[1]['G']==a['G']
    assert ledger.last(parallel,'ensemble')['n_new']==0
    assert ledger.ensemble_wall_s(parallel)==record['run_wall_s']*4

def test_template_500_and_factor_bound(tmp_path):
    import register
    from test_task_contract import ready
    c=scaffold(tmp_path/'cap')
    b=jload(c.spec('budget.json'))
    assert b['jobs']==4 and b['entry_hard_cap_cpuh']==500
    assert b['estimate']['total_cpuh']*b['caps']['factor']==500
    ready(c,'solver_validation')
    b['caps']['factor']=1.01
    jdump(c.spec('budget.json'),b)
    with pytest.raises(SystemExit, match='exceeds entry cap'):
        register.register(c)


def test_timeout_charge(tmp_path):
    c=case(tmp_path/'timeout')
    result=run_control.supervised(c.root,[sys.executable,'-c','import time;time.sleep(3)'],env=dict(os.environ,KP_MODEL_PHASE='sizes',JOBLIB_MULTIPROCESSING='1'),timeout=.2)
    assert result['timed_out'] and result['worker_limit']==4
    ledger.append(c,'execution_abandoned',dict(phase='sizes',returncode=-1,execution_receipt=result['receipt'],execution_receipt_sha256=result['receipt_sha256']))
    assert ledger.ensemble_wall_s(c)==result['elapsed_s']*4
