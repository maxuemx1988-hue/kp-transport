"""Atomic, fail-closed reservations for a shared CASE-family budget."""
from __future__ import annotations
import fcntl
import json
import math
import os
import tempfile
import time
from pathlib import Path

def _positive(x):
    return type(x) in (int,float) and math.isfinite(x) and x>0

def _load(path):
    p=Path(path)
    if not p.is_file():return {'schema':1,'cap':0.,'reservations':{}}
    d=json.loads(p.read_text())
    if not isinstance(d,dict) or d.get('schema')!=1 or not _positive(d.get('cap')) or not isinstance(d.get('reservations'),dict):raise ValueError('invalid shared budget account')
    for k,v in d['reservations'].items():
        if not k or not isinstance(v,dict) or not _positive(v.get('amount')) or not isinstance(v.get('owner'),str) or not v['owner'] or v.get('state') not in ('reserved','committed','released'):raise ValueError('invalid shared reservation')
    return d

def _write(path,d):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);fd,tmp=tempfile.mkstemp(prefix=p.name+'.',dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f:
            json.dump(d,f,sort_keys=True,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
        fd=os.open(p.parent,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def _lock(path):
    p=Path(path).with_suffix(Path(path).suffix+'.lock');p.parent.mkdir(parents=True,exist_ok=True);return p.open('a+')

def _total(d):
    return sum(float(x['amount']) for x in d['reservations'].values() if x['state'] in ('reserved','committed'))

def total(path):
    return _total(_load(path))

def snapshot(path):
    d=_load(path);used=_total(d)
    if used>d['cap']:raise ValueError('budget account overcommitted')
    return {'cap':d['cap'],'used':used,'remaining':d['cap']-used,'reservations':{k:dict(v) for k,v in sorted(d['reservations'].items())}}

def audit(path):
    d=_load(path);used=_total(d)
    if used>d['cap']:raise ValueError('budget account overcommitted')
    return {'valid':True,'cap':d['cap'],'used':used,'available':d['cap']-used,'ids':sorted(d['reservations'])}

def initialize(path,cap):
    if not _positive(cap):raise ValueError('invalid account cap')
    with _lock(path) as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);old=_load(path)
        if old['cap'] not in (0.,float(cap)) or old['reservations']:raise ValueError('account is already initialized or nonempty')
        d={'schema':1,'cap':float(cap),'reservations':old['reservations']};_write(path,d);return d

def reserve(path,reservation_id,amount,owner,*,cap=None):
    if not isinstance(reservation_id,str) or not reservation_id or not isinstance(owner,str) or not owner:raise ValueError('reservation id/owner required')
    if not _positive(amount):raise ValueError('reservation amount must be finite positive')
    with _lock(path) as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);d=_load(path)
        if cap is not None:
            if not _positive(cap):raise ValueError('invalid cap')
            if d['cap'] not in (0.,float(cap)):raise ValueError('cap immutable')
            d['cap']=float(cap)
        if not _positive(d['cap']):raise ValueError('budget account must be explicitly initialized')
        if reservation_id in d['reservations']:
            old=d['reservations'][reservation_id]
            if old['owner']==owner and old['amount']==float(amount) and old['state'] in ('reserved','committed'):return old.copy()
            raise ValueError('reservation already exists with different identity')
        used=sum(x['amount'] for x in d['reservations'].values() if x['state'] in ('reserved','committed'))
        if used+amount>d['cap']:raise ValueError('shared budget exhausted')
        row={'amount':float(amount),'owner':owner,'state':'reserved','created_at':time.time()};d['reservations'][reservation_id]=row;_write(path,d);return row.copy()

def commit(path,reservation_id,*,owner=None):return _transition(path,reservation_id,'committed',owner)
def release(path,reservation_id,*,owner=None):return _transition(path,reservation_id,'released',owner)
def _transition(path,reservation_id,state,owner):
    with _lock(path) as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);d=_load(path);row=d['reservations'].get(reservation_id)
        if not row:raise ValueError('unknown reservation')
        if owner is not None and row['owner']!=owner:raise ValueError('shared reservation owner mismatch')
        if row['state']=='committed' and state=='committed':return row.copy()
        if row['state']!='reserved' or state not in ('committed','released'):raise ValueError('invalid reservation transition')
        row['state']=state;row['updated_at']=time.time();_write(path,d);return row.copy()

def require_model2_inheritance(ctx,account_path,reservation_id,amount):
    import fullflow,ledger
    from common import jload,sha_file,Ctx
    origin=jload(ctx.spec('rerun-origin.json'),{}) or {};parent_s=origin.get('parent_case')
    if not isinstance(parent_s,str):raise ValueError('model2 budget inheritance requires parent origin')
    parent=Ctx(parent_s);ptask=jload(parent.spec('task.json'),{}) or {};ctask=jload(ctx.spec('task.json'),{}) or {}
    if ctx.root.resolve()!=parent.root.resolve().with_name(parent.root.name+'-model2-rerun'):raise ValueError('parent/sibling identity mismatch')
    if fullflow.validate_origin(ctx)!=origin or not ledger.verify(parent)[0] or not ledger.verify(ctx)[0]:raise ValueError('origin ledger invalid')
    reg=ledger.first(parent,'anchors')
    if not reg or reg.get('task_sha')!=sha_file(parent.spec('task.json')) or reg.get('budget_sha')!=sha_file(parent.spec('budget.json')):raise ValueError('parent registration/budget seal missing')
    ps=(ptask.get('study') or {}).get('screening') or {};cs=(ctask.get('study') or {}).get('screening') or {};pr=ptask.get('model_routing') or {};cr=ctask.get('model_routing') or {}
    if ps.get('account_file')!=str(account_path) or cs.get('account_file')!=str(account_path) or ps.get('reservation_id')!=reservation_id or cs.get('reservation_id')!=reservation_id or pr.get('budget_root')!=cr.get('budget_root') or Path(pr.get('budget_root','')).resolve()!=Path(account_path).resolve().parent:raise ValueError('parent/child reservation identity mismatch')
    receipt=jload(parent.reports_dir/'model2-rerun.json',{}) or {};digest=sha_file(ctx.spec('rerun-origin.json'))
    if receipt.get('case')!=str(ctx.root) or receipt.get('origin_sha256')!=digest or not any(e['kind']=='fullflow_rerun' and e.get('case')==str(ctx.root) and e.get('origin_sha256')==digest for e in ledger.entries(parent)):raise ValueError('parent takeover receipt/event missing')
    spent=ledger.ensemble_wall_s(parent);event=ledger.first(ctx,'fullflow_origin')
    if not event or event.get('parent_spent_s')!=spent or origin.get('parent_spent_s')!=spent:raise ValueError('parent spent not inherited')
    row=_load(account_path)['reservations'].get(reservation_id)
    if not row or row['owner']!=str(parent.root) or row['state']!='committed' or row['amount']!=float(amount) or spent>=amount*3600:raise ValueError('parent budget not available/committed')
    return {'mode':'inherit','parent':str(parent.root),'spent_s':spent,'amount':float(amount),'origin_sha256':digest}
