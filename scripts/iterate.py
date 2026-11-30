"""Agent-driven correction archive: start -> begin -> end -> stop.

The agent reasons and runs repairs; this module enforces bounded archival, takes
fresh audit snapshots, and renders the history in REPORT.md. It never edits spec,
executes supplied commands, or changes a gate's verdict.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import checks
import ledger
from common import Ctx, PASS, NA, jload, sha_file

REASONS = ("expected", "within_tolerance", "cannot_attribute", "no_progress",
           "budget_exhausted", "needs_scientific_decision")


def events(ctx):
    return [e for e in ledger.entries(ctx) if e["kind"].startswith("iteration_")]


def state(ctx):
    es = events(ctx)
    starts = [e for e in es if e["kind"] == "iteration_start"]
    if not starts:
        return None
    start = starts[-1]
    es = [e for e in es if e["n"] >= start["n"]]
    begins = [e for e in es if e["kind"] == "iteration_begin"]
    ends = [e for e in es if e["kind"] == "iteration_end"]
    stopped = next((e for e in reversed(es) if e["kind"] == "iteration_stop"), None)
    ended = {e["begin_n"] for e in ends}
    pending = next((e for e in reversed(begins) if e["n"] not in ended), None)
    return dict(start=start, begins=begins, ends=ends, stopped=stopped, pending=pending)


def _audit(ctx):
    res = checks.run_all(ctx)
    return {"stage": res["stage"], "counts": res["counts"],
            "gates": [{k: g.get(k) for k in ("code", "stage", "status", "detail")} for g in res["gates"]]}


def _fingerprints(ctx):
    from common import HERE
    return {"spec": {str(p.relative_to(ctx.root)): sha_file(p)
                     for p in sorted(ctx.spec_dir.rglob("*")) if p.is_file()},
            "scripts": {p.name: sha_file(p) for p in sorted(HERE.glob("*.py"))}}


def _evidence(ctx, source, label):
    """Copy evidence under a unique immutable path; ledger pins its content hash."""
    src = Path(source).expanduser().resolve()
    if not src.is_file():
        raise ValueError(f"evidence missing: {src}")
    dest = ctx.reports_dir / "iterations" / f"event-{len(ledger.entries(ctx))}-{label}{src.suffix}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as out, src.open("rb") as inp:
        shutil.copyfileobj(inp, out)
    return {"path": str(dest.relative_to(ctx.root)), "sha256": sha_file(dest)}


def _load_note(path, fields):
    note = jload(path)
    if not isinstance(note, dict):
        raise ValueError("note must be a JSON object")
    for field in fields:
        if not isinstance(note.get(field), str) or not note[field].strip():
            raise ValueError(f"note requires nonempty text field: {field}")
    return note


def start(ctx, max_rounds=3, no_progress_limit=2):
    if max_rounds < 1 or no_progress_limit < 1:
        raise ValueError("limits must be positive integers")
    verify(ctx)
    st = state(ctx)
    if st and not st["stopped"]:
        raise ValueError("an iteration session is already active")
    return ledger.append(ctx, "iteration_start", {"max_rounds": max_rounds,
        "no_progress_limit": no_progress_limit, "fingerprints": _fingerprints(ctx),
        "audit": _audit(ctx)})


def _active(ctx):
    verify(ctx)
    st = state(ctx)
    if not st or st["stopped"]:
        raise ValueError("no active session: run start first")
    return st


def begin(ctx, note_path):
    st = _active(ctx)
    if st["pending"]:
        raise ValueError("close the pending round with end first")
    if len(st["begins"]) >= st["start"]["max_rounds"]:
        raise ValueError("round budget exhausted: stop and report")
    tail = 0
    for e in reversed(st["ends"]):
        if e["outcome"] in ("no_progress", "reverted"):
            tail += 1
        else:
            break
    if tail >= st["start"]["no_progress_limit"]:
        raise ValueError("no-progress limit reached: stop and report")
    note = _load_note(note_path, ("problem", "hypothesis", "expected_effect", "discriminator", "scope", "rollback"))
    if not isinstance(note.get("evidence"), list) or not note["evidence"]:
        raise ValueError("proposal requires evidence references")
    return ledger.append(ctx, "iteration_begin", {"round": len(st["begins"]) + 1,
        "note": note, "artifact": _evidence(ctx, note_path, "proposal"),
        "fingerprints": _fingerprints(ctx), "audit": _audit(ctx)})


def end(ctx, note_path, diff_path, log_path, outcome):
    st = _active(ctx)
    if not st["pending"]:
        raise ValueError("no pending round")
    if outcome not in ("improved", "no_progress", "reverted"):
        raise ValueError("outcome must be improved/no_progress/reverted")
    note = _load_note(note_path, ("action", "observation", "verification", "attribution", "limitations"))
    for path in (diff_path, log_path):
        if not Path(path).is_file():
            raise ValueError(f"missing diff or verification log: {path}")
    before = st["pending"]["fingerprints"]
    after = _fingerprints(ctx)
    changed = {group: [name for name in sorted(set(before[group]) | set(after[group]))
                      if before[group].get(name) != after[group].get(name)]
               for group in ("spec", "scripts")}
    return ledger.append(ctx, "iteration_end", {"begin_n": st["pending"]["n"],
        "round": st["pending"]["round"], "outcome": outcome, "note": note,
        "changed_files": changed,
        "artifact": _evidence(ctx, note_path, "result"),
        "diff": _evidence(ctx, diff_path, "diff"), "log": _evidence(ctx, log_path, "verification"),
        "fingerprints": after, "audit": _audit(ctx)})


def stop(ctx, reason, note_path):
    st = _active(ctx)
    if st["pending"]:
        raise ValueError("archive the pending round with end before stopping")
    if reason not in REASONS:
        raise ValueError(f"reason must be one of {REASONS}")
    note = _load_note(note_path, ("conclusion", "basis", "remaining", "next_action"))
    snapshot = _audit(ctx)
    # Completion means all gates checked, including report-stage gates. Do not use
    # audit.admit(target=report), which intentionally skips the target-stage gates.
    if reason in ("expected", "within_tolerance") and any(g["status"] not in (PASS, NA) for g in snapshot["gates"]):
        raise ValueError("unresolved gates: cannot declare expected/within_tolerance; record the actual blocker")
    if reason == "within_tolerance":
        comparisons = jload(ctx.results_dir / "anchors.json", {}) or {}
        if not any(r.get("kind") == "paper" and r.get("status") == PASS
                   for r in comparisons.get("rows", [])):
            raise ValueError("within_tolerance needs a passing paper-anchor comparison, not only green internal gates")
    return ledger.append(ctx, "iteration_stop", {"reason": reason, "note": note,
        "artifact": _evidence(ctx, note_path, "conclusion"),
        "fingerprints": _fingerprints(ctx), "audit": snapshot})


def verify(ctx):
    ok, bad = ledger.verify(ctx)
    if not ok:
        raise ValueError("ledger broken: " + "; ".join(bad))
    for e in events(ctx):
        for key in ("artifact", "diff", "log"):
            ref = e.get(key)
            if not ref:
                continue
            path = (ctx.root / ref["path"]).resolve()
            if ctx.root not in path.parents or not path.is_file() or sha_file(path) != ref["sha256"]:
                raise ValueError(f"iteration evidence missing or changed: {ref['path']}")
    return True


def render(ctx, num):
    """Register process prose separately from measured physical numbers."""
    es = events(ctx)
    if not es:
        return ["## Correction and iteration archive", "", "No iteration session was recorded for this CASE.", ""]
    verify(ctx)
    lines = ["## Correction and iteration archive", "",
             "Agent reasoning below is process evidence, not an independent physical measurement. Gate verdicts remain authoritative.", ""]
    for e in es:
        src = f"reports/ledger.jsonl#n={e['n']}"
        def process_text(text):
            return num.raw(text, src, ledger_n=e["n"])
        lines.append(process_text(f"### {e['kind']} — ledger n={e['n']} ({e['time']})"))
        for key in ("reason", "outcome", "round", "max_rounds", "no_progress_limit"):
            if key in e:
                lines.append(process_text(f"- {key}: {e[key]}"))
        for key, value in e.get("note", {}).items():
            # Avoid table syntax in arbitrary agent text confusing gate-table checks.
            value = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
            lines.append(process_text(f"- {key}: {value.replace(chr(10), ' ').replace('|', ' / ')}"))
        if "changed_files" in e:
            lines.append(process_text(f"- changed files: {json.dumps(e['changed_files'], sort_keys=True)}"))
        for key in ("artifact", "diff", "log"):
            if key in e:
                ref = e[key]
                lines.append(process_text(f"- {key}: [{ref['path']}]({ref['path'].removeprefix('reports/')}) sha256={ref['sha256']}"))
        lines.append(process_text(f"- audit counts: {json.dumps(e['audit']['counts'], sort_keys=True)}"))
        lines.append("")
    st = state(ctx)
    if st and not st["stopped"]:
        lines += ["**Iteration session still open; no final reasoning conclusion has been archived.**", ""]
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    p.add_argument("--max-rounds", type=int, default=3)
    p.add_argument("--no-progress-limit", type=int, default=2)
    sub.add_parser("status")
    p = sub.add_parser("begin")
    p.add_argument("--note", required=True)
    p = sub.add_parser("end")
    p.add_argument("--note", required=True)
    p.add_argument("--diff", required=True)
    p.add_argument("--log", required=True)
    p.add_argument("--outcome", required=True, choices=("improved", "no_progress", "reverted"))
    p = sub.add_parser("stop")
    p.add_argument("--note", required=True)
    p.add_argument("--reason", required=True, choices=REASONS)
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    try:
        if a.cmd == "start":
            result = start(ctx, a.max_rounds, a.no_progress_limit)
        elif a.cmd == "begin":
            result = begin(ctx, a.note)
        elif a.cmd == "end":
            result = end(ctx, a.note, a.diff, a.log, a.outcome)
        elif a.cmd == "stop":
            result = stop(ctx, a.reason, a.note)
        else:
            verify(ctx)
            result = state(ctx)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        ap.exit(1, f"iteration: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
