"""Terminal missing-output takeover: model2 reruns trusted full flow in a fresh CASE.

A rerun is not a model API retry and never inherits numerical outputs or approvals.
Generated code/spec changes remain proposals for the host to review. One takeover
per original CASE; model2 failures do not recursively generate more CASEs.
"""
from __future__ import annotations
import argparse
import os
import copy
import json
import math
from pathlib import Path
import shutil
import numpy as np
from common import Ctx, PASS, FAIL, INCOMPLETE, jload, jdump, sha_file, physics_sha, compatible_physics_sha
import ledger


def configured(ctx):
    task=jload(ctx.spec('task.json'),{}) or {}
    route=task.get('model_routing') or {}
    options=route.get('model2_rerun') or {}
    return (task.get('mode') in ('conductance_curve','ucf') and route.get('required') is True
            and route.get('decision_role','model1')=='model1' and options.get('enabled',True) is True)


def measurements(ctx):
    """Accept finite G/variance values only from complete, sealed raw ensembles.

    This checks whether the requested numbers were obtained, not whether they
    establish a converged UCF platform. A measured zero variance is a number.
    """
    try:
        import spec as S
        from consistency import dimensions
        sp=S.load(ctx.root);data=jload(ctx.results_dir/'ensemble.json',{}) or {};st=jload(ctx.results_dir/'stats.json',{}) or {}
        if not data or not st:return {'available':False,'reason':'ensemble or fluctuation statistics missing'}
        __import__('sample_evidence').verify(ctx.results_dir/'ensemble.json',ctx.reports_dir/'ledger.jsonl','results/ensemble.json')
        if data.get('model_sha')!=sha_file(ctx.build_dir/'model.json') or not compatible_physics_sha(data):raise ValueError('ensemble model/physics identity is stale')
        if data.get('EF')!=sp['targets']['energies']['EF'] or data.get('g')!=sp['basis']['degeneracy']['g']:raise ValueError('ensemble energy/degeneracy differs from task')
        if dimensions(data.get('geometry'))!=dimensions(sp['targets']['geometry']):raise ValueError('ensemble geometry differs from task')
        if st.get('sha_ensemble')!=sha_file(ctx.results_dir/'ensemble.json'):raise ValueError('statistics refer to different raw samples')
        seals=[e for e in ledger.entries(ctx) if e['kind']=='stats' and e.get('artifact_file')=='results/stats.json' and e.get('artifact_sha256')==sha_file(ctx.results_dir/'stats.json')]
        if not seals:raise ValueError('statistics producer seal missing')
        grid=list(map(float,sp['targets']['w_grid']));n=int(sp['targets']['ensemble']['nconf'])
        if n<2 or list(map(float,data.get('w',[])))!=grid:raise ValueError('ensemble disorder grid or sample count incomplete')
        if data.get('nconf')!=n:raise ValueError('ensemble configuration count differs from task')
        from ensemble import seeds_for
        for i,w in enumerate(grid):
            if data.get('seeds',{}).get(f'{w:.6f}')!=seeds_for(int(sp['targets']['ensemble']['seed']),i,n):raise ValueError('ensemble realization seed schedule differs from task')
        import assurance
        if assurance.enabled(ctx,'records'):__import__('ensemble_records').verify(ctx,data)
        rows=st.get('per_w') or []
        if [float(r['W']) for r in rows]!=grid:raise ValueError('statistics grid incomplete')
        for w,row in zip(grid,rows):
            a=np.asarray(data['G'][f'{w:.6f}'],dtype=float)
            if a.size!=n or not np.isfinite(a).all():raise ValueError('incomplete/nonfinite realization samples')
            expected={'mean':float(a.mean()),'var':float(a.var(ddof=1)),'delta':float(a.std(ddof=1))}
            if row.get('n')!=n or any(row.get(k)!=value for k,value in expected.items()):raise ValueError('stored conductance/fluctuation values differ from samples')
        return {'available':True,'reason':'mean conductance and variance/DeltaG independently reconstructed from sealed samples',
                'platform_admitted':False,'note':'finite numerical measurements do not imply diffusive applicability, precision or size convergence'}
    except (ValueError,KeyError,TypeError,OSError) as exc:
        return {'available':False,'reason':str(exc)}


