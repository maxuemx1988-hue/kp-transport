"""Execute approved pipeline commands on a CASE copy; publish only completed runs.

Publication is journaled and recoverable. Checks refuse a half-published journal.
The existing CASE ledger remains the sole production ledger.
"""
from pathlib import Path
import os
import shutil
import sys
import uuid

import ledger
import run_control
from common import Ctx, HERE, jdump, jload, sha_file

FOLDERS = ('spec','build','results','sources','reports','figures')
PUBLISH = ('spec','build','results','reports','figures','runs/ensembles')


def tree(root, folders=FOLDERS):
    result = {}
    for folder in folders:
        base=Path(root)/folder
        for p in sorted(base.rglob('*')):
            if p.is_symlink():
                raise ValueError('staged execution refuses symlink: '+str(p))
            if p.is_file():
                result[str(p.relative_to(root))]=sha_file(p)
    return result


def pending(ctx):
    return [p for p in (ctx.runs_dir/'publications').glob('*/manifest.json')
            if jload(p).get('state') in ('prepared','publishing')]


def apply(ctx, manifest_path):
    """Idempotent publication; hashes and the exact ledger prefix are checked."""
    manifest=jload(manifest_path)
    stage=(ctx.root/manifest['stage']).resolve()
    if (ctx.runs_dir/'staged').resolve() not in stage.parents:
        raise ValueError('publication stage escaped CASE')
    for name,digest in manifest['files'].items():
        source=(stage/name).resolve();target=(ctx.root/name).resolve()
        if stage not in source.parents or ctx.root not in target.parents:
            raise ValueError('publication path escaped CASE')
        if not source.is_file() or sha_file(source)!=digest:
            raise ValueError('publication source missing or changed: '+name)
        if target.is_file() and sha_file(target) not in (digest, manifest['before'].get(name)):
            raise ValueError('publication target changed since execution: '+name)
    ledger_path=ctx.reports_dir/'ledger.jsonl'
    current=ledger_path.read_bytes() if ledger_path.exists() else b''
    original=(stage/'ledger-prefix.bin').read_bytes()
    staged=(stage/'reports/ledger.jsonl').read_bytes()
    if current not in (original,staged) or not staged.startswith(original):
        raise ValueError('publication ledger prefix changed')
    if not ledger.verify(Ctx(stage))[0]:
        raise ValueError('staged ledger failed integrity verification')
    manifest['state']='publishing';jdump(manifest_path,manifest)
    # ledger is promoted last; interrupted publication remains refused by D2.
    for name in sorted(manifest['files'],key=lambda x:x=='reports/ledger.jsonl'):
        target=ctx.root/name;target.parent.mkdir(parents=True,exist_ok=True)
        temporary=target.with_name(target.name+'.publish-'+manifest['run_id'])
        shutil.copyfile(stage/name,temporary);os.replace(temporary,target)
    manifest['state']='published';jdump(manifest_path,manifest)


def complete_refusal(ctx,phase,output,outputs,events,result):
    """A trusted producer's new sealed artifact can report a scientific refusal.

    Exit 1 alone is never sufficient. Crashes, timeouts and unsealed partial
    arrays stay staged. Report refusal may be delivered with its explicit gates.
    """
    if result['returncode']!=1 or result['timed_out'] or result.get('remaining_processes') or 'Traceback (most recent call last)' in result['stderr']:
        return False
    if not output or output not in outputs:
        return False
    if phase=='report':
        numbers=jload(ctx.reports_dir/'numbers.json',{}) or {}
        gates=jload(ctx.reports_dir/'gates.json',{}) or {}
        return numbers.get('report_sha256')==outputs[output] and bool(gates.get('gates'))
    import pipeline
    seals=[e for e in events if pipeline.producer_phase(e['kind'],e)==phase
           and e.get('artifact_file')==output and e.get('artifact_sha256')==outputs[output]]
    if phase=='ensemble':
        return any(e.get('complete') is True for e in seals)
    return bool(seals)


def recover(ctx, run_id):
    with run_control.lease(ctx.root):
        path=ctx.runs_dir/'publications'/run_id/'manifest.json'
        if not path.is_file() or path not in pending(ctx):
            raise ValueError('no pending publication with that run ID')
        manifest=jload(path)
        receipt=run_control.verify_receipt(ctx.root,manifest['receipt'],manifest['receipt_sha256'])
        publishable=receipt['state']=='completed' or manifest.get('complete_refusal') is True and receipt['state']=='child_failed' and receipt['returncode']==1
        if not publishable or run_control.group_members(receipt.get('pgid',-1)):
            raise ValueError('cannot recover an incomplete or still-running invocation')
        apply(ctx,path)
    return jload(path)


