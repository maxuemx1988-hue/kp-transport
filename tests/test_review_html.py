"""review_html.py must render the §6 differences list from *this* CASE.

Regression for a real leak: the §6 "与论文的差异" table (and the §7 questions)
used to be hardcoded with the bundled PRB111 example's values — 1200 configs,
L=40/80/120/300, Mz/My = 1,2,4 and Cd3As2 — so *every* CASE printed another
paper's parameters.  A CASE that declares no gaps must say so, not inherit them.

The numbers are read from `spec/gaps.json` (a declared, non-hashed spec file) or,
in its absence, from this CASE's NOT_APPLICABLE anchors.  The test asserts the
page contains the CASE's own declaration and none of the foreign literals.
"""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
EXAMPLE = ROOT / "examples" / "toy2band"

# Strings that belong to a *different* paper and must never appear in a CASE that
# did not declare them.  "0.390" is deliberately excluded: it is a substring of
# legitimate measured numbers (e.g. 0.3901).
FOREIGN = ("Cd₃As₂", "Cd3As2", "40/80/120/300", "L80W80", "L120W120",
           "Mz/My = 1, 2, 4", "Appendix A")


def _render(case: pathlib.Path) -> str:
    out = subprocess.run(
        [sys.executable, str(SCRIPTS / "review_html.py"),
         "--root", str(case), "--out", str(case / "reports" / "REVIEW_TEST.html")],
        capture_output=True, text=True, cwd=str(case))
    assert out.returncode == 0, out.stdout + out.stderr
    return (case / "reports" / "REVIEW_TEST.html").read_text(encoding="utf-8")


def test_gaps_are_rendered_from_this_case(tmp_path):
    case = tmp_path / "toy2band"
    shutil.copytree(EXAMPLE, case)
    sentinel = "SENTINEL_GAP_9f3a"
    (case / "spec" / "gaps.json").write_text(
        '{"items":[{"item":"%s","paper":"P","case":"C","impact":"I"}]}' % sentinel,
        encoding="utf-8")
    html = _render(case)
    assert sentinel in html, "spec/gaps.json row was not rendered"
    for bad in FOREIGN:
        assert bad not in html, f"review leaked another CASE's literal: {bad!r}"


def test_no_gaps_file_does_not_inherit_a_foreign_host(tmp_path):
    case = tmp_path / "toy2band"
    shutil.copytree(EXAMPLE, case)
    (case / "spec" / "gaps.json").unlink(missing_ok=True)
    (case / "spec" / "questions.json").unlink(missing_ok=True)
    html = _render(case)
    for bad in FOREIGN:
        assert bad not in html, f"review leaked another CASE's literal: {bad!r}"
    # with nothing declared it must say so (or fall back to this CASE's NA anchors)
    assert ("本 CASE 未登记与论文的差异" in html) or ("NOT_APPLICABLE" in html)