def ended(ctx):
    return any(e['kind'] in ('iteration_stop','task_end') or
               (e['kind']=='model_execution' and e.get('phase')=='report') for e in ledger.entries(ctx))


def planned_phases(ctx):
    import spec as S,study
    task=jload(ctx.spec('task.json'));sp=S.load(ctx.root)
    phases=['source','design','register','build','layers','symmetry']
    if (sp['targets'].get('wire') or {}).get('enabled',True):phases.append('wire')
    phases+=['clean','backend','ensemble']
    if study.platform(ctx):phases.append('regime')
    phases+=['stats','sizes']
    if __import__('web_validation').policy(ctx)[1]:phases.append('web_validate')
    if task['mode']=='ucf' and (not study.platform(ctx) or ((task.get('study') or {}).get('theory') or {}).get('required')):phases+=['rmt','wd']
    phases+=['anchors','report']
    return phases


def _copy_tree(src,dest):
    for p in Path(src).rglob('*'):
        if p.is_symlink():raise ValueError('rerun refuses symlink inputs')
    shutil.copytree(src,dest)


def protected_inputs(ctx):
    import yaml
    task=jload(ctx.spec('task.json'),{}) or {}
    sp=yaml.safe_load(ctx.spec('model.yaml').read_text())
    sp.pop('_root',None)
    if ((task.get('study') or {}).get('geometry') or {}).get('mode')=='auto':sp.get('targets',{}).pop('geometry',None)
    scientific={k:copy.deepcopy(task.get(k)) for k in ('mode','request','objective','scope_basis','deliverables','excluded','study')}
    previous=jload(ctx.spec('rerun-origin.json'),{}) or {}
    auto_regime=(previous.get('protected_inputs') or {}).get('planning_rules',{}).get('allow_regime_design')
    if auto_regime is None:auto_regime=not (((task.get('study') or {}).get('regime') or {}).get('ensembles'))
    if auto_regime and isinstance(scientific.get('study'),dict):
        scientific['study'].pop('regime',None)
    return {'model':sp,'task':scientific,'planning_rules':{'allow_regime_design':auto_regime},
            'promises':{n:sha_file(ctx.spec(n)) for n in ('thresholds.json','anchors.json','budget.json','leads.yaml') if ctx.spec(n).is_file()}}


def validate_origin(ctx):
    origin=jload(ctx.spec('rerun-origin.json'),{}) or {}
    if origin and origin.get('protected_inputs')!=protected_inputs(ctx):
        raise ValueError('model2 rerun scientific inputs/anchors/tolerances/budget changed; review a separate amended CASE rather than silently relax parent promises')
    return origin