def execute(ctx, phase, decision_n, command_args, timeout=3600):
    import pipeline
    with run_control.lease(ctx.root) as lease_fd:
        for abandoned in run_control.reconcile(ctx.root):
            kind='execution_abandoned' if abandoned['phase'] in pipeline.COMMANDS else 'runtime_recovery'
            ledger.append(ctx,kind,{'phase':abandoned['phase'],'run_id':abandoned['run_id'],
                'execution_receipt':abandoned['receipt'],'execution_receipt_sha256':abandoned['receipt_sha256'],
                'returncode':-1})
        if pending(ctx):
            raise ValueError('unfinished publication; use pipeline.py recover --run-id ID')
        pipeline.require_prior_decisions(ctx,phase)
        pipeline.authorize(ctx,phase,decision_n)
        run_id=uuid.uuid4().hex
        stage=ctx.runs_dir/'staged'/run_id
        stage.mkdir(parents=True)
        before=tree(ctx.root,PUBLISH)
        for folder in (*FOLDERS,'runs/ensembles','runs/executions','runs/diagnostics'):
            src=ctx.root/folder
            if src.exists():shutil.copytree(src,stage/folder)
        # Failed runs keep validated raw checkpoints; they never become production G arrays.
        for previous in (ctx.runs_dir/'staged').glob('*'):
            if previous==stage:continue
            # Completed publications already put all immutable records into the
            # authoritative CASE. Re-reading every old staging copy on each phase
            # makes otherwise linear sample handling quadratic in stage count.
            published=jload(ctx.runs_dir/'publications'/previous.name/'manifest.json',{}) or {}
            if published.get('state')=='published':continue
            for source in (previous/'runs/ensembles').rglob('*.json'):
                relative=source.relative_to(previous)
                target=stage/relative
                if target.exists() and sha_file(target)!=sha_file(source):
                    raise ValueError('conflicting immutable checkpoints across staged runs')
                if not target.exists():
                    target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
        prefix=(ctx.reports_dir/'ledger.jsonl').read_bytes()
        (stage/'ledger-prefix.bin').write_bytes(prefix)
        env=dict(os.environ,KP_MODEL_DECISION=str(decision_n),KP_MODEL_PHASE=phase,KP_ROOT=str(stage),KP_CASE_ROOT=str(ctx.root))
        if phase in ('ensemble','sizes','regime','web_validate') and os.getenv('KP_RECOVERY_JOBS','4')=='4' and jload(ctx.spec('budget.json'),{}).get('jobs')==4:
            budget=jload(ctx.spec('budget.json'))
            cap=float(budget['estimate']['total_cpuh'])*float(budget['caps']['factor'])
            remaining=cap*3600-ledger.ensemble_wall_s(ctx)
            import math
            if not math.isfinite(remaining) or remaining <= 40:
                raise ValueError('no parallel stage time left in registered budget')
            timeout=min(timeout, remaining/4-10)
            env.update(JOBLIB_MULTIPROCESSING='1', LOKY_MAX_CPU_COUNT='4', OPENBLAS_NUM_THREADS='1',
                       OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', NUMEXPR_NUM_THREADS='1', VECLIB_MAXIMUM_THREADS='1')
        argv=[sys.executable,str(HERE/command_args[0]),*command_args[1:],'--root',str(stage)]
        result=run_control.supervised(ctx.root,argv,cwd=stage,env=env,timeout=timeout,lease_fd=lease_fd)
        staged_ctx=Ctx(stage)
        output=pipeline.OUTPUTS.get(phase)
        outputs={output:sha_file(stage/output)} if output and (stage/output).is_file() else {}
        new_events=ledger.entries(staged_ctx)[len(ledger.entries(ctx)):]
        refusal=complete_refusal(staged_ctx,phase,output,outputs,new_events,result)
        disposition='complete_refusal' if refusal else result['state']
        record={'phase':phase,'decision_n':decision_n,'argv':argv,'disposition':disposition,
                'returncode':result['returncode'],'stdout':result['stdout'],'stderr':result['stderr'],
                'outputs':outputs,'producer_events':[e['n'] for e in new_events],
                'execution_receipt':result['receipt'],'execution_receipt_sha256':result['receipt_sha256'],
                'state':result['state']}
        if result['state']!='completed' and not refusal:
            # No partial numerical artifacts or producer events enter the original CASE.
            name=f'results/model_execution_{len(ledger.entries(ctx))}.json'
            jdump(ctx.root/name,record)
            return ledger.append(ctx,'model_execution',{'file':name,'phase':phase,'decision_n':decision_n,
                'outputs':{},'returncode':result['returncode'] or -1,'run_id':run_id,
                'execution_receipt':result['receipt'],'execution_receipt_sha256':result['receipt_sha256']})
        if tree(ctx.root,PUBLISH)!=before:
            raise ValueError('original CASE changed during staged execution; staged evidence retained')
        # Copy the receipt/logs so a report rendered in the next staged CASE can verify old runs.
        for receipt in (ctx.runs_dir/'executions').glob('*'):
            dest=stage/'runs/executions'/receipt.name
            shutil.copytree(receipt,dest,dirs_exist_ok=True)
        name=f'results/model_execution_{len(ledger.entries(staged_ctx))}.json'
        jdump(stage/name,record)
        event=ledger.append(staged_ctx,'model_execution',{'file':name,'phase':phase,'decision_n':decision_n,
            'outputs':outputs,'returncode':result['returncode'],'run_id':run_id,'disposition':disposition,
            'execution_receipt':result['receipt'],'execution_receipt_sha256':result['receipt_sha256']})
        after=tree(stage,PUBLISH)
        removed=sorted(set(before)-set(after))
        if removed:
            raise ValueError('staged command removed existing artifacts; explicit review required: '+', '.join(removed))
        changes={name:digest for name,digest in after.items() if before.get(name)!=digest}
        manifest={'schema':1,'run_id':run_id,'state':'prepared','complete_refusal':refusal,'stage':str(stage.relative_to(ctx.root)),
                  'before':{name:before.get(name) for name in changes},'files':changes,
                  'receipt':result['receipt'],'receipt_sha256':result['receipt_sha256']}
        path=ctx.runs_dir/'publications'/run_id/'manifest.json'
        jdump(path,manifest);apply(ctx,path)
        return event
