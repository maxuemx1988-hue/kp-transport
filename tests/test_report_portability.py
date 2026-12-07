"""A valid scalar lattice spacing must render; foreign source claims must not leak."""
from pathlib import Path
import shutil
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import report
from common import Ctx, jdump
import json
import ledger
from provenance import visible_text


@pytest.mark.parametrize('spacing,expected', [(1.0, 'a=[1, 1]'), ([1.0, 2.0], 'a=[1, 2]')])
def test_render_valid_spacing_and_source_specific_prose(tmp_path, spacing, expected):
    shutil.copytree(ROOT / 'templates/spec', tmp_path / 'spec')
    path = tmp_path / 'spec/model.yaml'
    sp = yaml.safe_load(path.read_text())
    sp['lattice']['a'] = spacing
    path.write_text(yaml.safe_dump(sp))
    report.build(Ctx(tmp_path))
    text = visible_text((tmp_path / 'reports/REPORT.md').read_text())
    assert expected in text
    assert 'Liu2014' not in text
    assert 'the paper does not declare an RMT class' not in text
    assert 'the paper computes one fixed geometry' not in text
    assert 'Optional analyses and Fermi-energy sweep observables' in text


def test_report_displays_deferred_measurement_target(tmp_path):
    shutil.copytree(ROOT / 'templates/spec', tmp_path / 'spec')
    ctx = Ctx(tmp_path)
    task = json.loads(ctx.spec('task.json').read_text())
    task['deferred_to'] = 'cases/measurement'
    jdump(ctx.spec('task.json'), task)
    report.build(ctx)
    text = visible_text((ctx.reports_dir / 'REPORT.md').read_text())
    assert 'deferred_to: cases/measurement' in text


def test_report_retains_zero_row_and_correct_precision_and_scope(tmp_path):
    shutil.copytree(ROOT / 'templates/spec', tmp_path / 'spec')
    ctx = Ctx(tmp_path)
    jdump(ctx.results_dir / 'ensemble.json', {'nconf': 64, 'w': [0., 2.], 'seed_base': 1,
        'G': {'0.000000': [3., 3.], '2.000000': [1., 2.]}})
    jdump(ctx.results_dir / 'stats.json', {'window': [2.], 'per_w': [
        {'W': 0., 'n': 64, 'mean': 3., 'delta': 0., 'sem': 0.},
        {'W': 2., 'n': 64, 'mean': .1, 'delta': .25, 'sem': .03}],
        'plateau': {'delta_mean': .25, 'delta_spread_rel': .1, 'mean_G_min': .1,
        'verdicts': {'flat': 'PASS', 'diffusive': 'NOT_APPLICABLE'},
        'statistical': {'n_min_window': 64, 'dg_sem_rel': .089, 'target_rel': .05,
                        'nconf_recommended': 201, 'sufficient': False}}})
    event = ledger.append(ctx, 'stats', {'file': 'results/stats.json'})
    report.build(ctx)
    text = visible_text((ctx.reports_dir / 'REPORT.md').read_text())
    assert '| 0.00 | 64 | 3 | 0 | 0 |' in text
    assert '**above the ceiling**' in text
    assert 'does not establish a UCF plateau' in text
    assert 'Overall scientific admission: **NOT ESTABLISHED**' in text
    numbers = json.loads((ctx.reports_dir / 'numbers.json').read_text())['numbers']
    assert all(n['ledger_n'] == event['n'] for n in numbers if n['source'] == 'results/stats.json')
