"""K3 (mode quantum) and S1 (EF-sweep anchor has a gated source).

K3 makes the conductance quantum a checked number: a paper that quotes a plateau
in units of 4e^2/h while the tool measures in e^2/h must have the factor made
explicit, so every staircase plateau is an integer multiple of g.

S1 makes sure a KIND=paper anchor on the EF-sweep operation is not backed by a
CASE-local helper script: results/ef_sweep.json must come from the gated
scripts/ef_sweep.py and the current model build.
"""
from __future__ import annotations

import json
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
EXAMPLE = ROOT / "examples" / "toy2band"
sys.path.insert(0, str(SCRIPTS))

import checks  # noqa: E402
import common  # noqa: E402
import ef_sweep  # noqa: E402


def _case(tmp_path):
    case = tmp_path / "case"
    shutil.copytree(EXAMPLE, case)
    return case


# ------------------------------------------------------------------ K3
def _wire(case, G, *, applicable=True):
    (case / "results").mkdir(exist_ok=True)
    (case / "results" / "wire.json").write_text(
        json.dumps({"kind": "wire", "applicable": applicable, "g": 2, "G": G, "T": [x / 2 for x in G]}),
        encoding="utf-8")


def test_k3_accepts_integer_multiple_of_g(tmp_path):
    case = _case(tmp_path)          # toy2band has g = 1
    _wire(case, [0.0, 1.0, 2.0, 3.0, 4.0])
    status, detail, ev = checks.k3(common.Ctx(str(case)))
    assert status == common.PASS, detail
    assert ev["quantum_e2h"] == 1.0


def test_k3_rejects_a_half_quantum_step(tmp_path):
    case = _case(tmp_path)
    _wire(case, [0.0, 1.0, 1.5, 3.0])   # 1.5 = 1.5 g
    status, detail, _ = checks.k3(common.Ctx(str(case)))
    assert status == common.FAIL, detail


def test_k3_is_na_when_the_wire_does_not_apply(tmp_path):
    case = _case(tmp_path)
    _wire(case, [0.0], applicable=False)
    status, _, _ = checks.k3(common.Ctx(str(case)))
    assert status == common.NA


# ------------------------------------------------------------------ S1
def _anchors(case, metric):
    (case / "spec" / "anchors.json").write_text(json.dumps({"items": [
        {"id": "a", "kind": "paper", "metric": metric, "expect": 4.0,
         "tolerance": {"rel": 0.5}, "source": "s", "conditions": {"EF": 0.25},
         "definition": "x", "quote": "q", "locator": "l", "from_claim": "c"}]}),
        encoding="utf-8")


def _ef_spec(case, enabled):
    model = (case / "spec" / "model.yaml").read_text(encoding="utf-8")
    if "ef_sweep:" not in model:
        model += f"\n# test\ntargets_ef_sweep_note: {enabled}\n"
        (case / "spec" / "model.yaml").write_text(model, encoding="utf-8")


def test_s1_na_without_an_ef_sweep_anchor(tmp_path):
    case = _case(tmp_path)
    _anchors(case, "delta_G")           # not an EF-sweep metric
    status, detail, _ = ef_sweep.gate(common.Ctx(str(case)))
    assert status == common.NA, detail


def test_s1_incomplete_when_anchor_exists_but_no_result(tmp_path):
    case = _case(tmp_path)
    _anchors(case, "delta_G_ef_sweep_clean")
    status, detail, _ = ef_sweep.gate(common.Ctx(str(case)))
    assert status == common.INCOMPLETE, detail


def test_s1_fails_when_ef_sweep_is_disabled_in_spec(tmp_path):
    case = _case(tmp_path)
    _anchors(case, "delta_G_ef_sweep_clean")
    (case / "results").mkdir(exist_ok=True)
    (case / "results" / "ef_sweep.json").write_text("{\"nconf\": 1}", encoding="utf-8")
    status, detail, _ = ef_sweep.gate(common.Ctx(str(case)))
    assert status == common.FAIL, detail
