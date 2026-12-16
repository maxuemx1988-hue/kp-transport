"""A resumable command entry point for reviewed transport CASEs."""
from __future__ import annotations
import argparse, fcntl, importlib, json, os, signal, subprocess, sys, time, uuid
from pathlib import Path
import _blas
from common import Ctx, HERE, SKILL_DIR, jdump, jload, sha_file, physics_sha
import ledger, pipeline, run_control, task_contract, model_call

EXIT={'COMPLETE':0,'TARGET_REACHED':0,'STARTING':0,'BLOCKED_INPUT':4,'BLOCKED_ENV':4,
      'BUSY':3,'REVIEW_REQUIRED':5,'INTERRUPTED':130,'EXECUTION_FAILED':1,'REPORT_REJECTED':2,'PREREQUISITE_REJECTED':2}
NUMERIC={'ensemble','regime','sizes','web_validate'}
CRITICAL={'register','build','layers','symmetry','wire','clean','backend'}

def phases(ctx):
    task=task_contract.load(ctx) or {};mode=task.get('mode')
    import spec, study, web_validation
    sp=spec.load(ctx.root)
    result=['source','design','register','build','layers','symmetry']
    if (sp['targets'].get('wire') or {}).get('enabled',True):result.append('wire')
    if mode!='derivation':result+=['clean','backend']
    if mode in task_contract.MEASURING_MODES:
        result.append('ensemble')
        if study.platform(ctx):result.append('regime')
        result+=['stats','sizes']
        if mode=='ucf' and (not study.platform(ctx) or ((task.get('study') or {}).get('theory') or {}).get('required')):
            result+=['rmt','wd']
        result.append('anchors')
        if web_validation.policy(ctx)[1]:result.append('web_validate')
    return result+['report']

def artifacts(ctx,phase):
    runs=[e for e in ledger.entries(ctx) if e['kind']=='model_execution' and e.get('phase')==phase]
    if not runs:return None
    event=runs[-1];out=pipeline.OUTPUTS[phase];path=ctx.root/out
    if event.get('returncode')!=0 and event.get('disposition')!='complete_refusal':return None
    if not path.is_file() or event.get('outputs',{}).get(out)!=sha_file(path):return None
    if phase=='register':
        import register
        if not ledger.first(ctx,'anchors') or ledger.stale(ctx,hard_only=True):return None
    elif phase=='ensemble':
        import ensemble_records
        data=jload(path)
        ensemble_records.verify(ctx,data)
    elif phase=='report':
        # A report produced before later numerical phases needs regeneration.
        if any(e['n']>event['n'] and e['kind'] in ('ensemble','stats','predict','anchor_comparison','web_validation','model_execution')
               for e in ledger.entries(ctx)):return None
    return event

def approved(ctx,phase):
    rows=[e for e in ledger.entries(ctx) if e['kind']=='model_decision' and e.get('phase')==phase]
    if not rows:return None
    event=pipeline.decision_event(ctx,rows[-1]['n'])
    if event['decision']['action']!='proceed':return None
    if phase in ('source','design'):
        actual=pipeline.approval_dependencies(ctx,phase)
        expected=event.get('approval_dependencies')
        if expected is None:expected={k:v for k,v in event.get('evidence_hashes',{}).items() if k in actual}
        if actual!=expected:return None
    else:
        try:pipeline.authorize(ctx,phase,event['n'])
        except ValueError:return None
    return event

def locked(ctx,name):
    path=ctx.runs_dir/'locks'/(name+'.lock')
    if not path.is_file():return False
    with path.open('rb') as stream:
        try:fcntl.flock(stream,fcntl.LOCK_SH|fcntl.LOCK_NB)
        except BlockingIOError:return True
    return False


def busy(ctx):
    return locked(ctx,'production')

def preflight(ctx):
    import spec,size_protocol
    errors=[]
    if not ledger.verify(ctx)[0]:return ['CASE ledger integrity failure']
    if ledger.first(ctx,'anchors') and ledger.stale(ctx,hard_only=True):
        return ['registered physics changed; use a fresh CASE without relabelling old samples']
    task=task_contract.load(ctx) or {}
    if task.get('status')!='ready':errors.append('task is a draft; finish paper inputs before running')
    if (task.get('model_routing') or {}).get('required') is not True:
        errors.append('this runner requires model_routing.required=true')
    sp=spec.load(ctx.root)
    errors += [f'{code} {msg}' for status,code,msg in spec.validate_spec(sp) if status!='PASS']
    # Generation is allowed only for unregistered measuring drafts, never history.
    if not ledger.first(ctx,'anchors') and task.get('mode') in task_contract.MEASURING_MODES:
        size_protocol.ensure_internal_ladder(ctx)
    errors += task_contract.validate(ctx,task)
    return errors

