"""The mechanisms behind the gates, tested without any workspace.

Every test here answers "if this broke, would a number in a report silently become
wrong?".  If a test needs a workspace, it does not belong in tests/.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

# numpy 2 renamed trapz -> trapezoid; the skill must run under both (kwant 1.5
# needs numpy 1.x, so the CI/host numpy may be either).
_TRAPZ = getattr(np, "trapezoid", None) or getattr(np, "trapz")

import common  # noqa: E402
import discretize as D  # noqa: E402
import leads as L  # noqa: E402
import ledger  # noqa: E402
import predict as P  # noqa: E402

SPEC_TEMPLATE = ROOT / "templates" / "spec" / "model.yaml"
SX = np.array([[0, 1], [1, 0]], dtype=complex)
SZ = np.array([[1, 0], [0, -1]], dtype=complex)


# ---------------------------------------------------------------- common
def test_sha_helpers_are_stable_and_distinct():
    a, b = ROOT / "scripts/common.py", ROOT / "scripts/spec.py"
    assert common.sha_file(a) == common.sha_file(a)
    assert common.sha_file(a) != common.sha_file(b)
    assert common.sha_obj({"x": 1}) == common.sha_obj({"x": 1})
    assert common.sha_obj({"x": 1}) != common.sha_obj({"x": 2})


def test_jdump_is_atomic_and_round_trips(tmp_path):
    p = tmp_path / "a.json"
    common.jdump(p, {"b": 1, "a": [1, 2]})
    assert common.jload(p) == {"b": 1, "a": [1, 2]}
    assert common.jload(tmp_path / "missing.json", {"d": 1}) == {"d": 1}


def test_find_root_prefers_explicit_then_nearest(tmp_path):
    (tmp_path / "spec").mkdir()
    nested = tmp_path / "build"
    nested.mkdir()
    (nested / "x.txt").write_text("x")
    assert common.find_root(str(tmp_path)) == tmp_path.resolve()


def test_physics_sha_ignores_report_code_but_not_solvers():
    """P6: editing a report template must not invalidate a physics number."""
    import hashlib
    h = hashlib.sha256()
    for name in common.PHYSICS:
        p = ROOT / "scripts" / name
        if p.exists():
            h.update(name.encode())
            h.update(p.read_bytes())
    assert h.hexdigest() == common.physics_sha()
    assert "report.py" not in common.PHYSICS
    assert "rgf.py" in common.PHYSICS
    assert "study.py" not in common.SOLVER_PRODUCERS
    assert "rgf.py" in common.SOLVER_PRODUCERS
    assert common.compatible_physics_sha({"physics_sha": "stale", "solver_sha": common.solver_sha()})
    assert not common.compatible_physics_sha({"physics_sha": "stale", "solver_sha": "wrong"})


# ---------------------------------------------------------------- discretize
@pytest.mark.parametrize("e", [1, 2, 3, 4])
def test_single_power_is_hermitian(e):
    terms = D.monomial_terms((e, 0), [1.0, 1.0], 1, np.eye(1))
    assert D.herm_error(terms) < 1e-12


def test_odd_power_maps_to_sine_and_reverses_sign():
    terms = D.monomial_terms((1, 0), [1.0, 1.0], 1, np.eye(1))
    R = {tuple(int(x) for x in r): m[0, 0] for r, m in terms}
    # sin(k) = (-i/2) e^{ik} + (i/2) e^{-ik}
    assert R[(1, 0)] == pytest.approx(-0.5j)
    assert R[(-1, 0)] == pytest.approx(0.5j)   # T_-R = T_R^dagger
    assert D.herm_error(terms) < 1e-12


def test_even_power_map_is_nonnegative_at_gamma():
    """k^2 -> (2-2cos)/a^2 must vanish at k=0, otherwise the band is shifted."""
    terms = D.monomial_terms((2, 0), [1.0, 1.0], 1, np.eye(1))
    assert D.bloch(terms, np.array([0.0, 0.0]), 1.0)[0, 0].real == pytest.approx(0.0, abs=1e-12)
    assert D.bloch(terms, np.array([np.pi, 0.0]), 1.0)[0, 0].real == pytest.approx(4.0)


@pytest.mark.parametrize("a", [1.0, 0.35, 2.4])
def test_continuum_limit_of_quadratic_and_quartic(a):
    terms = D.monomial_terms((2, 0), [a, a], 1, np.eye(1)) + D.monomial_terms((4, 0), [a, a], 1, 0.5 * np.eye(1))

    def h(k):
        return np.array([[k[0] ** 2 + 0.5 * k[0] ** 4]], dtype=complex)   # ky = 0

    err = D.continuum_error(terms, h, [a, a], k_max=0.02, nk=5, dims=2)
    assert err["max_rel"] < 1e-3


def test_herm_error_catches_a_missing_conjugate():
    terms = D.monomial_terms((1, 0), [1.0, 1.0], 2, SX)
    broken = [t for t in terms if tuple(t[0]) != (-1, 0)]
    assert D.herm_error(broken) > 0.1


# ---------------------------------------------------------------- leads
def _chain(eps=0.0, t=1.0):
    return np.array([[eps]], dtype=complex), np.array([[t]], dtype=complex)


def test_one_band_selfenergy_is_analytic():
    """Sigma_R = t*exp(i k) with cos k = (E-eps)/(2t)."""
    E, t = 0.3, 1.0
    H0, V = _chain(t=t)
    S = L.lead_selfenergy(H0, V, E, side="R")
    k = np.arccos(E / (2 * t))
    assert S[0, 0] == pytest.approx(t * np.exp(-1j * k), abs=1e-8)
    assert S[0, 0].imag < 0            # retarded: Im Sigma < 0


def test_one_band_transmission_is_one_inside_the_band():
    """T = 1 for a single channel with two identical leads (Landauer, exact)."""
    H0, V = _chain(t=1.0)
    for E in (-1.5, -0.5, 0.0, 0.7, 1.7):
        SL = L.lead_selfenergy(H0, V, E, side="L")
        SR = L.lead_selfenergy(H0, V, E, side="R")
        Gd = np.linalg.inv(E * np.eye(1) - H0 - SL - SR)
        GL = 1j * (SL - SL.conj().T)
        GR = 1j * (SR - SR.conj().T)
        T = np.trace(GL @ Gd @ GR @ Gd.conj().T).real
        assert T == pytest.approx(1.0, abs=1e-8)


def test_one_band_transmission_is_zero_outside_the_band():
    H0, V = _chain(t=1.0)
    for E in (-2.6, 2.6):
        SL = L.lead_selfenergy(H0, V, E, side="L")
        SR = L.lead_selfenergy(H0, V, E, side="R")
        Gd = np.linalg.inv(E * np.eye(1) - H0 - SL - SR)
        GL = 1j * (SL - SL.conj().T)
        GR = 1j * (SR - SR.conj().T)
        T = np.trace(GL @ Gd @ GR @ Gd.conj().T).real
        assert abs(T) < 1e-8


def test_two_channel_clean_wire_gives_t_equals_2():
    """K1's mechanism: two decoupled channels must give exactly 2."""
    eps = np.diag([-0.5, 0.5]).astype(complex)
    V = np.eye(2, dtype=complex) * 1.0
    E = 0.0
    SL = L.lead_selfenergy(eps, V, E, side="L")
    SR = L.lead_selfenergy(eps, V, E, side="R")
    Gd = np.linalg.inv(E * np.eye(2) - eps - SL - SR)
    GL = 1j * (SL - SL.conj().T)
    GR = 1j * (SR - SR.conj().T)
    T = np.trace(GL @ Gd @ GR @ Gd.conj().T).real
    assert T == pytest.approx(2.0, abs=1e-7)