def prepare(ctx, *, allowed_roots=None):
    import pipeline,run_control
    if os.environ.get('KP_FULLFLOW_FORBID_NEW_CASE','0') != '0':
        raise ValueError('job scope forbids a model2 sibling CASE')
    # No destination creation, journal, lock side effect or sibling cleanup until
    # the ready schema-2 routing and exact canonical containment are checked.
    task=__import__('task_contract').load(ctx) or {};route=task.get('model_routing') or {};rerun=route.get('model2_rerun') or {}
    if task.get('schema')!=1 or task.get('status')!='ready' or task.get('mode') not in __import__('task_contract').MEASURING_MODES:
        raise ValueError('model2 creation requires a ready measuring task contract')
    if route.get('schema')!=2 or route.get('decision_role','model1')!='model1' or rerun.get('enabled') is not True:
        raise ValueError('model2 creation requires original schema-2 model1 routing with takeover enabled')
    declared=rerun.get('allowed_root')
    if not isinstance(declared,str) or not Path(declared).is_absolute():
        raise ValueError('model2 allowed_root must be absolute')
    registration=ledger.first(ctx,'anchors')
    if registration and registration.get('task_sha')!=sha_file(ctx.spec('task.json')):
        raise ValueError('registered task scope changed')
    if allowed_roots is not None:
        if declared is None:raise ValueError('runtime roots cannot replace the frozen model2 allowed_root contract')
        roots=[Path(x).resolve() for x in allowed_roots]
        if len(roots)!=1 or str(roots[0])!=str(Path(declared).resolve()):raise ValueError('runtime and frozen model2 allowed_root differ')
    else:
        if declared is None:raise ValueError('model2 rerun requires a frozen absolute allowed_root in model_routing schema 2')
        roots=[Path(declared).resolve()]
    parent=ctx.root.resolve();root=roots[0]
    if not root.is_absolute() or not (parent==root or root in parent.parents):raise ValueError('CASE lies outside authorized model2 roots')
    target_path=parent.parent/(parent.name+'-model2-rerun')
    if not (target_path==root or root in target_path.parents):raise ValueError('model2 target lies outside authorized roots')
    if target_path.is_symlink() or target_path.resolve()!=target_path:
        raise ValueError('model2 target outside authorized scope')
    path=ctx.reports_dir/'model2-rerun.json'
    with run_control.lease(ctx.root,'model2-fullflow'):
        if path.is_file():
            receipt=jload(path)
            if receipt.get('case')!=str(target_path) or not target_path.is_dir():
                raise ValueError('model2 receipt target missing or outside authorized scope')
            target=Ctx(target_path)
            origin=jload(target.spec('rerun-origin.json'),{}) or {}
            if origin.get('parent_case')!=str(ctx.root) or receipt.get('origin_sha256')!=sha_file(target.spec('rerun-origin.json')):
                raise ValueError('existing model2 rerun identity changed')
            if not any(e['kind']=='fullflow_rerun' and e.get('origin_sha256')==receipt['origin_sha256'] for e in ledger.entries(ctx)):
                ledger.append(ctx,'fullflow_rerun',{'file':'reports/model2-rerun.json',**receipt})
            return target
        if ledger.first(ctx,'fullflow_rerun'):
            raise ValueError('model2 receipt missing for recorded takeover; review required')
        if not ledger.verify(ctx)[0]:raise ValueError('cannot rerun a CASE with a broken ledger')
        if __import__('staged_execution').pending(ctx) or run_control.unsealed(ctx.root):raise ValueError('recover pending/active parent execution before model2 takeover')
        if not ended(ctx):raise ValueError('model2 takeover requires a recorded terminal task event')
        if not configured(ctx):raise ValueError('model2 terminal takeover is disabled or this is already a model2 CASE')
        if measurements(ctx)['available']:raise ValueError('conductance and fluctuations already obtained; no missing-output takeover')
        target=Ctx(target_path)
        parent_spent=ledger.ensemble_wall_s(ctx)
        parent_hash=sha_file(ctx.reports_dir/'ledger.jsonl')
        marker=target.root/'.fullflow-creation.json'
        if target.root.exists():
            prior=jload(marker,{}) or {}
            if prior.get('parent_case')!=str(ctx.root) or prior.get('parent_ledger_sha256')!=parent_hash or prior.get('state')!='creating':
                raise ValueError('model2 rerun destination exists without a recoverable creation journal')
            import uuid
            archive=target.root/'_creation_archive'/uuid.uuid4().hex;archive.mkdir(parents=True)
            for p in list(target.root.iterdir()):
                if p.name not in ('.fullflow-creation.json','_creation_archive'):shutil.move(str(p),archive/p.name)
        else:target.root.mkdir()
        jdump(marker,{'schema':1,'state':'creating','parent_case':str(ctx.root),'parent_ledger_sha256':parent_hash})
        try:
            _copy_tree(ctx.spec_dir,target.spec_dir)
            if (ctx.root/'sources').is_dir():_copy_tree(ctx.root/'sources',target.root/'sources')
            for folder in ('results','build','reports','figures','runs'):(target.root/folder).mkdir()
            task=jload(target.spec('task.json'))
            task['model_routing']['decision_role']='model2'
            task.setdefault('assurance',{'schema':1})['runtime']=True
            task['model_routing']['model2_rerun']={'enabled':False,'reason':'one full-flow takeover; no recursive retries'}
            jdump(target.spec('task.json'),task)
            # Preserve physics and registration promises; only new run provenance
            # and model selection differ. Recompute all numerical artifacts.
            for name in ('geometry-plan.json',):
                if target.spec(name).exists():target.spec(name).unlink()
            origin={'schema':1,'parent_case':str(ctx.root),'parent_ledger_sha256':parent_hash,
                'parent_input_sha256':{p.name:sha_file(p) for p in ctx.spec_dir.iterdir() if p.is_file()},
                'protected_inputs':protected_inputs(ctx),
                'parent_spent_s':parent_spent,'decision_role':'model2','attempt':1,
                'trigger':measurements(ctx),'scope':'full fresh source/design/registration/solver/ensemble/statistics/report; no inherited numerical output or model approvals'}
            jdump(target.spec('rerun-origin.json'),origin)
            (target.root/'sources').mkdir(exist_ok=True)
            outcome={'measurements':origin['trigger'],
                'terminal_events':[{k:e.get(k) for k in ('kind','phase','reason','returncode','decision','model')} for e in ledger.entries(ctx)
                                   if e['kind'] in ('iteration_stop','task_end','model_execution','model_decision')][-30:],
                'gate_snapshot':jload(ctx.reports_dir/'gates.json',{})}
            jdump(target.root/'sources/parent-outcome.json',outcome)
            ledger.append(target,'fullflow_origin',{'file':'spec/rerun-origin.json','parent_case':str(ctx.root),
                          'parent_ledger_sha256':parent_hash,'parent_spent_s':parent_spent,'decision_role':'model2'})
            # Acquisition is performed anew. A web snapshot is recaptured from
            # the same allowed inputs; PDF OCR is rerun by the dedicated route.
            if (pipeline.policy(target).get('acquisition') or {}).get('mode')=='structured_web':
                src=ctx.root/'sources/web-inputs-only.json'
                for name in ('web-inputs-only.json','web-input-receipt.json'):
                    p=target.root/'sources'/name
                    if p.exists():p.unlink()
                __import__('web_inputs').record(target,src)
            receipt={'schema':1,'case':str(target.root),'origin_sha256':sha_file(target.spec('rerun-origin.json')),
                     'status':'prepared','decision_role':'model2'}
            jdump(path,receipt)
            ledger.append(ctx,'fullflow_rerun',{'file':'reports/model2-rerun.json',**receipt})
            jdump(marker,{'schema':1,'state':'ready','parent_case':str(ctx.root),'parent_ledger_sha256':parent_hash})
        except Exception:
            # Preserve the incomplete fresh directory for forensic review.
            raise
        return target


