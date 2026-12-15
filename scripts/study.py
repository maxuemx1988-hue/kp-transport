"""Explicit study objective, physical shape and preregistration geometry planning.

Legacy tasks retain their old contract; source origin never dictates new study goals.
"""
import math
from common import jload, jdump, sha_file


def policy(ctx):
    return (jload(ctx.spec('task.json'), {}) or {}).get('study')


def platform(ctx):
    p=policy(ctx)
    return (isinstance(p,dict) and p.get('schema')==1 and p.get('objective')=='ucf_platform'
            and (jload(ctx.spec('task.json'),{}) or {}).get('mode')=='ucf'
            and (jload(ctx.spec('task.json'),{}) or {}).get('status')=='ready')


def paper_comparison(ctx):
    p=policy(ctx)
    return p is None or bool(p.get('paper_comparison',False))


def validate(ctx,task):
    p=task.get('study')
    if p is None:return []
    errors=[]
    if not isinstance(p,dict) or p.get('schema')!=1 or p.get('objective') not in ('ucf_platform','paper_reproduction','model_validation'):
        return ['study needs schema=1 and a supported objective']
    if type(p.get('paper_comparison')) is not bool:errors.append('study.paper_comparison must be boolean')
    if p['objective']=='ucf_platform':
        if task.get('mode')!='ucf':errors.append('ucf_platform requires mode=ucf; conductance_curve is not a substitute')
        cfg=p.get('geometry') or {}
        if cfg.get('mode') not in ('auto','explicit'):errors.append('study.geometry.mode must be auto or explicit')
        if cfg.get('mode')=='auto':
            ratios=cfg.get('ratios')
            if ratios is not None and ratios!=[] and (not isinstance(ratios,list) or any(type(x) not in (int,float) or not math.isfinite(x) or x<=0 for x in ratios)):
                errors.append('study.geometry.ratios must contain positive physical extents when supplied')
            if cfg.get('family','auto') not in ('auto','quasi_1d','square','cube','explicit_ratio'):
                errors.append('study.geometry.family must be auto, quasi_1d, square, cube or explicit_ratio')
            bc=cfg.get('transverse_bc')
            if bc not in ('open','periodic') and not (isinstance(bc,list) and bc and all(x in ('open','periodic') for x in bc)):
                errors.append('study.geometry.transverse_bc must explicitly be open/periodic (or one per transverse axis)')
        if cfg.get('mode')=='explicit':
            try:
                sp=__import__('spec').load(ctx.root);physical_shape(sp)
                if not (sp['targets']['geometry'].get('transverse_bc')):errors.append('explicit platform geometry requires targets.geometry.transverse_bc')
            except (KeyError,TypeError,ValueError,AttributeError,OSError):errors.append('explicit platform geometry requires a complete geometry and axis mapping')
        base_length=None
        if 'screening' in p:
            if not isinstance(p['screening'],dict) or p['screening'].get('schema')!=1:
                errors.append('invalid pilot screening schema')
            base_length=__import__('spec').load(ctx.root)['targets']['geometry']['L']
        errors.extend(protocol_errors(p,base_length))
        if not p.get('paper_comparison') and not (p.get('theory') or {}).get('required'):
            pl=jload(ctx.spec('plateau.json'),{}) or {}
            if any((x.get('expect') or {}).get('delta_G') is not None for x in pl.get('items',[])):
                errors.append('platform without a theory/paper comparison must not inherit numeric Delta_G expectations from the toy template')
        if p.get('observable')!='variance_G':errors.append('ucf_platform primary observable must be variance_G')
        web=p.get('web_validation')
        if web is not None:
            if not isinstance(web,dict):errors.append('study.web_validation must be an object')
            else:
                for key in ('enabled','agreement_required'):
                    if type(web.get(key, True if key=='enabled' else False)) is not bool:errors.append('study.web_validation.'+key+' must be boolean')
                if not isinstance(web.get('tolerance_rel',.3),(int,float)) or not math.isfinite(web.get('tolerance_rel',.3)) or web.get('tolerance_rel',.3)<=0:errors.append('study.web_validation.tolerance_rel must be positive')
        if not (task.get('assurance') or {}).get('statistics',False):errors.append('ucf_platform requires statistics assurance for bootstrap precision evidence')
        for name in ('min_mean_G','max_clean_fraction','max_variance_ci_rel','variance_flat_rel','size_variance_rel','size_variance_abs'):
            x=(p.get('acceptance') or {}).get(name)
            if not isinstance(x,(int,float)) or not math.isfinite(x) or x<=0:errors.append('study.acceptance requires positive '+name)
        if not 0 < (p.get('acceptance') or {}).get('max_clean_fraction',2) < 1:
            errors.append('max_clean_fraction must be below one')
    return errors


