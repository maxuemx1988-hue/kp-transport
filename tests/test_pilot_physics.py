import sys
from pathlib import Path
import numpy as np,pytest,yaml
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import atomic_gaussian as ag, device,model,spec,common,kwant_backend


def test_gaussian_atomic_exact_and_moment():
    cfg=dict(strength_axis='K0_exact_finite',cell_vectors=[[1.,0],[0,1.]],site_positions=[[0,0],[.25,.2]],xi=.35,hbar_v=1.2,density=.25)
    geo=device.Geometry('test',2,2);seed=99
    p=device.make_disorder('atomic_gaussian_k0',.6,np.random.default_rng(seed),disorder_cfg=cfg,geometry=geo)
    coords=np.array([[i+x,j+y] for i in range(2) for j in range(2) for x,y in cfg['site_positions']]); n=len(coords)
    F=np.array([[np.exp(-np.linalg.norm(x-y)**2/(2*.35**2)) for y in coords] for x in coords])
    cov=F@F.T*.25/3; amplitude=np.sqrt(.6*1.2**2*n**2/(4*cov.sum()))
    rng=np.random.default_rng(seed);indices=rng.choice(n,2,replace=False)
    expected=F[:,indices]@rng.uniform(-amplitude,amplitude,2)
    values=np.concatenate([p(i,(j,)).diagonal() for i in range(2) for j in range(2)])
    np.testing.assert_allclose(values,expected,atol=1e-13)
    assert not np.isclose(values[0],values[1])
    assert not ag.draw(geo,cfg,0.,rng).any()
    samples=np.array([ag.draw(geo,cfg,.6,rng).flatten() for _ in range(6000)])
    assert np.std(np.mean(samples**2,axis=1))>.01
    assert 4*np.mean(samples.sum(axis=1)**2)/(n*1.2)**2==pytest.approx(.6,rel=.06)
    with pytest.raises(ValueError):ag.draw(device.Geometry('test',2,2,'periodic'),cfg,.6,rng)
    with pytest.raises(ValueError):ag.draw(geo,cfg,-1.,rng)


def test_kwant_3d_open_z(tmp_path):
    pytest.importorskip('kwant');c=common.Ctx(tmp_path);c.spec_dir.mkdir()
    sp={'meta':{'units':{'energy':'t','length':'a'}},'basis':{'dim':1,'order':['site0'],'degeneracy':{'g':2}},
        'hamiltonian':{'params':{'t':{'value':1.,'unit':'t','source':'fixture'}},'hoppings':[],
        'terms':[dict(id='mass',expr='t*(kx**2+ky**2+kz**2)',role='fixture',**{'class':'kinetic'})]},
        'fields':{},'lattice':{'dims':3,'a':[1,1,1],'mapping':{'rule':'sine-cosine','declared_powers':dict(x=2,y=2,z=2)}},
        'targets':{'transport_axis':'z','transverse_axes':['x','y'],'geometry':dict(L=5,W=[2,3],transverse_bc='open'),
        'energies':{'EF':3.3},'ensemble':{'nk_modes':401}}}
    c.spec('model.yaml').write_text(yaml.safe_dump(sp));common.jdump(c.spec('thresholds.json'),{'backend_rel':1e-5})
    model.compile_model(spec.load(tmp_path),c);out=kwant_backend.run(c)
    transverse=[4-2*np.cos(i*np.pi/3)-2*np.cos(j*np.pi/4) for i in (1,2) for j in (1,2,3)]
    count=sum(e<3.3<e+4 for e in transverse)
    assert count==2 and out['status']=='PASS'
    assert out['T_kwant']==pytest.approx(count) and out['T_rgf']==pytest.approx(count)
    assert out['T_over_gN']==pytest.approx(1.)
