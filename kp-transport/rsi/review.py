#!/usr/bin/env python3
"""Read-only triage for a kp-transport CASE.

Runs the installed skill's audit, classifies FAIL/INCOMPLETE/BLOCKED gates into
review areas, retrieves relevant RSI memory by gate/code/keyword, and writes a
human-review worksheet under RSI assets. It never edits the CASE or runs fixes.

Usage:
  python3 rsi/review.py --case /path/to/CASE
  python3 rsi/review.py --case /path/to/CASE --out reviews/my-review.md
  python3 rsi/review.py --case /path/to/CASE --json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ASSET_ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = Path.home() / ".pi/agent/skills/kp-transport"
AUDIT = SKILL_ROOT / "scripts/audit.py"

# Gate classes suggest an investigation route. They do not diagnose root cause.
RULES: dict[str, tuple[str, str, str]] = {
    "P1": ("CASE / spec", "Check that this is the intended CASE and its spec is present.", "Do not create production inputs from command-line guesses."),
    "P2": ("ledger integrity", "Inspect the ledger chain and recover from the recorded archive if needed.", "Never edit or regenerate a broken ledger in place."),
    "P3": ("pre-registration", "Check anchor registration order and whether this CASE already produced numbers.", "Do not re-register anchors after production; use a fresh CASE."),
    "P4": ("decision history", "Compare decisions.json with the registered ledger state and recorded amendments.", "Do not silently edit a registered decision."),
    "P5": ("budget registration", "Check that the budget was registered before production.", "Do not infer permission to exceed the registered budget."),
    "P6": ("stale physical results", "Compare physics/model fingerprints and identify exactly which results need recomputation.", "Do not relabel stale numbers with a new fingerprint."),
    "P7": ("threshold amendment", "Check the registered thresholds and amendment history.", "Do not loosen thresholds to make a result pass."),
    "G1": ("paper geometry", "Compare extracted paper geometry with the CASE geometry and explicit decisions.", "Do not change geometry after seeing results without a new CASE."),
    "G2": ("aspect ratio", "Check the registered geometry scaling decision and L/W.", "Do not alter aspect ratio to improve agreement."),
    "G3": ("size-rung consistency", "Compare every size rung to the active device width and registered scan.", "Do not interpret mismatched rungs as convergence."),
    "C1": ("basis / degeneracy", "Read the paper's absolute conductance unit, spinor contents, and channel quantum together.", "T=gN cannot detect a wrong g because g cancels; do not infer g from that identity."),
    "C2": ("Hamiltonian declaration", "Trace the term, units, source, and Hermiticity through spec and compiled model.", "Do not patch the solver to compensate for an undeclared or miscompiled term."),
    "C3": ("symmetry / fields", "Compare declared symmetry-breaking mechanisms with the compiled Hamiltonian.", "Do not infer the symmetry class from a desired RMT fit."),
    "C3b": ("symmetry verification", "Inspect symmetry_check output and the actual operators/terms.", "Do not change beta to make P(s) pass."),
    "C4": ("lattice / geometry", "Check axes, mapping powers, geometry and energy against the model and source.", "Do not repair a mismatch by editing generated model.json."),
    "B1": ("build provenance", "Rebuild only after confirming the spec is the intended source.", "Do not hand-edit build/model.json."),
    "B2": ("Hermiticity / hoppings", "Inspect the conjugate hopping pair in the declared basis.", "Do not raise Hermiticity tolerance to suppress a real mismatch."),
    "B3": ("continuum mapping", "Check the low-k discretization against the declared continuum Hamiltonian.", "Do not tune tolerance without an independent derivation."),
    "B4": ("wire / staircase", "Check energy resolution, subband bottoms, modes and plateau points; inspect results/wire.json.", "A grid-resolution failure is not evidence to change physical parameters."),
    "K1": ("same-lead clean limit", "Check T=N_modes for the identical-lead model and mode-count grid stability.", "Do not apply K1 to a contact with separate leads."),
    "K1b": ("separate-lead clean limit", "Check T<=min(Nlead,Ndevice) and the independent backend; inspect lead EF and coupling.", "Do not force the same-lead identity onto a contact."),
    "K2": ("mode-count stability", "Compare both mode grids and the band-edge margin.", "Do not change EF after observing production results without a new registration."),
    "Q1": ("independent backend", "Check environment and the backend comparison with the same CASE spec.", "A missing backend result is INCOMPLETE, not agreement."),
    "E1": ("ensemble size", "Check configuration count and whether the requested precision is supported.", "Do not present a pilot as production."),
    "E2": ("seed provenance", "Check seed derivation and stored per-realization seeds.", "Do not cherry-pick realizations."),
    "E3": ("compute budget", "Compare the pilot rate to the pre-registered budget; propose a new registration only with a scientific/compute rationale.", "Do not auto-raise the budget or continue past an R6 refusal."),
    "T1": ("plateau flatness", "Inspect the registered window and per-W delta_G; decide whether the failure is physical or a measurement-operation mismatch.", "Do not move the window or loosen flatness after seeing results."),
    "T2": ("diffusive-regime applicability", "Check <G>, channel count, L/W and localization evidence.", "NOT_APPLICABLE is not a failure to be fixed by threshold changes."),
    "T3": ("registered plateau comparison", "Check metric definition, anchor kind, conditions and source quote.", "Do not change the expected value or tolerance post hoc."),
    "T4": ("finite-size convergence", "Check that each rung matches the registered geometry/window and inspect budget evidence.", "Do not relax size tolerance or treat missing rungs as convergence."),
    "R2": ("RMT applicability / amplitude", "Check geometry and regime assumptions before comparing the RMT coefficient.", "Do not fit beta or a coefficient from the measured data."),
    "R3": ("level-spacing class", "Check the declared symmetry class and the independent spacing test.", "Do not edit the declared beta to match the nearest KS score."),
    "A1": ("anchor coverage", "Inspect which registered anchors lack a measured comparison.", "Do not delete inconvenient anchors after seeing results."),
    "A2": ("paper-anchor verdict", "Check quote, operation, geometry, and measured source before interpreting disagreement.", "Do not change the anchor to match the result."),
    "A3": ("anchor provenance", "Verify the verbatim quote, locator and extracted claim.", "Do not promote paraphrase to paper evidence."),
    "A4": ("metric operation", "Compare the metric's canonical operation to the paper's measurement protocol.", "Do not compare fixed-EF ensemble variance to an EF-sweep observable."),
    "S1": ("EF-sweep provenance", "Check that the skill-owned ef_sweep producer ran and the result carries current fingerprints.", "Do not substitute a local untracked script as a gated result."),
    "F1": ("number provenance", "Trace each report number to numbers.json and results/.", "Do not type or patch a reported number by hand."),
    "F2": ("report gate snapshot", "Regenerate the report from current machine artifacts, then audit it again.", "Do not edit the report's gate table by hand."),
    "F3": ("report ledger citations", "Check report references against the append-only CASE ledger.", "Do not rewrite ledger history."),
    "W1": ("pilot separation", "Check that pilot-sourced values are either labelled as pilot or omitted from production claims.", "Never quote pilot data as a result."),
}

PROTECTED_TEXT = {
    "spec/anchors.json": "paper anchors and expectations",
    "spec/plateau.json": "registered disorder/plateau window",
    "spec/budget.json": "registered compute budget",
    "spec/thresholds.json": "registered tolerances",
    "spec/decisions.json": "registered scientific decisions",
}
PROTECTED_CODES = {"P2", "P3", "P4", "P5", "P6", "P7", "A2", "C1", "C3", "C3b", "E3", "T3"}


def _run_audit(case: Path) -> dict[str, Any]:
    if not AUDIT.is_file():
        raise RuntimeError(f"kp-transport audit script not found: {AUDIT}")
    proc = subprocess.run(
        [sys.executable, str(AUDIT), "--root", str(case), "--json", "--no-write"],
        cwd=case, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180,
    )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"audit did not return JSON (exit={proc.returncode}): {proc.stderr[-1000:]}") from exc
    data["_exit_code"] = proc.returncode
    if proc.stderr.strip():
        data["_stderr"] = proc.stderr.strip()[-2000:]
    return data


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _failed_gates(audit: dict[str, Any]) -> list[dict[str, Any]]:
    return [g for g in audit.get("gates", []) if g.get("status") in {"FAIL", "INCOMPLETE", "BLOCKED_ENV"}]


def _memory_matches(gates: list[dict[str, Any]], limit: int = 5) -> list[dict[str, str]]:
    entries_dir = ASSET_ROOT / "memory/entries"
    hits: list[tuple[int, dict[str, str]]] = []
    tokens: set[str] = set()
    gate_codes: set[str] = set()
    for gate in gates:
        code = str(gate.get("code", ""))
        gate_codes.add(code.lower())
        title = str(gate.get("title", ""))
        detail = str(gate.get("detail", ""))
        tokens.add(code.lower())
        text = f"{code} {title} {detail}".lower()
        for word in re.findall(r"[a-z][a-z0-9_-]{2,}|[\u3400-\u9fff]{2,}", text):
            tokens.add(word)
    for path in entries_dir.glob("*.md"):
        body = path.read_text(encoding="utf-8")
        status_m = re.search(r"(?m)^- status:\s*(\w+)", body)
        if status_m and status_m.group(1) == "retired":
            continue
        words = set(re.findall(r"[a-z][a-z0-9_-]{2,}|[\u3400-\u9fff]{2,}", body.lower()))
        # Weight exact gate codes higher; keyword overlap is only a suggestion.
        code_hits = sum(1 for code in gate_codes if re.search(rf"(?<![a-z0-9]){re.escape(code)}(?![a-z0-9])", body, re.I))
        overlap = sum(1 for t in tokens if len(t) >= 4 and t in words)
        score = 4 * code_hits + overlap
        if score:
            title = next((line[2:].strip() for line in body.splitlines() if line.startswith("# ")), path.stem)
            hits.append((score, {"path": str(path), "title": title, "status": status_m.group(1) if status_m else "unknown"}))
    return [item for _, item in sorted(hits, key=lambda x: (-x[0], x[1]["path"]))[:limit]]


def classify_gate(gate: dict[str, Any]) -> dict[str, str]:
    code = str(gate.get("code", "?"))
    group, check, boundary = RULES.get(code, (
        "unmapped gate", "Read this gate's implementation and evidence before proposing a cause.",
        "No automated remediation is suggested for an unmapped gate."))
    status = gate.get("status", "UNKNOWN")
    protected = code in PROTECTED_CODES or any(code in {"P6", "G1", "G2", "G3"} for _ in [0])
    disposition = "human decision required" if protected else "agent may draft one hypothesis; human approves any patch"
    if status == "BLOCKED_ENV":
        disposition = "environment triage only; do not change scientific inputs"
    elif code in PROTECTED_CODES:
        disposition = "human decision required"
    return {"code": code, "status": status, "group": group, "detail": str(gate.get("detail", "")),
            "check": check, "boundary": boundary, "disposition": disposition}


def build_review(case: Path, audit: dict[str, Any]) -> str:
    gates = _failed_gates(audit)
    classified = [classify_gate(g) for g in gates]
    memory = _memory_matches(gates)
    stage = audit.get("stage", "unknown")
    counts = audit.get("counts", {})
    ledger_path = case / "reports/ledger.jsonl"
    ledger_count = sum(1 for line in ledger_path.read_text(encoding="utf-8").splitlines() if line.strip()) if ledger_path.exists() else 0
    spec_path = case / "spec/model.yaml"
    spec = spec_path.read_text(encoding="utf-8") if spec_path.exists() else ""
    g_match = re.search(r"(?m)^\s+g:\s*(\d+)", spec)
    g_line = f"`g={g_match.group(1)}`" if g_match else "not found in model.yaml"
    report = case / "reports/REPORT.md"
    report_status = "present" if report.exists() else "missing"
    lines = [
        f"# Supervised RSI Triage: {case.name}", "",
        f"- generated_utc: {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}",
        f"- case: `{case}`", f"- kp-transport: `{SKILL_ROOT}`", f"- stage: `{stage}`",
        f"- report: {report_status}", f"- model degeneracy: {g_line}",
        f"- ledger entries: {ledger_count}", f"- gate counts: `{json.dumps(counts, sort_keys=True)}`",
        "", "## Decision", "",
    ]
    if not gates:
        lines += ["No FAIL, INCOMPLETE or BLOCKED_ENV gates were returned by this audit.",
                  "This is not by itself scientific acceptance; use `audit.py --target report` and review its result."]
    else:
        lines += ["The CASE is not ready for an unqualified claim. This tool only triages evidence; it does not infer a root cause or edit files.", "", "## Blockers", ""]
        for item in classified:
            lines += [f"### {item['code']} — {item['status']}: {item['group']}", "",
                      f"- gate detail: {item['detail'] or '(no detail)' }",
                      f"- inspect: {item['check']}", f"- boundary: **{item['boundary']}**",
                      f"- disposition: {item['disposition']}", ""]
    lines += ["## Relevant memory (keyword suggestions only)", ""]
    if memory:
        for m in memory:
            lines.append(f"- [{m['title']}]({m['path']}) — status `{m['status']}`")
    else:
        lines.append("No memory entry matched the current blocker text. Search `memory/entries/` manually.")
    lines += ["", "## Proposed next review", "",
              "1. Open each gate's source JSON and the corresponding CASE spec/decision/ledger evidence.",
              "2. Record one root-cause hypothesis and one expected effect in a change record before editing.",
              "3. If the hypothesis touches a protected item below, stop for human scientific approval; use a fresh CASE when required.",
              "4. Make at most one behavior-level change per proposal; related files may change together.",
              "5. Run the smallest decisive check, then the risk-appropriate regression/physical checks from the RSI plan.",
              "6. Preserve FAIL/NA/INCOMPLETE when it reflects physics, applicability or missing evidence; do not iterate toward green by changing the goalposts.",
              "", "## Protected without explicit human approval", "",
              *[f"- `{name}`: {meaning}." for name, meaning in PROTECTED_TEXT.items()],
              "- `scripts/checks.py`, gate status semantics, `scripts/common.py` PHYSICS set, and any gate threshold/definition.",
              "- `basis.degeneracy.g` and its paper basis; a clean `T=gN` pass does not establish g.",
              "", "## Machine audit", "",
              f"`audit.py` exit code: `{audit.get('_exit_code')}`; this worksheet does not override `audit.py --target report`.",
              ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--case", required=True, help="CASE directory containing spec/ and reports/")
    ap.add_argument("--out", default=None, help="output markdown (default: RSI reviews/<case>/triage-<UTC>.md)")
    ap.add_argument("--json", action="store_true", help="print compact triage JSON; do not write a file")
    args = ap.parse_args(argv)
    case = Path(args.case).expanduser().resolve()
    if not case.is_dir() or not (case / "spec").is_dir():
        ap.error(f"not a kp-transport CASE (missing spec/): {case}")
    if not (case / "spec/model.yaml").is_file():
        ap.error(f"missing {case / 'spec/model.yaml'}")
    try:
        audit = _run_audit(case)
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"rsi.review: ERROR: {exc}", file=sys.stderr)
        return 2
    gates = _failed_gates(audit)
    result = {"case": str(case), "stage": audit.get("stage"), "counts": audit.get("counts", {}),
              "audit_exit_code": audit.get("_exit_code"),
              "blockers": [classify_gate(g) for g in gates],
              "memory": _memory_matches(gates)}
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = Path(args.out).expanduser().resolve() if args.out else ASSET_ROOT / "reviews" / case.name / f"triage-{stamp}.md"
        # Avoid accidentally writing into or overwriting a CASE artifact.
        if out == case or case in out.parents:
            print("rsi.review: refusing output inside the CASE; put reviews in RSI assets", file=sys.stderr)
            return 2
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(build_review(case, audit), encoding="utf-8")
        print(f"triage written: {out}")
        print(f"stage={result['stage']} counts={json.dumps(result['counts'], sort_keys=True)} blockers={len(gates)}")
        for b in result["blockers"]:
            print(f"  [{b['status']}] {b['code']} {b['group']}: {b['detail'][:120]}")
        print("No CASE files changed; no remediation commands were run.")
    return 0 if not gates else 1


if __name__ == "__main__":
    raise SystemExit(main())
