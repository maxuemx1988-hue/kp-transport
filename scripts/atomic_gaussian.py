"""Finite, open, single-orbital atomistic Gaussian disorder. W is K0, not RMS.

Use exact (untruncated) Gaussian sums in bounded tiles. Distinct impurity
locations; uniform amplitudes. K0 is set in expectation, not per realization.
"""
from functools import lru_cache
import numpy as np
from scipy.spatial.distance import cdist


def protocol(sp):
    geo=sp.get('_crystal_geometry') or {};target=sp['targets'];cfg=target['disorder']
    axes=[target['transport_axis'],*target['transverse_axes']]
    if len(axes)!=2 or not geo or len(geo['sites'])!=sp['basis']['dim'] or cfg.get('strength_axis')!='K0_exact_finite':
        raise ValueError('requires 2D explicit site-major single orbital crystal and finite K0 axis')
    return dict(cfg,cell_vectors=[geo['vectors'][geo['axes'].index(x)] for x in axes],
                site_positions=[s['position'] for s in geo['sites']])


def kernel(x,y,xi):
    return np.exp(cdist(x,y,'sqeuclidean')*(-.5/xi**2))


@lru_cache(maxsize=4)
def normalize(L,W,vectors,sites,xi,density,hbar_v):
    if not (0<density<=1 and xi>0 and hbar_v>0 and np.isfinite([density,xi,hbar_v]).all()):
        raise ValueError('invalid Gaussian parameters')
    v=np.asarray(vectors,float);s=np.asarray(sites,float)
    if v.shape!=(2,2) or s.ndim!=2 or s.shape[1]!=2 or not np.isfinite(v).all() or not np.isfinite(s).all():
        raise ValueError('invalid Cartesian coordinates')
    n=L*W*len(s); k=int(np.floor(n*density+.5))
    if not 1<=k<=n or n>20000:raise ValueError('unresolved impurity count or excessive exact kernel')
    area=abs(np.linalg.det(v))*L*W
    x=(np.indices((L,W)).reshape(2,-1).T@v)[:,None,:]+s
    x=x.reshape(-1,2)
    if len(np.unique(x,axis=0))!=n:raise ValueError('duplicate atomic positions')
    # K0 = A/(hbar*v*N)^2 * (nimp/N) * delta^2/3 * sum_j (sum_i Fij)^2
    squared=sum(float(np.sum(kernel(x[i:i+128],x,xi).sum(axis=1)**2)) for i in range(0,n,128))
    coefficient=area/(hbar_v*n)**2*(k/n)*squared/3
    if not np.isfinite(coefficient) or coefficient<=0:raise ValueError('invalid K0 normalization')
    return x,k,coefficient


def draw(geo,cfg,strength,rng):
    if geo.dims!=2 or geo._tbc()!=['open'] or cfg['strength_axis']!='K0_exact_finite':
        raise ValueError('finite K0 requires open 2D geometry')
    if not np.isfinite(strength) or strength<0:raise ValueError('invalid K0')
    vectors=tuple(map(tuple,cfg['cell_vectors']));sites=tuple(map(tuple,cfg['site_positions']))
    xi=cfg['xi'];L=geo.L;W=geo.W[0]
    x,k,c=normalize(L,W,vectors,sites,xi,cfg['density'],cfg['hbar_v'])
    delta=np.sqrt(strength/c);centers=x[rng.choice(len(x),k,replace=False)]
    amplitudes=rng.uniform(-delta,delta,size=k)
    field=np.concatenate([kernel(x[i:i+128],centers,xi)@amplitudes for i in range(0,len(x),128)])
    return field.reshape(L,W,len(sites))
