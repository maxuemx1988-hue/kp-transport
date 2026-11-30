"""The four optional analyses: Fermi preview, localization length, axis scan, Andreev.

Each of these is a *number that can be wrong*, so each test asserts an identity
rather than "it ran":

  M1  EF inside a band  -> PASS;  EF in the gap -> FAIL (a preview that cannot
      exist must not be reported as fine)
  L1  the transfer-matrix xi(W) matches an independent estimate from the decay of
      ln T with length (two methods, same answer), and xi shrinks like W^-2
  X1  a scan point below nconf_min is a FAIL, not a "smaller error bar"
  V1  a normal--superconductor interface doubles the subgap conductance,
      G(0) = 2 N_particle, and the S-matrix is unitary: R + T = N_modes
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import numpy as np
import pytest
import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(HERE))

from test_generality import _base, _p, _write  # noqa: E402


def _run(script, root):
    argv = [sys.executable, str(SCRIPTS / script.split()[0]), *script.split()[1:],
            "--root", str(root)]
    out = subprocess.run(argv, capture_output=True, text=True, cwd=str(root))
    return out.stdout + out.stderr


def _gate(root, name):
    """Call one gate in-process: (status, message, detail)."""
    sys.path.insert(0, str(SCRIPTS))
    import common
    import checks  # noqa: F401  (registers everything)
    ctx = common.Ctx(str(root))
    fn = {"M1": "fermi", "L1": "localization", "X1": "scan", "V1": "andreev"}[name]
    mod = __import__(fn)
    return mod.gate(ctx)


def _case(tmp_path, spec, powers=None):
    d = _write(tmp_path, spec, powers)
    out = _run("model.py", d)
    assert "dim=" in out, out
    return d


def _parabola(**kw):
    return _base(2, [("s", 2)], ["|up>", "|dn>"],
                 [{"id": "disp", "class": "scalar",
                   "expr": "C0 + C1*(kx**2 + ky**2)", "role": "parabola"}],
                 {"C0": _p(0.0), "C1": _p(0.5, "eV nm^2")},
                 {"g": 1, "meaning": "none", "kind": "paper", "basis": "one band"},
                 **kw)


# ----------------------------------------------------------------------- M1 ferm
def test_fermi_gate_passes_inside_a_band_and_fails_in_the_gap(tmp_path):
    spec = _parabola()
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "even in k"}
    spec["targets"]["energies"] = {"EF": 2.0, "unit": "eV"}
    spec["targets"]["fermi"] = {"enabled": True}
    d = _case(tmp_path, spec)
    out = _run("fermi.py", d)
    assert "fermi: PASS" in out, out
    st, msg, _ = _gate(d, "M1")
    assert st == "PASS", msg

    spec["targets"]["energies"] = {"EF": 99.0, "unit": "eV"}
    (d / "spec" / "model.yaml").write_text(
        yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), encoding="utf-8")
    assert "dim=" in _run("model.py", d)
    out = _run("fermi.py", d)
    assert "fermi: FAIL" in out, out                     # no band at EF=99
    st, msg, _ = _gate(d, "M1")
    assert st == "FAIL" and "outside the bands" in msg, msg


def test_fermi_preview_runs_in_3d(tmp_path):
    """A 3D k-grid preview: EF/DOS plus a coarea Fermi-surface area, no NA shortcut."""
    spec = _base(2, [("s", 2)], ["|up>", "|dn>"],
                 [{"id": "disp", "class": "scalar",
                   "expr": "C0 + C1*(kx**2 + ky**2 + kz**2)", "role": "parabola"}],
                 {"C0": _p(0.0), "C1": _p(0.5, "eV nm^2")},
                 {"g": 1, "meaning": "none", "kind": "paper", "basis": "one band"})
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "even in k"}
    spec["lattice"]["dims"] = 3
    spec["lattice"]["a"] = [1.0, 1.0, 1.0]
    spec["targets"]["transverse_axes"] = ["y", "z"]
    spec["targets"]["geometry"] = {"label": "L8W4W2", "L": 8, "W": [4, 2],
                                    "transverse_bc": "open"}
    spec["targets"]["energies"] = {"EF": 2.0, "unit": "eV"}
    spec["targets"]["fermi"] = {"enabled": True}
    d = _case(tmp_path, spec, powers={"x": [0, 1, 2], "y": [0, 1, 2], "z": [0, 1, 2]})
    out = _run("fermi.py", d)
    assert "fermi: PASS" in out and "dims=3" in out, out
    data = json.loads((d / "results" / "fermi.json").read_text())
    assert data["dims"] == 3 and data["nk"] == 41          # nk^3 stays affordable
    assert data["EF_in_band"] and data["fs_area_over_4pi"] > 0
    assert data["kext_z"] is not None
    st, msg, _ = _gate(d, "M1")
    assert st == "PASS", msg


def test_pairing_with_andreev_disabled_is_a_failure_not_na(tmp_path):
    """A superconducting term makes the Andreev analysis mandatory, not optional (V1)."""
    spec = _parabola()
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "even in k"}
    spec["basis"]["factors"]["nambu"] = True
    spec["basis"]["degeneracy"] = {"g": 1, "meaning": "nambu", "kind": "paper",
                                    "basis": "particle-hole doubled"}
    spec["hamiltonian"]["terms"].append(
        {"id": "pair", "class": "pairing", "expr": "0.1*sy", "role": "Delta"})
    spec["targets"]["andreev"] = {"enabled": False}
    d = _write(tmp_path, spec)
    st, msg, _ = _gate(d, "V1")
    assert st == "FAIL" and "pairing" in msg, (st, msg)

    # a non-BdG device with the analysis disabled is still (correctly) NA
    spec2 = _parabola()
    spec2["symmetry"]["inversion"] = {"broken": False, "mechanism": "even in k"}
    d2 = _write(tmp_path / "second", spec2)
    st2, _, _ = _gate(d2, "V1")
    assert st2 == "NOT_APPLICABLE", st2


def test_fermi_gate_is_not_applicable_when_not_requested(tmp_path):
    spec = _parabola()
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "even in k"}
    spec["targets"]["energies"] = {"EF": 2.0, "unit": "eV"}
    d = _case(tmp_path, spec)
    st, msg, _ = _gate(d, "M1")
    assert st in ("FAIL", "NOT_APPLICABLE"), msg
    spec["targets"]["fermi"] = {"enabled": False}
    (d / "spec" / "model.yaml").write_text(
        yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), encoding="utf-8")
    assert "dim=" in _run("model.py", d)
    st, msg, _ = _gate(d, "M1")
    assert st == "NOT_APPLICABLE", msg


# ------------------------------------------------------------- L1 localization
def test_localization_length_matches_the_conductance_decay(tmp_path):
    """1D Anderson: xi from the transfer matrix == xi from d<ln T>/dL, and xi ~ W^-2."""
    spec = _base(2, [("s", 2)], ["|up>", "|dn>"],
                 [{"id": "disp", "class": "scalar",
                   "expr": "C0 + C1*kx**2", "role": "1D chain"}],
                 {"C0": _p(-1.0, src="band centre at EF=0"), "C1": _p(0.5, "eV nm^2")},
                 {"g": 1, "meaning": "none", "kind": "paper", "basis": "one band"},
                 beta=1, flags={"spin": False, "orbital": False, "valley": False,
                                "layer": False, "nambu": False})
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "even in k"}
    spec["lattice"]["dims"] = 1
    spec["targets"]["transverse_axes"] = []
    spec["lattice"]["mapping"]["declared_powers"] = {"x": 2}
    spec["lattice"]["a"] = [1.0]
    spec["targets"]["geometry"] = {"label": "L200W1", "L": 200, "W": 1, "transverse_bc": "open"}
    spec["targets"]["energies"] = {"EF": 0.0, "unit": "eV"}
    spec["targets"]["w_grid"] = [0.0, 1.0, 2.0, 4.0]
    spec["targets"]["ensemble"] = {"nconf": 50, "seed": 20240101, "nk_modes": 101}
    d = _case(tmp_path, spec, powers={"x": [0, 1, 2]})

    sys.path.insert(0, str(SCRIPTS))
    import device as D
    import localization as LOC
    import model as M
    import rgf
    import spec as S
    sp = S.load(str(d))
    model = M.Model.load(str(d))
    op = S.operators(sp)
    site = 1.0

    def xi_transfer(W, seeds):
        blocks = D.build_blocks(model, D.Geometry("x", 200, 1, "open", 1, 0.0))
        gam = []
        for s in seeds:
            fn = D.make_disorder("scalar", W, np.random.default_rng(s), op)
            gam.append(1.0 / LOC.lyapunov(blocks, 0.0, fn, 60)["xi_min_cells"])
        return site / float(np.mean(gam))

    def xi_conductance(W, seeds):
        xs, ls = [], []
        for Lb in (20, 40, 80):
            blocks = D.build_blocks(model, D.Geometry("x", Lb, 1, "open", 1, 0.0))
            vals = [np.log(max(rgf.transmission(
                blocks, 0.0, disorder=D.make_disorder("scalar", W,
                                                      np.random.default_rng(s), op)), 1e-300))
                    for s in seeds]
            xs.append(Lb)
            ls.append(float(np.mean(vals)))
        return -2.0 * site / np.polyfit(xs, ls, 1)[0]

    seeds = list(range(5000, 5008))
    x1, x2 = xi_transfer(1.0, seeds), xi_transfer(2.0, seeds)
    assert 0.6 < x1 / xi_conductance(1.0, seeds) < 1.6, (x1, xi_conductance(1.0, seeds))
    assert 2.4 < x1 / x2 < 5.5, f"xi should fall like W^-2, got xi(1)/xi(2)={x1 / x2:.2f}"
    assert x2 / xi_conductance(2.0, seeds) < 1.6


# ------------------------------------------------------------------ X1 the scan
def test_scan_field_axis_moves_the_peierls_flux(tmp_path):
    """A `field` axis rebuilds the device with the point's flux; a no-op field is refused."""
    spec = _parabola()
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "even in k"}
    spec["targets"]["energies"] = {"EF": 2.0, "unit": "eV"}
    spec["fields"]["orbital_B"] = {"value": 0.0, "unit": "phi0"}
    d = _case(tmp_path, spec)
    axes = {"axes": [{"name": "orbital_B", "kind": "field", "values": [0.0, 0.25]}],
            "nconf": 50, "w": [1.0]}
    (d / "spec" / "axes.json").write_text(json.dumps(axes), encoding="utf-8")
    out = _run("scan.py", d)
    assert "scan: PASS" in out, out
    data = json.loads((d / "results" / "scan.json").read_text())
    assert len(data["points"]) == 2
    assert data["points"][0]["flux"] == 0.0
    assert data["points"][1]["flux"] == pytest.approx(0.25)
    g0 = data["points"][0]["rows"][0]["mean"]
    g1 = data["points"][1]["rows"][0]["mean"]
    assert abs(g0 - g1) > 1e-6, (g0, g1)   # the flux is in the device, not just recorded
    st, msg, _ = _gate(d, "X1")
    assert st == "PASS", msg

    # an `expr` field scanned as a field would be a silent no-op -> refuse it
    axes["axes"] = [{"name": "zeeman", "kind": "field", "values": [0.0, 1.0]}]
    (d / "spec" / "axes.json").write_text(json.dumps(axes), encoding="utf-8")
    out = _run("scan.py", d)
    assert "field axis" in out and "kind='param'" in out, out