# ---------------------------------------------------------------- ledger
@pytest.fixture()
def ws(tmp_path):
    (tmp_path / "spec").mkdir()
    (tmp_path / "spec" / "model.yaml").write_text("meta: {id: t}\n", encoding="utf-8")
    (tmp_path / "spec" / "thresholds.json").write_text("{}", encoding="utf-8")
    (tmp_path / "spec" / "anchors.json").write_text('{"items": []}', encoding="utf-8")
    return common.Ctx(tmp_path)


def test_ledger_chains_and_verifies(ws):
    ledger.append(ws, "register", {"a": 1})
    ledger.append(ws, "ensemble", {"b": 2})
    entries = ledger.entries(ws)
    assert [e["kind"] for e in entries] == ["register", "ensemble"]
    assert entries[1]["sha_prev"] == entries[0]["sha"]


def test_ledger_detects_tampering(ws):
    ledger.append(ws, "register", {"a": 1})
    ledger.append(ws, "ensemble", {"b": 2})
    p = ws.reports_dir / "ledger.jsonl"
    lines = p.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace('"a": 1', '"a": 9')
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok, bad = ledger.verify(ws)
    assert not ok and "content edited after append" in " ".join(bad)
    with pytest.raises(RuntimeError):
        ledger.append(ws, "stats", {"c": 3})     # refuses to extend a broken chain


def test_registered_before_respects_order(ws):
    ledger.append(ws, "pilot", {"p": 1})
    ledger.append(ws, "register", {"r": 1})
    ledger.append(ws, "ensemble", {"e": 1})
    n_ens = ledger.last(ws, "ensemble")["n"]
    reg = ledger.registered_before(ws, "register", n_ens)
    assert reg is not None and reg["sha"] == ledger.last(ws, "register")["sha"]
    assert ledger.registered_before(ws, "register", 1) is None
    # a registration after the result must NOT count as "before"
    assert ledger.registered_before(ws, "pilot", 1)["n"] == 0


# ---------------------------------------------------------------- predict
def test_wigner_surmises_are_normalised():
    s = np.linspace(0, 6, 4001)
    for beta in (1, 2, 4):
        assert _TRAPZ(P.wd_pdf(s, beta), s) == pytest.approx(1.0, abs=2e-3)
        assert P.wd_cdf(np.array([1e4]), beta)[0] == pytest.approx(1.0, abs=1e-9)


def test_ucf_constants_match_the_paper_values():
    assert P.ucf(1)["rms"] == pytest.approx(0.3651, abs=1e-4)
    assert P.ucf(2)["rms"] == pytest.approx(0.2582, abs=1e-4)
    assert P.ucf(4)["rms"] == pytest.approx(0.1826, abs=1e-4)


def test_ks_separates_goe_from_gue_synthetic_samples():
    rng = np.random.default_rng(7)
    s_goe = P.wd_cdf(np.linspace(0, 8, 20001), 1)
    sample = np.interp(rng.random(2000), s_goe, np.linspace(0, 8, 20001))
    assert P._ks(sample, 1) < P._ks(sample, 2)
    assert P._ks(sample, 1) < P._ks(sample, 4)
