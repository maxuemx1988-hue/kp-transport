#!/usr/bin/env python3
"""Optional model-2 second opinion for a *software/report* blocker (opt-in).

Default policy is unchanged: model 1 diagnoses physical FAILs; model 2 only takes
over on model-call failures. This helper is an explicit, bounded exception:

  * only when a prior iteration round ended no_progress/reverted (model 1 stalled);
  * only when the reached FAIL/INCOMPLETE set contains a software/report/provenance
    gate (F1,F2,F3,F5,D2) -- never a scientific commitment;
  * at most ONE model-2 proposal per CASE (counted in the ledger);
  * it starts a NEW iteration session (never silently reopens a stopped one) whose
    configured primary is model 2, archives one proposal, and stops. The host must
    still run the discriminator and close the round; nothing is auto-applied and no
    anchor/window/threshold/budget/geometry/g may be changed.

Usage: second_opinion.py <CASE> [--dry-run]
"""
import sys, json, tempfile
from pathlib import Path
sys.path.insert(0, "/public/home/maxue/.pi/agent/skills/kp-transport/scripts")
import iterate
from common import Ctx

SOFT = {"F1", "F2", "F3", "F5", "D2"}


def model2_name():
    for ln in (Path.home() / "RSI/kp-transport/key").read_text().splitlines():
        s = ln.replace("：", ":").strip().lower()
        if s.startswith("model 2"):
            return ln.replace("：", ":").split(":", 1)[1].strip()
    raise SystemExit("no configured model 2 in key")


def derive_cfg(m2):
    raw = (Path.home() / "RSI/kp-transport/key").read_text().splitlines()
    out = []
    for ln in raw:
        s = ln.replace("：", ":").strip().lower()
        if s.startswith("model 1"):
            ln = f"model 1: {m2}"
        elif s.startswith("model 2"):
            ln = f"model 2: {m2}"
        out.append(ln)
    work = Path.home() / "RSI/kp-transport/work" / ("so-" + Path(tempfile.mkstemp()[1]).stem[:10])
    work.mkdir(parents=True, mode=0o700)
    cfg = work / "key-m2"
    cfg.write_text("\n".join(out) + "\n"); cfg.chmod(0o600)
    return work, cfg


def main():
    case = sys.argv[1]
    dry = "--dry-run" in sys.argv
    m2 = model2_name()
    ctx = Ctx(case)
    audit = iterate._audit(ctx)
    soft = [g["code"] for g in audit["gates"]
            if g["code"] in SOFT and g["status"] in ("FAIL", "INCOMPLETE")]
    ev = iterate.events(ctx)
    used = [e for e in ev if e["kind"] == "iteration_begin"
            and (e.get("note") or {}).get("model") == m2]
    stalls = [e for e in ev if e["kind"] == "iteration_end"
              and e.get("outcome") in ("no_progress", "reverted")]
    checks = {"soft_blockers": soft, "model2_proposals_used": len(used),
              "stalled_rounds": len(stalls)}
    reasons = []
    if not soft:
        reasons.append("no software/report blocker (F1/F2/F3/F5/D2) present")
    if len(used) >= 1:
        reasons.append("model-2 second-opinion already used for this CASE (cap=1)")
    if not stalls:
        reasons.append("no prior round ended no_progress/reverted (model 1 has not stalled)")
    if reasons:
        print(json.dumps({"eligible": False, "checks": checks, "reasons": reasons},
                         ensure_ascii=False, indent=2))
        return 2
    if dry:
        print(json.dumps({"eligible": True, "checks": checks}, ensure_ascii=False, indent=2))
        return 0
    st = iterate.state(ctx)
    if not st or st.get("stopped"):
        e = iterate.start(ctx)
        print(json.dumps({"started_session_n": e["n"]}))
    work, cfg = derive_cfg(m2)
    try:
        try:
            res = iterate.auto(ctx, config_path=cfg)
        except Exception as exc:
            res = {"action": "second_opinion_error", "model_called": True,
                   "reason": type(exc).__name__ + ": " + str(exc)[:400]}
    finally:
        cfg.unlink(missing_ok=True)
        try: work.rmdir()
        except OSError: pass
    print(json.dumps({k: res.get(k) for k in ("action", "model_called", "model",
                  "fallback_active", "begin_n", "reason")}, ensure_ascii=False))
    if res.get("begin_n"):
        print("next: run a cheap discriminator via iterate.py run, then iterate.py end/stop")
    return 0


if __name__ == "__main__":
    sys.exit(main())
