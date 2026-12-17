"""Preregistered-window or independent exploration -> confirmation evidence.

Selection uses only exploration conductances; immutable receipt and raw snapshot
are frozen before confirmation. A reused realization seed cannot confirm a window.
"""
import argparse
from pathlib import Path
import numpy as np
from common import jload,jdump,sha_file,sha_obj,PASS,FAIL,INCOMPLETE,Ctx


def select(data,cfg):
    grid=sorted(float(w) for w in data['w'])
    minimum=int(cfg.get('min_points',3));flat=float(cfg['variance_flat_rel'])
    if minimum<3:raise ValueError('window selection needs at least three disorder points')
    candidates=[]
    for start in range(len(grid)):
        for stop in range(start+minimum,len(grid)+1):
            ws=grid[start:stop];arrays=[np.asarray(data['G'][f'{w:.6f}'],dtype=float) for w in ws]
            if any(len(a)<2 or not np.isfinite(a).all() for a in arrays):raise ValueError('exploration samples must be finite and complete')
            var=np.array([a.var(ddof=1) for a in arrays]);mean=float(var.mean())
            spread=float(np.ptp(var)/mean) if mean>0 else float('inf')
            if (spread<=flat and all(float(cfg['min_mean_G'])<a.mean()<float(cfg['max_mean_G']) for a in arrays)):
                # Deterministic choice: longest window, then smallest spread, then lowest W.
                candidates.append((-len(ws),spread,ws[0],ws))
    if not candidates:raise ValueError('no exploration window meets the declared selection rule; do not relax after seeing confirmation')
    return min(candidates)[3]


def verify(ctx,data):
    import study,ledger
    cfg=(study.policy(ctx) or {}).get('window_selection') or {}
    kind=cfg.get('kind')
    window=(jload(ctx.spec('plateau.json'),{}).get('items') or [{}])[0].get('w') or []
    if len(window)<3:return {'status':FAIL,'reason':'confirmation window needs >=3 strengths'}
    if kind=='preregistered':
        if not cfg.get('basis'):return {'status':INCOMPLETE,'reason':'a priori window needs an explicit basis'}
        return {'status':PASS,'kind':kind,'reason':'window frozen before confirmation; no search on confirmation data','window':window}
    if kind!='independent_exploration':return {'status':INCOMPLETE,'reason':'declare a priori window or independent exploration selection'}
    p=ctx.spec('window-selection.json');receipt=jload(p,{}) or {}
    source=ctx.root/'sources/window-exploration.json';d=jload(source,{}) or {}
    if not d or receipt.get('exploration_sha256')!=sha_file(source):return {'status':FAIL,'reason':'exploration snapshot hash missing/changed'}
    try:
        proof=__import__('sample_evidence').verify(source,ctx.root/'sources/exploration/ledger.jsonl',receipt.get('exploration_artifact'))
    except (ValueError,OSError) as exc:return {'status':FAIL,'reason':'exploration provenance: '+str(exc)}
    if proof['producer_sha256']!=receipt.get('producer_sha256') or proof['ledger_sha256']!=receipt.get('ledger_sha256'):
        return {'status':FAIL,'reason':'exploration producer snapshot differs from selection receipt'}
    if receipt.get('rule')!=cfg.get('rule') or select(d,cfg['rule'])!=window or receipt.get('window')!=window:
        return {'status':FAIL,'reason':'selected window differs from independently reconstructed rule'}
    same_hamiltonian=(bool(d.get('hamiltonian_sha')) and d.get('hamiltonian_sha')==data.get('hamiltonian_sha')) or (bool(d.get('model_sha')) and d.get('model_sha')==data.get('model_sha'))
    if not same_hamiltonian or d.get('EF')!=data.get('EF') or d.get('geometry')!=data.get('geometry'):
        return {'status':FAIL,'reason':'exploration and confirmation Hamiltonian/EF/geometry differ'}
    if not (d.get('physics_sha')==data.get('physics_sha') or (d.get('solver_sha') and d.get('solver_sha')==data.get('solver_sha'))) or (d.get('disorder_protocol_sha')!=data.get('disorder_protocol_sha')):
        return {'status':FAIL,'reason':'exploration and confirmation numerical/disorder protocol differs'}
    if d.get('solver')!=data.get('solver') or d.get('disorder')!=data.get('disorder') or d.get('g')!=data.get('g'):
        return {'status':FAIL,'reason':'exploration and confirmation physics differ'}
    exploratory=[s for seeds in d.get('seeds',{}).values() for s in seeds]
    confirmed=[s for seeds in data.get('seeds',{}).values() for s in seeds]
    if not exploratory or not confirmed or set(exploratory)&set(confirmed):return {'status':FAIL,'reason':'exploration and confirmation require disjoint realization seeds'}
    event=ledger.first(ctx,'anchors')
    if not event or (event.get('input_artifacts') or {}).get('spec/window-selection.json')!=sha_file(p):
        return {'status':INCOMPLETE,'reason':'window selection receipt not frozen before confirmation'}
    return {'status':PASS,'kind':kind,'window':window,'exploration_sha256':sha_file(source),
        'reason':'window reconstructed from separate exploration; confirmation seeds are disjoint'}


def prepare(ctx,source,rule):
    import ledger,shutil,study
    if ledger.first(ctx,'anchors'):raise ValueError('select in a fresh unregistered confirmation CASE')
    path=Path(source).resolve();d=jload(path)
    if path.parent.name!='results':raise ValueError('exploration input must be a producer-sealed results/ ensemble in an existing CASE')
    src_root=path.parent.parent
    proof=__import__('sample_evidence').verify(path,src_root/'reports/ledger.jsonl',str(path.relative_to(src_root)))
    window=select(d,rule)
    dest=ctx.root/'sources/window-exploration.json'
    if dest.exists():raise ValueError('exploration snapshot exists; preserve it and use a fresh CASE')
    dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
    chain=ctx.root/'sources/exploration/ledger.jsonl';chain.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src_root/'reports/ledger.jsonl',chain)
    receipt={'schema':1,'exploration_sha256':sha_file(dest),'window':window,'rule':rule,
        'exploration_artifact':proof['artifact_name'],'producer_sha256':proof['producer_sha256'],
        'ledger_sha256':proof['ledger_sha256'],
        'scope':'exploration only; confirmation must use independent seeds; no confirmation samples used'}
    jdump(ctx.spec('window-selection.json'),receipt)
    task=jload(ctx.spec('task.json'));task['study']['window_selection']={'kind':'independent_exploration','rule':rule};jdump(ctx.spec('task.json'),task)
    plateau=jload(ctx.spec('plateau.json'));plateau['items'][0]['w']=window;plateau['items'][0]['basis']='Independent exploration selection: spec/window-selection.json'
    jdump(ctx.spec('plateau.json'),plateau)
    ledger.append(ctx,'window_selection',{'file':'spec/window-selection.json','snapshot_sha256':sha_file(dest),'window':window})
    return receipt


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',required=True);ap.add_argument('--exploration',required=True);ap.add_argument('--rule',required=True)
    a=ap.parse_args(argv);r=prepare(Ctx(a.root),a.exploration,jload(a.rule));print('selected exploration window: '+str(r['window']));return 0
if __name__=='__main__':raise SystemExit(main())
