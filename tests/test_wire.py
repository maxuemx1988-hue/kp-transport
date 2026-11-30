"""Gate B4 (stage ``wire``): the subband dispersion and the conductance staircase.

B4 is the gate between "the model compiled" and "we run transport on it".  It
answers whether the device is a quasi-1D wire with the physics we think it has, and
it must do so by cross-checking two independent objects: the strip band structure
(``count_modes(..., return_bands=True)``) and a Green's-function transmission
(``rgf.transmission``).  These tests run the real scripts and then break the artefact
on purpose, because a gate that only ever says PASS is not a gate.
"""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import checks  # noqa: E402
import common  # noqa: E402
from test_generality import _base, _p, _run, _write  # noqa: E402


def _b4():
    return next(g for g in checks.GATES if g.code == "B4")


def _clean_wire(tmp_path):
    """A tiny 2x2 g=1 strip L8W4, compiled and checked with the real scripts."""
    spec = _base(2, [("s", 2)], ["|up>", "|dn>"],
                 [{"id": "disp", "class": "scalar",
                   "expr": "C0 + C1*(kx**2 + ky**2)", "role": "parabola"}],
                 {"C0": _p(0.0), "C1": _p(0.5, "eV nm^2")},
                 {"g": 1, "meaning": "none", "kind": "paper",
                  "basis": "both spin states are in the 2x2 spinor"})
    spec["symmetry"]["inversion"] = {"broken": False,
                                     "mechanism": "scalar and even in k"}
    d = _write(tmp_path, spec)
    assert "dim=2" in _run("model.py", d)
    out = _run("wire.py --no-plot", d)
    return d, out


def test_clean_wire_passes_and_the_identity_holds(tmp_path):
    d, out = _clean_wire(tmp_path)
    assert out.splitlines()[0].startswith("wire: PASS"), out
    w = json.loads((d / "results" / "wire.json").read_text(encoding="utf-8"))
    assert w["applicable"] is True and w["disorder_W"] == 0.0
    # the two independent objects agree at E_F: count_modes == measured T
    assert round(w["T_at_EF"]) == w["n_modes_at_EF"]
    assert abs(w["T_at_EF"] - round(w["T_at_EF"])) < 1e-3
    assert w["n_channels_at_EF"] == w["g"] * w["n_modes_at_EF"]
    # every step sits on a subband bottom, and every plateau is an integer of g
    assert w["n_steps"] > 0 and w["n_steps_matched"] == w["n_steps"]
    assert w["plateau"]["max_residual"] <= w["plateau"]["tolerance"]
    assert w["lowest_subband_curvature"] > 0
    assert w["model_sha"] == common.sha_file(d / "build" / "model.json")


def test_b4_passes_on_that_clean_wire(tmp_path):
    d, _ = _clean_wire(tmp_path)
    status, msg, _ = _b4().run(common.Ctx(str(d)))
    assert status == common.PASS, msg


def test_b4_flags_a_step_that_left_its_subband_bottom(tmp_path):
    d, _ = _clean_wire(tmp_path)
    p = d / "results" / "wire.json"
    w = json.loads(p.read_text(encoding="utf-8"))
    s = w["steps"][0]
    s["subband_bottom"] += 0.5 * w["band_width"]     # a step away from any bottom
    s["residual"] = abs(s["subband_bottom"] - s["step_energy"])
    s["matched"] = False
    p.write_text(json.dumps(w), encoding="utf-8")
    status, msg, _ = _b4().run(common.Ctx(str(d)))
    assert status == common.FAIL and "subband bottom" in msg


def test_b4_flags_a_plateau_that_is_not_an_integer(tmp_path):
    d, _ = _clean_wire(tmp_path)
    p = d / "results" / "wire.json"
    w = json.loads(p.read_text(encoding="utf-8"))
    w["plateau"]["max_residual"] = 10.0 * w["plateau"]["tolerance"]
    p.write_text(json.dumps(w), encoding="utf-8")
    status, msg, _ = _b4().run(common.Ctx(str(d)))
    assert status == common.FAIL and "integer" in msg


def test_b4_flags_a_stale_artefact(tmp_path):
    d, _ = _clean_wire(tmp_path)
    p = d / "results" / "wire.json"
    w = json.loads(p.read_text(encoding="utf-8"))
    w["model_sha"] = "0" * 64
    p.write_text(json.dumps(w), encoding="utf-8")
    status, msg, _ = _b4().run(common.Ctx(str(d)))
    assert status == common.FAIL and "different build" in msg


def test_b4_refuses_a_defaulted_tolerance(tmp_path):
    """Tolerances live in spec/thresholds.json; code may not invent one."""
    d, _ = _clean_wire(tmp_path)
    p = d / "spec" / "thresholds.json"
    th = json.loads(p.read_text(encoding="utf-8"))
    th.pop("wire_step_rel")
    p.write_text(json.dumps(th), encoding="utf-8")
    status, msg, _ = _b4().run(common.Ctx(str(d)))
    assert status == common.FAIL and "wire_step_rel" in msg


def test_b4_is_not_applicable_when_the_case_opts_out(tmp_path):
    import yaml
    d, _ = _clean_wire(tmp_path)
    p = d / "spec" / "model.yaml"
    spec = yaml.safe_load(p.read_text(encoding="utf-8"))
    spec["targets"]["wire"]["enabled"] = False
    p.write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), encoding="utf-8")
    status, msg, _ = _b4().run(common.Ctx(str(d)))
    assert status == common.NA and "skipped" in msg.lower()