def state_path(ctx):return ctx.runs_dir/'workflow/state.json'

def record(ctx,state,phase=None,**kw):
    old=jload(state_path(ctx),{}) or {}
    if 'started_at' not in kw and old.get('started_at') is not None:kw['started_at']=old['started_at']
    value={'schema':1,'state':state,'phase':phase,'root':str(ctx.root),'pid':os.getpid(),
           'time':time.strftime('%Y-%m-%dT%H:%M:%S'),**kw}
    jdump(state_path(ctx),value)
    return value

def status(ctx,verify=False):
    chain,errors=ledger.verify(ctx);events=ledger.entries(ctx)
    value={'root':str(ctx.root),'ledger_valid':chain,'ledger_errors':errors,'workflow':jload(state_path(ctx),{}),
           'producer_busy':busy(ctx),'last_event':{k:events[-1].get(k) for k in ('n','kind','phase','time')} if events else None,
           'measurements':{},'report':str(ctx.reports_dir/'REPORT.md') if (ctx.reports_dir/'REPORT.md').exists() else None}
    for name in ('clean','backend','stats','scaling'):
        path=ctx.results_dir/(name+'.json')
        if path.is_file():
            data=jload(path);value['measurements'][name]={k:data[k] for k in ('status','rel_diff','window','plateau','internal') if k in data}
    data=jload(ctx.results_dir/'ensemble.json',{}) or {}
    if data:
        value['measurements']['ensemble']={'nconf':data.get('nconf'),'points':len(data.get('w',[])),
            'records':(data.get('record_receipt') or {}).get('n_records'),'verified':None}
        if verify:
            import ensemble_records
            value['measurements']['ensemble']['verified']=ensemble_records.verify(ctx,data)
    return value

def final_audits(ctx):
    import audit,checks
    result=checks.run_all(ctx)
    admitted,why=audit.admit(result,'report')
    completed,missing=task_contract.completion(ctx,result)
    out={'admission':{'accepted':admitted,'reasons':why},'completion':{'accepted':completed,'reasons':missing},'counts':result['counts']}
    jdump(ctx.runs_dir/'workflow/final-audits.json',out)
    return out

def register_account(ctx):
    import budget_reservations as B
    task=task_contract.load(ctx) or {}
    if ((task.get('study') or {}).get('screening')) is not None:return None
    budget=jload(ctx.spec('budget.json'));path=budget.get('account_file');ident=budget.get('reservation_id')
    if not path and not ident:return None
    root=(task.get('model_routing') or {}).get('budget_root')
    if not path or not ident or not root or Path(path).resolve()!=Path(root).resolve()/'budget-reservations.json':
        raise ValueError('budget account and reservation must match model_routing.budget_root')
    amount=budget['estimate']['total_cpuh']*budget['caps']['factor']
    row=B.reserve(path,ident,amount,str(ctx.root))
    if row['state']!='reserved':raise ValueError('registration reservation already committed')
    return path,ident

def execute(ctx,phase,n,timeout):
    import budget_reservations as B
    reservation=register_account(ctx) if phase=='register' else None
    event=pipeline.execute(ctx,phase,n,timeout=timeout)
    if reservation:
        path,ident=reservation
        if event['returncode']==0:B.commit(path,ident,owner=str(ctx.root))
        elif not ledger.first(ctx,'anchors'):B.release(path,ident,owner=str(ctx.root))
    return event

def cached_prefix(ctx,until):
    if not ledger.verify(ctx)[0]:raise ValueError('CASE ledger integrity failure')
    plan=phases(ctx)
    if until not in plan:raise ValueError('requested target is not in this task plan')
    prefix=plan[:plan.index(until)+1]
    for phase in prefix:
        if phase in ('source','design'):
            if not approved(ctx,phase):return None
        else:
            event=artifacts(ctx,phase)
            if not event or event.get('returncode')!=0 and phase in CRITICAL:return None
    return prefix


