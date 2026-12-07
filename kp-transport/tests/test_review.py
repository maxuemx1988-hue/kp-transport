from __future__ import annotations

import importlib.util
from pathlib import Path

MODULE = Path(__file__).parents[1] / "rsi" / "review.py"
spec = importlib.util.spec_from_file_location("rsi_review", MODULE)
review = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(review)


def test_protected_scientific_gates_require_human_decision():
    item = review.classify_gate({"code": "C1", "status": "FAIL", "detail": "g uncertain"})
    assert item["disposition"] == "human decision required"
    assert "g" in item["boundary"]


def test_budget_block_does_not_recommend_auto_budget_change():
    item = review.classify_gate({"code": "E3", "status": "FAIL", "detail": "pilot too slow"})
    assert item["disposition"] == "human decision required"
    assert "Do not auto-raise" in item["boundary"]


def test_known_software_failure_allows_draft_but_not_automatic_patch():
    item = review.classify_gate({"code": "F2", "status": "FAIL", "detail": "missing gate"})
    assert item["disposition"] == "agent may draft one hypothesis; human approves any patch"
    assert "Do not edit" in item["boundary"]


def test_memory_search_never_returns_retired_entries(tmp_path, monkeypatch):
    entries = tmp_path / "memory" / "entries"
    entries.mkdir(parents=True)
    (entries / "active.md").write_text("# Active memory\n- status: active\nT1 plateau window flatness", encoding="utf-8")
    (entries / "retired.md").write_text("# Retired memory\n- status: retired\nT1 plateau window", encoding="utf-8")
    monkeypatch.setattr(review, "ASSET_ROOT", tmp_path)
    hits = review._memory_matches([{"code": "T1", "title": "plateau window", "detail": "flatness"}])
    assert [Path(h["path"]).name for h in hits] == ["active.md"]


def test_triage_report_does_not_mutate_case(tmp_path):
    (tmp_path / "spec").mkdir()
    (tmp_path / "spec/model.yaml").write_text("basis:\n  degeneracy:\n    g: 4\n", encoding="utf-8")
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports/ledger.jsonl").write_text("{}\n", encoding="utf-8")
    before = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*"))
    audit = {"stage": "stats", "counts": {"FAIL": 1}, "gates": [
        {"code": "T1", "status": "FAIL", "detail": "not flat"}
    ]}
    text = review.build_review(tmp_path, audit)
    after = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*"))
    assert before == after
    assert "No FAIL" not in text
    assert "not flat" in text
    assert "Do not move the window" in text
