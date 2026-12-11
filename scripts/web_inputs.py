"""Input-only structured webpage snapshot validation; never opens linked papers.

Expressions are screened as a small arithmetic AST, not evaluated. This module
records provenance only; human/model-reviewed spec construction remains separate.
"""
from __future__ import annotations
import argparse, ast, hashlib, json, math
from pathlib import Path
from common import Ctx,jload,jdump,sha_file

ALLOWED_AST=(ast.Expression,ast.BinOp,ast.UnaryOp,ast.Add,ast.Sub,ast.Mult,ast.Div,ast.Pow,ast.USub,ast.UAdd,ast.Name,ast.Constant,ast.Call,ast.Load)
FUNCTIONS={'sin','cos','tan','exp','sqrt','log'}
FORBIDDEN_FIELDS={'expected','curve','review','quality','completeness','label','rating','verdict','validation_result'}

def expression_check(expr):
    if not isinstance(expr,str):raise ValueError('Hamiltonian expression must be preserved as source text')
    try:tree=ast.parse(expr,mode='eval')
    except SyntaxError as e:raise ValueError('invalid expression syntax') from e
    for n in ast.walk(tree):
        if not isinstance(n,ALLOWED_AST):raise ValueError('expression contains forbidden syntax: '+type(n).__name__)
        if isinstance(n,ast.Call) and (not isinstance(n.func,ast.Name) or n.func.id not in FUNCTIONS):raise ValueError('only sin/cos/tan/exp/sqrt/log calls are allowed')
        if isinstance(n,ast.Name) and n.id.startswith('__'):raise ValueError('dunder names are forbidden')
    return hashlib.sha256(expr.encode()).hexdigest()

def validate_snapshot(snapshot):
    d=jload(snapshot)
    if not isinstance(d,dict) or not isinstance(d.get('dataset_version'),str) or not isinstance(d.get('items'),list):raise ValueError('snapshot needs dataset_version and input items')
    out=[]
    for item in d['items']:
        if not isinstance(item,dict) or not item.get('entry_id') or not item.get('url','').startswith('http://10.200.69.244:31037/validation/'):raise ValueError('entry must identify a validation webpage; external sources are not accepted')
        if set(item)-{'entry_id','url','title','fetched_at','page_sha256','input_parameters','hamiltonian','inputs_sha256'}:raise ValueError('snapshot has fields outside webpage input/Hamiltonian whitelist')
        for field in ('page_sha256','inputs_sha256'):
            value=item.get(field)
            if not isinstance(value,str) or len(value)!=64 or any(c not in '0123456789abcdef' for c in value):
                raise ValueError(field+' must be a lowercase SHA256 hex capture assertion')
        rows=item.get('input_parameters')
        if not isinstance(rows,list):raise ValueError('input_parameters rows missing')
        for row in rows:
            if not isinstance(row,list) or len(row)!=6:raise ValueError('input parameter rows must have six columns')
            path=str(row[0]).lower()
            if any(x in path for x in FORBIDDEN_FIELDS):raise ValueError('non-input validation/quality field is forbidden')
        h=item.get('hamiltonian')
        if not isinstance(h,str) or not h.strip():raise ValueError('webpage Hamiltonian expression is absent')
        # Web Hamiltonian prose/formula is archived as untrusted text. Never parse
        # or execute it here; expression_check is available only for a separately
        # isolated expression field and is deliberately not called on page prose.
        expr_sha=hashlib.sha256(h.encode()).hexdigest()
        out.append({'entry_id':item['entry_id'],'url':item['url'],'title':item.get('title'),
            'fetched_at':item.get('fetched_at'),'page_sha256':item.get('page_sha256'),
            'inputs_sha256':item.get('inputs_sha256'),'hamiltonian_sha256':expr_sha,
            'input_rows':len(rows),'input_snapshot_sha256':hashlib.sha256(json.dumps(rows,ensure_ascii=False,sort_keys=True).encode()).hexdigest()})
    return {'schema':1,'acquisition_mode':'structured_web_input_only','dataset_version':d['dataset_version'],
            'snapshot_sha256':sha_file(snapshot),'items':out,
            'scope':'parameter and Hamiltonian input fields only; no linked papers/PDFs or validation labels',
            'capture_evidence':'page_sha256 and inputs_sha256 are unverified capture assertions; only archived snapshot bytes are independently hashed here',
            'limitations':'snapshot receipt is workflow provenance, not source authenticity or correctness; HTML capture is not present in this adapter'}

def verify_receipt(ctx):
    import ledger
    dest=ctx.root/'sources/web-input-receipt.json'
    events=[e for e in ledger.entries(ctx) if e['kind']=='web_input_receipt']
    if not dest.is_file() or not events or events[-1].get('sha256')!=sha_file(dest):
        raise ValueError('structured webpage input receipt missing or changed')
    data=jload(dest);expected=validate_snapshot(ctx.root/'sources/web-inputs-only.json')
    if any(data.get(k)!=v for k,v in expected.items()) or events[-1].get('snapshot_sha256')!=expected['snapshot_sha256']:
        raise ValueError('web receipt differs from input-only snapshot revalidation')
    return data


def record(ctx,snapshot,entry_id=None):
    import ledger
    if ledger.first(ctx,'anchors') or any(e['kind']=='model_decision' for e in ledger.entries(ctx)):
        raise ValueError('capture web inputs before source/design decisions and registration; use a fresh CASE')
    receipt=validate_snapshot(snapshot)
    source=jload(snapshot)
    if entry_id is not None:
        selected=[x for x in source['items'] if x['entry_id']==entry_id]
        if len(selected)!=1:raise ValueError('requested entry_id is absent or duplicated')
        source={**source,'items':selected}
    elif len(source['items'])!=1:
        raise ValueError('a CASE intake must select exactly one webpage entry with --entry-id')
    snapshot_copy=ctx.root/'sources/web-inputs-only.json'
    if snapshot_copy.exists():raise ValueError('web input snapshot already exists; use a fresh CASE to replace acquisition evidence')
    task=jload(ctx.spec('task.json'),{}) or {};routing=task.get('model_routing') or {}
    routing['acquisition']={'mode':'structured_web','receipt':'sources/web-input-receipt.json'}
    task['model_routing']=routing
    snapshot_copy.parent.mkdir(parents=True,exist_ok=True);jdump(snapshot_copy,source)
    receipt=validate_snapshot(snapshot_copy)
    receipt['snapshot_file']='sources/web-inputs-only.json'
    dest=ctx.root/'sources/web-input-receipt.json';jdump(dest,receipt)
    jdump(ctx.spec('task.json'),task)
    ledger.append(ctx,'web_input_receipt',{'file':'sources/web-input-receipt.json','sha256':sha_file(dest),'snapshot_sha256':receipt['snapshot_sha256'],'items':len(receipt['items'])})
    return receipt

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',required=True);ap.add_argument('--snapshot',required=True);ap.add_argument('--entry-id')
    a=ap.parse_args(argv);ctx=Ctx(a.root).require_spec();r=record(ctx,Path(a.snapshot),a.entry_id);print('input-only webpage receipt: '+str(len(r['items']))+' entry(s)');return 0
if __name__=='__main__':raise SystemExit(main())
