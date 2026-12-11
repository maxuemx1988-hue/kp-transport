"""Immutable keyed realizations. Final aggregation is sealed by the CASE ledger."""
import json
import math
from pathlib import Path
from common import sha_obj, sha_file, jload

SCHEMA=1


def create(ctx, identity):
    generation=sha_obj({"schema":SCHEMA, "identity":identity})
    root=ctx.runs_dir/'ensembles'/generation
    manifest={"schema":SCHEMA,"generation":generation,"identity":identity}
    immutable(root/'manifest.json',manifest)
    return Store(ctx,root,manifest)


def immutable(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    # Fully write a unique temp then link atomically; interrupted writes stay outside *.json.
    import os, uuid
    if path.exists():
        if jload(path)!=value:raise ValueError('immutable record conflict: '+str(path))
        return
    temp=path.with_name(path.name+'.tmp-'+uuid.uuid4().hex)
    try:
        temp.write_text(json.dumps(value,sort_keys=True,allow_nan=False))
        with temp.open('rb') as stream:os.fsync(stream.fileno())
        try:os.link(temp,path)
        except FileExistsError:
            if jload(path)!=value:raise ValueError('immutable record conflict: '+str(path))
    finally:temp.unlink(missing_ok=True)


class Store:
    def __init__(self,ctx,root,manifest):
        self.ctx,self.root,self.manifest=ctx,root,manifest
        if manifest.get('generation')!=sha_obj({'schema':SCHEMA,'identity':manifest['identity']}):
            raise ValueError('ensemble identity/manifest mismatch')
    def key(self,wi,ci,seed):
        return {'generation':self.manifest['generation'],'w_index':wi,
                'W':self.manifest['identity']['w'][wi],'configuration':ci,'seed':seed}
    def add(self,wi,ci,seed,value):
        if not math.isfinite(float(value)):
            raise ValueError('non-finite realization')
        key=self.key(wi,ci,seed)
        payload={'schema':SCHEMA,'key':key,'G':float(value)}
        immutable(self.root/'samples'/f'{wi}-{ci}.json',{**payload,'sha256':sha_obj(payload)})
    def load(self,expected_seeds):
        result={};seen=set()
        for path in sorted((self.root/'samples').glob('*.json')):
            try:
                item=jload(path);key=item['key'];wi,ci=key['w_index'],key['configuration']
                if type(wi)!=int or type(ci)!=int or wi<0 or ci<0:
                    raise ValueError('invalid configuration index')
                if key!=self.key(wi,ci,expected_seeds[wi][ci]):
                    raise ValueError('seed/geometry/disorder key mismatch')
                payload={k:v for k,v in item.items() if k!='sha256'}
                if item.get('sha256')!=sha_obj(payload) or not math.isfinite(item['G']):
                    raise ValueError('corrupt realization')
                if (wi,ci) in seen or path.name!=f'{wi}-{ci}.json':
                    raise ValueError('duplicate or misplaced realization key')
                seen.add((wi,ci));result[(wi,ci)]=item['G']
            except (ValueError,TypeError,KeyError,IndexError) as exc:
                # Evidence is retained; there is no keep-last/drop-row repair.
                raise ValueError('quarantine required for '+str(path)+': '+str(exc)) from exc
        return result
    def receipt(self,expected_seeds):
        samples=self.load(expected_seeds)
        return {'schema':SCHEMA,'generation':self.manifest['generation'],
                'manifest':str((self.root/'manifest.json').relative_to(self.ctx.root)),
                'manifest_sha256':sha_file(self.root/'manifest.json'),
                'samples_digest':sha_obj(sorted((wi,ci,value) for (wi,ci),value in samples.items())),
                'n_records':len(samples)}


def verify(ctx,data):
    import ensemble
    ref=data.get('record_receipt')
    if not ref:raise ValueError('immutable ensemble record receipt missing')
    path=(ctx.root/ref['manifest']).resolve()
    allowed=(ctx.runs_dir/'ensembles').resolve()
    if allowed not in path.parents or not path.is_file() or sha_file(path)!=ref['manifest_sha256']:
        raise ValueError('immutable ensemble manifest missing or changed')
    store=Store(ctx,path.parent,jload(path))
    identity=store.manifest['identity']
    for name in ('EF','g','label','model_sha','physics_sha','geometry','solver'):
        if identity[name]!=data.get(name):raise ValueError('ensemble/record identity differs: '+name)
    if identity['w']!=data['w'] or identity['nconf']!=data['nconf'] or identity['seed_base']!=data['seed_base']:
        raise ValueError('ensemble/record grid, sample count or seed changed')
    seeds=[ensemble.seeds_for(data['seed_base'],wi,data['nconf']) for wi in range(len(data['w']))]
    samples=store.load(seeds)
    if store.receipt(seeds)!=ref or len(samples)!=len(data['w'])*data['nconf']:
        raise ValueError('ensemble record set is incomplete or changed')
    for wi,w in enumerate(data['w']):
        key=f'{w:.6f}'
        if data['seeds'].get(key)!=seeds[wi] or data['G'].get(key)!=[samples[(wi,ci)] for ci in range(data['nconf'])]:
            raise ValueError('aggregate differs from immutable keyed realizations')
    return True
