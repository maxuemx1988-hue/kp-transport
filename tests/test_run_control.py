"""Process leases, descendant cleanup, transactional staging and immutable samples."""
import json
import os
from pathlib import Path
import sys
import time

import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import run_control as R
import ensemble_records as E
from common import jdump,jload,sha_file,Ctx
from init import scaffold


def test_timeout_kills_workers_and_seals_logs(tmp_path):
    code = "import subprocess,sys,time; subprocess.Popen([sys.executable,'-c','import time; time.sleep(20)']); print('started',flush=True); time.sleep(20)"
    with R.lease(tmp_path) as fd:
        record=R.supervised(tmp_path,[sys.executable,'-c',code],timeout=.2,lease_fd=fd)
    assert record['state']=='timed_out'
    assert record['returncode']!=0 and not record['remaining_processes']
    assert not R.group_members(record['pgid'])
    assert 'started' in record['stdout']
    assert R.verify_receipt(tmp_path,record['receipt'],record['receipt_sha256'])['timed_out']
    (tmp_path/record['receipt']).with_name('stdout.log').write_text('tamper')
    with pytest.raises(ValueError,match='log'):R.verify_receipt(tmp_path,record['receipt'],record['receipt_sha256'])


def test_leader_exit_does_not_leave_writer_alive(tmp_path):
    marker=tmp_path/'orphan.txt'
    child="import time,pathlib; time.sleep(.8); pathlib.Path("+repr(str(marker))+").write_text('bad')"
    code="import subprocess,sys; subprocess.Popen([sys.executable,'-c',"+repr(child)+"])"
    result=R.supervised(tmp_path,[sys.executable,'-c',code],timeout=2)
    assert result['state']=='completed'
    assert not R.group_members(result['pgid'])
    time.sleep(.9)
    assert not marker.exists()


def test_abandoned_supervisor_retains_evidence_and_refuses_live_orphan(tmp_path,monkeypatch):
    folder=tmp_path/'runs/executions/abandoned';folder.mkdir(parents=True)
    jdump(folder/'state.json',{'schema':1,'run_id':'abandoned','phase':'ensemble',
        'pgid':123,'started_at':time.time()-.1,'state':'child_running'})
    monkeypatch.setattr(R,'group_members',lambda _: [{'pid':123}])
    with pytest.raises(ValueError,match='active orphan'):R.reconcile(tmp_path)
    monkeypatch.setattr(R,'group_members',lambda _:[])
    recovered=R.reconcile(tmp_path)
    assert recovered[0]['state']=='supervisor_interrupted'
    assert R.unsealed(tmp_path)==[]
    assert R.verify_receipt(tmp_path,recovered[0]['receipt'],recovered[0]['receipt_sha256'])['returncode']==-1


def test_exclusive_lease_refuses_second_producer(tmp_path):
    with R.lease(tmp_path):
        with pytest.raises(ValueError,match='active run'):
            with R.lease(tmp_path):pass
    with R.lease(tmp_path):pass


def identity():
    return dict(EF=.5,g=1,label='',model_sha='model',physics_sha='solver',
                geometry={'L':3,'W':2},solver={'backend':'rgf','eta':0},
                seed_base=8,w=[.1,.2],nconf=3,disorder={'kind':'scalar'})


def test_records_resume_idempotent_and_aggregate_verified(tmp_path):
    import ensemble
    ctx=Ctx(tmp_path);store=E.create(ctx,identity())
    seeds=[ensemble.seeds_for(8,i,3) for i in range(2)]
    store.add(0,0,seeds[0][0],1.2)
    resumed=E.create(ctx,identity())
    assert resumed.load(seeds)=={(0,0):1.2}
    for wi in range(2):
        for ci in range(3):resumed.add(wi,ci,seeds[wi][ci],1.2)
    data={**identity(),'G':{f'{w:.6f}':[1.2]*3 for w in identity()['w']},
          'seeds':{f'{w:.6f}':seeds[wi] for wi,w in enumerate(identity()['w'])},
          'record_receipt':resumed.receipt(seeds)}
    assert E.verify(ctx,data)
    resumed.add(0,0,seeds[0][0],1.2)
    assert E.verify(ctx,data)
    with pytest.raises(ValueError,match='conflict'):resumed.add(0,0,seeds[0][0],2.0)
    data['G']['0.100000'][0]=2
    with pytest.raises(ValueError,match='aggregate'):E.verify(ctx,data)
    changed=identity();changed['physics_sha']='new solver'
    assert E.create(ctx,changed).manifest['generation']!=store.manifest['generation']


