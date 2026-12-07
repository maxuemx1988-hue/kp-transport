"""Iteration history must precede actions, stay bounded, survive report rendering,
and never turn unresolved physical gates into acceptance."""
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import iterate
import ledger
import report
import checks
from common import Ctx
from init import scaffold


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    ctx = scaffold(tmp_path / "case")
    monkeypatch.setattr(iterate, "_audit", lambda _: {"stage": "report", "counts": {"FAIL": 1},
        "gates": [{"code": "T1", "status": "FAIL", "detail": "not flat"}]})
    return ctx


def note(ctx, name, data):
    p = ctx.root / name
    p.write_text(json.dumps(data))
    return p


def proposal(ctx):
    return note(ctx, "proposal.json", dict(problem="report note", hypothesis="wrong label",
        expected_effect="correct label", discriminator="test rendering", scope="report only",
        rollback="reverse own diff", evidence=["results/stats.json#plateau"]))


def outcome(ctx):
    return note(ctx, "outcome.json", dict(action="no code change; diagnostic only",
        observation="no effect", verification="test exit 0", attribution="inconclusive",
        limitations="not a physical measurement"))


def finish(ctx, value="no_progress"):
    iterate.run_command(ctx, [sys.executable, "-c", "print('verification completed')"])
    diff = ctx.root / "patch.diff"
    log = ctx.root / "verify.log"
    diff.write_text("")
    log.write_text("test exit 0\n")
    return iterate.end(ctx, outcome(ctx), diff, log, value)


def test_round_pairing_limits_and_proposal_before_result(ctx):
    iterate.start(ctx, max_rounds=1)
    with pytest.raises(ValueError, match="begin a round"):
        finish(ctx)
    begin = iterate.begin(ctx, proposal(ctx))
    with pytest.raises(ValueError, match="pending"):
        iterate.begin(ctx, proposal(ctx))
    end = finish(ctx)
    assert end["begin_n"] == begin["n"]
    assert begin["n"] < end["n"]
    with pytest.raises(ValueError, match="budget exhausted"):
        iterate.begin(ctx, proposal(ctx))
    assert ledger.verify(ctx)[0]


def test_no_progress_limit_and_explicit_stop(ctx):
    iterate.start(ctx, no_progress_limit=1)
    iterate.begin(ctx, proposal(ctx))
    finish(ctx)
    with pytest.raises(ValueError, match="no-progress"):
        iterate.begin(ctx, proposal(ctx))
    p = note(ctx, "conclusion.json", dict(conclusion="not resolved", basis="test inconclusive",
        remaining="T1", next_action="independent experiment"))
    with pytest.raises(ValueError, match="unresolved gates"):
        iterate.stop(ctx, "within_tolerance", p)
    iterate.stop(ctx, "cannot_attribute", p)
    assert iterate.state(ctx)["stopped"]["reason"] == "cannot_attribute"


def test_artifact_copied_and_tampering_detected(ctx):
    iterate.start(ctx)
    original = proposal(ctx)
    e = iterate.begin(ctx, original)
    original.write_text("changed caller copy")
    assert iterate.verify(ctx)
    (ctx.root / e["artifact"]["path"]).write_text("tampered archive")
    with pytest.raises(ValueError, match="changed"):
        iterate.verify(ctx)


def test_success_requires_report_gates_too(ctx, monkeypatch):
    iterate.start(ctx)
    p = note(ctx, "conclusion.json", dict(conclusion="done", basis="audit", remaining="none", next_action="none"))
    monkeypatch.setattr(iterate, "_audit", lambda _: {"counts": {"FAIL": 1},
        "gates": [{"code": "F1", "status": "FAIL"}], "stage": "report"})
    with pytest.raises(ValueError, match="unresolved"):
        iterate.stop(ctx, "expected", p)
    monkeypatch.setattr(iterate, "_audit", lambda _: {"counts": {"PASS": 1},
        "gates": [{"code": "F1", "status": "PASS"}], "stage": "report"})
    iterate.stop(ctx, "expected", p)


