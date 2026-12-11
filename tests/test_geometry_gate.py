"""G1: a CASE that claims to reproduce a paper must use the paper's geometry.

Regression for a real miss: the Liu2014 CASE extracted the paper's ribbon
("199 atoms in each column ... 24.348 nm") into spec/extracted.json, then built
the device 1.6x narrower (124 atoms, 15.25 nm) with no decision recorded.  Nothing
compared the two, so the width - which sets the number of modes - was a silent
choice.  G1 closes that: mismatch is FAIL unless a decision exempts it (R5).

G1 is pure spec-level, so each case is a copied example's spec/ with a crafted
extracted.json; no solver run is needed.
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


def _case(tmp_path, paper_width_nm, *, decisions=None):
    """toy2band's device is L40 W32 with a scalar lattice.a = 1, so its computed
    width is 32*1/10 = 3.2 (in whatever length unit the CASE uses)."""
    case = tmp_path / "case"
    shutil.copytree(EXAMPLE, case)
    (case / "spec" / "extracted.json").write_text(json.dumps({
        "items": [{"claim": "geometry", "value": "W ~ 3.2 (paper)", "locator": "p.1",
                   "quote": f"the width is {paper_width_nm} nm for the ribbon"}]}),
        encoding="utf-8")
    if decisions is not None:
        (case / "spec" / "decisions.json").write_text(
            json.dumps({"items": decisions}), encoding="utf-8")
    return case


def _g1(case):
    return checks.g1(common.Ctx(str(case)))


def _case_lw(tmp_path, paper_l_nm, paper_w_nm, *, decisions=None):
    """toy2band: L40 W32, scalar a=1 -> device length 4.0, width 3.2 (CASE units)."""
    case = tmp_path / "case"
    shutil.copytree(EXAMPLE, case)
    (case / "spec" / "extracted.json").write_text(json.dumps({
        "items": [{"claim": "geometry", "locator": "p.1",
                   "value": f"L ~ {paper_l_nm} nm, W ~ {paper_w_nm} nm",
                   "quote": (f"give a longitudinal length of {paper_l_nm} nm, while the "
                             f"width is {paper_w_nm} nm")}]}), encoding="utf-8")
    if decisions is not None:
        (case / "spec" / "decisions.json").write_text(
            json.dumps({"items": decisions}), encoding="utf-8")
    return case


def _g2(case):
    return checks.g2(common.Ctx(str(case)))


def test_matching_geometry_passes(tmp_path):
    status, detail, _ = _g1(_case(tmp_path, 3.2))
    assert status == common.PASS, detail


def test_narrower_device_fails_without_a_decision(tmp_path):
    status, detail, _ = _g1(_case(tmp_path, 24.348))
    assert status == common.FAIL, detail
    assert "no decision exempts it" in detail


def test_a_registered_geometry_decision_exempts(tmp_path):
    case = _case(tmp_path, 24.348, decisions=[
        {"id": "D5_width", "question": "Device width vs the paper",
         "options": ["paper", "narrower"], "chosen": "narrower", "why": "cost"}])
    status, detail, _ = _g1(case)
    assert status == common.PASS, detail
    assert "D5_width" in detail


def test_a_non_paper_case_is_not_applicable(tmp_path):
    case = _case(tmp_path, 24.348)
    model = (case / "spec" / "model.yaml").read_text(encoding="utf-8")
    (case / "spec" / "model.yaml").write_text(
        model.replace("kind: paper", "kind: synthetic"), encoding="utf-8")
    status, detail, _ = _g1(case)
    assert status == common.NA, detail


# ---------------------------------------------------------------- G2: aspect

def test_g2_exact_paper_size_passes(tmp_path):
    status, detail, _ = _g2(_case_lw(tmp_path, 4.0, 3.2))
    assert status == common.PASS, detail


def test_g2_proportional_scaling_passes(tmp_path):
    # device 4.0 x 3.2 is the paper's 8.0 x 6.4 scaled by 0.5
    status, detail, _ = _g2(_case_lw(tmp_path, 8.0, 6.4))
    assert status == common.PASS, detail
    assert "one factor" in detail


def test_g2_changing_only_one_side_fails(tmp_path):
    # paper 4.0 x 6.4: L matches, W is halved -> aspect changed
    status, detail, _ = _g2(_case_lw(tmp_path, 4.0, 6.4))
    assert status == common.FAIL, detail
    assert "not scaled by one factor" in detail


def test_g2_a_width_only_decision_does_not_exempt_the_aspect(tmp_path):
    case = _case_lw(tmp_path, 4.0, 6.4, decisions=[
        {"id": "D5_width", "question": "Device width vs the paper",
         "options": ["paper", "narrower"], "chosen": "narrower", "why": "cost"}])
    status, detail, _ = _g2(case)
    assert status == common.FAIL, detail


def test_g2_an_aspect_decision_exempts(tmp_path):
    case = _case_lw(tmp_path, 4.0, 6.4, decisions=[
        {"id": "D6_aspect", "question": "Aspect ratio L/W vs the paper",
         "options": ["paper", "changed"], "chosen": "changed", "why": "reason"}])
    status, detail, _ = _g2(case)
    assert status == common.PASS, detail
    assert "D6_aspect" in detail


# ---------------------------------------------------------------- G3: rungs
def _rungs(case, rungs):
    (case / "spec" / "sizes.json").write_text(json.dumps({"rungs": rungs}), encoding="utf-8")
    # The historical example contains inherited L24W16 metadata. Isolate the
    # size-rung tests from that independently detected plateau mismatch.
    p = case / "spec" / "plateau.json"
    data = json.loads(p.read_text())
    data["items"][0]["geometry"] = "L40W32"
    p.write_text(json.dumps(data), encoding="utf-8")


def test_g3_paper_rungs_at_fixed_aspect_pass(tmp_path):
    from test_size_protocol import paper_fixture
    case = _case(tmp_path, 24.348)
    _rungs(case, [])
    paper_fixture(common.Ctx(case))
    status, detail, _ = checks.g3(common.Ctx(str(case)))
    assert status == common.PASS, detail


def test_g3_a_rung_at_another_width_fails(tmp_path):
    case = _case(tmp_path, 24.348)
    _rungs(case, ["L40W32", "L80W64"])
    status, detail, _ = checks.g3(common.Ctx(str(case)))
    assert status == common.FAIL, detail
    assert ('paper' in detail or 'size rungs' in detail)
