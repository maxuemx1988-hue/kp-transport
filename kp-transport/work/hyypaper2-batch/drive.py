#!/usr/bin/env python3
"""Drive model-1 approved phases for a CASE: decide PHASE, then run PHASE.

Usage: drive.py <CASE> PHASE [PHASE ...] [--maxtok N]
Stops at the first phase whose decision action != proceed or whose run fails.
Prints a compact JSON summary per phase to stdout and appends to drive.log
next to this script.
"""
import json, os, subprocess, sys
from pathlib import Path

S = Path.home() / ".pi/agent/skills/kp-transport/scripts"
LOG = Path(__file__).with_name("drive.log")


def call(args, timeout):
    cfg = os.environ.get("KP_CONFIG")
    if cfg:
        args = [args[0], args[1], "--config", cfg, *args[2:]]
    return subprocess.run([sys.executable, str(S / "pipeline.py"), *args],
                          capture_output=True, text=True, timeout=timeout)


def parse(out):
    try:
        return json.loads(out)
    except Exception:
        # take the last JSON object printed
        for i, ch in enumerate(out):
            if ch in "{[":
                try:
                    return json.loads(out[i:])
                except Exception:
                    continue
    return None


def auto_on_fail(case, timeout=900):
    """Run the RSI iteration entrypoint after a failed phase.

    This only enters/resumes the session and archives ONE model proposal; it never
    executes a model-suggested command or patch. The proposal is returned to the
    host for review (run -> end -> stop). Set KP_NO_AUTO_ON_FAIL=1 to opt out.
    """
    cfg = os.environ.get("KP_CONFIG") or None
    code = (
        "import sys,json; sys.path.insert(0,{S!r}); import iterate; from common import Ctx; "
        "print(json.dumps(iterate.auto(Ctx({C!r}), config_path=({G!r} or None)), "
        "ensure_ascii=False, default=str))"
    ).format(S=str(S), C=case, G=cfg)
    try:
        res = subprocess.run([sys.executable, "-c", code], capture_output=True,
                             text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"action": "auto_timeout", "model_called": False,
                "reason": "iterate.auto exceeded its wall limit"}
    out = res.stdout.strip()
    try:
        data = json.loads(out.splitlines()[-1]) if out else {}
    except Exception:
        data = {"action": "auto_unparsed", "model_called": False,
                "reason": (res.stderr or out)[-800:]}
    return data


def main():
    a = sys.argv[1:]
    case = a[0]
    maxtok = "32000"
    if "--maxtok" in a:
        i = a.index("--maxtok"); maxtok = a[i + 1]; phases = a[1:i]
    else:
        phases = a[1:]
    for ph in phases:
        dec_args = ["--root", case, "decide", ph, "--max-tokens", maxtok]
        if (Path(case) / "sources/host-note.md").is_file():
            dec_args += ["--context", "sources/host-note.md"]
        dec = call(dec_args, 900)
        d = parse(dec.stdout)
        if d is None:
            rec = {"phase": ph, "stage": "decide", "error": (dec.stderr or dec.stdout)[-1500:]}
            print(json.dumps(rec)); LOG.open("a").write(json.dumps(rec) + "\n"); return 1
        action = (d.get("decision") or {}).get("action")
        n = d.get("n")
        rec = {"phase": ph, "stage": "decide", "n": n, "action": action,
               "reason": (d.get("decision") or {}).get("reason", "")[:400]}
        print(json.dumps(rec)); LOG.open("a").write(json.dumps(rec) + "\n")
        if action != "proceed":
            return 2
        if ph in ("source", "design"):
            continue
        run = call(["--root", case, "run", ph, "--decision", str(n)], 3600 * 6)
        r = parse(run.stdout)
        if r is None:
            rec = {"phase": ph, "stage": "run", "error": (run.stderr or run.stdout)[-2000:]}
            print(json.dumps(rec)); LOG.open("a").write(json.dumps(rec) + "\n"); return 3
        rec = {"phase": ph, "stage": "run", "n": r.get("n"), "returncode": r.get("returncode"),
               "outputs": r.get("outputs")}
        print(json.dumps(rec)); LOG.open("a").write(json.dumps(rec) + "\n")
        if r.get("returncode") != 0:
            # execution artifact carries stdout/stderr
            art = Path(case) / r.get("file", "")
            if art.is_file():
                try:
                    data = json.loads(art.read_text())
                    rec["stderr_tail"] = (data.get("stderr") or "")[-2500:]
                    rec["stdout_tail"] = (data.get("stdout") or "")[-1200:]
                    print(json.dumps(rec)); LOG.open("a").write(json.dumps(rec) + "\n")
                except Exception:
                    pass
            if os.environ.get("KP_NO_AUTO_ON_FAIL") != "1":
                auto = auto_on_fail(case)
                ar = {"phase": ph, "stage": "auto_on_fail", "action": auto.get("action"),
                      "model_called": auto.get("model_called"), "model": auto.get("model"),
                      "fallback_active": auto.get("fallback_active"),
                      "begin_n": auto.get("begin_n"), "reason": str(auto.get("reason"))[:600]}
                if auto.get("proposal"):
                    p = auto.get("proposal") or {}
                    ar["proposal"] = p
                print(json.dumps(ar)); LOG.open("a").write(json.dumps(ar) + "\n")
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