def protocol_errors(p,base_length=None):
    errors=[]
    window=p.get('window_selection') or {}
    if window.get('kind')=='preregistered':
        if not isinstance(window.get('basis'),str) or not window['basis'].strip():errors.append('a priori window requires study.window_selection.basis')
    elif window.get('kind')=='independent_exploration':
        rule=window.get('rule') or {}
        if any(not isinstance(rule.get(k),(int,float)) or not math.isfinite(rule[k]) for k in ('variance_flat_rel','min_mean_G','max_mean_G')):
            errors.append('independent exploration requires finite flatness and conductance bounds in the frozen selection rule')
        elif not (rule['variance_flat_rel']>0 and 0<=rule['min_mean_G']<rule['max_mean_G']):errors.append('invalid exploration selection bounds')
        if type(rule.get('min_points',3)) is not int or rule.get('min_points',3)<3:errors.append('exploration min_points must be >=3')
    else:errors.append('declare study.window_selection.kind=preregistered or independent_exploration')
    regime=p.get('regime') or {}
    if regime.get('method')!='ohmic_length':errors.append('platform requires registered study.regime.method=ohmic_length')
    refs=regime.get('ensembles') or []
    if not isinstance(refs,list) or len(refs)<3:errors.append('Ohmic regime study requires >=3 length ensembles')
    else:
        lengths=[]
        for ref in refs:
            if not isinstance(ref,dict) or type(ref.get('L')) is not int or ref['L']<=0:
                errors.append('regime length must be a positive integer');continue
            lengths.append(ref['L'])
            expected='results/ensemble.json' if ref['L']==base_length else f"results/ensemble_regime_L{ref['L']}.json"
            if ref.get('file')!=expected:errors.append('regime sample path must match its registered length')
        if len(set(lengths))!=len(lengths):errors.append('regime lengths must be distinct')
    for key in ('resistance_residual_rel','max_ell_over_L'):
        value=regime.get(key)
        if not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<value<1:errors.append('regime.'+key+' must lie in (0,1)')
    return errors


def plan_regime(ctx):
    """Numerical length diagnostics are optional provider input; design before approval."""
    import ledger,spec as S,size_protocol
    if not platform(ctx) or ledger.first(ctx,'anchors'):return None
    task=jload(ctx.spec('task.json'));p=task['study'];cfg=p.setdefault('regime',{})
    cfg.setdefault('method','ohmic_length');cfg.setdefault('resistance_residual_rel',.1);cfg.setdefault('max_ell_over_L',.2)
    if not cfg.get('ensembles'):
        length=int(S.load(ctx.root)['targets']['geometry']['L']);period=size_protocol.block_period(ctx)
        lengths=sorted({max(period,int(math.floor(length*f/period+.5))*period) for f in (.5,.75,1.)})
        if len(lengths)<3:raise ValueError('baseline too short for three distinct Ohmic diagnostic lengths')
        cfg['ensembles']=[{'L':n,'file':('results/ensemble.json' if n==length and 'screening' in p else f'results/ensemble_regime_L{n}.json')} for n in lengths]
    jdump(ctx.spec('task.json'),task)
    return cfg


def cell_lengths(sp):
    import numpy as np
    raw=sp['lattice']['a']
    values=list(raw) if isinstance(raw,(list,tuple)) else [raw]*3
    if not values or any(not math.isfinite(float(x)) or float(x)<=0 for x in values):raise ValueError('lattice constants must be finite and positive')
    values=(values+[values[-1]]*3)[:3]
    cell=dict(zip(('x','y','z'),map(float,values)))
    crystal=sp.get('_crystal_geometry') or {}
    if crystal:
        v=np.asarray(crystal['vectors'],dtype=float)
        gram=v@v.T;scale=np.sqrt(np.outer(np.diag(gram),np.diag(gram)))
        off=np.abs(gram-np.diag(np.diag(gram)))
        if np.any(off>1e-8*scale):
            raise ValueError('non-orthogonal crystal supercells require an explicit physical boundary/projection mapping; automatic extent/aspect calculation unsupported')
        for ax,row in zip(crystal['axes'],v):cell[ax]=float(np.linalg.norm(row))
    return cell


