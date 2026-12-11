import json,sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import web_inputs as W

FIXTURE=Path(__file__).parent/'fixtures/web-inputs-only.json'

def test_saved_web_input_snapshot_is_input_only_and_hash_pinned():
    r=W.validate_snapshot(FIXTURE)
    assert r['acquisition_mode']=='structured_web_input_only'
    assert len(r['items'])==12
    assert r['items'][0]['hamiltonian_sha256']
    assert 'no linked papers' in r['scope']

def test_web_snapshot_replaces_only_ocr_and_is_revalidated(tmp_path):
    from init import scaffold
    from common import jdump,jload
    import pipeline,ledger
    ctx=scaffold(tmp_path)
    W.record(ctx,FIXTURE,'tex:2503.18091')
    assert W.verify_receipt(ctx)['items']
    assert pipeline.pdf_required(ctx) is False
    (ctx.root/'sources/unread.pdf').write_bytes(b'not opened by the adapter')
    assert pipeline.pdf_required(ctx) is True
    (ctx.root/'sources/unread.pdf').unlink()
    data=jload(ctx.root/'sources/web-inputs-only.json');data['items'][0]['hamiltonian']+=' forged'
    jdump(ctx.root/'sources/web-inputs-only.json',data)
    with pytest.raises(ValueError,match='revalidation'):W.verify_receipt(ctx)


def test_case_intake_must_select_one_entry_without_cross_dataset_context(tmp_path):
    from init import scaffold
    ctx=scaffold(tmp_path)
    with pytest.raises(ValueError,match='exactly one'):W.record(ctx,FIXTURE)
    assert not (ctx.root/'sources/web-inputs-only.json').exists()
    r=W.record(ctx,FIXTURE,'tex:2503.18091')
    assert [x['entry_id'] for x in r['items']]==['tex:2503.18091']


def test_invalid_web_intake_does_not_mutate_task(tmp_path):
    from init import scaffold
    ctx=scaffold(tmp_path);before=ctx.spec('task.json').read_bytes()
    bad=tmp_path/'bad-input.json';bad.write_text('{}')
    with pytest.raises(ValueError):W.record(ctx,bad)
    assert ctx.spec('task.json').read_bytes()==before


def test_expression_ast_rejects_execution_and_attributes():
    with pytest.raises(ValueError):W.expression_check('__import__("os").system("id")')
    with pytest.raises(ValueError):W.expression_check('x.__class__')
    assert W.expression_check('A*kx**2 + sin(ky)')

def test_snapshot_cannot_smuggle_validation_or_external_source(tmp_path):
    d=json.loads(FIXTURE.read_text());d['items'][0]['review']='PASS'
    p=tmp_path/'bad.json';p.write_text(json.dumps(d))
    with pytest.raises(ValueError,match='whitelist'):W.validate_snapshot(p)
    d=json.loads(FIXTURE.read_text());d['items'][0]['url']='https://example.org/paper.pdf'
    p.write_text(json.dumps(d))
    with pytest.raises(ValueError,match='validation webpage'):W.validate_snapshot(p)
