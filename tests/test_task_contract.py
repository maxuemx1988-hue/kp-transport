"""Task scope is explicit, frozen and cannot be replaced by a diagnostic subset."""
import json
from pathlib import Path
import sys
import pytest
import yaml
sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
from init import scaffold
import task_contract as T
import register
import ledger
from common import jdump


def configure_size_protocol(ctx):
    from size_protocol import make_internal_rungs
    sp = yaml.safe_load(ctx.spec('model.yaml').read_text())
    factors = [1.0, 1.25, 1.5, 2.0]
    sizes = {'schema': 3, 'protocol': 'internal_fixed_aspect',
             'scale_factors': factors, 'aspect_tolerance_rel': .02,
             'block_period_cells': 1, 'bootstrap': 2000, 'bootstrap_seed': 8142026,
             'w': list(map(float, sp['targets'].get('w_grid', []))), 'window': [.3], 'paper_source_claim': None,
             'paper_rungs': [], 'paper_curves': []}
    sizes['rungs'] = make_internal_rungs(sp, factors)
    jdump(ctx.spec('sizes.json'), sizes)
    budget=json.loads(ctx.spec('budget.json').read_text())
    # Synthetic fixture historically allowed 10000 x 2 for the full ladder.
    # Pin both values explicitly rather than inheriting the production defaults.
    budget['estimate']['total_cpuh']=10000
    budget['caps']['factor']=2
    budget['entry_hard_cap_cpuh']=20000
    jdump(ctx.spec('budget.json'),budget)
    return sizes


def ready(ctx, mode='solver_validation'):
    sp = yaml.safe_load(ctx.spec('model.yaml').read_text())
    if mode in ('conductance_curve', 'ucf'):
        configure_size_protocol(ctx)
    task = {'schema': 1, 'status': 'ready', 'mode': mode,
            'assurance': {'schema':1,'diagnostics':True,'references':True},
            'request': 'Validate this model and solver', 'objective': 'Check clean transport',
            'scope_basis': 'Initial solver validation only, not a UCF claim',
            'coverage': [{'id': 'main', 'conditions': [
                {'path': ['targets', 'geometry'], 'equals': sp['targets']['geometry']},
                {'path': ['hamiltonian', 'params'], 'equals': sp['hamiltonian']['params']},
                {'path': ['targets', 'energies'], 'equals': sp['targets']['energies']}]}],
            'deliverables': ['results/clean.json'], 'excluded': ['UCF amplitude']}
    jdump(ctx.spec('task.json'), task)
    # Generic fixtures keep analytic controls out of anchors.json under the new rule.
    anchors = json.loads(ctx.spec('anchors.json').read_text())
    theory = [a for a in anchors.get('items', []) if a.get('kind') == 'theory']
    for item in theory:
        item.setdefault('derivation', 'analytic theory control registered separately from paper values')
    anchors['items'] = [a for a in anchors.get('items', []) if a.get('kind') != 'theory']
    jdump(ctx.spec('anchors.json'), anchors)
    jdump(ctx.spec('theory_controls.json'), {'items': theory})
    return task


def test_theory_expectation_is_not_a_registered_case_anchor(tmp_path):
    ctx = scaffold(tmp_path)
    task = ready(ctx, 'solver_validation')
    jdump(ctx.spec('task.json'), task)
    anchors = json.loads(ctx.spec('anchors.json').read_text())
    anchors['items'] = [{
        'id': 'ucf_goe', 'metric': 'delta_G', 'kind': 'theory',
        'role': 'falsifier', 'definition': 'delta_G.disorder_ensemble_fixed_EF',
        'conditions': {'EF': 0.8, 'W': 'window'}, 'expect': 0.3651,
        'tolerance': {'rel': 0.3}, 'source': 'Lee-Stone',
    }]
    jdump(ctx.spec('anchors.json'), anchors)
    with pytest.raises(SystemExit, match='theory.*controls'):
        register.register(ctx)
    jdump(ctx.spec('anchors.json'), {'items': [{
        'id': 'clean_modecount', 'metric': 'T_over_gN', 'kind': 'algorithmic',
        'role': 'prediction', 'definition': 'clean_limit.T_over_gN',
        'conditions': {'EF': 0.8}, 'expect': 1.0,
        'tolerance': {'rel': 0.002}, 'source': 'Landauer identity'}]})
    jdump(ctx.spec('theory_controls.json'), {'items': [{
        'id': 'ucf_goe', 'kind': 'theory', 'metric': 'delta_G',
        'expect': 0.3651, 'source': 'Lee-Stone 1985',
        'derivation': 'sqrt(2/(15*beta)) with beta=1 from C3b',
        'definition': 'delta_G.disorder_ensemble_fixed_EF'}]})
    register.register(ctx)


