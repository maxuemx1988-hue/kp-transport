"""Lattice declarations compile into the same H00/H01 blocks used by transport."""
from __future__ import annotations

import json
import pathlib
import sys

import pytest
import scipy.sparse as sparse

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import common  # noqa: E402
import device  # noqa: E402
import lattice_geometry  # noqa: E402
import model  # noqa: E402
import principal_layer  # noqa: E402
import ledger  # noqa: E402
import spec  # noqa: E402


def _spec(preset, dim, *, source=None, axes=None, vectors=None, sites=None, shells=None):
    basis_order = [f"orb{i}" for i in range(dim)]
    crystal = {
        "bond_length": 1.0,
        "hopping": "-t",
        "basis_order": basis_order,
        "orbitals_per_site": dim if preset == "square" else 1,
        "source": source or {"kind": "own", "quote": "declared geometry", "locator": "test"},
    }
    if preset:
        crystal["preset"] = preset
    else:
        crystal.update({"vectors": vectors, "sites": sites, "shells": shells})
    if axes:
        crystal["axes"] = axes
    return {
        "meta": {"units": {"energy": "t", "length": "d"}},
        "basis": {"dim": dim, "order": basis_order},
        "hamiltonian": {"params": {"t": {"value": 1.0, "unit": "t", "source": "test"}},
                        "terms": [], "hoppings": []},
        "fields": {},
        "lattice": {"dims": 2, "a": [1.0, 1.0], "crystal": crystal},
        "targets": {"transport_axis": "x", "transverse_axes": ["y"],
                    "geometry": {"L": 4, "W": 3, "transverse_bc": "open"},
                    "energies": {"EF": 0.0}},
    }


def _compiled(tmp_path, raw):
    resolved = lattice_geometry.resolve(raw)
    data = model.compile_model(resolved, common.Ctx(str(tmp_path)), write=False)
    data['_root'] = str(tmp_path)
    return resolved, model.Model(data)


@pytest.mark.parametrize("preset,dim,coordination", [
    ("square", 1, [4]),
    ("honeycomb_zigzag", 4, [3, 3, 3, 3]),
    ("honeycomb_armchair", 4, [3, 3, 3, 3]),
])
def test_presets_generate_the_declared_bulk_coordination(tmp_path, preset, dim, coordination):
    resolved, compiled = _compiled(tmp_path, _spec(preset, dim))
    assert resolved["_crystal_geometry"]["shell_checks"][0]["coordination"] == coordination
    assert compiled.data["crystal_geometry"]["preset"] == preset
    assert compiled.data["hoppings"]


@pytest.mark.parametrize("preset,dim", [("square", 1), ("honeycomb_zigzag", 4)])
def test_h00_h01_rebuild_matches_independent_three_layer_geometry(tmp_path, preset, dim):
    _, compiled = _compiled(tmp_path, _spec(preset, dim))
    geo = device.Geometry("test", 4, [3], "open", dims=2)
    blocks = device.build_blocks(compiled, geo, require_certificate=False)

    direct = principal_layer.independent_three_layers(compiled, geo, blocks.p)
    zero = sparse.csr_matrix(blocks.H0.shape, dtype=complex)
    assembled = sparse.bmat([
        [blocks.H0, blocks.V, zero],
        [blocks.V.conj().T, blocks.H0, blocks.V],
        [zero, blocks.V.conj().T, blocks.H0],
    ], format="csr")
    assert principal_layer.maximum(direct - assembled) < 1e-12
    assert principal_layer.maximum(blocks.H0 - blocks.H0.conj().T) < 1e-12


def test_vector_order_can_differ_from_device_axis_order(tmp_path):
    raw = _spec(None, 1, axes=["y", "x"],
                vectors=[[0.0, 1.0], [1.0, 0.0]],
                sites=[{"id": "A", "position": [0.0, 0.0]}],
                shells=[{"distance": 1.0, "expr": "-t", "coordination": 4}])
    _, compiled = _compiled(tmp_path, raw)
    blocks = device.build_blocks(compiled, device.Geometry("test", 3, [2], dims=2),
                                 require_certificate=False)
    direct = principal_layer.independent_three_layers(compiled, blocks.geo, blocks.p)
    zero = sparse.csr_matrix(blocks.H0.shape, dtype=complex)
    assembled = sparse.bmat([
        [blocks.H0, blocks.V, zero],
        [blocks.V.conj().T, blocks.H0, blocks.V],
        [zero, blocks.V.conj().T, blocks.H0],
    ], format="csr")
    assert blocks.p == 1
    assert principal_layer.maximum(direct - assembled) < 1e-12
    assert principal_layer.maximum(blocks.V) > 0


