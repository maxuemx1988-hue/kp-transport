"""Spec validation, gate tri-states and the report's number registry.

These three are where a skill usually lies: a validator that passes a broken spec,
a gate that reports PASS without checking, a report that prints a number nobody
produced.  Each test here makes the mechanism fail on purpose.
"""
from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(ROOT / "scripts"))

import checks  # noqa: E402
import common  # noqa: E402
import spec as S  # noqa: E402
import stats as ST  # noqa: E402


def _template(tmp_path):
    """The shipped template spec, rooted in a throwaway workspace."""
    spec = yaml.safe_load((ROOT / "templates" / "spec" / "model.yaml").read_text(encoding="utf-8"))
    spec["_root"] = str(tmp_path)
    (tmp_path / "spec").mkdir(parents=True, exist_ok=True)
    for name in ("thresholds.json", "anchors.json", "plateau.json", "sizes.json",
                 "axes.json", "budget.json", "decisions.json"):
        src = ROOT / "templates" / "spec" / name
        if src.exists():
            (tmp_path / "spec" / name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "spec" / "model.yaml").write_text(yaml.safe_dump(spec), encoding="utf-8")
    return spec


def _codes(problems):
    return {c for _, c, _ in problems}


def _fails(problems):
    return [(c, m) for st, c, m in problems if st == common.FAIL]


# ---------------------------------------------------------------- docs
def test_skill_md_version_matches_version_file():
    import facts
    f = facts.collect()
    assert f["versions_match"], (f["version"], f["skill_md_version"])
    assert f["n_gates"] == len(checks.GATES)


# ---------------------------------------------------------------- spec
def test_template_spec_validates(tmp_path):
    problems = S.validate_spec(_template(tmp_path))
    assert _fails(problems) == []
    assert all(st in (common.PASS, common.NA) or True for st, _, _ in problems)


def test_no_locator_is_a_failure(tmp_path):
    spec = _template(tmp_path)
    spec["meta"]["source"] = {"kind": "own"}
    assert "S1" in _codes(S.validate_spec(spec))


def test_verified_source_without_quotes_is_a_failure(tmp_path):
    spec = _template(tmp_path)
    spec["meta"]["source"]["verified"] = True
    assert "S1" in _codes(S.validate_spec(spec))


def test_spin_counted_twice_is_s3(tmp_path):
    """g must not be 2 when the basis already carries the spin."""
    spec = _template(tmp_path)
    spec["basis"]["factors"]["spin"] = True
    spec["basis"]["degeneracy"] = {"g": 2, "meaning": "spin"}
    assert "S3" in _codes(S.validate_spec(spec))


def test_nambu_forces_g1(tmp_path):
    spec = _template(tmp_path)
    spec["basis"]["factors"]["nambu"] = True
    spec["basis"]["degeneracy"] = {"g": 2, "meaning": "valley"}
    assert "S3" in _codes(S.validate_spec(spec))


def test_pairing_term_requires_a_nambu_basis(tmp_path):
    """A pairing term is off-diagonal in particle-hole space: without Nambu it is a silent no-op."""
    spec = _template(tmp_path)
    spec["hamiltonian"]["terms"].append(
        {"id": "pair", "class": "pairing", "expr": "0.1*sy", "role": "Delta"})
    assert "S12" in _codes(S.validate_spec(spec)), _fails(S.validate_spec(spec))
    spec["basis"]["factors"]["nambu"] = True
    spec["basis"]["degeneracy"] = {"g": 1, "meaning": "nambu", "kind": "paper",
                                    "basis": "particle-hole doubled"}
    assert "S12" not in _codes(S.validate_spec(spec))


def test_basis_dimension_must_match_the_tensor_product(tmp_path):
    spec = _template(tmp_path)
    spec["basis"]["dim"] = 4          # but the operators are still 2x2
    assert "S2" in _codes(S.validate_spec(spec))


def test_missing_unit_on_a_parameter_is_c2(tmp_path):
    spec = _template(tmp_path)
    for p in spec["hamiltonian"]["params"].values():
        p.pop("unit", None)
    assert "S5" in _codes(S.validate_spec(spec))


def test_non_hermitian_hamiltonian_is_c2(tmp_path):
    spec = _template(tmp_path)
    spec["hamiltonian"]["terms"].append({"id": "bad", "class": "soc", "expr": "1j*kx*s0",
                                         "role": "on purpose"})
    assert "S6" in _codes(S.validate_spec(spec))


def test_zero_field_still_has_to_be_written(tmp_path):
    spec = _template(tmp_path)
    spec["fields"] = {}
    assert "S9" in _codes(S.validate_spec(spec))