# ---------------------------------------------- G4 statistical sufficiency (advisory)
def test_stats_reports_the_deltaG_statistical_error(tmp_path):
    """nconf_min=50 is a floor, not a sample size: the Delta G error bar is surfaced."""
    spec = _parabola()
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "even in k"}
    spec["targets"]["energies"] = {"EF": 2.0, "unit": "eV"}
    d = _case(tmp_path, spec)
    (d / "results").mkdir(exist_ok=True)

    def fake(n):
        rng = np.random.default_rng(0)
        return {"EF": 2.0, "w": [1.25, 1.30, 1.35],
                "G": {f"{w:.6f}": list(rng.normal(3.0, 0.4, n)) for w in (1.25, 1.30, 1.35)}}

    sys.path.insert(0, str(SCRIPTS))
    import common
    import stats as ST
    for n, expect in ((50, False), (1000, True)):
        (d / "results" / "ensemble.json").write_text(json.dumps(fake(n)), encoding="utf-8")
        _, out = ST.plateau(common.Ctx(str(d)))
        s = out["plateau"]["statistical"]
        assert s["n_min_window"] == n, s
        assert s["sufficient"] is expect, s
    assert s["nconf_recommended"] == 201, s   # 5% ceiling -> 1 + 1/(2*0.05^2)


