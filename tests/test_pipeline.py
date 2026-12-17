"""Model-1 main flow and isolated OCR/iteration routing, without provider traffic."""
import io
import json
from pathlib import Path
import sys
import pytest
import yaml
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import pipeline as P
import model_call as M
import ledger
from common import jdump,sha_file
from init import scaffold


@pytest.fixture
def routed(tmp_path,monkeypatch):
    ctx=scaffold(tmp_path/'case')
    task=json.loads(ctx.spec('task.json').read_text())
    task.update(status='ready',model_routing={'required':True,'pdf_required':False},study=None)
    task['assurance'].update(runtime=False,records=False,statistics=False)
    jdump(ctx.spec('task.json'),task)
    monkeypatch.setattr(P,'private_dir',lambda _:tmp_path/'private')
    (tmp_path/'private').mkdir()
    monkeypatch.setattr(M,'load_config',lambda _:dict(base_url='https://invalid.test/v1',api_key='never-store-key',
                        primary='model-one',fallback='model-two',image_ocr='ocr-model',
                        image_ocr_fallback='ocr-fallback'))
    def call(messages,cfg,state,**kwargs):
        assert kwargs['allow_failover'] is False
        assert state['active']=='primary'
        return {'model':cfg['primary'],'content':json.dumps({'action':'proceed','reason':'test evidence',
                 'plan':'compile the stated model','checks':'Hermiticity and independent limits'}),'fallback_active':False}
    monkeypatch.setattr(M,'call_model',call)
    return ctx


def test_unapproved_register_cannot_generate_or_freeze_inputs(routed):
    import register
    before=routed.spec('model.yaml').read_bytes()
    with pytest.raises(ValueError,match='approved stages'):
        register.register(routed)
    assert routed.spec('model.yaml').read_bytes()==before
    assert ledger.first(routed,'anchors') is None


def test_decision_accepts_a_single_json_block_and_structured_checklists():
    content = '```json\n' + json.dumps({'action': 'proceed', 'reason': 'evidence',
               'plan': ['compile'], 'checks': ['Hermiticity']}) + '\n```'
    result = P.validate_decision(content)
    assert json.loads(result['plan']) == ['compile']
    with pytest.raises(ValueError):
        P.validate_decision('unstructured model commentary')


def test_truncated_implicit_budget_retries_same_model_and_state(routed,monkeypatch):
    calls=[];original=M.call_model
    def truncate_once(messages,cfg,state,**kw):
        calls.append((id(state),cfg['primary'],kw.get('max_tokens')))
        if len(calls)==1:
            state['attempts'].append({'status':'truncated_response'})
            raise M.ModelError('truncated')
        return original(messages,cfg,state,**kw)
    monkeypatch.setattr(M,'call_model',truncate_once)
    assert P.checkpoint(routed,'source')['decision']['action']=='proceed'
    assert calls[0][:2]==calls[1][:2] and calls[1][2]>=32768


def test_explicit_token_ceiling_is_respected(routed,monkeypatch):
    def fail(messages,cfg,state,**kw):
        state['attempts'].append({'status':'truncated_response'})
        raise M.ModelError('truncated')
    monkeypatch.setattr(M,'call_model',fail)
    with pytest.raises(M.ModelError):P.checkpoint(routed,'source',max_tokens=8192)
    assert not ledger.of(routed,'model_decision')


def test_stats_checkpoint_supplies_real_ensemble_evidence(routed,monkeypatch):
    ctx=routed
    P.checkpoint(ctx,'source');P.checkpoint(ctx,'design')
    raw={'w':[0.,.65],'G':{'0.000000':[20.,20.],'0.650000':[5.,7.]},
         'EF':1.5,'g':2,'nconf':2,'seed_base':777,'geometry':{'L':310,'W':25}}
    jdump(ctx.results_dir/'ensemble.json',raw)
    observed={}
    original=M.call_model
    def capture(messages,*a,**kw):
        observed.update(json.loads(messages[-1]['content'])['evidence'])
        return original(messages,*a,**kw)
    monkeypatch.setattr(M,'call_model',capture)
    P.checkpoint(ctx,'stats')
    row=observed['results/ensemble.json']
    assert row['sha256']==sha_file(ctx.results_dir/'ensemble.json')
    assert row['nconf']==2 and row['EF']==1.5
    assert row['per_w'][1]['mean']==6 and row['per_w'][1]['var']==2


def test_stats_checkpoint_rejects_unsealed_samples(routed,monkeypatch):
    ctx=routed
    task=json.loads(ctx.spec('task.json').read_text());task['assurance']['records']=True
    jdump(ctx.spec('task.json'),task)
    P.checkpoint(ctx,'source');P.checkpoint(ctx,'design')
    jdump(ctx.results_dir/'ensemble.json',{'w':[0.],'G':{'0.000000':[20.,20.]}})
    with pytest.raises(ValueError,match='receipt missing'):
        P.checkpoint(ctx,'stats')


