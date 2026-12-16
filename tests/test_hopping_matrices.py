import sys
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import spec,model
from common import Ctx

@pytest.mark.parametrize('form',['operators','nested','text','matrix'])
def test_explicit_z_transport(tmp_path,form):
    ops=['(M0-2*Mx-2*My-2*Mz)*tz','Mx*tz+A/(2*I)*tx','My*tz-A/(2*I)*ty','Mz*tz']
    p=dict(M0=-.4,Mx=-.5,My=-.5,Mz=-.5,A=1.)
    sp={'basis':{'dim':2,'tensor':[{'name':'t','dim':2}]},'hamiltonian':{'params':p,'terms':[],'hoppings':[]},'lattice':{'dims':3,'a':[1]*3},'targets':{'transport_axis':'z','transverse_axes':['x','y']}}
    for i,raw in enumerate(ops):
        matrix=spec.parse_expr(raw,sp)
        for sign in ([1,-1] if i else [1]):
            R=[0]*3
            if i:R[i-1]=sign
            m=matrix if sign==1 else matrix.H
            values=[[str(v) for v in row] for row in m.tolist()]
            expr={'operators':raw if sign==1 else raw.replace('/(2*I)','/(-2*I)'), 'nested':values, 'text':str(values).replace("'",''), 'matrix':str(m)}[form]
            sp['hamiltonian']['hoppings'].append(dict(R=R,expr=expr))
    ctx=Ctx(tmp_path);ctx.build_dir.mkdir(exist_ok=True)
    model.compile_model(sp,ctx);m=model.Model.load(tmp_path)
    assert m.data['axes']==['z','x','y']
    for k in np.random.default_rng(123).uniform(-3,3,(12,3)):
        z,x,y=k;mass=-.4+sum(1-np.cos(k));f=1.7*(np.sin(x)+1j*np.sin(y))
        np.testing.assert_allclose(m.h(k,{'A':1.7}),[[mass,f],[f.conjugate(),-mass]],atol=1e-12)

@pytest.mark.parametrize('bad',['[[1,2]]','[[1,2],[3]]','[[0,kx],[kx,0]]','bad*tx','2','[[0,oo],[0,1]]'])
def test_invalid_matrix(bad):
    with pytest.raises(ValueError):spec.hopping_matrix(bad,{},2,{'tx':spec._pauli(2)[1]})