def test_project_case_set_is_frozen_before_registration(tmp_path):
    root = tmp_path / 'project'
    a = scaffold(root / 'cases/a')
    b = scaffold(root / 'cases/b')
    ready(a)
    ready(b)
    project = {'schema': 1, 'status': 'ready', 'request': 'both branches',
               'objective': 'validate each branch', 'scope_basis': 'full requested set',
               'cases': [{'id': 'a', 'root': 'cases/a'}, {'id': 'b', 'root': 'cases/b'}]}
    jdump(root / 'project.json', project)
    assert T.project_contract(root, register=True)[0]
    project['cases'].pop()
    jdump(root / 'project.json', project)
    assert any('changed' in e for e in T.project_contract(root)[1])
    assert not T.project_contract(root, register=True)[0]


def test_scaffold_draft_blocks_registration(tmp_path):
    ctx = scaffold(tmp_path)
    with pytest.raises(SystemExit, match='draft'):
        register.register(ctx)
    assert ledger.first(ctx, 'anchors') is None


def test_paper_ucf_anchor_forces_a_measuring_mode(tmp_path):
    """A derivation contract cannot preregister the paper's Delta_G and then skip it."""
    ctx = scaffold(tmp_path)
    task = ready(ctx, 'derivation')  # excluded: ['UCF amplitude']
    task['excluded'] = ['No UCF plateau or Delta_G value is claimed.']
    jdump(ctx.spec('task.json'), task)
    jdump(ctx.spec('anchors.json'), {'items': [{
        'id': 'fig3a_delta_G', 'metric': 'delta_G', 'kind': 'paper', 'role': 'falsifier',
        'definition': 'delta_G.disorder_ensemble_fixed_EF', 'expect': 0.39,
        'tolerance': {'rel': 0.3}, 'quote': 'the theoretical result of 0.390',
        'locator': 'Fig. 3', 'from_claim': 'Fig 3', 'source': 'PRB 111, 214203'}]})
    errors = T.validate(ctx)
    assert any('paper UCF anchor' in e for e in errors)
    assert any('contradictory' in e for e in errors)
    # The same preregistration is legal once the mode measures the ensemble, and a
    # sentence that *claims* the plateau must not be read as denying it.
    task = ready(ctx, 'conductance_curve')
    task['excluded'] = ["No quasi-1D RMT universality claim (T2/R2 NA: L/W=1); "
                        "the claim is the paper's Fig.3(a) plateau only."]
    jdump(ctx.spec('task.json'), task)
    errors = T.validate(ctx)
    assert not any('paper UCF anchor' in e for e in errors)
    assert not any('contradictory' in e for e in errors)


def test_paper_ucf_anchor_requires_the_comparison_and_flatness_gate(tmp_path):
    ctx = scaffold(tmp_path)
    task = ready(ctx, 'conductance_curve')
    task['excluded'] = ['No RMT universality claim']
    jdump(ctx.spec('task.json'), task)
    jdump(ctx.spec('anchors.json'), {'items': [{
        'id': 'fig3a_delta_G', 'metric': 'delta_G', 'kind': 'paper', 'role': 'falsifier',
        'definition': 'delta_G.disorder_ensemble_fixed_EF', 'conditions': {'W': 'window', 'EF': 0.8},
        'expect': 0.39, 'tolerance': {'rel': 0.3},
        'quote': 'the theoretical result of 0.390', 'locator': 'Fig. 3',
        'from_claim': 'Fig 3', 'source': 'PRB 111, 214203'}]})
    jdump(ctx.spec('extracted.json'), {'items': [{'claim': 'Fig 3', 'quote': 'q', 'locator': 'Fig. 3',
        'value': '0.39'}]})
    jdump(ctx.spec('plateau.json'), {'items': [{'id': 'w', 'geometry': 'L40W32',
        'w': [0.3], 'expect': {'delta_G': 0.39}, 'tolerance': {'rel': 0.3}, 'basis': 'fig'}]})
    configure_size_protocol(ctx)
    register.register(ctx)
    codes = set(T.MODE_GATES['conductance_curve'] + T.OUTPUT_GATES + ['P5'])
    rows = [{'code': c, 'status': 'PASS'} for c in codes]
    ok, errors = T.completion(ctx, {'gates': rows})
    # Missing output files, but the required gate set now includes the anchor and flatness checks.
    required_missing = {e.split(':')[0] for e in errors if 'missing gate' in e}
    assert {'A1', 'A2', 'A3', 'A4', 'T1'} <= required_missing
    for name in set(T.BASE_FILES + T.MODE_FILES['conductance_curve'] + task['deliverables']):
        p = ctx.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('{}')
    for code in ('G3', 'T4'):
        rows.append({'code':code,'status':'PASS'})
    rows += [{'code': c, 'status': 'PASS'} for c in ('A1', 'A2', 'A3', 'A4', 'T1', 'B4', 'K3')]
    assert T.completion(ctx, {'gates': rows})[0]
    # A vacuous NA on the paper anchor must not count as satisfied.
    next(r for r in rows if r['code'] == 'A1')['status'] = 'NOT_APPLICABLE'
    assert not T.completion(ctx, {'gates': rows})[0]


