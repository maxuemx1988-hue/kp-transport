"""Opt-in pilot contract for NEW CASEs. No validation endpoints, no result tuning."""
import copy
import math
from common import jload,jdump,sha_obj,sha_file
import feasibility as F,study,spec,ledger


def canonical(sp):
    b=sp['basis'];t=sp['targets'];a=sp['lattice'];ham=sp['hamiltonian']
    result = {
        'basis': b['order'], 'basis_factors': b.get('factors', {}),
        'spinor_meaning': b.get('spinor_meaning'), 'operators': b.get('operators', []),
        'dim': b['dim'], 'tensor': b.get('tensor', []), 'g': b['degeneracy']['g'],
        'params': ham.get('params', {}), 'terms': ham.get('terms', []),
        'hoppings': ham.get('hoppings', []), 'units': sp['meta']['units'],
        'axes': [t['transport_axis']] + list(t.get('transverse_axes') or []),
        'lattice': a, 'geometry': t['geometry'], 'energies': t['energies'],
        'leads': t.get('leads'), 'disorder': t['disorder'],
        'hamiltonian_sha': sha_obj(ham), 'fields': sp.get('fields', {}),
    }
    result['crystal_geometry']=sp.get('_crystal_geometry') or a.get('crystal')
    # Source pins must be a snapshot, not mutable aliases of the model.
    return copy.deepcopy(result)


def check_contract(sp,task,cfg):
    if task.get('status')!='ready' or cfg.get('schema')!=1:raise ValueError('not a ready pilot')
    meta=sp.get('meta',{})
    if 'PhysRevB.00.000000' in str(meta) or '可运行的起点' in meta.get('title',''):
        raise ValueError('template is not a source model')
    current_pins=cfg['source_pins']
    actual=canonical(sp)
    for key in actual:
        if key not in current_pins:
            raise ValueError('source pins incomplete: '+key)
        if actual[key]!=current_pins[key]:raise ValueError('source/spec disagreement: '+key)
    if not cfg.get('source_locator','').strip():raise ValueError('source locator required')
    anchors=cfg.get('anchors',[])
    from anchors_check import DEFINITIONS
    for item in anchors:
        metric=item.get('metric')
        if metric not in DEFINITIONS or item.get('definition')!=DEFINITIONS[metric]:
            raise ValueError('anchor operation mismatch: '+str(metric))
    if actual['disorder']['kind']=='atomic_gaussian_k0':
        import atomic_gaussian
        protocol=atomic_gaussian.protocol(sp)
        if actual['geometry']['transverse_bc'] not in ('open',['open']):raise ValueError('atomic disorder requires open boundary')
        for k in ('xi','density','hbar_v'):
            if type(protocol.get(k)) not in (int,float) or not math.isfinite(protocol[k]) or protocol[k]<=0:raise ValueError('invalid Gaussian input '+k)
        if protocol['density']>1:raise ValueError('invalid impurity density')
    if actual['disorder']['kind'] in ('graphene_gaussian','gaussian_impurity'):
        raise ValueError('legacy cell RMS cannot represent atomic Gaussian disorder')
    return actual


def remaining(account):
    keys=('hard_cap_cpuh','committed_cpuh','reserve_cpuh','spent_cpuh')
    if any(type(account[k]) not in (float,int) or not math.isfinite(account[k]) or account[k]<0 for k in keys):
        raise ValueError('invalid shared CPU accounting')
    available=account[keys[0]]-sum(account[k] for k in keys[1:])
    if available<=0:raise ValueError('no shared CPU budget left')
    return available


def search(ctx,sp,config,acceptance):
    # Discrete candidates are the human-reviewed source/design allowlist. Never
    # infer permission to change EF or confinement from failed physics gates.
    import size_protocol
    base=sp['targets']; options=config['candidates'];free=config.get('free',[])
    if not isinstance(options,list) or not 1<=len(options)<=12 or not set(free)<={'geometry','EF'}:
        raise ValueError('invalid or unbounded candidate design')
    if free and not config.get('freedom_basis','').strip():raise ValueError('design freedom needs evidence')
    remaining_cpu=remaining(config['account']);rows=[]
    for item in options:
        trial=copy.deepcopy(sp);geo=trial['targets']['geometry'];E=item['EF']
        if set(item)!={'EF','L','W','projected_cpuh'}:raise ValueError('unexpected candidate fields')
        for k in ('L','W'):
            if 'geometry' not in free and item[k]!=geo[k]:raise ValueError('fixed geometry changed')
            geo[k]=item[k]
        widths=geo['W'] if isinstance(geo['W'],list) else [geo['W']]
        if len(widths)!=int(sp['lattice']['dims'])-1 or any(type(n)!=int or n<1 for n in [geo['L']]+widths):
            raise ValueError('invalid candidate extents')
        if type(E) not in (int,float) or not math.isfinite(E):raise ValueError('invalid candidate EF')
        if E!=base['energies']['EF'] and 'EF' not in free:raise ValueError('fixed EF changed')
        trial['targets']['energies']['EF']=E
        cost=item['projected_cpuh']
        if type(cost) not in (float,int) or not math.isfinite(cost) or cost<=0:raise ValueError('invalid pilot projection')
        row={'candidate':item};rows.append(row)
        if cost>remaining_cpu:row['status']='OVER_BUDGET';continue
        if math.prod(widths)*geo['L']>config['max_sites']:row['status']='OVER_SIZE';continue
        shape=study.physical_shape(trial)['physical_lengths'];ref=study.physical_shape(sp)['physical_lengths']
        if any(abs((x/shape[0])/(y/ref[0])-1)>.02 for x,y in zip(shape,ref)):
            row['status']='SHAPE_MISMATCH';continue
        try:
            size_protocol.make_internal_rungs(trial,period=size_protocol.block_period(ctx))
            result=F.preview(ctx,trial,acceptance)
            row.update(status=result['status'],capacity=result['clean_capacity'],near_edge=result['near_edge'])
        except ValueError as exc:
            row.update(status='UNRESOLVED',detail=str(exc))
    # Stable ordering: resolved interior first, then lowest cost, then declaration order.
    eligible=[x for x in rows if x['status']=='CANDIDATE']
    choice=min(eligible,key=lambda x:(x['near_edge'],x['candidate']['projected_cpuh']),default=None)
    return dict(options=rows,selected=choice,available_cpuh=remaining_cpu,scope='design_only')


