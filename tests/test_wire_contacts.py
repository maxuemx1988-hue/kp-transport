"""Contact devices need an explicitly separate matched-wire quantisation test."""
import json
from pathlib import Path
import sys
import yaml
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import wire, plots, checks, model
from common import Ctx, jdump, sha_file
from test_leads import _case, _blocks


def contact_case(tmp_path):
    _case(tmp_path)
    sp=yaml.safe_load((tmp_path/'spec/model.yaml').read_text())
    sp['targets']['wire']={'enabled':True,'nk':201,'nE':201,'n_ef':3}
    (tmp_path/'spec/model.yaml').write_text(yaml.safe_dump(sp))
    jdump(tmp_path/'spec/thresholds.json',{'modecount_rel':.002,'wire_step_rel':.01,
          'band_edge_margin':.001,'margin_floor':1e-6,'backend_rel':1e-5})
    ctx=Ctx(tmp_path)
    sp,m,blocks=_blocks(tmp_path)
    # compile_model returns data; explicitly persist it for collect's Model.load.
    jdump(ctx.build_dir/'model.json',m.data)
    return ctx


def test_contact_produces_auxiliary_and_actual_curves_without_mutating_spec(tmp_path):
    ctx=contact_case(tmp_path)
    before={n:sha_file(ctx.spec(n)) for n in ('model.yaml','leads.yaml')}
    d=wire.collect(ctx)
    assert d['applicable']
    assert d['validation']['kind']=='matched_auxiliary'
    assert d['validation']['leads_mode']=='same'
    assert d['lead']['mode']=='separate'
    assert len(d['energies'])==len(d['G'])==len(d['mode_counts'])
    assert len(d['contact_curve']['G'])==len(d['G'])
    assert not d['contact_curve']['integer_quantisation_required']
    assert np.max(np.abs(np.asarray(d['T'])-np.round(d['T'])))<.002
    assert any(abs(v-round(v))>.01 for v in d['contact_curve']['T'])
    assert wire.gate(ctx)[0]=='PASS'
    assert checks.k3(ctx)[0]=='PASS'
    assert before=={n:sha_file(ctx.spec(n)) for n in before}
    manifest=plots.all_figures(ctx)
    assert 'quantized_conductance.png' in manifest['figures']
    inventory={i['file']:i for i in plots.figure_inventory(ctx)}
    assert inventory['quantized_conductance.png']['required']


def test_old_contact_na_cannot_hide_missing_staircase(tmp_path):
    ctx=contact_case(tmp_path)
    jdump(ctx.results_dir/'wire.json',{'applicable':False,'reason':'old separate-lead skip'})
    assert wire.gate(ctx)[0]=='INCOMPLETE'
    assert checks.k3(ctx)[0]=='INCOMPLETE'
    item=next(i for i in plots.figure_inventory(ctx) if i['file']=='quantized_conductance.png')
    assert item['required'] and item['status']=='MISSING_DATA'


def test_auxiliary_identity_does_not_replace_contact_k1(tmp_path):
    ctx=contact_case(tmp_path)
    wire.collect(ctx)
    jdump(ctx.results_dir/'clean.json',{'lead':{'mode':'separate'}})
    assert checks.k1(ctx)[0]=='NOT_APPLICABLE'
    p=ctx.results_dir/'wire.json';d=json.loads(p.read_text())
    d['validation']['auxiliary']=False;jdump(p,d)
    assert wire.gate(ctx)[0]=='INCOMPLETE'