def test_immutable_records_do_not_clip_solver_roundoff(tmp_path):
    import ensemble
    ctx=Ctx(tmp_path);store=E.create(ctx,identity())
    seeds=[ensemble.seeds_for(8,i,3) for i in range(2)]
    store.add(0,0,seeds[0][0],-1e-34)
    assert store.load(seeds)[(0,0)]==-1e-34
    with pytest.raises(ValueError,match='non-finite'):
        store.add(0,1,seeds[0][1],float('nan'))


def test_duplicate_or_corrupt_record_is_not_dropped(tmp_path):
    import ensemble,shutil
    ctx=Ctx(tmp_path);store=E.create(ctx,identity());seeds=[ensemble.seeds_for(8,i,3) for i in range(2)]
    store.add(0,0,seeds[0][0],1)
    shutil.copyfile(store.root/'samples/0-0.json',store.root/'samples/extra.json')
    with pytest.raises(ValueError,match='quarantine'):store.load(seeds)


def test_staged_failure_never_publishes_partial_output(tmp_path,monkeypatch):
    import pipeline as P,staged_execution as S,ledger
    ctx=scaffold(tmp_path/'case')
    # Synthetic router approval, not a bypass used by real production.
    task=jload(ctx.spec('task.json'));task.update(status='ready',model_routing={'required':False})
    jdump(ctx.spec('task.json'),task)
    ledger.append(ctx,'test',{})
    monkeypatch.setattr(P,'require_prior_decisions',lambda *a:None)
    monkeypatch.setattr(P,'authorize',lambda *a:None)
    script=tmp_path/'producer.py'
    script.write_text("from pathlib import Path; Path('results/clean.json').write_text('{}'); raise SystemExit(4)")
    event=S.execute(ctx,'clean',0,(str(script),),timeout=2)
    assert event['returncode']==4
    assert not (ctx.results_dir/'clean.json').exists()
    assert len(list((ctx.runs_dir/'staged').glob('*/results/clean.json')))==1


def test_published_staging_cache_is_not_reimported(tmp_path,monkeypatch):
    import pipeline as P,staged_execution as S,ledger
    ctx=scaffold(tmp_path/'case')
    task=jload(ctx.spec('task.json'));task.update(status='ready',model_routing={'required':False})
    jdump(ctx.spec('task.json'),task);ledger.append(ctx,'test',{})
    monkeypatch.setattr(P,'require_prior_decisions',lambda *a:None)
    monkeypatch.setattr(P,'authorize',lambda *a:None)
    prior=ctx.runs_dir/'staged/already-published/runs/ensembles/generation/samples/0-0.json'
    prior.parent.mkdir(parents=True);prior.write_text('obsolete staging copy deliberately invalid')
    jdump(ctx.runs_dir/'publications/already-published/manifest.json',{'state':'published'})
    script=tmp_path/'producer.py';script.write_text('raise SystemExit(4)')
    result=S.execute(ctx,'clean',0,(str(script),),timeout=2)
    assert result['returncode']==4
    stages=[p for p in (ctx.runs_dir/'staged').iterdir() if p.name!='already-published']
    assert len(stages)==1
    assert not (stages[0]/'runs/ensembles/generation/samples/0-0.json').exists()


def test_real_ensemble_records_match_fresh_solve_and_recover_missing_aggregate(tmp_path):
    import ensemble, model, yaml
    ctx=scaffold(tmp_path/'case')
    task=jload(ctx.spec('task.json'))
    task.update(status='ready',model_routing={'required':False})
    task['assurance'].update(records=True,statistics=False)
    jdump(ctx.spec('task.json'),task)
    sp=yaml.safe_load(ctx.spec('model.yaml').read_text())
    sp['targets']['geometry']={'label':'L4W4','L':4,'W':4,'transverse_bc':'open'}
    sp['targets']['w_grid']=[.1,.2]
    sp['targets']['ensemble']['nconf']=4
    ctx.spec('model.yaml').write_text(yaml.safe_dump(sp))
    budget=jload(ctx.spec('budget.json'))
    budget['estimate'].update(cpuh_per_config=1,total_cpuh=1000)
    jdump(ctx.spec('budget.json'),budget)
    model.compile_model(__import__('spec').load(ctx.root),ctx)
    _,first=ensemble.run(ctx,jobs=1)
    assert E.verify(ctx,first)
    values=first['G']
    (ctx.results_dir/'ensemble.json').unlink()
    _,resumed=ensemble.run(ctx,jobs=1)
    assert values==resumed['G']
    assert E.verify(ctx,resumed)
    assert __import__('ledger').last(ctx,'ensemble')['n_new']==0


