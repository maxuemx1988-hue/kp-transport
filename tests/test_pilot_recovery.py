import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import pipeline,recovery_evidence,common,ledger
from init import scaffold


def test_recovery_refusal_requires_complete_evidence(tmp_path,monkeypatch):
    ctx=scaffold(tmp_path);report=ctx.reports_dir/'REPORT.md';report.parent.mkdir(exist_ok=True);report.write_text('refusal')
    digest=common.sha_file(report);common.jdump(ctx.reports_dir/'gates.json',{'gates':[{'status':'FAIL'}]})
    common.jdump(ctx.reports_dir/'numbers.json',{'report_sha256':digest})
    receipt=ctx.root/'runs/executions/r/receipt.json'
    common.jdump(receipt,dict(returncode=1,state='child_failed',timed_out=False,remaining_processes=[],logs={}))
    raw=dict(phase='report',decision_n=1,returncode=1,disposition='complete_refusal',execution_receipt='runs/executions/r/receipt.json',
             execution_receipt_sha256=common.sha_file(receipt),outputs={'reports/REPORT.md':digest},producer_events=[],stderr='')
    path=ctx.results_dir/'model_execution_2.json';common.jdump(path,raw)
    event=dict(raw,n=2,kind='model_execution',artifact_file='results/model_execution_2.json',artifact_sha256=common.sha_file(path))
    monkeypatch.setattr(pipeline,'decision_event',lambda c,n:dict(n=n,phase='report',decision=dict(action='proceed')))
    assert recovery_evidence.resolved_refusal(ctx,[event],event)
    for k,v in [('phase','sizes'),('returncode',0),('execution_receipt_sha256','bad'),('disposition','timed_out')]:
        assert not recovery_evidence.resolved_refusal(ctx,[event],dict(event,**{k:v}))
    report.write_text('edited')
    assert not recovery_evidence.resolved_refusal(ctx,[event],event)
