"""Append-only, hash-chained ledger.

One line per event, JSONL, each linked to the previous by sha256.  This is what
makes three otherwise-unenforceable claims checkable:

  R4  an anchor was registered *before* the number it is compared with
  R5  a decision was never edited afterwards (the chain would break)
  R7  every number in the report points at a ledger entry, not at a human

Reading the chain also detects insertion/deletion/reordering after the fact.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import json
import time
from pathlib import Path

from common import code_sha, jload, jdump, physics_sha, sha_file, sha_obj


def _path(ctx):
    return ctx.reports_dir / "ledger.jsonl"


def entries(ctx) -> list[dict]:
    p = _path(ctx)
    if not p.exists():
        return []
    out = []
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def verify(ctx, fix=False) -> tuple[bool, list[str]]:
    """Recompute the chain. A mismatch means history was rewritten."""
    items = entries(ctx)
    prev = "0" * 64
    bad = []
    for i, e in enumerate(items):
        if e.get("n") != i:
            bad.append(f"entry {i}: n={e.get('n')} (gap or reordering)")
        body = {k: v for k, v in e.items() if k not in ("sha",)}
        if body.get("sha_prev") != prev:
            bad.append(f"entry {i}: sha_prev mismatch (entry inserted/removed)")
        want = sha_obj({**body, "sha_prev": prev})
        if e.get("sha") != want:
            bad.append(f"entry {i}: content edited after append")
        prev = e.get("sha", "")
    if fix and bad:
        raise RuntimeError("ledger chain is broken, refusing to append:\n  " + "\n  ".join(bad))
    return (not bad), bad


def append(ctx, kind: str, payload: dict | None = None, tag: str = "") -> dict:
    ok, bad = verify(ctx)
    if not ok:
        raise RuntimeError("ledger chain is broken, refusing to append:\n  " + "\n  ".join(bad))
    items = entries(ctx)
    prev = items[-1]["sha"] if items else "0" * 64
    body = {
        "n": len(items),
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "kind": kind,
        **{f"sha_{k}": v for k, v in _frozen(ctx).items()},
        **(payload or {}),
    }
    if tag:
        body["tag"] = tag
    body["sha_prev"] = prev
    body["sha"] = sha_obj(body)
    p = _path(ctx)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(body, sort_keys=True, ensure_ascii=False) + "\n")
    return body


def _frozen(ctx) -> dict:
    """Fingerprints that must not change once production has started."""
    out = {"code": physics_sha(), "code_all": code_sha()}
    for name in ("model.yaml", "leads.yaml", "thresholds.json", "anchors.json"):
        p = ctx.spec(name)
        out[name.split(".")[0]] = sha_file(p) if p.exists() else ""
    return out


def first(ctx, kind: str) -> dict | None:
    return next((e for e in entries(ctx) if e["kind"] == kind), None)


def last(ctx, kind: str) -> dict | None:
    for e in reversed(entries(ctx)):
        if e["kind"] == kind:
            return e
    return None


def of(ctx, kind: str) -> list[dict]:
    return [e for e in entries(ctx) if e["kind"] == kind]


def registered_before(ctx, kind: str, ref_n: int) -> dict | None:
    """The most recent `kind` entry that appeared before ledger position ref_n."""
    hit = None
    for e in entries(ctx):
        if e["n"] >= ref_n:
            break
        if e["kind"] == kind:
            hit = e
    return hit


# Only these invalidate a production number.  "code_all" (every script, including
# report.py and the checks themselves) is watched but is not a reason to throw the
# numbers away: otherwise editing a plot label would demand a week of re-runs and
# everyone would learn to ignore the warning.
HARD = ("code", "model", "leads", "thresholds", "anchors")


def stale(ctx, hard_only: bool = True) -> list[str]:
    """Fingerprints that changed since the last production entry."""
    # "result" (the clean limit) is deliberately NOT a baseline: re-running the cheap
    # check after changing the solver would otherwise re-stamp old ensemble numbers as
    # current.  Only the ensemble/statistics productions define what must be invalidated.
    prod = [e for e in entries(ctx) if e["kind"] in ("ensemble", "stats", "predict")]
    if not prod:
        return []
    last = prod[-1]
    now = _frozen(ctx)
    # A tolerance may be amended, but only visibly: a thresholds.json hash that appears
    # in a recorded "decision" entry is a documented amendment (gate P7), so it relaxes
    # this fingerprint to "soft" (verdicts must be recomputed, numbers stay valid).
    amended = {e.get("thresholds_sha") for e in entries(ctx) if e["kind"] == "decision"}
    out = []
    for k, v in now.items():
        was = last.get("sha_" + k)
        if not was or was == v:
            continue
        hard = k in HARD and not (k == "thresholds" and v in amended)
        if hard or not hard_only:
            tag = "" if hard else " (amended)"
            out.append(f"{k}: ledger={was[:12]} now={v[:12]}{tag}")
    return out
