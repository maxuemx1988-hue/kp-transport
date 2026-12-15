"""Check budget units against independently computed L*(cross section)^3 ratios."""
from pathlib import Path
import sys
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import common,device,ensemble


def configuration(tmp_path,total=50):
    (tmp_path/'spec').mkdir(exist_ok=True)
    common.jdump(tmp_path/'spec/budget.json',{'estimate':{'cpuh_per_config':.00014,'total_cpuh':total},'caps':{'factor':1.}})
    return {'_root':str(tmp_path),'targets':{'geometry':{'L':496,'W':40,'transverse_bc':'open'}},'lattice':{'dims':2}}


def blocks(L,W):
    class B:pass
    b=B();b.geo=device.Geometry('fixture',L,[W],dims=2)
    return b


def test_scaled_geometry_compares_pilot_to_scaled_reference_cost(tmp_path):
    sp=configuration(tmp_path)
    # 1.0s is under the conservative 0.504*(1.25)^4=1.230s envelope.
    out=ensemble.budget_check(blocks(620,50),sp,10,80,1.0)
    assert out['verdict']==common.PASS,out
    assert out['geometry_cost_factor']==pytest.approx(1.25**4)


def test_base_geometry_cost_cap_is_not_waived(tmp_path):
    sp=configuration(tmp_path)
    out=ensemble.budget_check(blocks(496,40),sp,10,80,1.)
    assert out['verdict']==common.FAIL
    assert any('pilot' in x for x in out['reasons'])


def test_total_budget_cap_still_uses_actual_measured_cost(tmp_path):
    sp=configuration(tmp_path,total=.1)
    out=ensemble.budget_check(blocks(620,50),sp,10,80,1.)
    assert out['verdict']==common.FAIL
    assert out['projected_cpuh']==pytest.approx(800/3600)
    assert any('spent' in x for x in out['reasons'])