def correction_ready(ctx,phase,last_run):
    output=__import__('pipeline').OUTPUTS[phase]
    path=ctx.root/output
    if not path.is_file():return False
    commands=[e for e in ledger.entries(ctx) if e['kind']=='iteration_command' and e['n']>last_run['n']
              and e.get('returncode')==0 and not e.get('timed_out')
              and (e.get('outputs') or {}).get(output)==sha_file(path)]
    if not commands:return False
    __import__('iterate').verify(ctx)
    return True


def scientific_refusal(ctx,phase,event):
    if phase not in ('regime','stats','sizes','rmt','wd','anchors','report'):return False
    output=__import__('pipeline').OUTPUTS[phase]
    path=ctx.root/output
    if event.get('returncode')!=1 or not path.is_file() or (event.get('outputs') or {}).get(output)!=sha_file(path):return False
    record=jload(ctx.root/event['artifact_file'],{}) if event.get('artifact_file') else {}
    if 'Traceback (most recent call last)' in record.get('stderr',''):return False
    if event.get('execution_receipt'):return event.get('disposition')=='complete_refusal'
    return any(e.get('artifact_file')==output and e.get('artifact_sha256')==sha_file(path)
               and __import__('pipeline').producer_phase(e['kind'],e)==phase for e in ledger.entries(ctx))