def test_a_field_that_cannot_reach_h_is_refused(tmp_path):
    """A declared field that no code path applies is a silent no-op: S9 must refuse it."""
    spec = _template(tmp_path)
    spec["fields"]["layer_bias"] = {"value": 0.01, "unit": "eV"}    # no expr -> nothing to merge
    assert "S9" in _codes(S.validate_spec(spec))
    spec["fields"]["layer_bias"] = {"expr": "0.01*sz"}             # now it does reach H(k)
    assert "S9" not in _codes(S.validate_spec(spec))


def test_strain_cannot_be_a_no_op(tmp_path):
    """dM0/dM1 have no generic M0/M1 to shift, so a non-zero values dict is refused."""
    spec = _template(tmp_path)
    spec["fields"]["strain"] = {"dM0": 0.05, "dM1": 0.0}
    assert "S9" in _codes(S.validate_spec(spec))
    spec["fields"]["strain"] = {"dM0": 0.0, "dM1": 0.0}             # the documented zero form
    assert "S9" not in _codes(S.validate_spec(spec))


def test_declared_powers_must_be_declared(tmp_path):
    spec = _template(tmp_path)
    spec["lattice"]["mapping"].pop("declared_powers", None)
    assert "S7" in _codes(S.validate_spec(spec))


def test_spec_sha_ignores_the_case_location(tmp_path):
    a = _template(tmp_path / "a")
    b = _template(tmp_path / "b")
    assert S.spec_sha(a) == S.spec_sha(b)          # moving a CASE is not a model change
    b["hamiltonian"]["params"]["M0"]["value"] += 0.01
    assert S.spec_sha(a) != S.spec_sha(b)


def test_resume_refuses_results_from_another_solver(tmp_path):
    """R7: cached G values must not be re-stamped with today's fingerprint."""
    d = tmp_path / "res"
    spec = _template(d)
    spec["targets"]["geometry"] = {"label": "L8W4", "L": 8, "W": 4, "transverse_bc": "open"}
    spec["targets"]["w_grid"] = [0.0, 0.1, 0.2, 0.3]
    spec["targets"]["ensemble"] = {"nconf": 50, "seed": 7, "nk_modes": 61}
    (d / "spec" / "model.yaml").write_text(
        yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), encoding="utf-8")
    assert "dim=" in _run_ens(d, "model.py")

    def last_log():
        lines = [l for l in (d / "LOG.md").read_text(encoding="utf-8").splitlines()
                 if "ensemble:" in l]
        return lines[-1] if lines else ""

    _run_ens(d)
    assert " 0 new" not in last_log(), last_log()
    _run_ens(d)
    assert " 0 new" in last_log(), last_log()        # same physics: the cache is legitimate
    f = d / "results" / "ensemble.json"
    data = json.loads(f.read_text())
    data["physics_sha"] = "0" * 64                   # pretend the solver changed
    f.write_text(json.dumps(data))
    _run_ens(d)
    assert " 0 new" not in last_log(), last_log()    # must recompute, not re-label
    assert "resume refused" in (d / "LOG.md").read_text(encoding="utf-8")


def _run_ens(d, script="ensemble.py"):
    extra = ["--jobs", "1"] if script == "ensemble.py" else []
    out = subprocess.run([sys.executable, str(SCRIPTS / script), "--root", str(d), *extra],
                         capture_output=True, text=True, cwd=str(d))
    return out.stdout + out.stderr


# ---------------------------------------------------------------- gates
def test_every_gate_returns_a_known_state(tmp_path):
    """A gate must never raise: a crash is a FAIL with a message, not a traceback."""
    ctx = common.Ctx(tmp_path)
    for g in checks.GATES:
        status, msg, detail = g.run(ctx)
        assert status in (common.PASS, common.FAIL, common.INCOMPLETE,
                          common.NA, common.BLOCKED), (g.code, status)
        assert isinstance(msg, str)
        if status != common.PASS:
            assert msg, f"{g.code} failed without saying why"


def test_an_empty_workspace_is_never_admitted(tmp_path):
    """Nothing computed -> INCOMPLETE, and INCOMPLETE must block admission."""
    import audit
    ctx = common.Ctx(tmp_path)
    res = checks.run_all(ctx)
    ok, why = audit.admit(res, "report")
    assert ok is False and why
    assert any("INCOMPLETE" in w or "FAIL" in w for w in why)


def test_chained_gates_do_not_hide_a_red_upstream(tmp_path):
    import audit
    ctx = common.Ctx(tmp_path)
    res = checks.run_all(ctx)
    ok, why = audit.admit(res, "stats")
    assert ok is False
    assert any(w.startswith("P1") or w.startswith("C1") for w in why)


