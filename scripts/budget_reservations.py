"""Atomic shared budget reservations for new, not-yet-registered work.

This is deliberately a small file-backed service: one account file, one lock,
unique reservation IDs, fail-closed accounting. It does not alter historical
CASE ledgers and never authorizes a scientific claim.
"""
from __future__ import annotations
import fcntl
import json
import math
import os
import tempfile
import time
from pathlib import Path


def _positive(value):
    return type(value) in (float,int) and math.isfinite(value) and value>0


def _load(path):
    if not Path(path).is_file():
        return {'schema': 1, 'cap': 0.0, 'reservations': {}}
    data=json.loads(Path(path).read_text())
    if not isinstance(data,dict) or data.get('schema')!=1 or not _positive(data.get('cap')) or not isinstance(data.get('reservations'),dict):
        raise ValueError('invalid shared budget account')
    for key,row in data['reservations'].items():
        if (not key or not isinstance(row,dict) or not _positive(row.get('amount')) or
                not isinstance(row.get('owner'),str) or not row['owner'] or
                row.get('state') not in ('reserved','committed','released')):
            raise ValueError('invalid shared budget reservation')
    return data


def _write(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name+'.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(data, f, indent=2, sort_keys=True, allow_nan=False); f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name): os.unlink(name)


def _lock(path):
    p = Path(path).with_suffix(Path(path).suffix+'.lock')
    p.parent.mkdir(parents=True, exist_ok=True)
    return p.open('a+')


def initialize(path, cap):
    """Create one immutable empty account before CASE design begins."""
    if not _positive(cap):raise ValueError('invalid account cap')
    with _lock(path) as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        old=_load(path)
        if old.get('cap',0) not in (0,float(cap)):raise ValueError('cap is immutable')
        if old.get('reservations'):raise ValueError('cannot initialize an account with reservations')
        data={'schema':1,'cap':float(cap),'reservations':old.get('reservations',{})}
        _write(path,data)
        return data


def reserve(path, reservation_id, amount, owner, *, cap=None):
    if not isinstance(reservation_id, str) or not reservation_id:
        raise ValueError('reservation id required')
    if not isinstance(owner, str) or not owner:
        raise ValueError('reservation owner required')
    if not _positive(amount):
        raise ValueError('reservation amount must be positive')
    with _lock(path) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = _load(path)
        if cap is not None:
            if not _positive(cap): raise ValueError('invalid cap')
            if data.get('cap', 0) not in (0, cap): raise ValueError('cap is immutable')
            data['cap'] = float(cap)
        data.setdefault('reservations', {})
        if reservation_id in data['reservations']:
            existing=data['reservations'][reservation_id]
            if existing.get('owner')==owner and existing.get('amount')==float(amount) and existing.get('state') in ('reserved','committed'):
                return existing.copy()
            raise ValueError('reservation already exists with different identity')
        used = sum(float(x['amount']) for x in data['reservations'].values()
                   if x.get('state') in ('reserved', 'committed'))
        if used + amount > float(data.get('cap', 0)): raise ValueError('shared budget exhausted')
        data['reservations'][reservation_id] = {'amount': float(amount), 'owner': owner,
                                                'state': 'reserved', 'created_at': time.time()}
        _write(path, data)
        return data['reservations'][reservation_id].copy()


def commit(path, reservation_id, *, owner=None):
    return _transition(path, reservation_id, 'committed', owner)


def release(path, reservation_id, *, owner=None):
    return _transition(path, reservation_id, 'released', owner)


def _transition(path, reservation_id, state, owner):
    with _lock(path) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = _load(path); row = data.get('reservations', {}).get(reservation_id)
        if not row: raise ValueError('unknown reservation')
        if owner is not None and row['owner']!=owner:raise ValueError('shared reservation owner mismatch')
        if row['state']=='committed' and state=='committed':return row.copy()
        allowed=(row['state']=='reserved' and state in ('committed','released'))
        if not allowed:raise ValueError('invalid reservation transition')
        row['state'] = state; row['updated_at'] = time.time(); _write(path, data)
        return row.copy()