def test_structured_or_quote_transport_claims_need_deferral(tmp_path):
    ctx = scaffold(tmp_path)
    ready(ctx, 'derivation')
    jdump(ctx.spec('extracted.json'), {'items': [
        {'claim': 'Fig 3 theory line (a)', 'kind': 'transport', 'metric': 'delta_G',
         'quote': 'the theoretical result', 'locator': 'Fig. 3', 'value': '0.390'}]})
    assert any('deferred_to' in e for e in T.validate(ctx))
    jdump(ctx.spec('extracted.json'), {'items': [
        {'claim': 'Fig 3 theory line (a)', 'quote': 'conductance fluctuation plateau',
         'locator': 'Fig. 3', 'value': '0.390'}]})
    assert any('deferred_to' in e for e in T.validate(ctx))


def test_model_only_task_on_a_paper_transport_claim_needs_a_deferral(tmp_path):
    """A derivation of a conductance/fluctuation paper must say where the result is measured."""
    ctx = scaffold(tmp_path)
    ready(ctx, 'derivation')
    jdump(ctx.spec('extracted.json'), {'items': [
        {'claim': 'plateau', 'quote': 'saturates at one mode', 'locator': 'Fig. 12',
         'value': '4 e^2/h'}]})
    errors = T.validate(ctx)
    assert any('deferred_to' in e for e in errors)
    target = scaffold(tmp_path / 'cases' / 'measure')
    jdump(target.spec('task.json'), ready(target, 'conductance_curve'))
    task = ready(ctx, 'derivation')
    task['deferred_to'] = 'cases/measure'
    jdump(ctx.spec('task.json'), task)
    assert not any('deferred_to' in e for e in T.validate(ctx))
    bad = ready(ctx, 'derivation')
    bad['deferred_to'] = 'later'
    jdump(ctx.spec('task.json'), bad)
    assert any('existing measuring CASE' in e for e in T.validate(ctx))
    # A measuring mode needs no deferral, and a non-paper source is out of scope.
    jdump(ctx.spec('task.json'), ready(ctx, 'conductance_curve'))
    assert not any('deferred_to' in e for e in T.validate(ctx))


def test_e3_uses_the_registered_cap_factor_and_cumulative_wall_time(tmp_path):
    ctx = scaffold(tmp_path)
    import checks
    ledger.append(ctx, 'anchors', {'budget_total_cpuh': 10.0, 'budget_cap_factor': 1.0})
    ledger.append(ctx, 'ensemble', {'wall_s': 5.5 * 3600.0, 'run_wall_s': 5.5 * 3600.0})
    ledger.append(ctx, 'ensemble', {'wall_s': 11.0 * 3600.0, 'run_wall_s': 5.5 * 3600.0})
    status, detail, _ = checks.e3(ctx)
    assert status == 'FAIL' and '2 ensemble event(s)' in detail
    # The same cumulative wall time passes when the registered factor really is larger.
    ctx2 = scaffold(tmp_path / 'b')
    ledger.append(ctx2, 'anchors', {'budget_total_cpuh': 10.0, 'budget_cap_factor': 2.0})
    ledger.append(ctx2, 'ensemble', {'wall_s': 10.5 * 3600.0})
    assert checks.e3(ctx2)[0] == 'PASS'