def test_scan_below_nconf_min_fails_instead_of_shrinking_the_error_bar(tmp_path):
    spec = _parabola()
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "even in k"}
    spec["targets"]["energies"] = {"EF": 2.0, "unit": "eV"}
    d = _case(tmp_path, spec)
    axes = {"axes": [{"name": "EF", "kind": "energy", "values": [1.0, 2.0]}],
            "nconf": 50, "w": [0.5, 1.0]}
    (d / "spec" / "axes.json").write_text(json.dumps(axes), encoding="utf-8")
    out = _run("scan.py", d)
    assert "scan: PASS" in out, out
    st, msg, _ = _gate(d, "X1")
    assert st == "PASS", msg

    axes["nconf"] = 10
    (d / "spec" / "axes.json").write_text(json.dumps(axes), encoding="utf-8")
    out = _run("scan.py", d, )
    st, msg, _ = _gate(d, "X1")
    assert st == "FAIL" and "nconf_min" in msg, msg

    (d / "spec" / "axes.json").write_text(json.dumps({"axes": []}), encoding="utf-8")
    st, msg, _ = _gate(d, "X1")
    assert st == "NOT_APPLICABLE", msg


# -------------------------------------------------------------- V1 Andreev
def _bdg(**kw):
    spec = _base(4, [("s", 2), ("n", 2)],
                 ["|up,p>", "|up,h>", "|dn,p>", "|dn,h>"],
                 [{"id": "disp", "class": "scalar", "expr": "(C0 + C1*kx**2)*nz",
                   "role": "particle dispersion on the Nambu diagonal"},
                  {"id": "gap", "class": "pairing", "expr": "Delta*nx",
                   "role": "s-wave gap"}],
                 {"C0": _p(-1.0, src="EF at mid-band"), "C1": _p(0.5, "eV nm^2"),
                  "Delta": _p(0.05)},
                 {"g": 1, "meaning": "nambu", "kind": "paper",
                  "basis": "particle and hole are both in the matrix"},
                 nambu=True, beta=1, **kw)
    spec["basis"]["nambu_order"] = {"particle": [0, 2], "hole": [1, 3]}
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "s-wave, even in k"}
    spec["lattice"]["dims"] = 1
    spec["targets"]["transverse_axes"] = []
    spec["lattice"]["mapping"]["declared_powers"] = {"x": 2}
    spec["lattice"]["a"] = [1.0]
    spec["targets"]["geometry"] = {"label": "L80W1", "L": 80, "W": 1, "transverse_bc": "open"}
    spec["targets"]["energies"] = {"EF": 0.0, "unit": "eV"}
    spec["targets"]["w_grid"] = [0.0, 0.1, 0.2, 0.3]
    spec["targets"]["ensemble"] = {"nconf": 50, "seed": 20240101, "nk_modes": 101}
    spec["targets"]["andreev"] = {"enabled": True, "gap_param": "Delta",
                                  "ideal_interface": True, "E": [0.0, 0.01, 0.02]}
    return spec


def test_andreev_conductance_is_doubled_and_the_s_matrix_is_unitary(tmp_path):
    d = _case(tmp_path, _bdg(), powers={"x": [0, 1, 2]})
    out = _run("andreev.py", d)
    assert "andreev: PASS" in out, out
    data = json.loads((d / "results" / "andreev.json").read_text())
    r0 = next(r for r in data["rows"] if r["E"] == 0.0)
    assert r0["n_particle_L"] >= 1
    ratio = r0["G"] / r0["n_particle_L"]
    assert ratio > 1.9, f"subgap conductance should be 2 per channel, got {ratio:.3f}"
    assert ratio < 2.0 + 1e-9
    for r in data["rows"]:
        assert r["checks"]["trace_identity_abs"] < 1e-6, r["checks"]
        assert r["checks"]["unitarity_abs"] < 1e-5, r["checks"]
    st, msg, _ = _gate(d, "V1")
    assert st == "PASS", msg