def test_render_keeps_archive_and_registers_process_text(ctx):
    iterate.start(ctx)
    iterate.begin(ctx, proposal(ctx))
    finish(ctx)
    n = report.Num(ctx)
    text = "\n".join(iterate.render(ctx, n))
    assert "iteration_begin" in text and "iteration_end" in text
    assert "still open" in text
    assert "not an independent physical measurement" in text
    assert all(i["source"].startswith("reports/ledger.jsonl#n=") for i in n.items)
    assert all(isinstance(i["ledger_n"], int) for i in n.items)


def test_full_report_includes_history_without_f1_regression(ctx):
    # report.py consumes the normalized lattice spacing used in compiled CASEs.
    path = ctx.spec("model.yaml")
    sp = yaml.safe_load(path.read_text())
    sp["lattice"]["a"] = [1.0, 1.0]
    path.write_text(yaml.safe_dump(sp))
    # The template's placeholder anchor source prose has unrelated raw numbers;
    # this test isolates the new archive-to-report provenance path.
    ctx.spec("anchors.json").write_text('{"items": []}')
    iterate.start(ctx)
    iterate.begin(ctx, proposal(ctx))
    finish(ctx)
    p = note(ctx, "conclusion.json", dict(conclusion="partial", basis="incomplete",
        remaining="missing production", next_action="run pipeline"))
    iterate.stop(ctx, "cannot_attribute", p)
    report.build(ctx)
    text = (ctx.reports_dir / "REPORT.md").read_text()
    assert "Correction and iteration archive" in text
    assert "cannot_attribute" in text
    # A legacy, unregistered template is allowed to render diagnostic evidence,
    # but must no longer pass exact-source provenance without producer-time seals.
    assert checks.f1(ctx)[0] == "FAIL"
    assert checks.f2(ctx)[0] == "PASS"


def test_tolerance_stop_needs_paper_comparison(ctx, monkeypatch):
    iterate.start(ctx)
    monkeypatch.setattr(iterate, "_audit", lambda _: {"counts": {"PASS": 1},
        "gates": [{"code": "F1", "status": "PASS"}], "stage": "report"})
    p = note(ctx, "conclusion.json", dict(conclusion="within registered tolerance",
        basis="registered paper anchor", remaining="none", next_action="none"))
    with pytest.raises(ValueError, match="paper-anchor"):
        iterate.stop(ctx, "within_tolerance", p)
    ctx.results_dir.mkdir(exist_ok=True)
    (ctx.results_dir / "anchors.json").write_text(json.dumps({"rows": [
        {"kind": "paper", "status": "PASS", "id": "paper_value"}]}))
    iterate.stop(ctx, "within_tolerance", p)


def test_unfinished_round_rendered_and_changed_spec_recorded(ctx):
    iterate.start(ctx)
    iterate.begin(ctx, proposal(ctx))
    assert "still open" in "\n".join(iterate.render(ctx, report.Num(ctx)))
    path = ctx.spec("model.yaml")
    path.write_text(path.read_text() + "\n# diagnostic edit for fingerprint test\n")
    e = finish(ctx)
    assert e["changed_files"]["spec"] == ["spec/model.yaml"]
    assert e["changed_files"]["scripts"] == []


def test_report_blocker_routes_next_to_iteration_archive(ctx, monkeypatch):
    import next as next_script
    monkeypatch.setattr(checks, "run_all", lambda _: {"stage": "report", "gates": [
        {"code": "T1", "status": "FAIL", "stage": "stats"}]})
    _, red, command, hint = next_script.next_action(ctx)
    assert red and "iterate.py" in command and command.endswith(" auto")
    assert "11-auto-iteration.md" in hint
    iterate.start(ctx)
    assert next_script.next_action(ctx)[2].endswith(" auto")
