"""Pilot: necessary capacity bound, never a diffusion or plateau verdict.

The preview uses Bloch counts in memory only. Real production additionally
requires a registered, sealed clean run at this geometry, model and EF.
"""
import math
from common import jload, sha_file, physics_sha
import ledger


def integer(x):
    if type(x) not in (int,float) or not math.isfinite(x) or x < 0 or int(x) != x:
        raise ValueError('mode counts must be nonnegative integers')
    return int(x)


def bounds(capacity, acceptance):
    n=integer(capacity)
    lo=acceptance['min_mean_G']; fraction=acceptance['max_clean_fraction']
    if not all(type(x) in (int,float) and math.isfinite(x) and x>0 for x in (lo,fraction)) or fraction>=1:
        raise ValueError('invalid conductance limits')
    hi=fraction*n
    return dict(status='NO_CHANNEL' if not n else 'EMPTY_RANGE' if hi<=lo else 'CANDIDATE',
                clean_capacity=n,lower_exclusive=lo,upper_exclusive=hi,
                units='e^2/h',platform_established=False)


def screen_rows(clean,sp,acceptance,preview=False):
    import device,spec
    t=sp['targets']; ef=float(t['energies']['EF'])
    if clean.get('geometry')!=device.geometry_from_spec(sp).to_json():
        raise ValueError('clean geometry/BC/flux mismatch')
    rows=[x for x in clean['rows'] if x.get('E')==ef]
    if len(rows)!=1:raise ValueError('expected one row at the active EF')
    row=rows[0];g=integer(row['g']); n=integer(row['n_modes']); nd=integer(row['n_modes_device'])
    if not g or g!=sp['basis']['degeneracy']['g'] or row.get('gN')!=g*n:
        raise ValueError('inconsistent degeneracy/capacity')
    contact=(t.get('leads') or {}).get('mode','same')=='separate'
    if contact:
        if row.get('n_modes_bound')!=min(n,nd) or row.get('e_lead')!=spec.leads_cfg(sp)['EF']:
            raise ValueError('separate contact bound/EF mismatch')
    elif nd!=n or 'n_modes_bound' in row:
        raise ValueError('matched lead mode mismatch')
    if row.get('stable') is not True or integer(row['n_modes_fine'])!=n or (contact and row.get('n_modes_device_fine')!=nd):
        raise ValueError('unstable or missing double-grid mode counts')
    result=bounds(g*min(n,nd),acceptance)
    result.update(EF=ef,g=g,n_lead=n,n_device=nd,near_edge=row.get('warn_band_edge'))
    if not preview and result['status']=='CANDIDATE' and (clean.get('status')!='PASS' or row.get('verdict')!='PASS'):
        result['status']='CLEAN_REFUSED'
    return result


def active(ctx):
    import study
    return study.platform(ctx) and (study.policy(ctx) or {}).get('screening') is not None


def preview(ctx,sp,acceptance,limit=4096):
    import model,device,solve,size_protocol,rgf
    geo=device.geometry_from_spec(sp); period=size_protocol.block_period(ctx)
    block_dim=geo.n_transverse*period*sp['basis']['dim']
    if block_dim>limit:
        raise ValueError('preview block exceeds resource limit')
    m=model.Model(model.compile_model(sp,ctx,write=False))
    # A disposable count only; never an H1 certificate or a production transmission.
    block=device.build_blocks(m,geo,require_certificate=False)
    E=float(sp['targets']['energies']['EF']);nk=integer(sp['targets']['ensemble']['nk_modes'])
    if not 3<=nk<=4001:raise ValueError('preview nk outside bounded range')
    if block_dim>512:
        nk_coarse=min(nk,101)
        def _sparse_pair(nk_val):
            dev=rgf.count_modes_sparse(block.H0,block.V,E,p=block.p,a=m.a[0],nk=nk_val)
            if block.lead is None:return dev,dev
            ld=rgf.count_modes_sparse(block.lead['H0'],block.lead['V'],block.lead['EF'],p=block.p,a=m.a[0],nk=nk_val)
            return ld,dev
        l,a=_sparse_pair(nk_coarse);lf,af=_sparse_pair(min(4001,nk_coarse*2))
    else:
        l,a=solve.count_for(block,m,E,nk);lf,af=solve.count_for(block,m,E,nk*2)
    counts=[integer(float(x['n_modes'])) for x in (l,a,lf,af)]
    n,nd,nf,ndf=counts;g=sp['basis']['degeneracy']['g']
    th=jload(ctx.spec('thresholds.json')); margin=min(float(x['margin_E']) for x in (l,a,lf,af))
    row=dict(E=E,g=g,gN=g*n,n_modes=n,n_modes_device=nd,n_modes_fine=nf,
             n_modes_device_fine=ndf,stable=counts[:2]==counts[2:],warn_band_edge=margin<th.get('band_edge_margin',.001))
    if block.lead is not None:row.update(n_modes_bound=min(n,nd),e_lead=block.lead['EF'])
    out=screen_rows(dict(rows=[row],geometry=geo.to_json()),sp,acceptance,preview=True)
    if out['status']=='CANDIDATE' and (not math.isfinite(margin) or margin<=th.get('margin_floor',1e-6)):
        out['status']='EDGE_UNRESOLVED'
    out.update(nk=nk,geometry=geo.to_json(),hamiltonian=m.data['sha256'],scope='design_only')
    return out


def require_candidate(result):
    if result['status']!='CANDIDATE':
        raise ValueError('platform screening refused: '+str(result))
    return result


def verify_clean(ctx,sp):
    import spec, study
    if not ledger.verify(ctx)[0]:raise ValueError('invalid ledger')
    reg=ledger.first(ctx,'anchors') or {}
    frozen=reg.get('input_artifacts',{})
    for name in ('task.json','model.yaml','thresholds.json','screening.json'):
        if frozen.get('spec/'+name)!=sha_file(ctx.spec(name)):raise ValueError('unfrozen or changed '+name)
    path=ctx.results_dir/'clean.json';clean=jload(path,{})
    events=[e for e in ledger.entries(ctx) if e['kind']=='result' and e.get('result')=='clean']
    if not events or events[-1].get('artifact_sha256')!=sha_file(path) or events[-1]['n']<=reg['n'] or events[-1].get('sha_code')!=physics_sha():
        raise ValueError('clean producer seal absent, stale or changed')
    model_path=ctx.build_dir/'model.json';compiled=jload(model_path)
    if clean.get('model_sha')!=sha_file(model_path) or compiled['spec_sha256']!=spec.spec_sha(sp) or clean.get('thresholds_sha')!=sha_file(ctx.spec('thresholds.json')):
        raise ValueError('clean model/spec/threshold mismatch')
    registered=jload(ctx.spec('screening.json'))
    current=require_candidate(screen_rows(clean,sp,study.policy(ctx)['acceptance']))
    if registered['hamiltonian']!=compiled['sha256'] or any(registered[k]!=current[k] for k in ('EF','g','n_device','n_lead','clean_capacity')):
        raise ValueError('clean evidence differs from registered design')
    return current