def test_budget_preflight_includes_already_spent_work(tmp_path):
    import ensemble
    ctx = scaffold(tmp_path)
    sp = yaml.safe_load(ctx.spec('model.yaml').read_text())
    sp['_root'] = str(ctx.root)
    jdump(ctx.spec('budget.json'), {'estimate': {'total_cpuh': 1, 'cpuh_per_config': 1},
                                  'caps': {'factor': 1}})
    ledger.append(ctx, 'ensemble', {'wall_s': 2700, 'run_wall_s': 2700})
    result = ensemble.budget_check(None, sp, 1, 1, 1800)
    assert result['verdict'] == 'FAIL'
    assert result['spent_hours'] == .75


def test_failed_regime_invocation_is_charged_to_the_same_compute_budget(tmp_path,monkeypatch):
    import run_control
    ctx=scaffold(tmp_path)
    task=json.loads(ctx.spec('task.json').read_text());task.update(status='ready',model_routing={'required':False});jdump(ctx.spec('task.json'),task)
    monkeypatch.setattr(run_control,'verify_receipt',lambda *args:{'elapsed_s':120.})
    ledger.append(ctx,'model_execution',{'phase':'regime','returncode':1,
        'execution_receipt':'runs/executions/test/receipt.json','execution_receipt_sha256':'test'})
    assert ledger.ensemble_wall_s(ctx)==120.


def test_legacy_budget_checkpoints_do_not_double_count(tmp_path):
    ctx = scaffold(tmp_path)
    ledger.append(ctx, 'ensemble', {'file': 'results/ensemble.json', 'wall_s': 10, 'n_new': 2})
    ledger.append(ctx, 'ensemble', {'file': 'results/ensemble.json', 'wall_s': 15, 'n_new': 1})
    ledger.append(ctx, 'ensemble', {'file': 'results/ensemble.json', 'wall_s': 15, 'n_new': 0})
    assert ledger.ensemble_wall_s(ctx) == 15
    ledger.append(ctx, 'ensemble', {'file': 'results/ensemble.json', 'wall_s': 8, 'n_new': 2})
    ledger.append(ctx, 'ensemble', {'file': 'results/ensemble_L80.json', 'wall_s': 20, 'n_new': 2})
    assert ledger.ensemble_wall_s(ctx) == 43


@pytest.mark.parametrize('bad_target', ['later', '/tmp/measure', '../measure', 'cases/model'])
def test_invalid_deferred_target_is_rejected(tmp_path, bad_target):
    ctx = scaffold(tmp_path)
    ready(scaffold(tmp_path / 'cases/model'), 'derivation')
    task = ready(ctx, 'derivation')
    task['deferred_to'] = bad_target
    assert any('deferred_to' in e for e in T.validate(ctx, task))


def test_project_sibling_deferral_resolves_without_parent_traversal(tmp_path):
    ctx = scaffold(tmp_path / 'cases/model')
    ready(scaffold(tmp_path / 'cases/measure'), 'conductance_curve')
    jdump(tmp_path / 'project.json', {'cases': []})
    task = ready(ctx, 'derivation')
    task['deferred_to'] = 'cases/measure'
    assert not any('deferred_to' in e for e in T.validate(ctx, task))


def test_measuring_task_must_declare_its_physics_inputs(tmp_path):
    ctx = scaffold(tmp_path)
    task = ready(ctx, 'conductance_curve')
    from size_protocol import make_internal_rungs, block_period
    sizes = {'schema': 3, 'protocol': 'internal_fixed_aspect', 'scale_factors': [1,1.25,1.5,2],
             'aspect_tolerance_rel': .02, 'block_period_cells': 1, 'bootstrap': 2000,
             'bootstrap_seed': 8142026, 'w': [0.0,0.3,0.6], 'window': [0.3],
             'paper_source_claim': None, 'paper_rungs': [], 'paper_curves': []}
    sizes['rungs'] = make_internal_rungs(yaml.safe_load(ctx.spec('model.yaml').read_text()))
    jdump(ctx.spec('sizes.json'), sizes)
    jdump(ctx.spec('task.json'), task)
    assert not any('measuring task' in e for e in T.validate(ctx))
    sp = yaml.safe_load(ctx.spec('model.yaml').read_text())
    del sp['targets']['leads']
    ctx.spec('model.yaml').write_text(yaml.safe_dump(sp))
    errors = T.validate(ctx)
    assert any('targets.leads.mode' in e for e in errors)
    # A model-only task is not held to the measuring inputs.
    jdump(ctx.spec('task.json'), ready(ctx, 'solver_validation'))
    assert not any('measuring task' in e for e in T.validate(ctx))


