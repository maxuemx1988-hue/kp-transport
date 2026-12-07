"""Machine-captured commands, source diffs and report completion guards."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import audit
import checks
import iterate
import ledger
import model_call
from init import scaffold


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    ctx = scaffold(tmp_path / 'case')
    monkeypatch.setattr(iterate, '_audit', lambda _: {
        'stage': 'report', 'counts': {'FAIL': 1},
        'gates': [{'code': 'T1', 'status': 'FAIL', 'stage': 'stats', 'detail': 'not flat'}]})
    return ctx


def note(ctx, name, data):
    p = ctx.root / name
    p.write_text(json.dumps(data))
    return p


def begin(ctx):
    p = note(ctx, 'proposal.json', dict(problem='test', hypothesis='one cause',
        expected_effect='observable', discriminator='read evidence', scope='spec comment',
        rollback='reverse comment', evidence=['spec/model.yaml']))
    return iterate.begin(ctx, p)


def finish(ctx, outcome='no_progress'):
    p = note(ctx, 'result.json', dict(action='diagnostic', observation='output captured',
        verification='see command', attribution='inconclusive', limitations='not physics'))
    return iterate.end(ctx, p, outcome=outcome)


def test_machine_execution_and_auto_diff(ctx):
    iterate.start(ctx)
    begin(ctx)
    with pytest.raises(ValueError, match='machine-captured'):
        finish(ctx)
    result = iterate.run_command(ctx, [sys.executable, '-c',
        "import sys; print('actual stdout'); print('actual stderr', file=sys.stderr)"])
    captured = json.loads((ctx.root / result['artifact']['path']).read_text())
    assert captured['stdout'] == 'actual stdout\n'
    assert captured['stderr'] == 'actual stderr\n'
    assert captured['returncode'] == 0
    p = ctx.spec('model.yaml')
    p.write_text(p.read_text() + '\n# change auto-captured\n')
    with pytest.raises(ValueError, match='current sources'):
        finish(ctx, 'improved')
    iterate.run_command(ctx, [sys.executable, '-c', "print('post-edit check')"])
    end = finish(ctx, 'improved')
    diff = json.loads((ctx.root / end['diff']['path']).read_text())
    assert '+# change auto-captured' in diff['patch']
    assert end['evidence_mode'] == 'machine_captured'
    assert iterate.verify(ctx)


def test_failure_and_timeout_are_not_improvement(ctx):
    iterate.start(ctx)
    begin(ctx)
    result = iterate.run_command(ctx, [sys.executable, '-c', 'raise SystemExit(3)'])
    assert result['returncode'] == 3
    result = iterate.run_command(ctx, [sys.executable, '-c', 'import time; time.sleep(5)'], timeout=.05)
    assert result['timed_out'] and result['returncode'] != 0
    with pytest.raises(ValueError, match='successful captured'):
        finish(ctx, 'improved')
    finish(ctx)


def test_duplicate_hypothesis_refused_without_new_evidence(ctx):
    iterate.start(ctx, no_progress_limit=3)
    begin(ctx)
    iterate.run_command(ctx, [sys.executable, '-c', 'print(1)'])
    finish(ctx)
    with pytest.raises(ValueError, match='duplicate attempt'):
        begin(ctx)
    p = ctx.spec('model.yaml')
    p.write_text(p.read_text() + '\n# new evidence\n')
    begin(ctx)


def test_open_and_tampered_archive_block_report_admission(ctx):
    iterate.start(ctx)
    assert checks.f4(ctx)[0] == 'INCOMPLETE'
    res = {'gates': [{'code': 'F4', 'stage': 'report', 'status': 'INCOMPLETE',
                     'title': 'archive', 'detail': 'still open'}]}
    assert audit.admit(res, 'report')[0] is False
    event = begin(ctx)
    (ctx.root / event['baseline']['path']).write_text('tampered')
    assert checks.f4(ctx)[0] == 'FAIL'


def test_stop_closes_f4_but_preserves_scientific_failure(ctx, monkeypatch):
    iterate.start(ctx)
    p = note(ctx, 'conclusion.json', dict(conclusion='stop', basis='missing evidence',
        remaining='T1', next_action='independent check'))
    iterate.stop(ctx, 'cannot_attribute', p)
    assert checks.f4(ctx)[0] == 'PASS'
    import next as next_script
    monkeypatch.setattr(checks, 'run_all', lambda _: {'stage': 'report', 'gates': [
        {'code': 'T1', 'status': 'FAIL', 'stage': 'stats'}]})
    _, red, command, hint = next_script.next_action(ctx)
    assert red and command == 'cat reports/REPORT.md'
    assert 'cannot_attribute' in hint


def test_enter_starts_failure_session_but_never_reopens_stop(ctx, monkeypatch):
    assert iterate.enter(ctx)['action'] == 'propose_or_stop'
    assert len([e for e in iterate.events(ctx) if e['kind'] == 'iteration_start']) == 1
    iterate.enter(ctx)
    assert len([e for e in iterate.events(ctx) if e['kind'] == 'iteration_start']) == 1
    p = note(ctx, 'conclusion.json', dict(conclusion='stop', basis='gap', remaining='T1', next_action='review'))
    iterate.stop(ctx, 'cannot_attribute', p)
    assert iterate.enter(ctx)['action'] == 'report_stop'


def test_enter_does_not_treat_future_or_routine_missing_output_as_failure(ctx, monkeypatch):
    monkeypatch.setattr(iterate, '_audit', lambda _: {'stage': 'build', 'counts': {}, 'gates': [
        {'code': 'B4', 'stage': 'wire', 'status': 'INCOMPLETE'},
        {'code': 'B3', 'stage': 'build', 'status': 'PASS'}]})
    assert iterate.enter(ctx)['action'] == 'continue_pipeline'
    assert iterate.state(ctx) is None


def test_auto_archives_model_proposal_but_never_executes_it(ctx, monkeypatch, tmp_path):
    monkeypatch.setattr(model_call, 'load_config', lambda _: {
        'base_url': 'https://example.invalid/v1', 'api_key': 'secret',
        'primary': 'deepseek-v4.1-flash', 'fallback': 'gpt-6.1-sol',
        'timeout': 1, 'max_tokens': 100})
    (ctx.results_dir / 'stats.json').write_text(json.dumps({'plateau': {'delta_mean': 0.39},
                                                         'samples': list(range(1000))}))
    def fake_call(messages, config, state, **kwargs):
        payload = json.loads(messages[-1]['content'])
        assert payload['evidence']['results/stats.json']['summary']['plateau']['delta_mean'] == 0.39
        assert payload['evidence']['results/stats.json']['summary']['samples']['truncated']
        assert len(json.dumps(payload['evidence'])) < 150000
        assert 'api_key' not in payload['evidence']
        return {'model': 'deepseek-v4.1-flash', 'fallback_active': False,
            'content': json.dumps(dict(problem='T1 fails', hypothesis='window is too broad',
                expected_effect='spread decreases if diagnosis is correct',
                discriminator='inspect registered window and per-W data',
                scope='diagnosis only', rollback='no changes made'))}
    monkeypatch.setattr(model_call, 'call_model', fake_call)
    result = iterate.auto(ctx, work_root=tmp_path / 'private')
    assert result['action'] == 'proposal_archived'
    assert result['model_called'] and result['model'] == 'deepseek-v4.1-flash'
    events = iterate.events(ctx)
    assert [e['kind'] for e in events] == ['iteration_start', 'iteration_begin']
    st = iterate.state(ctx)
    assert st['pending'] is not None
    assert 'rollback' in json.loads((ctx.root / st['pending']['artifact']['path']).read_text())
    # The orchestrator only opens a proposal round; no command is executed.
    assert not any(e['kind'] == 'iteration_command' for e in events)
    work = next((tmp_path / 'private').iterdir())
    assert (work / 'model-state.json').exists()
    assert 'secret' not in (work / 'model-state.json').read_text()
    assert oct((work.stat().st_mode) & 0o777) == '0o700'


def test_auto_does_not_call_model_without_blockers(ctx, monkeypatch, tmp_path):
    monkeypatch.setattr(iterate, '_audit', lambda _: {'stage': 'build', 'counts': {}, 'gates': [
        {'code': 'B3', 'status': 'PASS', 'stage': 'build', 'detail': ''}]})
    monkeypatch.setattr(model_call, 'call_model', lambda *a, **k: pytest.fail('unexpected model call'))
    result = iterate.auto(ctx, work_root=tmp_path)
    assert result['action'] == 'continue_pipeline'
    assert result['model_called'] is False
    assert iterate.state(ctx) is None


def test_audit_auto_json_is_one_machine_readable_envelope(ctx, monkeypatch, capsys):
    monkeypatch.setattr(iterate, 'auto', lambda c: {'action': 'task_complete', 'model_called': False})
    assert audit.main(['--root', str(ctx.root), '--auto', '--json', '--no-write']) == 0
    out = json.loads(capsys.readouterr().out)
    assert set(out) == {'audit', 'auto'}
    assert out['auto']['action'] == 'task_complete'


@pytest.mark.parametrize('action', ['model_error', 'blocked_env', 'invalid_proposal', 'stop_required'])
def test_audit_auto_returns_nonzero_for_failure(ctx, monkeypatch, capsys, action):
    monkeypatch.setattr(iterate, 'auto', lambda c: {'action': action, 'model_called': False})
    assert audit.main(['--root', str(ctx.root), '--auto', '--json', '--no-write']) == 1
    assert json.loads(capsys.readouterr().out)['auto']['action'] == action


def test_auto_cannot_bypass_requested_acceptance(ctx):
    with pytest.raises(SystemExit) as exc:
        audit.main(['--root', str(ctx.root), '--auto', '--complete-task'])
    assert exc.value.code == 2


def test_audit_auto_delegates_to_iterate_auto(ctx, monkeypatch, capsys):
    import audit
    seen = {}
    def fake_auto(c):
        seen['root'] = str(c.root)
        return {'action': 'continue_pipeline', 'model_called': False}
    monkeypatch.setattr(iterate, 'auto', fake_auto)
    assert audit.main(['--root', str(ctx.root), '--auto', '--json', '--no-write']) == 0
    assert seen['root'] == str(ctx.root)
    assert 'continue_pipeline' in capsys.readouterr().out


def test_auto_does_not_call_model_for_an_already_complete_task(ctx, monkeypatch, tmp_path):
    import task_contract
    monkeypatch.setattr(task_contract, 'completion', lambda c, a: (True, []))
    monkeypatch.setattr(model_call, 'call_model', lambda *a, **k: pytest.fail('unexpected model call'))
    result = iterate.auto(ctx, work_root=tmp_path)
    assert result == {'action': 'task_complete', 'model_called': False}
    assert iterate.state(ctx) is None


def test_f4_incomplete_can_close_with_success_only_if_other_gates_pass(ctx, monkeypatch):
    iterate.start(ctx)
    p = note(ctx, 'conclusion.json', dict(conclusion='done', basis='checks', remaining='none', next_action='none'))
    monkeypatch.setattr(iterate, '_audit', lambda _: {'stage': 'report', 'counts': {},
        'gates': [{'code': 'F1', 'status': 'PASS'}, {'code': 'F4', 'status': 'INCOMPLETE'}]})
    iterate.stop(ctx, 'expected', p)
    assert checks.f4(ctx)[0] == 'PASS'
