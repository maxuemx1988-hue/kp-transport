"""Shared helpers: paths, hashing, JSON, status, code fingerprint.

Everything the rest of the skill writes goes through here, so that a number can
always be traced back to (a) an input spec, (b) a code fingerprint, (c) an
environment fingerprint.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

PASS, FAIL, INCOMPLETE, NA, BLOCKED = "PASS", "FAIL", "INCOMPLETE", "NOT_APPLICABLE", "BLOCKED_ENV"

#: scripts whose bytes decide whether two numbers came from "the same code"
PRODUCERS = ("common.py", "spec.py", "model.py", "lattice_geometry.py", "principal_layer.py", "discretize.py", "device.py", "leads.py",
             "rgf.py", "kwant_backend.py", "solve.py", "ensemble.py", "ef_sweep.py", "sweep.py",
             "stats.py", "predict.py", "loclen.py", "plots.py", "report.py", "study.py", "regime.py", "regime_run.py", "atomic_gaussian.py", "window_selection.py", "web_inputs.py", "sample_evidence.py", "fullflow.py", "web_validation.py", "web_validation_source.py", "feasibility.py", "design_screen.py", "recovery_evidence.py", "budget_reservations.py")

# The subset that can move a number in results/*.json.  Editing a report template or
# a gate must not invalidate a physics result (that would train people to ignore the
# staleness warning); editing the solver must.
PHYSICS = ("common.py", "spec.py", "model.py", "lattice_geometry.py", "principal_layer.py", "discretize.py", "device.py", "leads.py",
           "rgf.py", "solve.py", "ensemble.py", "ensemble_records.py", "stats.py", "uncertainty.py", "predict.py", "size_protocol.py", "study.py", "regime.py", "atomic_gaussian.py", "window_selection.py", "sample_evidence.py", "feasibility.py", "design_screen.py")

# Narrow fingerprint for raw transport solver outputs (G realizations and H00/H01 blocks).
# Modifying post-processing/screening/window scripts must not invalidate raw G samples.
SOLVER_PRODUCERS = ("spec.py", "model.py", "lattice_geometry.py", "principal_layer.py", "discretize.py",
                    "device.py", "leads.py", "rgf.py", "solve.py", "atomic_gaussian.py")

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent


def find_root(explicit: str | None = None) -> Path:
    """Workspace root: --root, else $KP_ROOT, else nearest dir containing spec/."""
    if explicit:
        return Path(explicit).resolve()
    env = os.environ.get("KP_ROOT")
    if env:
        return Path(env).resolve()
    p = Path.cwd().resolve()
    for cand in (p, *p.parents):
        if (cand / "spec").is_dir():
            return cand
    return p


def jload(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def jdump(path, obj, indent=2):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=indent, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, p)


def sha_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha_obj(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def physics_sha() -> str:
    h = hashlib.sha256()
    for name in PHYSICS:
        p = HERE / name
        if p.exists():
            h.update(name.encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def solver_sha() -> str:
    """Fingerprint of core transport/Hamiltonian solver files only."""
    h = hashlib.sha256()
    for name in SOLVER_PRODUCERS:
        p = HERE / name
        if p.exists():
            h.update(name.encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def compatible_physics_sha(data: dict | None) -> bool:
    """True if data matches either the full physics_sha or the narrow solver_sha."""
    if not isinstance(data, dict):
        return False
    if data.get("physics_sha") == physics_sha():
        return True
    s_sha = data.get("solver_sha")
    return bool(isinstance(s_sha, str) and s_sha and s_sha == solver_sha())


def code_sha() -> str:
    h = hashlib.sha256()
    for name in PRODUCERS:
        p = HERE / name
        if p.exists():
            h.update(name.encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def env_record() -> dict:
    rec = {"python": sys.version.split()[0], "platform": platform.platform(),
           "code_sha256": code_sha(), "physics_sha256": physics_sha(),
           "time": time.strftime("%Y-%m-%dT%H:%M:%S")}
    for mod in ("numpy", "scipy", "sympy", "matplotlib", "kwant"):
        try:
            m = __import__(mod)
            rec[mod] = getattr(m, "__version__", "?")
        except Exception as exc:  # pragma: no cover - environment dependent
            rec[mod] = f"unavailable: {type(exc).__name__}"
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        rec[var] = os.environ.get(var)
    return rec


def run(cmd, cwd=None, check=False, timeout=None):
    p = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), text=True,
                       capture_output=True, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError(f"command failed ({p.returncode}): {cmd}\n{p.stdout}\n{p.stderr}")
    return p


class Ctx:
    """A workspace: spec/ (inputs), build/ (derived), runs/ (single shots),
    results/ (ensembles), reports/ (conclusions), figures/."""

    def __init__(self, root=None):
        self.root = find_root(root)
        self.spec_dir = self.root / "spec"
        self.build_dir = self.root / "build"
        self.runs_dir = self.root / "runs"
        self.results_dir = self.root / "results"
        self.reports_dir = self.root / "reports"
        self.figures_dir = self.root / "figures"

    def p(self, rel):
        return self.root / rel

    def spec(self, name):
        return self.spec_dir / name

    def report(self, name, obj=None, default=None):
        path = self.reports_dir / name
        if obj is None:
            return jload(path, default)
        jdump(path, obj)
        return obj

    def log(self, line, tag=""):
        path = self.root / "LOG.md"
        prefix = time.strftime("%Y-%m-%d %H:%M ")
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{prefix}{tag}{line.rstrip()}\n")

    def require_spec(self):
        missing = [n for n in ("model.yaml", "thresholds.json") if not self.spec(n).exists()]
        if missing:
            raise SystemExit(
                f"workspace {self.root} is missing spec/{', spec/'.join(missing)}; "
                f"run: python3 {SKILL_DIR}/scripts/init.py --into {self.root}")
        return self
