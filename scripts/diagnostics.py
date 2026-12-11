"""Falsifiable RSI experiments, bound to captured commands; no scientific PASS oracle."""
from pathlib import Path
from common import sha_file

VERDICTS={'supports','rules_out','inconclusive'}

def validate_plan(plan):
    if not isinstance(plan,dict) or plan.get('schema')!=1:raise ValueError('diagnostic requires schema=1')
    for field in ('symptom','experiment','affected_gate','limitations'):
        if not isinstance(plan.get(field),str) or not plan[field].strip():raise ValueError('diagnostic requires '+field)
    candidates=plan.get('hypotheses')
    if not isinstance(candidates,list) or len(candidates)<2:raise ValueError('diagnostic requires at least two competing hypotheses')
    ids=set()
    for c in candidates:
        if not isinstance(c,dict):raise ValueError('invalid diagnostic hypothesis')
        for field in ('id','cause','predicted_observation'):
            if not isinstance(c.get(field),str) or not c[field].strip():raise ValueError('hypothesis requires '+field)
        if c['id'] in ids:raise ValueError('duplicate hypothesis id')
        ids.add(c['id'])
    return plan

def inputs(ctx,paths):
    refs=[]
    for name in paths:
        p=(ctx.root/name.split('#',1)[0]).resolve()
        if ctx.root not in p.parents or not p.is_file():raise ValueError('diagnostic input missing or outside CASE: '+name)
        refs.append({'path':str(p.relative_to(ctx.root)),'sha256':sha_file(p)})
    if not refs:raise ValueError('diagnostic has no file evidence')
    return refs

def assess(ctx,begin,commands,note):
    plan=validate_plan(begin['note']['diagnostic'])
    if note.get('schema')!=1 or note.get('verdict') not in VERDICTS:raise ValueError('assessment needs schema=1 and supports/rules_out/inconclusive')
    if note.get('hypothesis_id') not in {x['id'] for x in plan['hypotheses']}:raise ValueError('assessment names an unregistered hypothesis')
    for field in ('observation','basis','limitations','next_action'):
        if not isinstance(note.get(field),str) or not note[field].strip():raise ValueError('assessment requires '+field)
    refs=note.get('command_events') or [];by={x['n']:x for x in commands}
    if not refs or any(n not in by or by[n].get('begin_n')!=begin['n'] for n in refs):raise ValueError('assessment references missing/unrelated command events')
    for n in refs:
        e=by[n]
        if not e.get('diagnostic_only'):raise ValueError('assessment must reference an isolated diagnostic command')
        if e.get('production_mutations'):raise ValueError('diagnostic command mutated production artifacts')
        if note['verdict']!='inconclusive' and (e.get('returncode')!=0 or e.get('timed_out')):raise ValueError('failed or timed-out experiment can only be inconclusive')
    if 'input_snapshot' in note and note['input_snapshot'] != begin.get('diagnostic_inputs',[]):
        raise ValueError('assessment input snapshot differs from the registered diagnostic snapshot')
    return dict(note,interpretation_only=True,scientific_admission=False)

def verify(ctx,events):
    by={e['n']:e for e in events}
    for e in events:
        if e['kind']=='iteration_begin' and e.get('diagnostic_schema')==1:
            validate_plan(e['note'].get('diagnostic'))
            if not e.get('diagnostic_inputs'):raise ValueError('diagnostic proposal lacks input snapshot')
            for ref in e['diagnostic_inputs']:
                snapshot=ref.get('snapshot',{})
                p=(ctx.root/snapshot.get('path','')).resolve()
                if ctx.root not in p.parents or not p.is_file() or sha_file(p)!=ref['sha256'] or snapshot.get('sha256')!=ref['sha256']:
                    raise ValueError('diagnostic snapshot changed or escaped CASE: '+ref['path'])
        elif e['kind']=='iteration_command' and e.get('diagnostic_only'):
            clone=(ctx.root/e.get('execution_root','')).resolve();allowed=(ctx.root/'runs'/'diagnostics').resolve()
            if allowed not in clone.parents or not clone.is_dir():raise ValueError('diagnostic clone missing or outside runs/diagnostics')
            if e.get('production_mutations'):raise ValueError('diagnostic execution mutated original production files')
            artifact=__import__('common').jload(ctx.root/e['artifact']['path'])
            for name,digest in artifact.get('output_hashes',{}).items():
                p=(clone/name).resolve()
                if clone not in p.parents or not p.is_file() or sha_file(p)!=digest:raise ValueError('diagnostic output changed: '+name)
        elif e['kind']=='iteration_assessment':
            begin=by.get(e.get('begin_n'))
            if not begin or begin['kind']!='iteration_begin':raise ValueError('assessment has no diagnostic proposal')
            commands=[x for x in events if x['kind']=='iteration_command' and x.get('begin_n')==begin['n']]
            if assess(ctx,begin,commands,e['note'])!=e['note']:raise ValueError('diagnostic assessment changed')
    return True

__all__=['VERDICTS','validate_plan','inputs','assess','verify']