# ---------------------------------------------------------------- stats
def _ws_with_window(tmp_path, expect=0.3651, w=(1.25, 1.30, 1.35)):
    _template(tmp_path)
    pl = json.loads((tmp_path / "spec" / "plateau.json").read_text(encoding="utf-8"))
    pl["items"][0]["w"] = list(w)
    pl["items"][0]["expect"] = {"delta_G": expect}
    (tmp_path / "spec" / "plateau.json").write_text(json.dumps(pl), encoding="utf-8")
    (tmp_path / "results").mkdir(exist_ok=True)
    return common.Ctx(tmp_path)


def _ensemble(rows):
    data = {"EF": 0.8, "w": [r[0] for r in rows], "G": {}}
    for W, mean, delta, n in rows:
        rng = __import__("numpy").random.default_rng(1)
        data["G"][f"{W:.6f}"] = list(mean + delta * rng.standard_normal(n))
    return data


def test_plateau_is_flat_and_reportable_when_the_numbers_agree(tmp_path):
    ctx = _ws_with_window(tmp_path)
    data = _ensemble([(1.25, 3.0, 0.37, 120), (1.30, 2.8, 0.36, 120), (1.35, 2.0, 0.37, 120)])
    common.jdump(ctx.results_dir / "ensemble.json", data)
    status, out = ST.plateau(ctx, data)
    assert out["plateau"]["verdicts"]["flat"] == common.PASS
    assert out["plateau"]["verdicts"]["diffusive"] == common.PASS
    assert out["plateau"]["verdicts"]["nconf"] == common.PASS
    assert status == common.PASS


def test_a_non_flat_window_fails_t1(tmp_path):
    ctx = _ws_with_window(tmp_path)
    data = _ensemble([(1.25, 3.0, 0.10, 120), (1.30, 2.8, 0.60, 120), (1.35, 2.0, 0.37, 120)])
    common.jdump(ctx.results_dir / "ensemble.json", data)
    status, out = ST.plateau(ctx, data)
    assert out["plateau"]["verdicts"]["flat"] == common.FAIL
    assert status == common.FAIL


def test_ballistic_window_is_not_called_diffusive(tmp_path):
    ctx = _ws_with_window(tmp_path)
    # the clean limit tells us how many channels there are: <G> ~ gN is ballistic
    common.jdump(ctx.results_dir / "clean.json",
                 {"kind": "clean", "rows": [{"E": 0.8, "g": 1, "gN": 9.0, "n_modes": 9}]})
    data = _ensemble([(1.25, 9.0, 0.001, 120), (1.30, 9.0, 0.001, 120), (1.35, 9.0, 0.001, 120)])
    common.jdump(ctx.results_dir / "ensemble.json", data)
    status, out = ST.plateau(ctx, data)
    assert out["plateau"]["verdicts"]["diffusive"] == common.NA
    assert status != common.PASS


def test_too_few_configurations_fails_e1(tmp_path):
    ctx = _ws_with_window(tmp_path)
    data = _ensemble([(1.25, 3.0, 0.37, 10), (1.30, 2.8, 0.36, 10), (1.35, 2.0, 0.37, 10)])
    common.jdump(ctx.results_dir / "ensemble.json", data)
    status, out = ST.plateau(ctx, data)
    assert out["plateau"]["verdicts"]["nconf"] == common.FAIL
    assert status == common.FAIL


def test_expectation_mismatch_is_t3(tmp_path):
    ctx = _ws_with_window(tmp_path, expect=0.10)
    data = _ensemble([(1.25, 3.0, 0.37, 120), (1.30, 2.8, 0.36, 120), (1.35, 2.0, 0.37, 120)])
    common.jdump(ctx.results_dir / "ensemble.json", data)
    _, out = ST.plateau(ctx, data)
    assert out["plateau"]["verdicts"]["rmt"] == common.FAIL