def test_numeric_plateau_expectation_forces_flatness_without_a_paper_anchor(tmp_path):
    ctx = scaffold(tmp_path)
    task = ready(ctx, 'conductance_curve')
    task['excluded'] = ['No RMT universality claim']
    jdump(ctx.spec('task.json'), task)
    jdump(ctx.spec('anchors.json'), {'items': [{
        'id': 'clean_modecount', 'metric': 'T_over_gN', 'kind': 'algorithmic',
        'role': 'prediction', 'definition': 'clean_limit.T_over_gN',
        'conditions': {'W': 0.0, 'EF': 0.8}, 'expect': 1.0,
        'tolerance': {'rel': 0.002}, 'source': 'Landauer identity (control, not a paper value)'}]})
    jdump(ctx.spec('plateau.json'), {'items': [{'id': 'w', 'geometry': 'L40W32',
        'w': [0.3], 'expect': {'delta_G': 0.3651}, 'tolerance': {'rel': 0.3},
        'basis': 'registered before the sweep'}]})
    configure_size_protocol(ctx)
    register.register(ctx)
    codes = set(T.MODE_GATES['conductance_curve'] + T.OUTPUT_GATES + ['P5'])
    rows = [{'code': c, 'status': 'PASS'} for c in codes]
    _, errors = T.completion(ctx, {'gates': rows})
    required_missing = {e.split(':')[0] for e in errors if 'missing gate' in e}
    assert 'T1' in required_missing and not ({'A1', 'A2'} & required_missing)


def test_registered_scope_cannot_shrink_or_be_retrofilled(tmp_path):
    ctx = scaffold(tmp_path)
    task = ready(ctx)
    register.register(ctx)
    assert T.gate(ctx)[0] == 'PASS'
    task['mode'] = 'derivation'
    jdump(ctx.spec('task.json'), task)
    assert T.gate(ctx)[0] == 'FAIL'
    with pytest.raises(SystemExit):
        register.amend(ctx, 'Reduce task to derivation to avoid unfinished solver checks')
    with pytest.raises(SystemExit, match='already registered'):
        register.register(ctx, force=True)


def test_diagnostic_can_register_without_fake_plateau(tmp_path):
    ctx = scaffold(tmp_path)
    ready(ctx)
    jdump(ctx.spec('plateau.json'), {'items': []})
    jdump(ctx.spec('sizes.json'), {'rungs': []})
    register.register(ctx)
    assert T.gate(ctx)[0] == 'PASS'


def test_coverage_mismatch_and_ucf_missing_sizes_are_refused(tmp_path):
    ctx = scaffold(tmp_path)
    task = ready(ctx, 'ucf')
    task['coverage'][0]['conditions'][0]['equals']['L'] = 1
    jdump(ctx.spec('task.json'), task)
    jdump(ctx.spec('sizes.json'), {'rungs': []})
    errors = T.validate(ctx)
    assert any('differs' in e for e in errors)
    assert any('>=4' in e for e in errors)


def test_legacy_not_silently_assigned_and_missing_outputs_block(tmp_path):
    ctx = scaffold(tmp_path)
    ctx.spec('task.json').unlink()
    assert T.gate(ctx)[0] == 'INCOMPLETE'
    ready(ctx)
    register.register(ctx)
    rows = [{'code': c, 'status': 'PASS'} for c in set(T.MODE_GATES['solver_validation'] + T.OUTPUT_GATES + ['B4', 'K3'])]
    ok, errors = T.completion(ctx, {'gates': rows})
    assert not ok and any('missing deliverable' in e for e in errors)
    for name in set(T.BASE_FILES + T.MODE_FILES['solver_validation']):
        p = ctx.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('{}')
    assert T.completion(ctx, {'gates': rows})[0]
    next(r for r in rows if r['code'] == 'Q1')['status'] = 'BLOCKED_ENV'
    assert not T.completion(ctx, {'gates': rows})[0]