def test_principal_period_groups_more_than_one_crystal_cell(tmp_path):
    raw = _spec("square", 1)
    raw["lattice"]["crystal"]["principal_period_cells"] = 2
    _, compiled = _compiled(tmp_path, raw)
    geo = device.Geometry("test", 4, [2], dims=2)
    blocks = device.build_blocks(compiled, geo, require_certificate=False)
    direct = principal_layer.independent_three_layers(compiled, geo, blocks.p)
    zero = sparse.csr_matrix(blocks.H0.shape, dtype=complex)
    assembled = sparse.bmat([
        [blocks.H0, blocks.V, zero],
        [blocks.V.conj().T, blocks.H0, blocks.V],
        [zero, blocks.V.conj().T, blocks.H0],
    ], format="csr")
    assert blocks.p == 2
    assert principal_layer.maximum(direct - assembled) < 1e-12


@pytest.mark.parametrize("preset,dim", [("square", 1), ("honeycomb_zigzag", 4)])
def test_preset_edge_and_qep_checks_use_compiled_blocks(tmp_path, preset, dim):
    _, compiled = _compiled(tmp_path, _spec(preset, dim))
    blocks = device.build_blocks(compiled, device.Geometry("test", 4, [3], dims=2),
                                 require_certificate=False)
    assert principal_layer.edge_coordination(compiled, blocks.geo)["matches"]
    assert principal_layer.qep_certificate(blocks, 0.0)["status"] == common.PASS


def test_arbitrary_site_basis_gets_identity_operator_without_guessing_tensor_factors():
    raw = _spec("square", 3)
    raw["lattice"]["crystal"]["orbitals_per_site"] = 3
    raw["lattice"]["crystal"]["basis_order"] = ["orb0", "orb1", "orb2"]
    raw["basis"]["order"] = ["orb0", "orb1", "orb2"]
    resolved = lattice_geometry.resolve(raw)
    assert not resolved["basis"].get("tensor")
    assert resolved["basis"]["operators"][0]["name"] == "crystal_identity"
    assert spec.operators(resolved)["eye"].shape == (3, 3)


def test_paper_geometry_source_is_tied_to_exact_extracted_claim(tmp_path):
    (tmp_path / "spec").mkdir()
    quote = "The atoms form a honeycomb lattice."
    locator = "Sec. II, p. 3"
    claim = {"claim": "graphene_lattice", "quote": quote, "locator": locator}
    (tmp_path / "spec" / "extracted.json").write_text(json.dumps({"items": [claim]}))
    raw = _spec("square", 1, source={"kind": "paper", "quote": quote,
                                     "locator": locator, "from_claim": "graphene_lattice"})
    raw["_root"] = str(tmp_path)
    resolved = lattice_geometry.resolve(raw)
    assert resolved["_crystal_geometry"]["source"]["extracted_sha256"] == common.sha_file(
        tmp_path / "spec" / "extracted.json")

    raw["lattice"]["crystal"]["source"]["quote"] = "A changed quote."
    with pytest.raises(ValueError, match="exactly match"):
        lattice_geometry.resolve(raw)


def test_principal_layer_certificate_is_sealed_and_stale_checked(tmp_path):
    from common import jdump, sha_file
    from lattice_geometry import resolve
    import principal_layer
    root = tmp_path / "case"
    for folder in ("spec", "build", "results", "reports"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    raw = _spec("square", 1)
    raw["_root"] = str(root)
    resolved = resolve(raw)
    (root / "spec" / "model.yaml").write_text(
        __import__("yaml").safe_dump(raw, sort_keys=False))
    (root / "spec" / "thresholds.json").write_text(json.dumps({"model_herm": 1e-9}))
    built = model.compile_model(resolved, common.Ctx(str(root)), write=True)
    (root / "build" / "model.json").write_text(json.dumps(built))
    record = principal_layer.collect(common.Ctx(str(root)))
    path = root / "results" / "principal_layer.json"
    common.jdump(path, record)
    # Direct producer receipt in this focused synthetic unit test: the full-flow
    # integration separately verifies model-routing stage authorization.
    ledger.append(common.Ctx(str(root)), "principal_layer", {"file":"results/principal_layer.json", "status":record["status"]})
    assert principal_layer.gate(common.Ctx(str(root)))[0] == common.PASS
    path.write_text(path.read_text() + " ")
    assert principal_layer.gate(common.Ctx(str(root)))[0] == common.FAIL
