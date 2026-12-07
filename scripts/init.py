"""Create a CASE from the templates, or reset one while keeping its history.

    python3 scripts/init.py --into /path/to/new-case          # scaffold
    python3 scripts/init.py --reset --root .                  # archive and restart

A CASE is the unit that a number belongs to: one model, one geometry family, one
registered set of anchors.  `--reset` is the honest way to change a registered
anchor: the old ledger is archived, never edited, so the fact that a window moved
stays visible.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import shutil
import time

from common import Ctx, SKILL_DIR, jdump, jload

SPEC_FILES = ("model.yaml", "thresholds.json", "anchors.json", "plateau.json",
              "sizes.json", "axes.json", "budget.json", "decisions.json", "extracted.json", "theory_controls.json", "task.json")


def scaffold(into, case_id=None, force=False):
    ctx = Ctx(into)
    if ctx.spec_dir.exists() and any(ctx.spec_dir.iterdir()) and not force:
        raise SystemExit(f"{ctx.spec_dir} already has files; use --force or --reset")
    for name in SPEC_FILES:
        src, dst = SKILL_DIR / "templates" / "spec" / name, ctx.spec_dir / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    if case_id:
        import yaml
        p = ctx.spec_dir / "model.yaml"
        spec = yaml.safe_load(p.read_text(encoding="utf-8"))
        spec["meta"]["id"] = case_id
        p.write_text(yaml.safe_dump(spec, allow_unicode=True, sort_keys=False), encoding="utf-8")
    for d in ("build", "results", "reports", "figures", "runs"):
        (ctx.root / d).mkdir(parents=True, exist_ok=True)
    (ctx.root / "LOG.md").touch()
    ctx.log(f"scaffolded CASE {case_id or '(unnamed)'} from templates", tag="[init] ")
    return ctx


def reset(ctx, why="manual reset"):
    stamp = time.strftime("%Y%m%dT%H%M%S")
    arch = ctx.root / "archive" / stamp
    arch.mkdir(parents=True, exist_ok=True)
    moved = []
    for rel in ("build", "results", "reports", "figures", "runs"):
        src = ctx.root / rel
        if src.exists():
            shutil.move(str(src), str(arch / rel))
            moved.append(rel)
            src.mkdir(parents=True, exist_ok=True)
    led = ctx.root / "reports" / "ledger.jsonl"
    if (arch / "reports" / "ledger.jsonl").exists():
        ctx.log(f"RESET: {why}; previous history archived at archive/{stamp} "
                f"(moved: {', '.join(moved)})", tag="[init] ")
    (ctx.root / "archive").mkdir(parents=True, exist_ok=True)
    jdump(ctx.root / "archive" / stamp / "reset.json", {"why": why, "moved": moved})
    return arch


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--into", default=None, help="directory of the new CASE")
    ap.add_argument("--root", default=None, help="existing CASE (for --reset)")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--why", default="manual reset")
    ap.add_argument("--case-id", default=None)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    if a.reset:
        if not a.root:
            raise SystemExit("--reset needs --root")
        ctx = Ctx(a.root)
        arch = reset(ctx, a.why)
        print(f"archived to {arch}")
        return 0
    if not a.into:
        raise SystemExit("give --into DIR (or --reset --root DIR)")
    ctx = scaffold(a.into, a.case_id, a.force)
    print(f"scaffolded {ctx.root}")
    print("next: edit spec/model.yaml, then  python3 scripts/model.py --root .")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