def physical_shape(sp,geo=None):
    t=sp['targets'];g=geo or t['geometry']
    axes=[t['transport_axis']]+list(t.get('transverse_axes') or [])
    cell=cell_lengths(sp)
    widths=g['W'] if isinstance(g['W'],(list,tuple)) else [g['W']]
    counts=[g['L']]+list(widths)
    if len(axes)!=len(counts):raise ValueError('geometry must name every transverse extent')
    lengths=[float(n)*cell[ax] for n,ax in zip(counts,axes)]
    return {'axes':axes,'cell_lengths':[cell[ax] for ax in axes],
            'physical_lengths':lengths,'ratios':[x/min(lengths) for x in lengths],
            'definition':'supercell translation extents; explicit physical boundary offsets require a separate geometry mapping'}


def choose_shape(sp,cfg):
    """Choose a numerical research shape, never infer source-paper dimensions."""
    axes=[sp['targets']['transport_axis']]+list(sp['targets'].get('transverse_axes') or [])
    dims=int(sp['lattice']['dims'])
    if dims not in (2,3) or len(axes)!=dims or len(set(axes))!=dims or any(a not in ('x','y','z') for a in axes):
        raise ValueError('shape planning needs complete distinct axes for a 2D/3D model; a quasi-1D device has a transverse cross section, unlike a true 1D chain')
    requested=cfg.get('ratios')
    family=cfg.get('family','auto')
    if family not in ('auto','quasi_1d','square','cube','explicit_ratio'):raise ValueError('unsupported research shape family')
    if requested is not None and requested!=[]:
        if isinstance(requested,str) or not isinstance(requested,list) or len(requested)!=dims or any(type(x) is not float and type(x) is not int or not math.isfinite(x) or x<=0 for x in requested):
            raise ValueError('explicit physical ratios must be positive and match [transport, transverse...] axes')
        chosen=list(map(float,requested));selected='explicit_ratio';origin='provided'
        reason='explicit supplied physical ratios take precedence over automatic shape choice'
    else:
        if family=='explicit_ratio':raise ValueError('explicit_ratio family requires physical ratios')
        selected='quasi_1d' if family=='auto' else family
        if selected=='square' and dims!=2:raise ValueError('square research shape requires a 2D model')
        if selected=='cube' and dims!=3:raise ValueError('cube research shape requires a 3D model')
        chosen=([5.]+[1.]*(dims-1)) if selected=='quasi_1d' else [1.]*dims
        origin='program_designed'
        reason='default elongated coherent device with a finite transverse cross section' if family=='auto' else 'program-designed dimensions for the requested shape family'
    return {'requested_ratios':requested,'chosen_ratios':chosen,'requested_family':family,
            'family':selected,'shape_origin':origin,'selection_basis':reason,
            'candidate_families':['quasi_1d','square' if dims==2 else 'cube'],
            'theory_applicability':'geometric design only; diffusion, effective anisotropy and theory are checked separately'}


