"""Bind raw ensemble bytes to complete producer events and an intact ledger chain.

This is workflow provenance, not a signature authenticating an external author.
"""
from types import SimpleNamespace
from pathlib import Path
import ledger
from common import sha_file


def verify(path,ledger_path,artifact_name=None):
    path=Path(path);ledger_path=Path(ledger_path)
    if ledger_path.name!='ledger.jsonl':raise ValueError('sample ledger must be ledger.jsonl')
    ctx=SimpleNamespace(reports_dir=ledger_path.parent)
    ok,errors=ledger.verify(ctx)
    if not ok:raise ValueError('sample producer ledger chain invalid: '+'; '.join(errors))
    digest=sha_file(path)
    events=ledger.entries(ctx)
    seals=[e for e in events if e.get('kind')=='ensemble' and e.get('complete') is True
        and e.get('sha_ensemble')==digest
        and (artifact_name is None or e.get('artifact_file')==artifact_name)]
    if not seals:raise ValueError('raw samples have no matching complete ensemble producer event')
    event=seals[-1]
    if event.get('artifact_sha256')!=digest:raise ValueError('sample artifact digest differs from producer seal')
    if event.get('model_decision_n') is not None:
        decision=next((e for e in events if e['n']==event['model_decision_n']),{})
        if (decision.get('kind')!='model_decision' or decision.get('phase')!=event.get('model_phase')
                or (decision.get('decision') or {}).get('action')!='proceed' or decision['n']>=event['n']):
            raise ValueError('ensemble producer has no prior matching model approval')
    return {'producer_n':event['n'],'producer_sha256':event['sha'],
            'ledger_sha256':sha_file(ledger_path),'samples_sha256':digest,
            'artifact_name':event.get('artifact_file')}