def test_model_interpretation_cannot_be_skipped(routed):
    with pytest.raises(ValueError, match='approve source'):
        P.checkpoint(routed, 'build')
    P.checkpoint(routed, 'source')
    with pytest.raises(ValueError, match='approve design'):
        P.checkpoint(routed, 'build')


def test_next_uses_model_one_checkpoint_not_direct_script(routed):
    import next as N
    assert 'decide source' in N.next_action(routed)[2]
    P.checkpoint(routed, 'source')
    assert 'decide design' in N.next_action(routed)[2]


def test_main_stages_always_use_model_one_and_stale_approval_is_rejected(routed):
    ctx=routed
    e=P.checkpoint(ctx,'source')
    assert e['model']=='model-one'
    assert 'approval_dependencies' in e
    # Writing another model_decision_* receipt into results/ must not invalidate an unconsumed approval
    e_design=P.checkpoint(ctx,'design')
    P.authorize(ctx,'source',e['n'])
    P.authorize(ctx,'design',e_design['n'])
    ctx.spec('model.yaml').write_text(ctx.spec('model.yaml').read_text()+'\n# changed\n')
    with pytest.raises(ValueError,match='stale'):
        P.authorize(ctx,'source',e['n'])


def test_direct_producer_cannot_bypass_required_model_decision(routed):
    with pytest.raises(ValueError,match='model routing required'):
        ledger.append(routed,'ensemble',{'wall_s':1})
    assert not ledger.entries(routed)


def test_run_uses_only_trusted_commands_and_records_outputs(routed,monkeypatch):
    ctx=routed
    P.checkpoint(ctx,'source');P.checkpoint(ctx,'design')
    e=P.checkpoint(ctx,'build')
    class Result:
        returncode=0;stdout='compiled';stderr=''
    def run(argv,**kwargs):
        assert argv[1].endswith('/model.py')
        assert kwargs['env']['KP_MODEL_PHASE']=='build'
        jdump(ctx.build_dir/'model.json',{'test':'model'})
        return Result()
    monkeypatch.setattr(P.subprocess,'run',run)
    result=P.execute(ctx,'build',e['n'])
    assert result['outputs']['build/model.json']==sha_file(ctx.build_dir/'model.json')
    assert P.gate(ctx)[0]=='PASS'
    with pytest.raises(ValueError):
        P.execute(ctx,'build',e['n'])
    jdump(ctx.build_dir/'model.json',{'test':'tampered'})
    assert P.gate(ctx)[0]=='FAIL'


@pytest.mark.parametrize('runtime',[False,True])
def test_real_scripts_close_the_routed_derivation_flow(routed,runtime):
    from test_task_contract import ready
    ctx = routed
    ready(ctx, 'derivation')
    task = json.loads(ctx.spec('task.json').read_text())
    task['model_routing'] = {'required': True, 'pdf_required': False,'decision_role':'model1'}
    task['deliverables'] = []
    task['assurance'].update(runtime=runtime,records=runtime)
    jdump(ctx.spec('task.json'), task)
    sp = yaml.safe_load(ctx.spec('model.yaml').read_text())
    sp['targets']['wire']['enabled'] = False
    ctx.spec('model.yaml').write_text(yaml.safe_dump(sp))
    P.checkpoint(ctx, 'source'); P.checkpoint(ctx, 'design')
    for phase in ('register', 'build', 'layers', 'symmetry', 'report'):
        event = P.checkpoint(ctx, phase)
        execution = P.execute(ctx, phase, event['n'])
        record = json.loads((ctx.root / execution['artifact_file']).read_text())
        assert execution['returncode'] == 0, record
    assert P.gate(ctx)[0] == 'PASS', P.gate(ctx)
    decisions=[e for e in ledger.entries(ctx) if e['kind']=='model_decision']
    assert all(e.get('decision_role','model1')=='model1' and e['model']=='model-one' for e in decisions)
    import checks
    assert checks.f1(ctx)[0] == 'PASS', checks.f1(ctx)
    assert checks.f2(ctx)[0] == 'PASS', checks.f2(ctx)


def test_required_pdf_needs_image_ocr_before_decisions(routed):
    t=json.loads(routed.spec('task.json').read_text());t['model_routing']['pdf_required']=True
    jdump(routed.spec('task.json'),t)
    with pytest.raises(ValueError,match='image-OCR'):
        P.checkpoint(routed,'source')


