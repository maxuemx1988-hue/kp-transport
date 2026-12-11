"""Preregistered IID realization bootstrap; intervals describe sampling, not systematics."""
import numpy as np
from common import jload, sha_file


def config(ctx):
    import assurance
    if not assurance.enabled(ctx,'statistics'):
        return None
    cfg=(jload(ctx.spec('thresholds.json'),{}) or {}).get('statistics')
    validate_config(cfg)
    return cfg


def validate_config(cfg):
    if not isinstance(cfg,dict) or cfg.get('schema')!=1 or cfg.get('method')!='iid_percentile_bootstrap':
        raise ValueError('statistics requires schema=1, method=iid_percentile_bootstrap')
    if type(cfg.get('resamples'))!=int or not 1000<=cfg['resamples']<=100000:
        raise ValueError('statistics.resamples must be 1000 through 100000')
    if type(cfg.get('seed'))!=int or not 0<=cfg['seed']<2**32:
        raise ValueError('statistics.seed must be a nonnegative uint32')
    if not isinstance(cfg.get('confidence'),(int,float)) or not .8<=cfg['confidence']<=.99:
        raise ValueError('statistics.confidence must lie in [0.8,0.99]')


def _interval(values,confidence):
    q=(1-confidence)/2
    return [float(x) for x in np.quantile(values,[q,1-q])]


def summarize(data,cfg,window,expect=None):
    validate_config(cfg)
    strengths=[float(w) for w in data['w']]
    if len(set(strengths))!=len(strengths):
        raise ValueError('duplicate strengths in statistical grid')
    boot=[];vboot=[];rows=[]
    for wi,w in enumerate(strengths):
        arr=np.asarray(data['G'][f'{w:.6f}'],dtype=float)
        if arr.size<2 or not np.isfinite(arr).all():
            raise ValueError('complete finite samples are required for bootstrap')
        rng=np.random.default_rng(np.random.SeedSequence([cfg['seed'],wi]))
        means=[];variances=[]
        # Bounded batches avoid allocating B*n for large ensembles.
        batch=max(1,min(128,1000000//arr.size))
        for start in range(0,cfg['resamples'],batch):
            draws=arr[rng.integers(0,arr.size,size=(min(batch,cfg['resamples']-start),arr.size))]
            means.extend(draws.mean(axis=1));variances.extend(draws.var(axis=1,ddof=1))
        means=np.asarray(means);variances=np.asarray(variances);delta=np.sqrt(variances)
        centred=arr-arr.mean();m2=float(np.mean(centred**2))
        skew=float(np.mean(centred**3)/m2**1.5) if m2>0 else None
        kurt=float(np.mean(centred**4)/m2**2-3) if m2>0 else None
        row={'W':w,'n':int(arr.size),'mean_interval':_interval(means,cfg['confidence']),
             'variance_interval':_interval(variances,cfg['confidence']),
             'delta_interval':_interval(delta,cfg['confidence']),
             'delta_bootstrap_sem':float(delta.std(ddof=1)),
             'skewness':skew,'excess_kurtosis':kurt,
             'distribution_note':'shape diagnostics, not a Gaussianity acceptance test',
             'limitations':['IID realizations assumed; no guarantee for undersampled rare tails',
                            'constant samples cannot establish absence of rare fluctuations']}
        if expect is not None and float(expect)>0:
            row['delta_ratio_interval']=_interval(delta/float(expect),cfg['confidence'])
            row['variance_ratio_interval']=_interval(variances/float(expect)**2,cfg['confidence'])
        rows.append(row);boot.append(delta);vboot.append(variances)
    selected=[i for i,w in enumerate(strengths) if w in list(map(float,window))]
    if not selected or len(selected)!=len(window):
        raise ValueError('bootstrap window is missing from the frozen disorder grid')
    draws=np.stack(boot)
    win=draws[selected].mean(axis=0)
    vdraws=np.stack(vboot)
    vwin=vdraws[selected].mean(axis=0)
    # Independent strength streams: ensemble seeds include w_index.
    observed=np.array([np.std(data['G'][f'{w:.6f}'],ddof=1) for w in strengths])
    order=np.argsort(strengths);peak_index=int(np.argmax(observed))
    pos=int(np.where(order==peak_index)[0][0])
    neighbors=[float(strengths[order[max(0,pos-1)]]),float(strengths[order[min(len(order)-1,pos+1)]])]
    maxima=draws.max(axis=0)
    # Ties share weight; a constant curve must not fabricate a unique peak.
    ties=draws==maxima
    weights=ties/ties.sum(axis=0)
    probabilities=weights.mean(axis=1)
    ranking=np.argsort(-probabilities);chosen=[];mass=0.
    for index in ranking:
        chosen.append(int(index));mass+=float(probabilities[index])
        if mass>=cfg['confidence']:break
    return {'schema':1,'method':cfg['method'],'confidence':cfg['confidence'],
            'resamples':cfg['resamples'],'seed':cfg['seed'],'resampling_unit':'whole realization per disorder strength',
            'systematic_errors':'not quantified: lattice discretization, finite size, source interpretation and digitization',
            'rows':rows,
            'window':{'w':list(map(float,window)),'delta_mean_interval':_interval(win,cfg['confidence']),
                      'delta_mean_bootstrap_sem':float(win.std(ddof=1)),
                      'variance_mean_interval':_interval(vwin,cfg['confidence']),
                      'variance_mean_bootstrap_sem':float(vwin.std(ddof=1))},
            'peak':{'metric':'delta_G','domain':'registered sampled disorder grid',
                    'sampled_argmax':strengths[peak_index],
                    'sampled_ties':[strengths[i] for i in range(len(strengths)) if observed[i]==observed.max()],
                    'neighbor_bracket':neighbors,'boundary_limited':pos in (0,len(order)-1),
                    'grid':strengths,'bootstrap_argmax_probability':[float(p) for p in probabilities],
                    'bootstrap_grid_support':sorted(strengths[i] for i in chosen),
                    'support_mass':mass,
                    'height_interval':_interval(maxima,cfg['confidence']),
                    'limitations':'grid support and neighbor bracket do not bound an unobserved between-grid maximum; no sub-grid peak estimate'}}


def verify(ctx,stats):
    cfg=config(ctx)
    if cfg is None:return
    path=ctx.results_dir/'ensemble.json'
    if stats.get('sha_ensemble')!=sha_file(path):
        raise ValueError('statistics ensemble hash is stale')
    if stats.get('thresholds_sha')!=sha_file(ctx.spec('thresholds.json')):
        raise ValueError('statistics thresholds hash is stale')
    data=jload(path)
    item=(jload(ctx.spec('plateau.json'),{}).get('items') or [{}])[0]
    expect=(item.get('expect') or {}).get('delta_G')
    if stats.get('window')!=list(map(float,item.get('w',[]))) or (stats.get('plateau') or {}).get('expect')!=expect:
        raise ValueError('statistics window or expectation differs from frozen inputs')
    expected=summarize(data,cfg,stats['window'],expect)
    if expected!=stats.get('uncertainty'):
        raise ValueError('stored bootstrap uncertainty differs from raw-ensemble recomputation')