def run(ctx,config_path=None,timeout=3600):
    """Execute only fixed trusted stages; stop on physical failure or a revision proposal."""
    import pipeline,model_call,run_control
    if pipeline.decision_role(ctx)!='model2':raise ValueError('fullflow rerun runner requires a model2 CASE')
    with run_control.lease(ctx.root,'fullflow-driver'):
        status_path=ctx.reports_dir/'fullflow-state.json'
        def finish(status,phase=None,reason=None):
            result={'action':'model2_fullflow_rerun','case':str(ctx.root),'status':status,'phase':phase,'reason':reason,
                    'measurements':measurements(ctx)}
            jdump(status_path,result)
            return result
        try:
            # Never append a decision before recovery: it would invalidate the
            # interrupted publication's original ledger prefix.
            for pending in __import__('staged_execution').pending(ctx):
                __import__('staged_execution').recover(ctx,pending.parent.name)
            if run_control.unsealed(ctx.root):return finish('BLOCKED_RECOVERY',reason='unsealed or active invocation must be reconciled before more decisions')
            validate_origin(ctx)
            __import__('study').plan(ctx)
            __import__('study').plan_regime(ctx)
            if pipeline.pdf_required(ctx) and not pipeline.ocr_complete(ctx):
                pdfs=sorted((ctx.root/'sources').rglob('*.pdf'))
                if not pdfs:return finish('BLOCKED_INPUT','source','PDF required but source PDF missing')
                for p in pdfs:pipeline.ocr(ctx,str(p.relative_to(ctx.root)),pages=None,config_path=config_path)
            for phase in planned_phases(ctx):
                events=ledger.entries(ctx)
                if phase in ('source','design'):
                    decisions=[e for e in events if e['kind']=='model_decision' and e.get('phase')==phase]
                    if (decisions and pipeline.decision_event(ctx,decisions[-1]['n'])['decision']['action']=='proceed'
                            and decisions[-1].get('approval_dependencies')==pipeline.approval_dependencies(ctx,phase)):continue
                else:
                    runs=[e for e in events if e['kind']=='model_execution' and e.get('phase')==phase]
                    if runs:
                        last=runs[-1]
                        if last['returncode']!=0:
                            if scientific_refusal(ctx,phase,last):continue
                            if not correction_ready(ctx,phase,last):return finish('FAILED',phase,'previous fullflow phase failed; preserve evidence and review')
                        else:
                            output=pipeline.OUTPUTS[phase]
                            if (last.get('outputs') or {}).get(output)!=sha_file(ctx.root/output):
                                if not correction_ready(ctx,phase,last):return finish('FAILED',phase,'completed phase output changed without a captured correction')
                            else:continue
                event=pipeline.checkpoint(ctx,phase,config_path=config_path)
                if event['decision']['action']!='proceed':
                    return finish('REVIEW_REQUIRED',phase,'model2 '+event['decision']['action']+': '+event['decision']['reason'])
                if phase not in ('source','design'):
                    execution=pipeline.execute(ctx,phase,event['n'],timeout=timeout,config_path=config_path)
                    if execution.get('validation_followup'):
                        return finish('REVIEW_REQUIRED',phase,'bounded validation diagnosis opened; review and capture discriminating checks before continuing')
                    if execution['returncode']!=0 and not scientific_refusal(ctx,phase,execution):
                        return finish('FAILED',phase,'trusted phase failed; no gate bypass')
            import task_contract,checks
            complete,why=task_contract.completion(ctx,checks.run_all(ctx))
            return finish('COMPLETE' if complete else 'INCOMPLETE','report','; '.join(why))
        except model_call.ModelError as exc:return finish('BLOCKED_ENV',reason=str(exc))
        except (ValueError,OSError,KeyError,TypeError) as exc:return finish('BLOCKED',reason=str(exc))


def maybe_restart(ctx,config_path=None,terminal=False,timeout=3600):
    if not configured(ctx):return {'action':'no_model2_rerun','reason':'outside enabled original measuring flow'}
    if terminal and not ended(ctx):ledger.append(ctx,'task_end',{'reason':'explicit task-end request'})
    if not ended(ctx):return {'action':'no_model2_rerun','reason':'task not ended'}
    result=measurements(ctx)
    if result['available']:return {'action':'no_model2_rerun','reason':result['reason']}
    try:
        child=prepare(ctx)
        result=run(child,config_path=config_path,timeout=timeout)
        # Runtime state is separate from the immutable creation receipt.
        jdump(ctx.reports_dir/'model2-rerun-status.json',result)
        return result
    except (ValueError,OSError,KeyError,TypeError) as exc:
        return {'action':'model2_fullflow_rerun','status':'BLOCKED','reason':str(exc)}


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',required=True);ap.add_argument('--config',type=Path)
    ap.add_argument('--timeout',type=float,default=3600);ap.add_argument('--resume',action='store_true')
    a=ap.parse_args(argv);ctx=Ctx(a.root)
    result=run(ctx,a.config,a.timeout) if a.resume else maybe_restart(ctx,a.config,terminal=True,timeout=a.timeout)
    print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result.get('status')=='COMPLETE' or result['action']=='no_model2_rerun' else 1
if __name__=='__main__':raise SystemExit(main())
