"""Regime baseline must reuse its own producer-sealed base, never relabel/re-solve it."""
from pathlib import Path
import sys
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import common,device,ledger,regime_run


def setup_case(tmp_path,monkeypatch,*,sealed=True,baseline_file='results/ensemble.json'):
    (tmp_path/'spec').mkdir()
    ctx=common.Ctx(tmp_path)
    common.jdump(ctx.build_dir/'model.json',{'model':'analytic test fixture'})
    sp={'basis':{'degeneracy':{'g':2}},'lattice':{'dims':2},
        'targets':{'geometry':{'label':'L5W4','L':5,'W':4,'transverse_bc':'open'},
                   'energies':{'EF':1.5},'ensemble':{'nconf':50,'seed':77},
                   'w_grid':[.65],'disorder':{'kind':'scalar'}}}
    geo=device.geometry_from_spec(sp)
    data={'kind':'ensemble','EF':1.5,'g':2,'geometry':geo.to_json(),'seed_base':77,'nconf':50,'w':[.65],
          'G':{'0.650000':[2.]*50},'seeds':{'0.650000':regime_run.ensemble.seeds_for(77,0,50)},
          'model_sha':common.sha_file(ctx.build_dir/'model.json'),'physics_sha':common.physics_sha(),
          'disorder':'scalar','solver':{'backend':'rgf','eta':1e-8}}
    common.jdump(ctx.results_dir/'ensemble.json',data)
    ledger.append(ctx,'anchors',{'test_only':True})
    if sealed:
        digest=common.sha_file(ctx.results_dir/'ensemble.json')
        ledger.append(ctx,'ensemble',{'file':'results/ensemble.json','sha_ensemble':digest,'complete':True})
    monkeypatch.setattr(regime_run.spec,'load',lambda root:sp)
    monkeypatch.setattr(regime_run.study,'policy',lambda c:{'regime':{'method':'ohmic_length','ensembles':[{'L':5,'file':baseline_file}]}})
    monkeypatch.setattr(__import__('pipeline'),'guard',lambda *a:None)
    calls=[]
    monkeypatch.setattr(regime_run.ensemble,'run',lambda *a,**kw:calls.append(kw))
    monkeypatch.setattr(regime_run.regime,'evaluate',lambda *a:{'status':'PASS','test_only':True})
    common.jdump(ctx.spec('plateau.json'),{'items':[{'w':[.65]}]})
    return ctx,calls


def test_sealed_baseline_reference_does_not_call_solver(tmp_path,monkeypatch):
    ctx,calls=setup_case(tmp_path,monkeypatch)
    assert regime_run.run(ctx)==common.PASS
    assert calls==[]


def test_missing_producer_seal_cannot_be_reused(tmp_path,monkeypatch):
    ctx,calls=setup_case(tmp_path,monkeypatch,sealed=False)
    with pytest.raises(ValueError,match='producer|seal'):
        regime_run.run(ctx)
    assert calls==[]


def test_relabelled_baseline_path_is_rejected(tmp_path,monkeypatch):
    ctx,calls=setup_case(tmp_path,monkeypatch,baseline_file='results/ensemble_regime_L5.json')
    with pytest.raises(ValueError,match='baseline|reuse|ensemble.json'):
        regime_run.run(ctx)
    assert calls==[]