def test_pdf_pages_record_actual_ocr_fallback_and_persist_evidence(routed,monkeypatch):
    import pymupdf
    ctx=routed;p=ctx.root/'sources/paper.pdf';p.parent.mkdir()
    doc=pymupdf.open();doc.new_page().insert_text((20,30),'A short paper page');doc.save(p);doc.close()
    seen=[]
    def call(messages,cfg,state,**kwargs):
        seen.append((cfg['primary'],cfg['fallback']))
        assert cfg['primary']==cfg['image_ocr']=='ocr-model'
        assert cfg['fallback']==cfg['image_ocr_fallback']=='ocr-fallback'
        assert kwargs['allow_failover'] is True
        assert messages[0]['content'][1]['image_url']['url'].startswith('data:image/png;base64,')
        return {'model':cfg['fallback'],'content':'Transcribed page text'}
    monkeypatch.setattr(M,'call_model',call)
    P.ocr(ctx,'sources/paper.pdf',[1])
    event=ledger.entries(ctx)[-1]
    assert seen==[('ocr-model','ocr-fallback')]
    assert event['model']=='ocr-fallback' and P.valid_ocr(ctx,event)
    data=json.loads((ctx.root/event['artifact_file']).read_text())
    assert data['model']=='ocr-fallback'
    assert data['ocr_primary']=='ocr-model' and data['ocr_fallback']=='ocr-fallback'
    assert data['tiles'][0]['model']=='ocr-fallback'
    (ctx.root/data['image']).write_bytes(b'changed')
    assert not P.valid_ocr(ctx,event)


def test_pdf_optout_does_not_skip_a_present_source_pdf(routed):
    p = routed.root / 'sources/paper.pdf'
    p.parent.mkdir(); p.write_bytes(b'PDF source exists')
    with pytest.raises(ValueError, match='image-OCR'):
        P.checkpoint(routed, 'source')


def test_ocr_requires_every_page_not_a_single_token_receipt(routed, monkeypatch):
    import pymupdf
    ctx = routed
    path = ctx.root / 'sources/paper.pdf'
    path.parent.mkdir()
    document = pymupdf.open()
    document.new_page(); document.new_page()
    document.save(path); document.close()
    monkeypatch.setattr(M, 'call_model', lambda messages, cfg, state, **kw:
                        {'model': cfg['primary'], 'content': 'OCR page'})
    P.ocr(ctx, 'sources/paper.pdf', [1])
    assert not P.ocr_complete(ctx)
    P.ocr(ctx, 'sources/paper.pdf', [2])
    assert P.ocr_complete(ctx)


def test_model_revise_decision_blocks_execution(routed, monkeypatch):
    P.checkpoint(routed, 'source'); P.checkpoint(routed, 'design')
    monkeypatch.setattr(M, 'call_model', lambda messages, cfg, state, **kw:
                        {'model': cfg['primary'], 'content': json.dumps({
                            'action': 'revise', 'reason': 'missing evidence',
                            'plan': 'fix inputs first', 'checks': 'validate again'})})
    receipt = P.checkpoint(routed, 'build')
    with pytest.raises(ValueError, match='not approved'):
        P.execute(routed, 'build', receipt['n'])
    assert not (routed.build_dir / 'model.json').exists()


def test_missing_source_decision_or_unwrapped_build_never_passes(routed):
    assert P.gate(routed)[0]=='INCOMPLETE'
    P.checkpoint(routed,'source');P.checkpoint(routed,'design')
    jdump(routed.build_dir/'model.json',{})
    assert P.gate(routed)[0]=='INCOMPLETE'


@pytest.mark.parametrize('bad', ['empty','truncated','schema'])
def test_iteration_unusable_primary_output_switches_to_model_two(tmp_path,bad):
    cfg={'base_url':'https://invalid.test','api_key':'secret','primary':'one','fallback':'two'}
    state=M.load_state(tmp_path/'s.json',cfg);seen=[]
    def opener(req,timeout):
        name=json.loads(req.data)['model'];seen.append(name)
        content=json.dumps({'action':'proceed','reason':'r','plan':'p','checks':'c'})
        finish='stop'
        if name=='one':
            if bad=='empty':content=''
            elif bad=='truncated':finish='length'
            else:content='{}'
        return io.BytesIO(json.dumps({'choices':[{'message':{'content':content},'finish_reason':finish}]}).encode())
    reply=M.call_model([{}],cfg,state,opener=opener,response_validator=P.validate_decision)
    assert seen==['one','one','two'] and reply['fallback_active']
    assert state['active']=='fallback'


def test_main_pipeline_and_ocr_never_substitute_on_bad_response(tmp_path):
    cfg={'base_url':'https://invalid.test','api_key':'secret','primary':'one','fallback':'two'}
    state=M.load_state(tmp_path/'s.json',cfg);seen=[]
    def opener(req,timeout):
        seen.append(json.loads(req.data)['model']);return io.BytesIO(b'{}')
    with pytest.raises(M.ModelError):
        M.call_model([{}],cfg,state,opener=opener,allow_failover=False)
    assert seen==['one'] and state['active']=='primary'
