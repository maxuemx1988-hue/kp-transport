from pathlib import Path
import sys,copy
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import pytest
from init import scaffold
from common import jload,jdump,sha_file
import feasibility as F, spec, device, model, ledger
A={'min_mean_G':5,'max_clean_fraction':.25}

@pytest.mark.parametrize('n,status',[(0,'NO_CHANNEL'),(1,'EMPTY_RANGE'),(20,'EMPTY_RANGE'),(21,'CANDIDATE'),(34,'CANDIDATE')])
def test_strict(n,status):
    assert F.bounds(n,A)['status']==status
    assert not F.bounds(n,A)['platform_established']

@pytest.mark.parametrize('n',[False,float('nan'),-1,1.1,None])
def test_bad_counts(n):
    with pytest.raises(ValueError):F.bounds(n,A)

def case(tmp_path):
    c=scaffold(tmp_path);sp=spec.load(c.root);sp['targets']['leads']={'mode':'separate','EF':1.}
    row=dict(E=.8,n_modes=30,n_modes_device=20,n_modes_bound=20,n_modes_fine=30,n_modes_device_fine=20,stable=True,gN=30,g=1,e_lead=1.,verdict='PASS')
    return c,sp,dict(status='PASS',rows=[row],geometry=device.geometry_from_spec(sp).to_json())

def test_contact_active(tmp_path):
    c,sp,data=case(tmp_path)
    assert F.screen_rows(data,sp,A)['status']=='EMPTY_RANGE'
    for k,x in [('n_modes_fine',29),('n_modes_device_fine',21),('E',.9),('g',2),('stable',False),('n_modes_bound',30),('e_lead',.9)]:
        bad=copy.deepcopy(data);bad['rows'][0][k]=x
        with pytest.raises(ValueError):F.screen_rows(bad,sp,A)
    data['geometry']['L']+=1
    with pytest.raises(ValueError):F.screen_rows(data,sp,A)

def test_preview_no_write(tmp_path):
    c=scaffold(tmp_path); sp=spec.load(c.root)
    with pytest.raises(ValueError,match='resource'):F.preview(c,sp,A,1)
    out=F.preview(c,sp,A)
    assert out['status']=='EMPTY_RANGE' and out['clean_capacity']==9
    assert not (c.build_dir/'model.json').exists() and not ledger.entries(c)
    # Large transverse cross-section (>512 block dim) uses sparse mode counter up to 4096.
    sp_large=copy.deepcopy(sp)
    sp_large['targets']['geometry']['W']=260
    sp_large['targets']['ensemble']['nk_modes']=15
    out_large=F.preview(c,sp_large,A)
    assert out_large['clean_capacity']>0

def test_real_clean_binding(tmp_path):
    import solve
    c=scaffold(tmp_path);sp=spec.load(c.root)
    task=jload(c.spec('task.json'));task.update(status='ready',model_routing={'required':False});task['study']['acceptance']['min_mean_G']=1
    jdump(c.spec('task.json'),task);jdump(c.spec('screening.json'),F.preview(c,sp,task['study']['acceptance']))
    ledger.append(c,'anchors',{'input_artifacts':{'spec/'+p.name:sha_file(p) for p in c.spec_dir.glob('*') if p.is_file()}})
    model.compile_model(sp,c);solve.clean(c)
    assert F.verify_clean(c,sp)['clean_capacity']==9
    p=c.results_dir/'clean.json';p.write_text(p.read_text()+' ')
    with pytest.raises(ValueError,match='seal'):F.verify_clean(c,sp)