def run(ctx,args):
    # A finished prefix can be verified while a later phase is running. This path
    # writes nothing and cannot start a second producer or re-sample a configuration.
    if args.until!='report':
        cached=cached_prefix(ctx,args.until)
        if cached is not None:
            out=status(ctx)
            if 'ensemble' in cached and 'ensemble' in out['measurements']:
                out['measurements']['ensemble']['verified']=True
            return {'state':'TARGET_REACHED','phase':args.until,'root':str(ctx.root),'read_only':True,
                    'reused_phases':cached,'measurements':out['measurements'],
                    'reason':'verified cached prefix; full task not certified'}
    with run_control.lease(ctx.root,'workflow'):
        if busy(ctx):return {'state':'BUSY','reason':'a producer owns this CASE; use status without restarting it'}
        prior=jload(state_path(ctx),{}) or {}
        start=prior.get('started_at',time.time())
        deadline=start+args.wall_hours*3600
        record(ctx,'PREFLIGHT',started_at=start)
        errors=preflight(ctx)
        if errors:return record(ctx,'BLOCKED_INPUT',errors=errors,started_at=start)
        if pipeline.pdf_required(ctx) and not pipeline.ocr_complete(ctx):
            return record(ctx,'BLOCKED_INPUT',errors=['complete pipeline OCR before source review'],started_at=start)
        import staged_execution
        for manifest in staged_execution.pending(ctx):
            staged_execution.recover(ctx,manifest.parent.name)
        plan=phases(ctx)
        if args.until not in plan:raise ValueError('requested target is not in this task plan')
        plan=plan[:plan.index(args.until)+1]
        for phase in plan:
            if time.time()>=deadline:return record(ctx,'INTERRUPTED',phase,reason='original workflow deadline reached',started_at=start)
            if phase in ('source','design'):
                if approved(ctx,phase):continue
            else:
                event=artifacts(ctx,phase)
                if event:
                    if event.get('returncode')!=0 and phase in CRITICAL:
                        return record(ctx,'PREREQUISITE_REJECTED',phase,reason='sealed prerequisite failed; review its scientific evidence',started_at=start)
                    continue
            event=approved(ctx,phase)
            if event is None:
                record(ctx,'DECIDING',phase,started_at=start)
                event=pipeline.checkpoint(ctx,phase,context=args.context,config_path=args.config,max_tokens=args.max_tokens)
            if event['decision']['action']!='proceed':
                return record(ctx,'REVIEW_REQUIRED',phase,reason=event['decision']['reason'],started_at=start)
            if phase in ('source','design'):continue
            record(ctx,'RUNNING',phase,decision=event['n'],started_at=start)
            execution=execute(ctx,phase,event['n'],timeout=min(args.phase_timeout,deadline-time.time()))
            if not artifacts(ctx,phase):
                return record(ctx,'EXECUTION_FAILED',phase,reason='required producer output is missing, changed or not sealed',execution=execution,started_at=start)
            if execution.get('returncode')!=0 and phase in CRITICAL:
                return record(ctx,'PREREQUISITE_REJECTED',phase,reason='sealed prerequisite failed; downstream measurements were not authorized',started_at=start)
        if args.until!='report':return record(ctx,'TARGET_REACHED',args.until,reason='partial workflow target reached; full task not certified',started_at=start)
        audits=final_audits(ctx)
        return record(ctx,'COMPLETE' if audits['completion']['accepted'] and audits['admission']['accepted'] else 'REPORT_REJECTED',
                      'report',audits=audits,started_at=start)

def doctor(config,api=False):
    modules={}
    for name in ('numpy','scipy','sympy','yaml','joblib','matplotlib','kwant'):
        try:mod=importlib.import_module(name);modules[name]=getattr(mod,'__version__','available')
        except ImportError:modules[name]=None
    out={'python':sys.executable,'skill':str(SKILL_DIR),'modules':modules,'workers':4,'BLAS_threads':1,'entry_cap_cpuh':500,
         'config_file':str(config),'api_test':'not requested'}
    try:
        cfg=model_call.load_config(config)
        out['models']={k:cfg[k] for k in ('primary','fallback','image_ocr','image_ocr_fallback')}
        if api:
            state={'primary':cfg['primary'],'fallback':cfg['fallback'],'active':'primary','primary_failures':0,'attempts':[]}
            reply=model_call.call_model([{'role':'user','content':'Return exactly OK.'}],cfg,state,timeout=35,max_tokens=1024,allow_failover=False)
            out['api_test']='PASS' if reply['content'].strip()=='OK' else 'unexpected reply'
    except model_call.ModelError as exc:out['config_error']=str(exc)
    out['usable']=all(modules.values()) and 'config_error' not in out and (not api or out['api_test']=='PASS')
    return out

