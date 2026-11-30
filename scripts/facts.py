"""Machine-generated facts about the skill itself.

Every count that appears in SKILL.md or DESIGN.md should come from here rather than
from a sentence someone typed once: the docs then cannot drift away from the code
without the number changing on the next run.

    python3 scripts/facts.py            # print
    python3 scripts/facts.py --json     # -> reports/facts.json style output
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse
import json
import re
from pathlib import Path

import checks
from common import PHYSICS, PRODUCERS, SKILL_DIR, code_sha, physics_sha


def _lines(path: Path) -> int:
    try:
        return sum(1 for _ in path.open(encoding="utf-8"))
    except OSError:
        return 0


def skill_md_version() -> str:
    """The `version:` line of SKILL.md frontmatter, so docs and VERSION cannot drift."""
    p = SKILL_DIR / "SKILL.md"
    if not p.exists():
        return "?"
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.startswith("version:"):
            return line.split(":", 1)[1].strip()
    return "?"


def _version() -> str:
    p = SKILL_DIR / "VERSION"
    return p.read_text(encoding="utf-8").strip() if p.exists() else "?"


def collect() -> dict:
    scripts = sorted(p.name for p in (SKILL_DIR / "scripts").glob("*.py"))
    refs = sorted(p.name for p in (SKILL_DIR / "references").glob("*.md"))
    tests = sorted(p.name for p in (SKILL_DIR / "tests").glob("test_*.py"))
    stages: dict[str, int] = {}
    rules: dict[str, int] = {}
    for g in checks.GATES:
        stages[g.stage] = stages.get(g.stage, 0) + 1
        rules[g.rule] = rules.get(g.rule, 0) + 1
    return {
        "version": _version(),
        "skill_md_version": skill_md_version(),
        "versions_match": skill_md_version() == _version(),
        "n_gates": len(checks.GATES),
        "gates_by_stage": dict(sorted(stages.items())),
        "gates_by_rule": dict(sorted(rules.items())),
        "gate_codes": [g.code for g in checks.GATES],
        "n_scripts": len(scripts),
        "script_lines": {s: _lines(SKILL_DIR / "scripts" / s) for s in scripts},
        "n_script_lines": sum(_lines(SKILL_DIR / "scripts" / s) for s in scripts),
        "physics_producers": list(PHYSICS),
        "all_producers": list(PRODUCERS),
        "n_references": len(refs),
        "references": refs,
        "n_tests": len(tests),
        "tests": tests,
        "n_stages": len(checks.STAGES),
        "stages": list(checks.STAGES),
        "physics_sha256": physics_sha(),
        "code_sha256": code_sha(),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    f = collect()
    if a.out:
        Path(a.out).write_text(json.dumps(f, indent=2) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps(f, indent=2))
        return 0
    print(f"version          {f['version']} "
          f"(SKILL.md {f['skill_md_version']}, match={f['versions_match']})")
    print(f"gates            {f['n_gates']} over {f['n_stages']} stages "
          f"({f['gates_by_stage']})")
    print(f"rules            {f['gates_by_rule']}")
    print(f"scripts          {f['n_scripts']} files, {f['n_script_lines']} lines")
    print(f"references       {f['n_references']}, tests {f['n_tests']}")
    print(f"physics sha      {f['physics_sha256'][:16]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
