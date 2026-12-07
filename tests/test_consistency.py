"""Cross-file metadata must be valid when frozen, not merely unchanged later."""
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import checks
import ledger
import register
from common import Ctx
from consistency import plateau_problems
from init import scaffold


@pytest.fixture
def ctx(tmp_path):
    ctx = scaffold(tmp_path / 'case')
    from test_task_contract import ready
    ready(ctx)
    return ctx


def set_plateau(ctx, **fields):
    p = ctx.spec('plateau.json')
    d = json.loads(p.read_text())
    d['items'][0].update(fields)
    p.write_text(json.dumps(d))


def test_shipped_template_has_consistent_metadata(ctx):
    sp = yaml.safe_load(ctx.spec('model.yaml').read_text())
    assert plateau_problems(sp, json.loads(ctx.spec('plateau.json').read_text())) == []
    register.register(ctx)
    assert checks.p3(ctx)[0] == 'PASS'


def test_inherited_geometry_refused_before_registration(ctx):
    set_plateau(ctx, geometry='L50W62')
    with pytest.raises(SystemExit, match='geometry=.*targets.geometry'):
        register.register(ctx)
    assert ledger.first(ctx, 'anchors') is None
    assert checks.g3(ctx)[0] == 'FAIL'


def test_geometry_validation_not_bypassed_by_no_size_rungs(ctx):
    ctx.spec('sizes.json').write_text('{"rungs": []}')
    set_plateau(ctx, geometry='L50W62')
    assert checks.g3(ctx)[0] == 'FAIL'


def test_wrong_model_label_cannot_hide_actual_dimensions(ctx):
    p = ctx.spec('model.yaml')
    sp = yaml.safe_load(p.read_text())
    sp['targets']['geometry']['label'] = 'L50W62'
    p.write_text(yaml.safe_dump(sp))
    set_plateau(ctx, geometry='L50W62')
    assert checks.g3(ctx)[0] == 'FAIL'


def test_optional_geometry_absent_is_compatible(ctx):
    p = ctx.spec('plateau.json')
    d = json.loads(p.read_text())
    d['items'][0].pop('geometry')
    p.write_text(json.dumps(d))
    register.register(ctx)


def test_structured_width_vector_and_custom_label():
    sp = {'targets': {'geometry': {'L': 10, 'W': [8, 6], 'label': 'sample'}, 'w_grid': [0, 1]}}
    good = {'items': [{'id': 'p', 'geometry': {'L': 10, 'W': [8, 6]}, 'w': [1]}]}
    assert plateau_problems(sp, good) == []
    good['items'][0]['geometry'] = 'sample'
    assert plateau_problems(sp, good) == []
    good['items'][0]['geometry'] = 'L10W8x7'
    assert plateau_problems(sp, good)


def test_window_change_is_refused_even_before_production(ctx):
    register.register(ctx)
    set_plateau(ctx, basis='Changed explanatory metadata after freezing')
    status, detail, _ = checks.p3(ctx)
    assert status == 'FAIL' and 'plateau.json changed' in detail


def test_runtime_detects_geometry_or_window_mismatch(ctx):
    register.register(ctx)
    set_plateau(ctx, w=[12345])
    status, detail, _ = checks.g3(ctx)
    assert status == 'FAIL' and 'not on targets.w_grid' in detail
