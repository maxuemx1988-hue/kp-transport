"""Delivery regressions: default report plots results; reuse cannot hide omissions."""
from pathlib import Path
import shutil
import sys
import json

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import plots
import report
import checks
from common import Ctx, jdump


@pytest.fixture
def case(tmp_path):
    shutil.copytree(ROOT / 'templates/spec', tmp_path / 'spec')
    sp = yaml.safe_load((tmp_path / 'spec/model.yaml').read_text())
    sp['targets']['disorder']['paper_mapping'] = 'W_tool=2*W_paper'
    (tmp_path / 'spec/model.yaml').write_text(yaml.safe_dump(sp))
    ctx = Ctx(tmp_path)
    jdump(ctx.build_dir / 'model.json', {})
    jdump(ctx.results_dir / 'ensemble.json', {'EF': .8, 'nconf': 3, 'seed_base': 1,
        'w': [0., 1.], 'G': {'0.000000': [3., 3., 3.], '1.000000': [1., 2., 3.]}})
    jdump(ctx.results_dir / 'stats.json', {'per_w': [
        {'W': 0., 'delta': 0., 'mean': 3.}, {'W': 1., 'delta': 1., 'mean': 2.}],
        'window': [1.], 'plateau': {'delta_mean': 1.}})
    jdump(ctx.results_dir / 'wigner.json', {'hist': {'s': [.5, 1.], 'p': [.2, .5]},
        'grid': [0., 1., 2.], 'curves': {'1': [0., .5, .1], '2': [0., .6, .1],
        '4': [0., .7, .1]}, 'best_beta': 1, 'declared_beta': 1})
    return ctx


def test_report_default_writes_and_verifies_source_backed_images(case):
    # Exercise report.main, keeping report prose out of this rendering integration.
    original_build = report.build
    def check_build(ctx):
        delivery = plots.check_figures(ctx)
        jdump(ctx.reports_dir / 'figure_check.json', delivery)
        return {'gates': [{'code': 'F5', 'stage': 'report', 'status': delivery['status']}]}
    report.build = check_build
    try:
        assert report.main(['--root', str(case.root)]) == 0
        wanted = {'G_vs_W.png', 'dG_vs_W.png', 'dG_vs_G.png', 'wigner_ps.png'}
        manifest = json.loads((case.reports_dir / 'figures.json').read_text())
        assert wanted <= set(manifest['figures'])
        assert plots.check_figures(case)['status'] == 'PASS'
        (case.figures_dir / 'dG_vs_W.png').unlink()
        assert report.main(['--root', str(case.root), '--no-figures']) == 1
    finally:
        report.build = original_build


def test_standalone_audit_f5_detects_deleted_and_unembedded_images(case):
    p = case.spec('model.yaml')
    sp = yaml.safe_load(p.read_text())
    sp['targets']['wire']['enabled'] = False
    sp['targets']['deliverables'] = []
    p.write_text(yaml.safe_dump(sp))
    jdump(case.spec('sizes.json'), {'rungs': []})
    manifest = plots.all_figures(case)
    jdump(case.reports_dir / 'figures.json', manifest)
    links = '\n'.join(f'![plot](../figures/{f})' for f in manifest['figures'])
    (case.reports_dir / 'REPORT.md').write_text(links)
    assert checks.f5(case)[0] == 'PASS'
    (case.figures_dir / 'dG_vs_W.png').unlink()
    assert checks.f5(case)[0] == 'FAIL'
    import audit
    result = {'gates': [{'code': 'F5', 'stage': 'report', 'status': 'FAIL',
                         'title': 'figure delivery', 'detail': 'deleted image'}]}
    assert audit.admit(result, 'report')[0] is False
    jdump(case.reports_dir / 'figures.json', plots.all_figures(case))
    (case.reports_dir / 'REPORT.md').write_text('No images')
    assert checks.f5(case)[0] == 'FAIL'


def test_changed_source_and_image_fail_reuse_check(case):
    jdump(case.reports_dir / 'figures.json', plots.all_figures(case))
    image = case.figures_dir / 'G_vs_W.png'
    image.write_bytes(b'broken PNG')
    assert plots.check_figures(case)['status'] == 'FAIL'
    jdump(case.reports_dir / 'figures.json', plots.all_figures(case))
    d = json.loads((case.results_dir / 'stats.json').read_text())
    d['per_w'][1]['delta'] = 2.
    jdump(case.results_dir / 'stats.json', d)
    result = plots.check_figures(case)
    assert result['status'] == 'FAIL'
    assert any('source changed' in e for e in result['errors'])


def test_montage_or_contact_sheet_is_not_a_deliverable(case):
    jdump(case.reports_dir / 'figures.json', plots.all_figures(case))
    assert plots.check_figures(case)['status'] == 'PASS'
    montage = case.figures_dir / 'standard_figures_contact_sheet.png'
    montage.write_bytes((case.figures_dir / 'G_vs_W.png').read_bytes())
    result = plots.check_figures(case)
    assert result['status'] == 'FAIL'
    assert any('unregistered figure file' in e for e in result['errors'])
    # Replacing a standard named file with a composite is caught as a byte change.
    montage.unlink()
    (case.figures_dir / 'dG_vs_G.png').write_bytes(b'composite of several plots')
    assert any('bytes changed' in e for e in plots.check_figures(case)['errors'])


def test_missing_computation_is_explicit_and_never_drawn(case):
    items = {i['file']: i for i in plots.figure_inventory(case)}
    assert items['subbands.png']['status'] == 'MISSING_DATA'
    # The template deliberately has no invented size ladder; no scaling is
    # requested until paper size evidence is extracted and registered.
    assert items['scaling.png']['status'] == 'NOT_REQUESTED'
    assert items['dos.png']['status'] == 'NOT_REQUESTED'
    assert not (case.figures_dir / 'scaling.png').exists()


def test_zero_disorder_point_and_axis_mapping_are_preserved(case, monkeypatch):
    captured = {}
    def save(fig, ctx, name):
        ax = fig.axes[0]
        captured[name] = {'x': list(ax.lines[0].get_xdata()),
                          'y': list(ax.lines[0].get_ydata()), 'xlabel': ax.get_xlabel()}
        plots.plt.close(fig)
        return name
    monkeypatch.setattr(plots, '_save', save)
    plots.dg_vs_w_and_g(case)
    assert captured['dG_vs_W.png']['x'] == [0., 1.]
    assert captured['dG_vs_W.png']['y'][0] == 0.
    assert 'W_tool=2*W_paper' in captured['dG_vs_W.png']['xlabel']


@pytest.mark.parametrize('g', [1, 2])
def test_channel_quantum_and_vertical_units_follow_g(case, monkeypatch, g):
    jdump(case.results_dir / 'wire.json', {'energies': [0., 1.], 'G': [0., float(g)],
        'g': g, 'EF': .5, 'n_channels_at_EF': g})
    def save(fig, ctx, name):
        ax = fig.axes[0]
        assert ax.get_ylabel() == r'$G$ $(e^2/h)$'
        assert any(f'{g} e^2/h' in t.get_text() for t in ax.texts)
        assert np.allclose(ax.lines[0].get_ydata(), [0., float(g)])
        plots.plt.close(fig)
    monkeypatch.setattr(plots, '_save', save)
    plots.quantized_conductance(case)
