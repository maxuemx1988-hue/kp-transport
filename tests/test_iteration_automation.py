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


def test_f4_incomplete_can_close_with_success_only_if_other_gates_pass(ctx, monkeypatch):
    iterate.start(ctx)
    p = note(ctx, 'conclusion.json', dict(conclusion='done', basis='checks', remaining='none', next_action='none'))
    monkeypatch.setattr(iterate, '_audit', lambda _: {'stage': 'report', 'counts': {},
        'gates': [{'code': 'F1', 'status': 'PASS'}, {'code': 'F4', 'status': 'INCOMPLETE'}]})
    iterate.stop(ctx, 'expected', p)
    assert checks.f4(ctx)[0] == 'PASS'
