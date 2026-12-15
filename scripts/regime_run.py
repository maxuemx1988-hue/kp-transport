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
    # Validate any reuse before dispatching even the short-length jobs.
    # Reorder only a reused file (no solver call); keep legacy solver order.
    for ref in sorted(refs, key=lambda r: r['file']!='results/ensemble.json'):
        length = int(ref['L'])
        # Preserve v2.9 platform schedules; pilot schedules must reuse the exact baseline.
        legacy = (not __import__('feasibility').active(ctx) and
                  (study.policy(ctx) or {}).get('objective')=='ucf_platform' and
                  ref['file']==f'results/ensemble_regime_L{length}.json')
        if length == base.L and not legacy:
            if ref['file'] != 'results/ensemble.json':
                raise ValueError('baseline regime reference must reuse results/ensemble.json; do not relabel or re-solve sealed samples')
            # Reuse the same producer-sealed artifact, never alias/restamp samples.
            __import__('sample_evidence').verify(
                ctx.results_dir/'ensemble.json', ctx.reports_dir/'ledger.jsonl',
                'results/ensemble.json')
            if (data.get('geometry') != base.to_json()
                    or data.get('model_sha') != sha_file(ctx.build_dir/'model.json')
                    or data.get('physics_sha') != __import__('common').physics_sha()
                    or data.get('EF') != float(sp['targets']['energies']['EF'])
                    or data.get('g') != int(sp['basis']['degeneracy']['g'])
                    or data.get('nconf') != int(sp['targets']['ensemble']['nconf'])
                    or data.get('seed_base') != int(sp['targets']['ensemble']['seed'])
                    or data.get('w') != [float(w) for w in sp['targets']['w_grid']]):
                raise ValueError('baseline reuse model/geometry/physics/EF/g/sampling identity mismatch')
            expected_seeds = {f'{float(w):.6f}': ensemble.seeds_for(
                data['seed_base'], wi, data['nconf']) for wi,w in enumerate(data['w'])}
            if data.get('seeds') != expected_seeds:
                raise ValueError('baseline reuse seed identity mismatch')
            if __import__('assurance').enabled(ctx,'records'):
                __import__('ensemble_records').verify(ctx,data)
            continue
        expected=f"results/ensemble_regime_L{length}.json"
        if ref['file']!=expected:raise ValueError('regime ensemble path must be '+expected)
        g=device.Geometry('regime_L'+str(length),length,base.W,base.transverse_bc,base.dims,base.flux)
        ensemble.run(ctx,label='regime_L'+str(length),geometry=g)
    win=(jload(ctx.spec('plateau.json'),{}).get('items') or [{}])[0]['w']
    result=regime.evaluate(ctx,data,win)
    jdump(ctx.results_dir/'regime.json',result)
    ledger.append(ctx,'regime',{'file':'results/regime.json','status':result['status']})
    return result['status']


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',default=None)
    a=ap.parse_args(argv);status=run(Ctx(a.root));print('regime: '+status);return 0 if status==PASS else 1
if __name__=='__main__':raise SystemExit(main())