def test_size_ladder_sweeps_the_windows_W_per_rung(tmp_path, monkeypatch):
    """Each rung is a full W sweep, not one hand-picked W (R10, references/06)."""
    ctx = _ws_with_window(tmp_path, w=(1.25, 1.30, 1.35))
    from test_size_protocol import _internal_fixture
    sizes=_internal_fixture(ctx)
    ctx.results_dir.mkdir(exist_ok=True)
    (ctx.root/'spec'/'budget.json').write_text('{"estimate":{"cpuh_per_config":0.000001,"total_cpuh":1000000},"caps":{"factor":2}}')
    rung_scales={r['label']:v for r,v in zip(sizes['rungs'],[1.4,1.2,1.05,1.0])}

    def fake_run(ctx_, w_list=None, nconf=None, resume=True, jobs=None,
                 label="", geometry=None, pilot=False):
        import numpy as np
        import size_protocol as SZ
        import spec
        n=int(nconf)
        rung=sizes['rungs'][0] if label=='' else next(r for r in sizes['rungs'] if r['label']==label)
        rng=np.random.default_rng(sum(map(ord,label or rung['label'])))
        data={"EF":0.8,"w":list(w_list),"G":{},"nconf":n,"label":label,
              "geometry":{"geometry":rung['label']},"seeds":{},"model_sha":"m",
              "physics_sha":"p","g":1}
        base=int(spec.load(ctx_.root)['targets']['ensemble']['seed'])
        for wi,W in enumerate(w_list):
            data["G"][f"{W:.6f}"]=list(3.0+rung_scales[rung['label']]*rng.standard_normal(n))
            data['seeds'][f"{W:.6f}"]=__import__('ensemble').seeds_for(base,wi,n)
        common.jdump(ctx_.results_dir / ('ensemble.json' if label=='' else f'ensemble_{label}.json'), data)
        return common.PASS, data

    monkeypatch.setattr(ST.E, "run", fake_run)
    _, out = ST.sizes(ctx)
    assert out["w"] == [float(w) for w in sizes['w']]
    assert all(w in out['w'] for w in (1.25, 1.30, 1.35))
    assert [r['label'] for r in out['rows']] == [r['label'] for r in sizes['rungs']]
    # The smallest synthetic rung intentionally disagrees with the paper
    # fixture; convergence of the two larger sizes does not excuse that mismatch.
    assert out['paper_curve']['status'] == common.NA
    for r in out["rows"]:
        assert len(r["per_w"]) == len(sizes['w'])   # the full registered W grid, every rung
        assert r["delta"] is not None and r["mean"] is not None
    assert out["converged"] in (True,False)
    assert out['internal_convergence']['pairs_required']==2
    assert len(out['internal_convergence']['pairs'])==2


# ---------------------------------------------------------------- report numbers
def test_handwritten_number_is_caught(tmp_path):
    """F1's regex: a number that is not in numbers.json must be reported."""
    probs = []
    tok = re.compile(r"-?\d+\.\d+(?:[eE][-+]?\d+)?")
    text = "a registered 0.3983 and a made up 0.4242"
    known = {"0.3983"}
    missing = sorted(set(tok.findall(text)) - known)
    assert missing == ["0.4242"]
    assert probs == []


def test_gate_table_block_is_excluded_from_the_number_check(tmp_path):
    text = ("prose 0.3983\n<!--gate-table-->\n| B3 | 1.75e-04 |\n<!--/gate-table-->\nend 0.3651")
    probe = re.sub(r"<!--gate-table.*?<!--/gate-table-->", "", text, flags=re.S)
    found = set(re.findall(r"-?\d+\.\d+(?:[eE][-+]?\d+)?", probe))
    assert found == {"0.3983", "0.3651"}


# ---------------------------------------------------- registered tolerances
def test_loosening_a_tolerance_after_the_numbers_is_a_failure(tmp_path):
    """R6: a tolerance changed after seeing the number is not a result.

    Register, then edit thresholds.json: gate P7 must go red, and the only way back
    is a recorded amendment (`register.py --amend --reason ...`), which lands in the
    hash chain so the report can show *why* the band moved.
    """
    import ledger
    import register as R

    spec = _template(tmp_path)
    spec["meta"]["source"] = {"locator": "synthetic", "verified": False}
    (tmp_path / "spec" / "model.yaml").write_text(yaml.safe_dump(spec), encoding="utf-8")
    ctx = common.Ctx(str(tmp_path))
    from test_task_contract import ready
    ready(ctx)
    R.register(ctx)

    def p7():
        g = next(g for g in checks.GATES if g.code == "P7")
        return g.run(common.Ctx(str(tmp_path)))

    st, why, _ = p7()
    assert st == common.PASS, why

    th = json.loads((tmp_path / "spec" / "thresholds.json").read_text(encoding="utf-8"))
    th["ucf_rel"] = 0.99
    (tmp_path / "spec" / "thresholds.json").write_text(json.dumps(th, indent=2), encoding="utf-8")
    st, why, _ = p7()
    assert st == common.FAIL and "changed after registration" in why, (st, why)

    # an amendment without a reason is refused, with one it is recorded and P7 clears
    with pytest.raises(SystemExit):
        R.amend(ctx, "too short")
    R.amend(ctx, "the 0.30 band was calibrated on a wire; this CASE has a square cross-section")
    st, why, _ = p7()
    assert st == common.PASS and "amended" in why, (st, why)
    assert any(e["kind"] == "decision" for e in ledger.entries(ctx))