@pytest.mark.parametrize('crash',[False,True])
def test_complete_scientific_refusal_is_delivered_but_crash_is_not(tmp_path,monkeypatch,crash):
    import pipeline as P,staged_execution as S,ledger
    from common import HERE
    ctx=scaffold(tmp_path/'case')
    task=jload(ctx.spec('task.json'));task.update(status='ready',model_routing={'required':False})
    jdump(ctx.spec('task.json'),task);ledger.append(ctx,'test',{})
    monkeypatch.setattr(P,'require_prior_decisions',lambda *a:None)
    monkeypatch.setattr(P,'authorize',lambda *a:None)
    script=tmp_path/'refused.py'
    source=("import sys; sys.path.insert(0,"+repr(str(HERE))+")\n"
            "from common import Ctx,jdump\nimport ledger\n"
            "ctx=Ctx('.')\njdump(ctx.results_dir/'stats.json',{'status':'FAIL','reason':'not flat'})\n"
            "ledger.append(ctx,'stats',{'file':'results/stats.json','status':'FAIL'})\n")
    source+=("raise RuntimeError('crashed after sealing')\n" if crash else "raise SystemExit(1)\n")
    script.write_text(source)
    result=S.execute(ctx,'stats',0,(str(script),),timeout=5)
    assert result['returncode']==1
    if crash:
        assert not (ctx.results_dir/'stats.json').exists()
        assert not ledger.of(ctx,'stats')
    else:
        assert result['disposition']=='complete_refusal'
        assert jload(ctx.results_dir/'stats.json')['status']=='FAIL'
        assert ledger.of(ctx,'stats')[0]['status']=='FAIL'


def test_staged_deletion_requires_review_and_preserves_original(tmp_path,monkeypatch):
    import pipeline as P,staged_execution as S,ledger
    ctx=scaffold(tmp_path/'case')
    task=jload(ctx.spec('task.json'));task.update(status='ready',model_routing={'required':False})
    jdump(ctx.spec('task.json'),task);ledger.append(ctx,'test',{})
    original=ctx.results_dir/'previous.json';jdump(original,{'keep':True})
    monkeypatch.setattr(P,'require_prior_decisions',lambda *a:None)
    monkeypatch.setattr(P,'authorize',lambda *a:None)
    script=tmp_path/'delete.py'
    script.write_text("from pathlib import Path; Path('results/previous.json').unlink()")
    with pytest.raises(ValueError,match='removed existing artifacts'):
        S.execute(ctx,'clean',0,(str(script),),timeout=2)
    assert jload(original)=={'keep':True}
    assert not ledger.of(ctx,'model_execution')


def test_publication_recovery_checks_sources_and_replays_ledger(tmp_path,monkeypatch):
    import staged_execution as S,ledger
    ctx=scaffold(tmp_path/'case');ledger.append(ctx,'test',{})
    stage=ctx.runs_dir/'staged'/'unit';stage.mkdir(parents=True)
    (stage/'reports').mkdir();(stage/'results').mkdir()
    prefix=(ctx.reports_dir/'ledger.jsonl').read_bytes()
    (stage/'ledger-prefix.bin').write_bytes(prefix)
    (stage/'reports/ledger.jsonl').write_bytes(prefix)
    (stage/'results/new.json').write_text('{}')
    path=ctx.runs_dir/'publications/unit/manifest.json'
    jdump(path,dict(run_id='unit',stage='runs/staged/unit',state='prepared',before={'results/new.json':None},
                   files={'results/new.json':sha_file(stage/'results/new.json')}))
    assert S.pending(ctx)
    S.apply(ctx,path)
    assert (ctx.results_dir/'new.json').read_text()=='{}'
    assert not S.pending(ctx)
    S.apply(ctx,path) # same-hash replay is idempotent
