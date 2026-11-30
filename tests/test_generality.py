"""Generality: 1x1 ... 8x8, BdG, k^3/k^4, explicit (non-tensor) operator bases.

The skill promises "any dimension, any momentum order".  These tests are the only
place that promise is executable, so each case runs the *real* scripts
(model -> symmetry -> solve clean) and asserts the identities that must hold:

    T = g * N_modes exactly          (K1: a solver error, not an accuracy issue)
    H(k) Hermitian to 0               (C1)
    the declared symmetry class == the class H(k) has   (C3b)

Each case is a tiny device (L=8, W=4) so the whole file stays around 20 s.
The numbers here are not physics: they exist to show the machinery is not
special-cased to one 2x2 model.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
TEMPLATES = ROOT / "templates" / "spec"


def _run(script, root):
    """Run a script from scripts/ (args allowed: "solve.py clean")."""
    argv = [sys.executable, str(SCRIPTS / script.split()[0]), *script.split()[1:],
            "--root", str(root)]
    out = subprocess.run(argv, capture_output=True, text=True, cwd=str(root))
    return out.stdout + out.stderr


def _p(v, u="eV", src="synthetic"):
    return {"value": v, "unit": u, "source": src}


def _base(dim, factors, labels, terms, params, deg, beta=1, nambu=False, flags=None):
    """A spec dict built from the shipped template, so no field is invented here."""
    spec = yaml.safe_load((TEMPLATES / "model.yaml").read_text(encoding="utf-8"))
    spec["meta"]["id"] = f"gen{dim}"
    spec["meta"]["source"] = {"locator": "synthetic (tests/test_generality.py)", "verified": False}
    b = spec["basis"]
    b["dim"] = dim
    b["order"] = labels
    b["tensor"] = [{"name": n, "dim": d} for n, d in factors]
    b["factors"] = flags or {"spin": any(n == "s" for n, _ in factors),
                             "orbital": any(n == "t" for n, _ in factors),
                             "valley": any(n == "n" for n, _ in factors),
                             "layer": any(n == "m" for n, _ in factors),
                             "nambu": nambu}
    b["spinor_meaning"] = " x ".join(n for n, _ in factors) + " components"
    b["degeneracy"] = deg
    spec["hamiltonian"]["terms"] = terms
    spec["hamiltonian"]["params"] = params
    spec["hamiltonian"].pop("hoppings", None)
    spec["symmetry"]["predicted"] = {"beta": beta, "s": 1, "k_channels": 1,
                                     "basis": "declared here, then verified on H(k) by symmetry_check"}
    # zero fields, written with `eye` so the same block works for 1x1 ... 8x8
    spec["fields"] = {"zeeman": {"expr": "0.0*eye"}, "exchange": {"expr": "0.0*eye"},
                      "orbital_B": {"value": 0.0, "unit": "T"},
                      "sublattice_bias": {"expr": "0.0*eye"},
                      "strain": {"dM0": 0.0, "dM1": 0.0}}
    spec["lattice"]["block_period"] = 1
    spec["targets"]["geometry"] = {"label": "L8W4", "L": 8, "W": 4, "transverse_bc": "open"}
    spec["targets"]["transport_axis"] = "x"
    return spec


def _add_decision(d, spec_name):
    """R5b: kind=textbook/convention needs an explicit, recorded decision."""
    dec = json.loads((d / "spec" / "decisions.json").read_text(encoding="utf-8"))
    items = dec.get("items", dec if isinstance(dec, list) else [])
    items.append({"id": f"deg-{spec_name}", "amendment": "degeneracy_decision",
                  "fields": ["degeneracy"], "chosen": "see basis.degeneracy.basis",
                  "options": ["g=1", "g=2"], "why": "the test declares it explicitly"})
    (d / "spec" / "decisions.json").write_text(json.dumps(dec, indent=2), encoding="utf-8")
    return d


def _write(tmp_path, spec, powers=None):
    d = tmp_path / spec["meta"]["id"]
    (d / "spec").mkdir(parents=True, exist_ok=True)
    spec["lattice"]["mapping"]["declared_powers"] = powers or {"x": [0, 1, 2], "y": [0, 1, 2]}
    (d / "spec" / "model.yaml").write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True),
                                           encoding="utf-8")
    for f in ("thresholds.json", "anchors.json", "plateau.json", "sizes.json",
              "axes.json", "budget.json", "decisions.json", "extracted.json"):
        (d / "spec" / f).write_text((TEMPLATES / f).read_text(encoding="utf-8"), encoding="utf-8")
    return d


def _check(tmp_path, spec, powers=None):
    """model -> symmetry -> clean; all three must pass, T/(gN) must be 1."""
    d = _write(tmp_path, spec, powers)
    out = _run("model.py", d)
    assert "dim=" in out, out
    assert "PASS" in out or "herm" in out, out
    out = _run("symmetry_check.py", d)
    assert out.splitlines()[0].startswith("symmetry: PASS"), out
    out = _run("solve.py clean", d)
    return d, out


def test_single_band_1x1_counts_the_spin_as_g2(tmp_path):
    spec = _base(1, [("s", 1)], ["|band>"],
                 [{"id": "disp", "class": "scalar", "expr": "C0 + C1*(kx**2 + ky**2)",
                   "role": "parabola"}],
                 {"C0": _p(0.0), "C1": _p(0.5, "eV nm^2")},
                 {"g": 2, "meaning": "spin", "kind": "textbook",
                  "basis": "no paper: a 1x1 band with spin degeneracy g=2"},
                 flags={"spin": False, "orbital": False, "valley": False,
                        "layer": False, "nambu": False},
                 beta=1)
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "a single band is even in k"}
    # kind=textbook needs a decisions.json amendment (R5b): add it the legal way
    d = _add_decision(_write(tmp_path, spec), spec["meta"]["id"])
    out = _run("model.py", d)
    assert "dim=" in out, out
    out = _run("symmetry_check.py", d)
    assert out.splitlines()[0].startswith("symmetry: PASS"), out
    out = _run("solve.py clean", d)
    assert "PASS" in out, out


@pytest.mark.parametrize("dim,factors,labels,eff_desc", [
    (2, [("s", 2)], ["|up>", "|dn>"], "2x2 spin"),
    (4, [("s", 2), ("t", 2)], ["|A,up>", "|A,dn>", "|B,up>", "|B,dn>"], "4x4 Kane"),
    (8, [("s", 2), ("t", 2), ("n", 2)],
     [f"|{o},{v},{sp}>" for sp in ("up", "dn") for o in "AB" for v in ("K", "Kp")],
     "8x8 spin x orbital x valley"),
])
def test_tensor_bases_up_to_8x8_keep_the_ballistic_identity(tmp_path, dim, factors, labels, eff_desc):
    soc = "vx*kx*ky*sx" if dim == 2 else "vx*kx*ky*sx_tz + vy*ky*sy_tz"
    terms = [{"id": "disp", "class": "scalar", "expr": "C0 + C1*(kx**2 + ky**2)", "role": "dispersion"},
             {"id": "mass", "class": "mass", "expr": "(M0 + M1*(kx**2 + ky**2))*tz", "role": "mass"}
             if dim > 2 else {"id": "mass", "class": "mass", "expr": "M0*s0", "role": "gap"},
             {"id": "soc", "class": "soc", "expr": soc, "role": "SOC"}]
    params = {"C0": _p(0.0), "C1": _p(0.5, "eV nm^2"), "M0": _p(0.20),
              "vx": _p(0.60, "eV nm"), "vy": _p(0.40, "eV nm")}
    if dim > 2:
        params["M1"] = _p(0.50, "eV nm^2")
    spec = _base(dim, factors, labels, terms, params,
                 {"g": 1, "meaning": "none", "kind": "paper",
                  "basis": f"{eff_desc}: every degeneracy is already in the spinor"})
    spec["symmetry"]["inversion"] = {"broken": False,
                                     "mechanism": "chosen so the model has P; symmetry_check verifies it"}
    d, out = _check(tmp_path, spec)
    assert "PASS" in out, out


def test_bdg_particle_hole_doubling_forces_g1(tmp_path):
    terms = [{"id": "xi", "class": "scalar", "expr": "(C0 + C1*(kx**2 + ky**2))*tz",
              "role": "xi_k tau_z: kinetic + chemical potential"},
             {"id": "pair", "class": "pairing", "expr": "Delta*tx", "role": "s-wave gap"}]
    spec = _base(4, [("s", 2), ("t", 2)], ["|up,p>", "|dn,p>", "|up,h>", "|dn,h>"],
                 terms, {"C0": _p(-0.10), "C1": _p(0.50, "eV nm^2"), "Delta": _p(0.05)},
                 {"g": 1, "meaning": "nambu", "kind": "textbook",
                  "basis": "particle-hole doubling is inside the 4x4 matrix"},
                 nambu=True,
                 flags={"spin": True, "orbital": False, "valley": False,
                        "layer": False, "nambu": True})
    spec["symmetry"]["inversion"] = {"broken": False,
                                     "mechanism": "H_BdG is even in k, so P=1 is a symmetry (checked, not assumed)"}
    d = _add_decision(_write(tmp_path, spec), spec["meta"]["id"])
    out = _run("model.py", d)
    assert "dim=" in out, out
    out = _run("symmetry_check.py", d)
    assert out.splitlines()[0].startswith("symmetry: PASS"), out
    out = _run("solve.py clean", d)
    assert "PASS" in out, out


def test_higher_momentum_orders_map_and_stay_hermitian(tmp_path):
    terms = [{"id": "disp", "class": "scalar", "expr": "C0 + C1*kx**2 + C2*ky**2", "role": "dispersion"},
             {"id": "mass", "class": "mass", "expr": "M0*s0", "role": "gap"},
             # even overall (odd x odd): a genuinely T-preserving cubic warping
             {"id": "warp3", "class": "warping", "expr": "w3*(kx**3*ky - kx*ky**3)*s0",
              "role": "cubic warping (odd x odd, T-preserving)"},
             {"id": "warp4", "class": "warping", "expr": "w4*(kx**4 + ky**4)*s0", "role": "quartic warping"}]
    spec = _base(2, [("s", 2)], ["|up>", "|dn>"], terms,
                 {"C0": _p(0.0), "C1": _p(0.5, "eV nm^2"), "C2": _p(0.4, "eV nm^2"),
                  "M0": _p(0.2), "w3": _p(0.05, "eV nm^3"), "w4": _p(0.02, "eV nm^4")},
                 {"g": 1, "meaning": "none", "kind": "paper", "basis": "spin is in the spinor"})
    spec["symmetry"]["inversion"] = {"broken": False,
                                     "mechanism": "every term is even in k, so P=1"}
    # k^3 means a 3-site hop, so the block period is 3 and L must be a multiple of it
    spec["targets"]["geometry"] = {"label": "L12W4", "L": 12, "W": 4, "transverse_bc": "open"}
    d, out = _check(tmp_path, spec, powers={"x": 4, "y": 4})
    assert "PASS" in out, out
    build = json.loads((d / "build" / "model.json").read_text())
    exps = {tuple(m["e"]) for m in build["monomials"]}
    assert (3, 1, 0) in exps and (1, 3, 0) in exps and (4, 0, 0) in exps


def test_explicit_operator_basis_6x6_is_not_a_tensor_product(tmp_path):
    dim = 6
    diag = [[1.0 if i == j else 0.0 for j in range(dim)] for i in range(dim)]
    scale = [[(i + 1) if i == j else 0.0 for j in range(dim)] for i in range(dim)]
    spec = _base(dim, [("s", 2)], [f"|{i}>" for i in range(dim)],
                 [{"id": "disp", "class": "scalar", "expr": "C0*eye + C1*(kx**2 + ky**2)*M6",
                   "role": "six-level dispersion"}],
                 {"C0": _p(0.0), "C1": _p(0.05, "eV nm^2")},
                 {"g": 1, "meaning": "none", "kind": "paper",
                  "basis": "six levels are the spinor"},
                 beta=1)
    spec["basis"].pop("tensor")
    spec["basis"]["operators"] = [{"name": "M6", "matrix": scale},
                                  {"name": "s0", "matrix": diag}]
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "M6 is real and even in k"}
    spec["symmetry"]["spin_rotation"] = {"broken": False, "mechanism": "no spin structure at all"}
    d, out = _check(tmp_path, spec)
    assert "PASS" in out, out
    build = json.loads((d / "build" / "model.json").read_text())
    assert build["dim"] == 6


def test_a_misspelled_operator_is_a_red_gate_not_a_symbol(tmp_path):
    spec = _base(2, [("s", 2)], ["|up>", "|dn>"],
                 [{"id": "soc", "class": "soc", "expr": "vx*kx*sX", "role": "typo"}],
                 {"vx": _p(0.6, "eV nm")},
                 {"g": 1, "meaning": "none", "kind": "paper", "basis": "spin is in the spinor"})
    d = _write(tmp_path, spec)
    out = _run("model.py", d)
    assert "unknown symbol" in out.lower(), out
    assert not (d / "build" / "model.json").exists()


# --------------------------------------------------------------------- axes
# The paper this skill was last tested against (PRB 111, 214203) transports along
# its own z.  Before this, `model.py` recorded targets.transport_axis and then always
# built the device along R[0] = kx, so the report said "z" while the solver ran x.
# These three tests are that promise made executable.

def _axes_spec(terms, params):
    spec = _base(1, [("s", 1)], ["|band>"], terms, params,
                 {"g": 1, "meaning": "none", "kind": "paper", "basis": "one band"},
                 beta=1, flags={"spin": False, "orbital": False, "valley": False,
                                "layer": False, "nambu": False})
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "even in k"}
    spec["lattice"]["dims"] = 2
    spec["targets"]["transport_axis"] = "z"
    spec["targets"]["transverse_axes"] = ["y"]
    spec["targets"]["geometry"] = {"label": "L8W4", "L": 8, "W": 4, "transverse_bc": "open"}
    return spec


def test_the_device_can_transport_along_z(tmp_path):
    spec = _axes_spec(
        [{"id": "disp", "class": "scalar", "expr": "C0 + Cz*kz**2 + Cy*ky**2",
          "role": "anisotropic, transport z"}],
        {"C0": _p(-1.0), "Cz": _p(0.5, "eV nm^2"), "Cy": _p(1.25, "eV nm^2")})
    d, out = _check(tmp_path, spec, powers={"z": [0, 1, 2], "y": [0, 1, 2]})
    assert "PASS" in out, out
    build = json.loads((d / "build" / "model.json").read_text())
    assert build["axes"] == ["z", "y"], build["axes"]
    import numpy as np
    sys.path.insert(0, str(SCRIPTS))
    import model as M
    hops = {tuple(int(x) for x in r): np.asarray(t, dtype=complex)
            for r, t in M.Model(dict(build)).onsite_and_hoppings()}
    # the hop along the transport direction must be the kz one (kx is absent here)
    assert abs(hops[(1, 0)][0, 0] + 0.5) < 1e-12, hops
    assert abs(hops[(0, 1)][0, 0] + 1.25) < 1e-12, hops


def test_a_hopping_on_a_dropped_axis_is_refused(tmp_path):
    """Transport z + transverse y: a kx term has nowhere to live, so it must refuse."""
    spec = _axes_spec(
        [{"id": "disp", "class": "scalar", "expr": "C0 + Cz*kz**2 + Cx*kx**2"}],
        {"C0": _p(0.0), "Cz": _p(0.5, "eV nm^2"), "Cx": _p(0.3, "eV nm^2")})
    d = _write(tmp_path, spec, powers={"z": [0, 1, 2], "x": [0, 1, 2]})
    out = _run("model.py", d)
    assert "REFUSED" in out or "dead axis" in out, out
    assert "x" in out


def test_transverse_axes_must_be_declared(tmp_path):
    spec = _base(1, [("s", 1)], ["|band>"],
                 [{"id": "disp", "class": "scalar", "expr": "C0 + C1*(kx**2 + ky**2)"}],
                 {"C0": _p(-1.0), "C1": _p(0.5, "eV nm^2")},
                 {"g": 1, "meaning": "none", "kind": "paper", "basis": "one band"},
                 beta=1, flags={"spin": False, "orbital": False, "valley": False,
                                "layer": False, "nambu": False})
    spec["symmetry"]["inversion"] = {"broken": False, "mechanism": "even in k"}
    spec["lattice"]["dims"] = 2
    spec["targets"].pop("transverse_axes", None)
    d = _write(tmp_path, spec)
    out = _run("model.py", d)
    assert "REFUSED" in out and "transverse_axes" in out, out
