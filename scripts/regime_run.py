"""Run the preregistered fixed-width Ohmic length diagnostics using trusted ensemble producer."""
import argparse
import copy
from common import Ctx,jload,jdump,PASS,FAIL,sha_file
import device,ensemble,spec,study,ledger,regime


def run(ctx):
    sp=spec.load(ctx.root);cfg=(study.policy(ctx) or {}).get('regime') or {}
    __import__('pipeline').guard(ctx,'regime')
    base=device.geometry_from_spec(sp)
    if cfg.get('method')!='ohmic_length':raise ValueError('declare study.regime.method=ohmic_length before registration')
    if not ledger.first(ctx,'anchors'):raise ValueError('regime production requires registration')
    data=jload(ctx.results_dir/'ensemble.json',{}) or {}
    if not data:raise ValueError('confirmation ensemble missing')
    refs=cfg.get('ensembles') or []
    for ref in refs:
        expected=f"results/ensemble_regime_L{int(ref['L'])}.json"
        if ref['file']!=expected:raise ValueError('regime ensemble path must be '+expected)
        g=device.Geometry('regime_L'+str(ref['L']),int(ref['L']),base.W,base.transverse_bc,base.dims,base.flux)
        ensemble.run(ctx,label='regime_L'+str(ref['L']),geometry=g)
    win=(jload(ctx.spec('plateau.json'),{}).get('items') or [{}])[0]['w']
    result=regime.evaluate(ctx,data,win)
    jdump(ctx.results_dir/'regime.json',result)
    ledger.append(ctx,'regime',{'file':'results/regime.json','status':result['status']})
    return result['status']


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',default=None)
    a=ap.parse_args(argv);status=run(Ctx(a.root));print('regime: '+status);return 0 if status==PASS else 1
if __name__=='__main__':raise SystemExit(main())
