"""Unified diffusive applicability evidence, recomputed from raw conductance samples.

Conductance bounds alone are necessary, not sufficient. UCF acceptance additionally
requires a registered Ohmic length diagnostic at fixed cross section: mean sample
resistance <1/G> must be affine in length, with positive bulk resistance and a resolved scattering
length well below the device length. This is not the fixed-shape size study.
"""
import numpy as np
from common import jload,sha_file,sha_obj,PASS,FAIL,INCOMPLETE


def evaluate(ctx,data,window):
    import study,spec as S
    cfg=study.policy(ctx) or {};a=cfg.get('acceptance') or {}
    clean=jload(ctx.results_dir/'clean.json',{}) or {};sp=S.load(ctx.root)
    if not clean or not (ctx.build_dir/'model.json').is_file():
        return {'status':INCOMPLETE,'reason':'clean/model evidence missing'}
    EF=float(sp['targets']['energies']['EF'])
    rows=[r for r in clean.get('rows',[]) if abs(float(r.get('E',EF))-EF)<1e-9]
    from common import compatible_physics_sha
    from consistency import dimensions
    clean_geometry=clean.get('geometry') or {}
    active_geometry=sp['targets']['geometry']
    if (clean.get('model_sha')!=data.get('model_sha') or data.get('model_sha')!=sha_file(ctx.build_dir/'model.json')
            or not compatible_physics_sha(data) or dimensions(clean_geometry)!=dimensions(active_geometry)):
        return {'status':FAIL,'reason':'clean/ensemble geometry or model/physics identity differs from active inputs'}
    gN=rows[0].get('gN') if len(rows)==1 else None
    if len(rows)==1 and rows[0].get('n_modes_bound') is not None:
        gN=float(rows[0].get('g',data.get('g',1)))*float(rows[0]['n_modes_bound'])
    means=[float(np.mean(data['G'][f'{float(w):.6f}'])) for w in window]
    limits={'min_mean_G':float(a.get('min_mean_G',5)),
            'max_clean_fraction':float(a.get('max_clean_fraction',.25))}
    if gN is None or not np.isfinite(gN) or gN<=0:
        return {'status':INCOMPLETE,'reason':'positive clean channel capacity at active EF missing','limits':limits}
    bounds=all(limits['min_mean_G']<g<limits['max_clean_fraction']*gN for g in means)
    base={'limits':limits,'mean_G':means,'clean_gN':float(gN),'bounds_pass':bool(bounds),
          'clean_sha256':sha_file(ctx.results_dir/'clean.json'),
          'note':'conductance bounds are necessary but alone cannot establish diffusion'}
    if not bounds:return dict(base,status=FAIL,reason='registered conductance bounds exclude metallic/nonballistic range')
    diagnostic=(cfg.get('regime') or {})
    if diagnostic.get('method')!='ohmic_length':
        return dict(base,status=INCOMPLETE,reason='preregistered Ohmic length diagnostic missing')
    refs=diagnostic.get('ensembles') or []
    if len(refs)<3:return dict(base,status=INCOMPLETE,reason='Ohmic diagnostic needs >=3 length ensembles at fixed cross section')
    samples=[]
    for ri,ref in enumerate(refs):
        p=(ctx.root/ref['file']).resolve()
        if ctx.root not in p.parents or not p.is_file():return dict(base,status=INCOMPLETE,reason='length diagnostic sample file missing')
        d=jload(p);geo=d.get('geometry') or {}
        try:__import__('sample_evidence').verify(p,ctx.reports_dir/'ledger.jsonl',ref['file'])
        except (ValueError,OSError) as exc:return dict(base,status=FAIL,reason=str(exc))
        if d.get('model_sha')!=data.get('model_sha') or not (d.get('physics_sha')==data.get('physics_sha') or (d.get('solver_sha') and d.get('solver_sha')==data.get('solver_sha'))) or d.get('EF')!=data.get('EF') or d.get('g')!=data.get('g'):
            return dict(base,status=FAIL,reason='length diagnostic model/physics/EF/g differs from confirmation ensemble')
        if geo.get('W')!=(data.get('geometry') or {}).get('W') or geo.get('transverse_bc')!=(data.get('geometry') or {}).get('transverse_bc'):
            return dict(base,status=FAIL,reason='Ohmic diagnostic must fix transverse widths and boundaries')
        if geo.get('flux')!=(data.get('geometry') or {}).get('flux'):
            return dict(base,status=FAIL,reason='Ohmic diagnostic magnetic flux differs')
        if int(geo.get('L',0))!=int(ref['L']):return dict(base,status=FAIL,reason='length diagnostic geometry differs from registration')
        if (d.get('solver')!=data.get('solver') or d.get('disorder')!=data.get('disorder')
                or d.get('nconf')!=data.get('nconf') or d.get('seed_base')!=data.get('seed_base')):
            return dict(base,status=FAIL,reason='length diagnostic solver/disorder/sampling identity differs from confirmation')
        if d.get('seeds')!=data.get('seeds'):
            return dict(base,status=FAIL,reason='length diagnostic seeds differ from frozen full disorder grid')
        import assurance
        if assurance.enabled(ctx,'records'):__import__('ensemble_records').verify(ctx,d)
        samples.append((int(geo['L']),d,sha_file(p)))
    lengths=np.array([x[0] for x in samples],dtype=float)
    if len(set(lengths))!=len(lengths) or np.any(lengths<=0):return dict(base,status=FAIL,reason='duplicate/invalid diagnostic lengths')
    limit=float(diagnostic.get('resistance_residual_rel',.1));maxell=float(diagnostic.get('max_ell_over_L',.2))
    checks=[]
    for wi,w in enumerate(window):
        arrays=[np.asarray(d['G'][f'{float(w):.6f}'],dtype=float) for _,d,_ in samples]
        if any(len(x)<50 or not np.isfinite(x).all() or np.any(x<=0) for x in arrays):return dict(base,status=FAIL,reason='mean resistance diagnostic requires >=50 finite strictly positive realization conductances')
        sample_resistance=[1/x for x in arrays]
        resistance=np.array([x.mean() for x in sample_resistance]);slope,intercept=np.polyfit(lengths,resistance,1)
        residual=float(np.max(abs(resistance-(intercept+slope*lengths)))/max(np.ptp(resistance),1e-12))
        # Define an operational elastic scale from slope and clean capacity. This
        # contact-subtracted Drude proxy is explicit; no microscopic ell claim.
        ell=1/(float(gN)*slope) if slope>0 else float('inf')
        ratio=ell/float(sp['targets']['geometry']['L'])
        import uncertainty
        bootcfg=uncertainty.config(ctx)
        if bootcfg is None:return dict(base,status=INCOMPLETE,reason='Ohmic diagnostic requires frozen bootstrap statistics')
        nboot=int(bootcfg['resamples']);rng=np.random.default_rng(np.random.SeedSequence([bootcfg['seed'],wi,9081]))
        resampled=[[] for _ in arrays]
        if len({len(x) for x in arrays})!=1:return dict(base,status=FAIL,reason='paired length bootstrap requires equal realization counts')
        for start in range(0,nboot,128):
            indices=rng.integers(0,len(arrays[0]),size=(min(128,nboot-start),len(arrays[0])))
            for i,arr in enumerate(sample_resistance):resampled[i].extend(arr[indices].mean(axis=1))
        resampled=np.asarray(resampled)
        if not np.isfinite(resampled).all() or np.any(resampled<=0):return dict(base,status=FAIL,reason='nonpositive bootstrap mean in Ohmic diagnostic')
        centered=lengths-lengths.mean()
        slopes=centered@np.asarray(resampled)/float(centered@centered)
        q=(1-float(bootcfg['confidence']))/2
        slope_ci=np.quantile(slopes,[q,1-q])
        ell_upper=1/(float(gN)*slope_ci[0]) if slope_ci[0]>0 else float('inf')
        ratio_upper=ell_upper/float(active_geometry['L'])
        checks.append({'W':float(w),'slope':float(slope),'contact_intercept':float(intercept),
            'slope_interval':[float(x) for x in slope_ci],
            'resistance_residual_rel':residual,
            'ell_Drude_cells':float(ell) if np.isfinite(ell) else None,
            'ell_over_L':float(ratio) if np.isfinite(ratio) else None,
            'ell_over_L_upper':float(ratio_upper) if np.isfinite(ratio_upper) else None,
            'pass':bool(slope_ci[0]>0 and intercept>=0 and residual<=limit and ratio_upper<=maxell)})
    return dict(base,status=PASS if bounds and all(x['pass'] for x in checks) else FAIL,
        reason='fixed-width Ohmic resistance and registered conductance bounds',
        resistance_definition='mean over realizations of R=1/G, in h/e^2',
        bootstrap_method='paired realization indices across fixed-cross-section lengths',
        ohmic_checks=checks,source_sha256=[x[2] for x in samples],
        limitations='finite-length Drude diagnostic; size convergence, symmetry and phase coherence remain separate conditions')