def review(ctx):
    """Deterministic, non-reserving candidate preview included in Model-1 phase evidence."""
    if ledger.first(ctx,'anchors'):raise ValueError('cannot plan candidates after registration')
    task=jload(ctx.spec('task.json'),{}) or {};cfg=((task.get('study') or {}).get('screening') or {})
    if not cfg:return None
    sp=spec.load(ctx.root);actual=check_contract(sp,task,dict(cfg,anchors=jload(ctx.spec('anchors.json'),{}).get('items',[])))
    candidates=search(ctx,sp,cfg,task['study']['acceptance'])
    receipt=dict(schema=1,canonical=actual,candidates=candidates,
      source_hashes={x:sha_file(ctx.spec(x)) for x in ('model.yaml','task.json','anchors.json','budget.json')},
      physics_sha=F.physics_sha(),mode='deterministic preview only; no resource reservation or production approval')
    jdump(ctx.reports_dir/'candidate-review.json',receipt)
    return receipt


def prepare(ctx):
    import pipeline,task_contract
    if ledger.first(ctx,'anchors'):raise ValueError('registered designs are immutable')
    if not pipeline.enabled(ctx):raise ValueError('screened studies require model routing')
    pipeline.require_prior_decisions(ctx,'register')
    task=jload(ctx.spec('task.json'));p=task['study'];cfg=p['screening'];sp=spec.load(ctx.root)
    if p['geometry'].get('mode')!='explicit':raise ValueError('pilot requires an explicit approved baseline; use search before final design')
    if p['geometry'].get('fixed_axes'):raise ValueError('fixed confinement needs separate effective model')
    errors=task_contract.validate(ctx,task)
    if errors:raise ValueError('; '.join(errors))
    current=check_contract(sp,task,dict(cfg,anchors=jload(ctx.spec('anchors.json'))['items']))
    budget=jload(ctx.spec('budget.json'));cap=budget['estimate']['total_cpuh']*budget['caps'].get('factor',1.)
    # Approval requests are read-only with respect to the shared account.
    # Reserve only after authorization and under the CASE execution lease.
    reviewed=review(ctx)
    if any(reviewed['source_hashes'][k]!=sha_file(ctx.spec(k)) for k in reviewed['source_hashes']):raise ValueError('candidate review became stale')
    report=reviewed['candidates'];choice=report['selected']
    if not choice:raise ValueError('no feasible registered candidate; retain diagnostic only')
    item=choice['candidate']
    if any(item[k]!=current['geometry'][k] for k in ('L','W')) or item['EF']!=current['energies']['EF']:
        raise ValueError('selected design differs: use a fresh reviewed CASE, never auto-edit')
    if not 0<cap<=report['available_cpuh']:raise ValueError('registered allowance exceeds shared remainder')
    out=F.require_candidate(F.preview(ctx,sp,p['acceptance']))
    out.update(account_file=cfg['account_file'],reservation_id=cfg['reservation_id'],requested_cpuh=cap)
    out.update(candidates=report,canonical=current,model_file=sha_file(ctx.spec('model.yaml')),
               task_file=sha_file(ctx.spec('task.json')),anchor_file=sha_file(ctx.spec('anchors.json')),
               budget_file=sha_file(ctx.spec('budget.json')),physics=F.physics_sha())
    jdump(ctx.spec('screening.json'),out)
    return out


def verify_registration(ctx,sp):
    rec=jload(ctx.spec('screening.json'),{})
    hashes={'model_file':'model.yaml','task_file':'task.json','anchor_file':'anchors.json','budget_file':'budget.json'}
    if any(rec.get(k)!=sha_file(ctx.spec(f)) for k,f in hashes.items()) or rec.get('physics')!=F.physics_sha():
        raise ValueError('screening receipt missing or stale')
    if rec.get('status')!='CANDIDATE' or sha_obj(rec.get('canonical'))!=sha_obj(canonical(sp)):
        raise ValueError('unapproved or inconsistent design')