def plan(ctx):
    """Materialize optional absolute sizes before approval/snapshot, never after freeze."""
    if not platform(ctx):return None
    import spec as S, ledger, yaml, size_protocol
    sp=S.load(ctx.root);p=policy(ctx);cfg=p['geometry']
    if ledger.first(ctx,'anchors'):return None
    if cfg.get('fixed_axes') or ((p.get('geometry') or {}).get('fixed_axes')):
        raise ValueError('fixed physical thickness must use an explicitly defined effective-dimensional geometry; automatic all-axis scaling is not appropriate')
    if cfg['mode']=='explicit':
        shape=physical_shape(sp);shape.update(designed_by='user',geometry=sp['targets'].get('geometry'),
            source='spec/model.yaml physical geometry',limitations='explicit size is a baseline only; it does not establish diffusion or a plateau')
        jdump(ctx.reports_dir/'geometry-plan.json',shape)
        jdump(ctx.spec('geometry-plan.json'),shape)
        return shape
    selection=choose_shape(sp,cfg)
    ratios=selection['chosen_ratios']
    axes=[sp['targets']['transport_axis']]+list(sp['targets'].get('transverse_axes') or [])
    if cfg.get('transverse_bc') not in ('open','periodic') and not (isinstance(cfg.get('transverse_bc'),list) and cfg['transverse_bc'] and all(x in ('open','periodic') for x in cfg['transverse_bc'])):
        raise ValueError('auto geometry requires an explicit transverse_bc: open/periodic')
    if len(axes) not in (2,3):
        raise ValueError('automatic geometry planning supports 2D/3D shapes only')
    # Geometry scale is a numerical design, bounded by explicit preregistered caps.
    constants=cell_lengths(sp);cell=[constants[ax] for ax in axes]
    period=size_protocol.block_period(ctx)
    minimum=int(cfg.get('min_cells',8));cap=int(cfg.get('max_base_sites',20000));tol=float(cfg.get('aspect_tolerance_rel',.02))
    if minimum<4 or cap<minimum or not 0<tol<=.05:raise ValueError('invalid auto geometry resource/tolerance bounds')
    chosen=None
    for n in range(minimum,minimum+1000):
        scale=max(n*c/r for c,r in zip(cell,ratios))
        counts=[max(minimum,int(math.floor(scale*r/c+.5))) for c,r in zip(cell,ratios)]
        counts[0]=max(period,int(math.floor(counts[0]/period+.5))*period)
        if math.prod(counts)>cap:break
        lengths=[n*c for n,c in zip(counts,cell)]
        err=max(abs((lengths[i]/lengths[0])/(ratios[i]/ratios[0])-1) for i in range(len(axes)))
        if err<=tol:
            candidate={'L':counts[0],'W':counts[1] if len(counts)==2 else counts[1:]}
            import copy
            trial=copy.deepcopy(sp);trial['targets']['geometry']=candidate
            try:size_protocol.make_internal_rungs(trial,period=period,aspect_tolerance_rel=tol)
            except ValueError:continue
            chosen=(counts,err);break
    if chosen is None:raise ValueError('cannot integerize requested physical shape within resource cap; no fallback to toy geometry')
    counts,err=chosen;W=counts[1] if len(counts)==2 else counts[1:]
    label='L'+str(counts[0])+'W'+'x'.join(map(str,counts[1:]))
    path=ctx.spec('model.yaml');source=yaml.safe_load(path.read_text())
    old=source['targets'].get('geometry') or {}
    geo={'label':label,'L':counts[0],'W':W,'transverse_bc':cfg['transverse_bc']}
    source['targets']['geometry']=geo
    # Existing ready coverage is rebuilt only before registration, with its old pins checked.
    task=jload(ctx.spec('task.json'))
    for item in task.get('coverage',[]):
        if not any(cond.get('path')==['targets','geometry'] for cond in item.get('conditions',[])):
            item.setdefault('conditions',[]).append({'path':['targets','geometry'],'equals':geo})
        for cond in item.get('conditions',[]):
            if cond.get('path')==['targets','geometry']:
                if cond['equals'] not in (old,geo):raise ValueError('coverage geometry conflict before automatic design')
                cond['equals']=geo
    text=yaml.safe_dump(source,allow_unicode=True,sort_keys=False)
    if path.read_text()!=text:path.write_text(text)
    jdump(ctx.spec('task.json'),task)
    shape=physical_shape(S.load(ctx.root));shape.update(designed_by='program',**selection,
        aspect_rel_error=err,geometry=geo,source='study.geometry; not paper dimensions',
        limitations='baseline planning does not itself establish open channels or diffusive/UCF applicability')
    jdump(ctx.reports_dir/'geometry-plan.json',shape)
    jdump(ctx.spec('geometry-plan.json'),shape)
    pl=jload(ctx.spec('plateau.json'),{}) or {}
    for item in pl.get('items',[]):item['geometry']=label
    jdump(ctx.spec('plateau.json'),pl)
    return shape
