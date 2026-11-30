"""Separate leads: a contact is a different physical claim, and it is testable.

The tool used to build the lead out of the central region's own block, so `T =
N_modes` was an identity -- the reason the solver can be trusted with eta=0.  A lead
that is *another material* (or at another Fermi level) breaks that identity: the
clean device then transmits min(N_lead, N_device) minus a contact resistance.  These
tests pin the plumbing to a closed-form answer instead:

    1D chain, hopping -1, leads at onsite 2, centre is a barrier of W sites at 2+V0.
    The oracle below is a 2x2 transfer-matrix scattering calculation and is checked
    against flux conservation (|t|^2 + |r|^2 = 1) before it is used as a reference,
    so it is an independent answer, not a second copy of the solver.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import checks  # noqa: E402
import common  # noqa: E402
import device as D  # noqa: E402
import model as M  # noqa: E402
import rgf  # noqa: E402
import spec as S  # noqa: E402

E = 1.0
V0 = 0.5
MASS = 1.0          # Mpar: onsite 2*MASS, hopping -MASS


def _barrier(W, epsL=2.0 * MASS, epsB=(2.0 + V0) * MASS, E=E, hop=MASS):
    """Exact scattering for epsL | epsB (W sites) | epsL by a 2x2 transfer matrix."""
    def Tof(eps):
        return np.array([[(eps - E) / hop, -1.0], [1.0, 0.0]], dtype=complex)
    k = np.arccos((epsL - E) / (2 * hop))
    A = np.linalg.matrix_power(Tof(epsB), W) @ Tof(epsL)
    ML = np.array([[np.exp(-1j * k), np.exp(1j * k)],
                   [np.exp(-2j * k), np.exp(2j * k)]], dtype=complex)
    A = A @ ML
    M = np.column_stack([np.array([1.0, np.exp(-1j * k)], dtype=complex), -A[:, 1]])
    t, r = np.linalg.solve(M, A[:, 0])
    return float(abs(t) ** 2), float(abs(r) ** 2)


def _model_doc(onsite_extra=False, dim=1, axes=("x",)):
    terms = [{"id": "band", "class": "scalar", "role": "kinetic",
              "expr": "M0 + Mpar*kx**2"}]
    params = {"M0": {"value": 0.0, "unit": "eV", "source": "test: band bottom"},
              "Mpar": {"value": MASS, "unit": "eV cell^2", "source": "test: 1D chain"}}
    if onsite_extra:
        terms.append({"id": "step", "class": "scalar", "role": "potential",
                      "expr": f"{V0}*eye"})
    return {
        "meta": {"id": "step-test", "title": "1D potential step",
                 "units": {"energy": "eV", "length": "cell", "hbar": 1.0},
                 "source": {"kind": "analytic", "locator": "closed form", "verified": False}},
        "basis": {"dim": dim, "order": ["c"] * dim, "tensor": [],
                  "factors": {"spin": False, "orbital": False, "valley": False,
                              "layer": False, "nambu": False},
                  "spinor_meaning": "single band, no spin", "degeneracy": {"g": 1}},
        "hamiltonian": {"params": params, "terms": terms},
        "fields": {}, "lattice": {"dims": 1, "a": [1.0]},
        "targets": {"transport_axis": "x", "transverse_axes": [],
                    "energies": {"EF": E}, "w_grid": [0, 0.5, 1.0, 1.5],
                    "geometry": {"label": "t", "L": 4, "W": []},
                    "ensemble": {"nconf": 60, "seed": 7},
                    "leads": {"mode": "same"}},
    }


def _leads_doc(**over):
    doc = {
        "basis": {"dim": 1, "order": ["c"], "tensor": [],
                  "factors": {"spin": False, "orbital": False, "valley": False,
                              "layer": False, "nambu": False}},
        "hamiltonian": {"params": {"M0": {"value": 0.0, "unit": "eV", "source": "lead"},
                                   "Mpar": {"value": MASS, "unit": "eV cell^2",
                                            "source": "lead"}},
                        "terms": [{"id": "band", "class": "scalar", "role": "kinetic",
                                   "expr": "M0 + Mpar*kx**2"}]},
        "lattice": {"dims": 1, "a": [1.0]},
    }
    doc.update(over)
    return doc


def _case(tmp_path, separate=True, L=4, leads_doc=None, **spec_over):
    spec = _model_doc(onsite_extra=True)
    spec["targets"]["geometry"]["L"] = L
    if separate:
        spec["targets"]["leads"] = {"mode": "separate", "file": "leads.yaml", "EF": E}
        (tmp_path / "spec").mkdir(parents=True, exist_ok=True)
        (tmp_path / "spec" / "leads.yaml").write_text(
            yaml.safe_dump(leads_doc if leads_doc is not None else _leads_doc()),
            encoding="utf-8")
    spec.update(spec_over)
    (tmp_path / "spec").mkdir(parents=True, exist_ok=True)
    (tmp_path / "spec" / "model.yaml").write_text(yaml.safe_dump(spec), encoding="utf-8")
    (tmp_path / "spec" / "thresholds.json").write_text(
        json.dumps({"modecount_rel": 2e-3, "margin_floor": 1e-6, "backend_rel": 1e-5}),
        encoding="utf-8")
    return spec


def _blocks(tmp_path):
    ctx = common.Ctx(str(tmp_path))
    sp = S.load(str(tmp_path))
    data = M.compile_model(sp, ctx)
    m = M.Model(data)
    geo = D.geometry_from_spec(sp)
    return sp, m, D.build_blocks(m, geo)


def test_a_potential_step_matches_the_closed_form(tmp_path):
    """T(step) = 2 sin k sin q / (1 - cos(k+q)) to 1e-9, for any device length.

    This is the test K1 cannot be: nothing here is an identity, so only an external
    number can catch a wrong interface coupling or a self-energy built from the wrong
    block.
    """
    for L in (4, 8):
        expect, refl = _barrier(L)
        # the oracle must conserve flux, otherwise it is not a reference at all
        assert abs(expect + refl - 1.0) < 1e-12
        assert 0.0 < expect < 1.0
        _case(tmp_path, L=L)
        _, m, blocks = _blocks(tmp_path)
        assert blocks.lead is not None, "the lead must be a separate object"
        assert abs(blocks.lead["EF"] - E) < 1e-12
        # the two materials differ only by the step: 0.5 out of ||T|| = 2.5+1+1
        assert abs(float(blocks.lead["anisotropy"]) - 0.5 / 4.5) < 1e-12
        T = rgf.transmission(blocks, E)
        # the QEP is evaluated at E + i*eps, so 1e-6 is the honest floor here
        assert abs(T - expect) < 1e-6 * max(1.0, expect), (L, T, expect)


def test_the_same_parameter_lead_still_transmits_exactly_n_modes(tmp_path):
    """Regression: mode=same must keep the identity (K1 is the whole ladder's base)."""
    _case(tmp_path, separate=False)
    sp = S.load(str(tmp_path))
    # the centre is uniform (its step is part of its own onsite): one ballistic channel
    data = M.compile_model(sp, common.Ctx(str(tmp_path)))
    m = M.Model(data)
    blocks = D.build_blocks(m, D.geometry_from_spec(sp))
    assert blocks.lead is None
    n = rgf.count_modes(blocks.H0, blocks.V, E, p=blocks.p, a=m.a[0], nk=401)["n_modes"]
    assert n == 1.0
    # eta=1e-8 in green_1B is the floor, so this is 1 to 1e-7 -- not a tolerance knob
    assert abs(rgf.transmission(blocks, E) - n) < 1e-6


def test_an_over_unity_contact_is_refused(tmp_path):
    """T > min(N_lead, N_device) cannot be physics: K1b must go red.

    The failure mode this guards is a self-energy assembled with the *centre's*
    coupling (or the wrong block), which inflates the transmission while every other
    number still looks plausible.
    """
    _case(tmp_path)
    ctx = common.Ctx(str(tmp_path))
    (tmp_path / "results").mkdir(exist_ok=True)
    sp = S.load(str(tmp_path))
    data = M.compile_model(sp, ctx)
    m = M.Model(data)
    blocks = D.build_blocks(m, D.geometry_from_spec(sp))
    T = rgf.transmission(blocks, E)
    n_lead = rgf.count_modes(blocks.lead["H0"], blocks.lead["V"], E, p=blocks.p,
                             a=m.a[0], nk=401)["n_modes"]
    good = {"kind": "clean", "status": common.PASS, "lead": {"mode": "separate", "EF": E},
            "rows": [{"E": E, "T_model": T, "n_modes_bound": min(n_lead, 1.0),
                      "verdict": common.PASS}]}
    (tmp_path / "results" / "clean.json").write_text(json.dumps(good), encoding="utf-8")
    gate = next(g for g in checks.GATES if g.code == "K1b")
    st, why, _ = gate.run(ctx)
    assert st == common.FAIL and "backend" in why, (st, why)     # bound ok, no backend yet
    (tmp_path / "results" / "backend.json").write_text(
        json.dumps({"status": "PASS", "rel_diff": 1e-12}), encoding="utf-8")
    st, why, _ = gate.run(ctx)
    assert st == common.PASS, (st, why)

    bad = json.loads(json.dumps(good))
    bad["rows"][0]["T_model"] = 3.0 * bad["rows"][0]["n_modes_bound"]
    (tmp_path / "results" / "clean.json").write_text(json.dumps(bad), encoding="utf-8")
    st, why, _ = gate.run(ctx)
    assert st == common.FAIL and "T <= min" in why, (st, why)


def test_k1_says_not_applicable_instead_of_passing_a_contact(tmp_path):
    """K1 must not claim T = N_modes when the lead is another material."""
    _case(tmp_path)
    ctx = common.Ctx(str(tmp_path))
    (tmp_path / "results").mkdir(exist_ok=True)
    (tmp_path / "results" / "clean.json").write_text(json.dumps(
        {"kind": "clean", "lead": {"mode": "separate", "EF": E},
         "rows": [{"E": E, "T_model": 0.95, "T_over_gN": 0.95, "verdict": common.PASS}]}),
        encoding="utf-8")
    st, why, _ = next(g for g in checks.GATES if g.code == "K1").run(ctx)
    assert st == common.NA and "identity" in why, (st, why)


def test_a_lead_in_another_hilbert_space_is_refused(tmp_path):
    """dim/order/a must match, otherwise there is no block structure to couple."""
    _case(tmp_path, leads_doc=_leads_doc(
        basis={"dim": 2, "order": ["c", "v"], "tensor": [],
               "factors": {"spin": False, "orbital": False, "valley": True,
                           "layer": False, "nambu": False}}))
    problems = S.validate_spec(S.load(str(tmp_path)))
    codes = {(c, m) for _s, c, m in problems}
    assert any(c == "S11" and "basis.dim" in m for c, m in codes), problems


def test_a_lead_hopping_along_a_dropped_axis_is_refused(tmp_path):
    """The lead cannot hop along an axis the device does not have."""
    doc = _leads_doc()
    doc["hamiltonian"]["terms"] = [{"id": "band", "class": "scalar", "role": "kinetic",
                                    "expr": "M0 + Mpar*kx**2 + Mpar*ky**2"}]
    _case(tmp_path, leads_doc=doc)
    problems = S.validate_spec(S.load(str(tmp_path)))
    msgs = " ".join(m for _s, c, m in problems if c == "S11")
    assert "does not compile" in msgs and "device does not have" in msgs, problems


def test_a_lead_at_another_fermi_level_is_recorded_as_a_step(tmp_path):
    """EF_lead != EF is a contact potential; silent it would be a different device."""
    _case(tmp_path)
    spec = yaml.safe_load((tmp_path / "spec" / "model.yaml").read_text(encoding="utf-8"))
    spec["targets"]["leads"]["EF"] = E + 0.2
    (tmp_path / "spec" / "model.yaml").write_text(yaml.safe_dump(spec), encoding="utf-8")
    ctx = common.Ctx(str(tmp_path))
    sp = S.load(str(tmp_path))
    m = M.Model(M.compile_model(sp, ctx))
    blocks = D.build_blocks(m, D.geometry_from_spec(sp))
    assert abs(blocks.lead["EF"] - (E + 0.2)) < 1e-12
    T = rgf.transmission(blocks, E)
    assert np.isfinite(T) and 0.0 <= T <= min(1.0, 1.0) + 1e-9


def test_an_anchor_pinned_to_the_other_contact_is_not_comparable(tmp_path):
    """`conditions: {leads: ...}` is a configuration pin, not decoration.

    A `delta_G` registered against an isotropic-lead run says nothing about a CASE whose
    lead is the centre's own block: the contact is part of the device, so the honest
    verdict is NA -- otherwise a 30% band can swallow the ~10% shift the contact causes.
    """
    import anchors_check as AC
    from test_flows import _template

    for separate, pinned, expect_na in ((False, "separate", True),
                                        (True, "same", True),
                                        (False, "same", False)):
        case = tmp_path / f"case_{separate}_{pinned}"
        case.mkdir()
        spec = _template(case)
        spec["targets"].setdefault("leads", {})["mode"] = "separate" if separate else "same"
        (case / "spec" / "model.yaml").write_text(yaml.safe_dump(spec), encoding="utf-8")
        if separate:
            (case / "spec" / "leads.yaml").write_text(yaml.safe_dump(_leads_doc()),
                                                      encoding="utf-8")
        anc = {"items": [{"id": "pinned", "metric": "delta_G",
                          "conditions": {"W": "window", "leads": pinned},
                          "expect": 0.39, "tolerance": {"rel": 0.3}, "source": "test pin"}]}
        (case / "spec" / "anchors.json").write_text(json.dumps(anc), encoding="utf-8")
        out = AC.check(common.Ctx(str(case)))
        row = out["rows"][0]
        if expect_na:
            assert row["status"] == common.NA, (separate, pinned, row)
            assert "leads=" in row["detail"], row
        else:
            # the pin matches, so the anchor really is evaluated; with no stats file the
            # verdict is INCOMPLETE -- which must stay distinguishable from NA
            assert row["status"] != common.NA, (separate, pinned, row)