def background(ctx,args):
    if busy(ctx) or locked(ctx,'workflow'):return {'state':'BUSY','reason':'a producer or controller owns this CASE'}
    output=ctx.runs_dir/'workflow'/('launch-'+uuid.uuid4().hex+'.log');output.parent.mkdir(parents=True,exist_ok=True)
    argv=[sys.executable,str(Path(__file__).resolve()),'run','--root',str(ctx.root),'--until',args.until,
          '--wall-hours',str(args.wall_hours),'--phase-timeout',str(args.phase_timeout),'--config',str(args.config),'--json']
    if args.context:argv+=['--context',args.context]
    if args.max_tokens is not None:argv+=['--max-tokens',str(args.max_tokens)]
    with output.open('xb') as stream:
        proc=subprocess.Popen(argv,stdout=stream,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
    return {'state':'STARTING','pid':proc.pid,'log':str(output),'root':str(ctx.root)}

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    d=sub.add_parser('doctor');d.add_argument('--config',type=Path,default=model_call.DEFAULT_CONFIG);d.add_argument('--api',action='store_true')
    i=sub.add_parser('init');i.add_argument('--root',required=True)
    st=sub.add_parser('status');st.add_argument('--root',required=True);st.add_argument('--verify',action='store_true');st.add_argument('--json',action='store_true')
    r=sub.add_parser('run');r.add_argument('--root',required=True);r.add_argument('--until',default='report',choices=list(pipeline.PHASES))
    r.add_argument('--context');r.add_argument('--config',type=Path,default=model_call.DEFAULT_CONFIG)
    r.add_argument('--max-tokens',type=int,default=32768)
    r.add_argument('--wall-hours',type=float,default=24.);r.add_argument('--phase-timeout',type=float,default=86400.)
    r.add_argument('--detach',action='store_true');r.add_argument('--json',action='store_true')
    args=parser.parse_args(argv)
    if hasattr(args,'config'):args.config=args.config.expanduser().resolve()
    os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',WIRE_JOBS='1',KP_RECOVERY_JOBS='4',LOKY_MAX_CPU_COUNT='4')
    try:
        if args.command=='doctor':
            out=doctor(args.config,args.api);code=0 if out['usable'] else 4
        elif args.command=='init':
            from init import scaffold
            ctx=scaffold(args.root);out={'state':'DRAFT','root':str(ctx.root),'reason':'fill the paper model and task inputs before run'};code=0
        elif args.command=='status':out=status(Ctx(args.root).require_spec(),args.verify);code=0 if out['ledger_valid'] else 4
        else:
            signal.signal(signal.SIGTERM,interrupt_workflow)
            ctx=Ctx(args.root).require_spec()
            if not 0<args.wall_hours<=24 or not 0<args.phase_timeout<=86400:raise ValueError('wall and phase limits must be positive and within 24 hours')
            out=background(ctx,args) if args.detach else run(ctx,args);code=EXIT[out['state']]
        print(json.dumps(out,ensure_ascii=False,indent=2));return code
    except KeyboardInterrupt:
        if 'ctx' in locals():out=record(ctx,'INTERRUPTED',reason='interrupted; sealed samples and receipts retained')
        else:out={'state':'INTERRUPTED'}
        print(json.dumps(out,ensure_ascii=False));return 130
    except model_call.ModelError as exc:
        out=record(ctx,'BLOCKED_ENV',reason=str(exc)) if 'ctx' in locals() else {'state':'BLOCKED_ENV','reason':str(exc)}
        print(json.dumps(out,ensure_ascii=False));return 4
    except SystemExit as exc:
        out={'state':'BLOCKED_INPUT','reason':str(exc),'root':str(getattr(args,'root',''))}
        print(json.dumps(out,ensure_ascii=False));return 4
    except (ValueError,OSError,KeyError,TypeError) as exc:
        state='BUSY' if isinstance(exc,ValueError) and ' lease' in str(exc) else 'EXECUTION_FAILED'
        if 'ctx' in locals() and state!='BUSY':
            out=record(ctx,state,jload(state_path(ctx),{}).get('phase'),error=type(exc).__name__,reason=str(exc))
        else:out={'state':state,'error':type(exc).__name__,'reason':str(exc)}
        print(json.dumps(out,ensure_ascii=False));return EXIT[state]

def interrupt_workflow(*_):
    raise KeyboardInterrupt()


if __name__=='__main__':
    raise SystemExit(main())
