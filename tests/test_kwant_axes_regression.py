"""Regression: resolved 2D crystal coordinates must reach the real Kwant solver.
The finite square strip has two analytically open transverse modes at E=1.5t.
This is a software verification fixture, not a dataset replacement or report result.
"""
from pathlib import Path
import sys
import numpy as np
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import common,model,spec,device,kwant_backend


def test_resolved_square_crystal_uses_two_compiled_device_axes(tmp_path,monkeypatch):
    pytest.importorskip('kwant')
    (tmp_path/'spec').mkdir()
    raw={'meta':{'units':{'energy':'t','length':'a'}},
         'basis':{'dim':1,'order':['site0'],'degeneracy':{'g':2}},
         'hamiltonian':{'params':{'t':{'value':1.,'unit':'t','source':'analytic fixture'}},
                        'terms':[{'id':'onsite','class':'scalar','expr':'4*t','role':'square Laplacian'}],'hoppings':[]},
         'fields':{},
         'lattice':{'dims':2,'a':[1.,1.],
                    'crystal':{'preset':'square','bond_length':1.,'hopping':'-t','basis_order':['site0'],
                               'source':{'kind':'own','quote':'square strip fixture','locator':'regression'}}},
         'targets':{'transport_axis':'x','transverse_axes':['y'],
                    'geometry':{'L':5,'W':4,'transverse_bc':'open'},
                    'energies':{'EF':1.5},'ensemble':{'nk_modes':401}}}
    import yaml
    (tmp_path/'spec/model.yaml').write_text(yaml.safe_dump(raw))
    common.jdump(tmp_path/'spec/thresholds.json',{'backend_rel':1e-5})
    ctx=common.Ctx(tmp_path)
    resolved=spec.load(tmp_path)
    compiled=model.compile_model(resolved,ctx,write=True)
    assert len(resolved['lattice']['a'])==3  # The normalized Cartesian coordinate convention.
    assert len(compiled['a'])==2             # The actual device axes.
    original_build=device.build_blocks
    # The test isolates the backend; real CASE production retains mandatory H1.
    monkeypatch.setattr(device,'build_blocks',lambda m,g: original_build(m,g,require_certificate=False))
    out=kwant_backend.run(ctx)
    analytic_modes=sum(2*(1-np.cos(n*np.pi/5))<1.5<2*(3-np.cos(n*np.pi/5)) for n in range(1,5))
    assert analytic_modes==2
    assert out['status']=='PASS',out
    assert out['T_kwant']==pytest.approx(analytic_modes,abs=1e-8)
    assert out['T_rgf']==pytest.approx(analytic_modes,abs=1e-8)
    assert out['reference_provenance']['validation']['residual']<1e-8
