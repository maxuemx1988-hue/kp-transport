"""Adversarial provenance tests: same-value citations and legacy restamping fail."""
from pathlib import Path
import sys
import json
import copy
import pytest
sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
import provenance as P
import ledger
import register
import checks
import report
from init import scaffold
from common import jdump, sha_file
from test_task_contract import ready


@pytest.fixture
def evidence(tmp_path):
    ctx = scaffold(tmp_path)
    ready(ctx)
    register.register(ctx)
    jdump(ctx.results_dir / 'measure.json', {'value': 0.125, 'count': 8, 'same': 0.125})
    event = ledger.append(ctx, 'validation', {'file': 'results/measure.json'})
    num = P.Num(ctx)
    text = '# Exact evidence\n\n' + num.at('results/measure.json', ['value'], '.3f') + ' and ' + num.at('results/measure.json', ['count'], '.0f') + '\n'
    save(ctx, num.items, text)
    return ctx, event


def save(ctx, items, text):
    p = ctx.reports_dir / 'REPORT.md'
    p.write_text(text)
    jdump(ctx.reports_dir / 'numbers.json', {'schema': 2, 'numbers': items, 'report_sha256': sha_file(p)})


def mutate(ctx, change_item=None, change_text=None):
    reg = json.loads((ctx.reports_dir / 'numbers.json').read_text())
    text = (ctx.reports_dir / 'REPORT.md').read_text()
    if change_item: change_item(reg['numbers'][0])
    if change_text: text = change_text(text)
    save(ctx, reg['numbers'], text)


def test_exact_field_hash_event_and_integers_pass(evidence):
    ctx, event = evidence
    assert P.verify(ctx) == []
    assert checks.f1(ctx)[0] == 'PASS'
    assert checks.f3(ctx)[0] == 'PASS'
    num = P.Num(ctx)
    with pytest.raises(ValueError, match='explicit JSON path'):
        num(.125, source='results/measure.json')
    with pytest.raises(ValueError, match='differs'):
        num(.126, source='results/measure.json', path=['value'])


@pytest.mark.parametrize('edit', [
    lambda i: i.update(value=.126),
    lambda i: i.update(json_path=['missing']),
    lambda i: i.update(source='results/unknown.json'),
    lambda i: i.update(ledger_n=0),
    lambda i: i.update(event_sha256='0'*64),
    lambda i: i.update(source_sha256='0'*64),
    lambda i: i.update(text='0.126'),
])
def test_forged_numeric_reference_rejected(evidence, edit):
    ctx, _ = evidence
    mutate(ctx, change_item=edit)
    assert P.verify(ctx)


def test_changed_source_cannot_be_restamped_with_current_hash(evidence):
    ctx, _ = evidence
    p = ctx.results_dir / 'measure.json'
    jdump(p, {'value': .126, 'count': 8, 'same': .125})
    assert any('source bytes' in e for e in P.verify(ctx))
    num = P.Num(ctx)
    text = num.at('results/measure.json', ['value'], '.3f')
    save(ctx, num.items, text)
    assert P.verify(ctx)  # matching current bytes do not match producer-time seal


def test_same_number_elsewhere_does_not_cover_unregistered_occurrence(evidence):
    ctx, _ = evidence
    mutate(ctx, change_text=lambda t: t + '\nClaim .125 and 8 without citations.\n')
    assert any('unregistered number' in e for e in P.verify(ctx))


@pytest.mark.parametrize('claim', ['## Measured 42', '`42`', 'Measured 0.125'])
def test_heading_or_inline_code_cannot_hide_a_number(evidence, claim):
    ctx, _ = evidence
    mutate(ctx, change_text=lambda t: t + '\n' + claim + '\n')
    assert any('unregistered number' in e for e in P.verify(ctx))


def test_duplicate_occurrence_marker_rejected(evidence):
    ctx, _ = evidence
    mutate(ctx, change_text=lambda t: t + P.MARKER.search(t)[0])
    assert any('duplicated' in e for e in P.verify(ctx))


def test_legacy_event_is_not_upgraded_by_rendering(tmp_path):
    ctx = scaffold(tmp_path)
    jdump(ctx.results_dir / 'old.json', {'value': .5})
    # No producer-time artifact event exists. Renderer must not append one.
    before = ledger.entries(ctx)
    num = P.Num(ctx)
    save(ctx, num.items, '')
    text = num.at('results/old.json', ['value'], '.2f')
    save(ctx, num.items, text)
    assert P.verify(ctx)
    assert ledger.entries(ctx) == before


def test_raw_cannot_bypass_measured_field_provenance(evidence):
    ctx, event = evidence
    num = P.Num(ctx)
    with pytest.raises(ValueError):
        num.raw('Made up 42', 'results/measure.json', event['n'])
    process = num.raw(f"### {event['kind']} — ledger n={event['n']} ({event['time']})", f'reports/ledger.jsonl#n={event["n"]}', event['n'])
    save(ctx, num.items, process)
    assert any('outside archive' in e for e in P.verify(ctx))


def test_registry_report_bytes_binding_rejects_later_edits(evidence):
    ctx, _ = evidence
    p = ctx.reports_dir / 'REPORT.md'
    p.write_text(p.read_text() + '\nchanged prose\n')
    assert any('report bytes' in e for e in P.verify(ctx))


def test_report_numeric_spans_have_paths_seals_and_no_physics_rewrites(tmp_path):
    ctx = scaffold(tmp_path)
    ready(ctx)
    register.register(ctx)
    before = sha_file(ctx.spec('model.yaml'))
    report.build(ctx)
    assert checks.f1(ctx)[0] == 'PASS', checks.f1(ctx)
    assert checks.f3(ctx)[0] == 'PASS'
    assert sha_file(ctx.spec('model.yaml')) == before
    reg = json.loads((ctx.reports_dir / 'numbers.json').read_text())
    assert reg['schema'] == 2
    assert all(i['ledger_n'] is not None and 'json_path' in i for i in reg['numbers'] if i['kind']=='field')


def test_final_gate_snapshot_detects_status_lie(evidence):
    ctx, _ = evidence
    # F2 must not just accept the complete code set; statuses have to agree.
    gates = [{'code': g.code, 'status': 'PASS'} for g in checks.GATES]
    jdump(ctx.reports_dir / 'gates.json', {'gates': gates})
    text = '\n'.join(f'| {g.code} | rule | PASS | detail |' for g in checks.GATES)
    text = text.replace('| F1 | rule | PASS |', '| F1 | rule | FAIL |')
    (ctx.reports_dir / 'REPORT.md').write_text(text)
    assert checks.f2(ctx)[0] == 'FAIL'
