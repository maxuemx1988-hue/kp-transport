"""Read-only D2 helper: a later complete refusal is not an unsealed crash.

This does not mark a physical gate PASS. It only distinguishes completed,
independently checkable refusal from a broken invocation of the same phase.
"""
from common import jload,sha_file
import run_control,staged_execution


def resolved_refusal(ctx,events,event):
    import pipeline
    phase=event.get('phase');output=pipeline.OUTPUTS.get(phase)
    if (not output or event.get('kind')!='model_execution' or event.get('returncode')!=1 or
        event.get('disposition')!='complete_refusal' or not event.get('execution_receipt')):return False
    try:
        receipt=run_control.verify_receipt(ctx.root,event['execution_receipt'],event['execution_receipt_sha256'])
        if receipt['state']!='child_failed' or receipt['returncode']!=1 or receipt.get('timed_out') or receipt.get('remaining_processes'):return False
        artifact=ctx.root/event['artifact_file']
        if not artifact.is_file() or sha_file(artifact)!=event['artifact_sha256']:return False
        details=jload(artifact)
        for name in ('decision_n','phase','disposition','returncode','execution_receipt','execution_receipt_sha256','outputs'):
            if details[name]!=event[name]:return False
        if not (ctx.root/output).is_file() or event['outputs'][output]!=sha_file(ctx.root/output):return False
        decision=pipeline.decision_event(ctx,event['decision_n'])
        if decision['phase']!=phase or decision['decision']['action']!='proceed' or decision['n']>=event['n']:return False
        sealed=[e for e in events if e['n'] in details['producer_events'] and decision['n']<e['n']<event['n'] and e.get('model_decision_n')==decision['n']]
        return staged_execution.complete_refusal(ctx,phase,output,event['outputs'],sealed,dict(receipt,stderr=details['stderr']))
    except (KeyError,ValueError,TypeError,OSError):return False