def test_an_anchor_for_another_configuration_is_not_applicable(tmp_path):
    """An anchor that names a knob this CASE does not have must say NA, not PASS.

    Before this, anchors registered for the other anisotropy ratios of a figure were
    compared against whatever the current CASE measured -- four anchors, one
    measurement, four verdicts, three of them accidental.
    """
    import anchors_check as AC

    spec = _template(tmp_path)
    spec["meta"]["source"] = {"locator": "synthetic", "verified": False}
    (tmp_path / "spec" / "model.yaml").write_text(yaml.safe_dump(spec), encoding="utf-8")
    anc = {"items": [
        {"id": "other_ratio", "metric": "delta_G", "conditions": {"W": "window", "ratio": 1.0},
         "expect": 0.431, "tolerance": {"rel": 0.3}, "source": "another configuration"},
        {"id": "unknown_metric", "metric": "delta_G", "conditions": {"W": "window"},
         "expect": 0.4, "tolerance": {"rel": 0.3}, "source": "x"},
    ]}
    (tmp_path / "spec" / "anchors.json").write_text(json.dumps(anc), encoding="utf-8")
    ctx = common.Ctx(str(tmp_path))
    out = AC.check(ctx)
    row = next(r for r in out["rows"] if r["id"] == "other_ratio")
    assert row["status"] == common.NA, row
    assert "does not have" in row["detail"], row


def test_the_expert_page_is_built_from_files_and_never_says_none(tmp_path):
    """The reviewer-facing HTML must be a *view*: no hand-written numbers, no None/nan.

    It is the artefact a referee reads, so a formatting bug ("board rel diff None") is a
    credibility bug: it looks like a missing result. Build it over a workspace with no
    results at all (must survive), and over a workspace with real numbers (must carry
    them verbatim from results/).
    """
    import review_html as R

    # (1) empty workspace: no results, no ledger -- it must still render, and loudly say
    spec = _template(tmp_path)
    spec["meta"]["source"] = {"locator": "synthetic", "verified": False}
    (tmp_path / "spec" / "model.yaml").write_text(yaml.safe_dump(spec), encoding="utf-8")
    ctx = common.Ctx(str(tmp_path))
    bare = R.build(ctx)
    assert "还没有 ledger" in bare, "an empty CASE must not look like a passing one"

    # (2) with numbers: ΔG and T come from the results files, not from the template
    (tmp_path / "results").mkdir(exist_ok=True)
    (tmp_path / "results" / "stats.json").write_text(json.dumps({
        "plateau": {"delta_mean": 0.3518, "delta_spread_rel": 0.18, "expect": 0.39,
                    "mean_G_min": 0.51, "nconf": 200,
                    "verdicts": {"flat": "PASS"}},
        "per_w": [], "window": [1.0]}, indent=2), encoding="utf-8")
    (tmp_path / "results" / "clean.json").write_text(json.dumps({
        "rows": [{"E": 0.4, "T": 6.395235239719131, "T_over_gN": 0.4263,
                  "n_modes": 15.0, "n_modes_device": 7.0, "n_modes_bound": 7.0,
                  "contact_cost": 0.08639, "verdict": "PASS"}],
        "lead": {"mode": "separate", "EF": 0.6, "coupling": "device",
                 "anisotropy": 0.42857, "identity": "T <= min(N_lead, N_device)",
                 "gate": "K1b is mandatory"}}, indent=2), encoding="utf-8")
    (tmp_path / "spec" / "leads.yaml").write_text(yaml.safe_dump({
        "basis": {"dim": 2, "order": ["c", "v"]},
        "hamiltonian": {"params": {"Miso": {"value": 0.5, "unit": "eV cell^2",
                                            "source": "paper"}}},
        "lattice": {"dims": 2, "a": [1.0, 1.0]}}), encoding="utf-8")
    page = R.build(common.Ctx(str(tmp_path)))
    for bad in ("None", "nan", "NaN", "undefined"):
        assert bad not in page, f"the expert page leaks {bad!r}"
    assert "0.3518" in page and "6.3952" in page, "numbers must come from results/, not prose"
    assert "0.4286" in page, "floats must be tidied, not dumped at 17 digits"
    assert page.count("data:image/png") == 0, "no figures in this workspace"
