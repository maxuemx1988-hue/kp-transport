"""Render a self-contained expert-review page for an admitted CASE.

`report.py` writes REPORT.md for the machine-side record (every number is
cross-checked by gate F1).  This script writes the same evidence for a *human
referee*: one HTML file, no network, figures inlined as base64, and next to every
claim the paper's own words.

Nothing here computes physics or invents numbers: every value is read from
`results/*.json` / `reports/gates.json` / `spec/*`, and every quotation comes from
`spec/extracted.json` (R8: a quote that cannot be checked is not evidence) or from
`spec/paper_excerpt.txt`.  The only hand-written text is the prose and the list of
open questions, which contain no numbers.

    python3 scripts/review_html.py --root <CASE> [--out reports/EXPERT_REVIEW.html]
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import base64
import html
import json
import math
from pathlib import Path

import yaml

from common import Ctx, SKILL_DIR, jload, physics_sha

FIG_CAPTIONS = {
    "G_vs_W": "⟨G⟩(W)：无序强度（峰峰值 V）扫描的平均电导（门 T1/T2）。",
    "dG_vs_W": "ΔG(W)：无序系综的电导涨落；阴影是事前注册平台窗口（门 T1/T3）。",
    "dG_vs_G": "ΔG 对 ⟨G⟩：扩散区里两者解耦（UCF 的定义性特征）。",
    "wigner_ps": "相邻能级间距分布 P(s) 与 Wigner surmise：β=1/2/4 的 KS 距离。",
    "scaling": "尺寸收敛：各档 L 的 ΔG(W)，以及窗口平均 ⟨ΔG⟩ 随 L（门 T4）。",
    "subbands": "清洁极限的子带底与电导台阶（门 B4）。",
    "quantized_conductance": "量子化电导：T(E) 台阶落在子带底（门 B4/K1）。",
    "dos": "态密度：工作点在带内、离带边有余量（门 M1）。",
}


def _fill(txt, rel, nconf):
    """Substitute only numbers this CASE measured. {rel} {nconf} {sem}."""
    n = float(nconf or 0)
    sem = (100 / math.sqrt(2 * n)) if n > 0 else float("nan")
    for k, v in (("rel", f"{100 * float(rel or 0):.1f}"),
                 ("nconf", str(int(n))), ("sem", f"{sem:.1f}")):
        txt = str(txt).replace("{" + k + "}", v)
    return txt


def _questions(qs, rel, nconf, anc_rows):
    """§7 questions.  Read `spec/questions.json`; the only numbers substituted are
    the CASE's own ({rel} {nconf} {sem}), never a paper value.  With no
    questions.json, derive one question per NA anchor of *this* CASE."""
    out = [(_fill(q.get("q", ""), rel, nconf), _fill(q.get("a", ""), rel, nconf))
           for q in (qs or [])]
    if out:
        return out
    for r in anc_rows:
        if str(r.get("status")) == "NOT_APPLICABLE":
            out.append((f"锚点 <code>{esc(r.get('id'))}</code> 为何未覆盖？",
                        f"本 CASE 判 NA：{esc(r.get('note') or r.get('control') or '')}"))
    if not out:
        out.append(("本 CASE 未覆盖论文的哪些部分？",
                    "登记在 <code>spec/gaps.json</code>；没有登记则视为无。"))
    return out


# --------------------------------------------------------------------- helpers
def _kind(r) -> str:
    """Anchor provenance.  The pre-R9 schema had no `kind`; those anchors were all
    claims of the paper, so a missing kind defaults to 'paper' (backward compatible)."""
    k = r.get("kind")
    return k if k in ("paper", "theory", "algorithmic") else "paper"


def esc(x) -> str:
    return html.escape(str(x), quote=False)


def fnum(x, nd: int = 4) -> str:
    """Format a float without trailing noise: 7.0 -> 7, 0.4285714... -> 0.4286."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "—"
    return f"{v:.{nd}f}".rstrip("0").rstrip(".") if v != int(v) else f"{int(v)}"


def pct(a, b) -> str:
    return f"{100.0 * (b - a) / b:+.1f}%"


def img_tag(path: Path) -> str:
    if not path.exists():
        return f'<div class="miss">缺少图：{esc(path.name)}</div>'
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f'<img alt="{esc(path.stem)}" src="data:image/png;base64,{b64}">'


def load_yaml(p: Path) -> dict:
    return yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}


STATUS_CLASS = {"PASS": "ok", "FAIL": "bad", "INCOMPLETE": "inc",
                "NOT_APPLICABLE": "na", "BLOCKED_ENV": "blk"}


# ----------------------------------------------------------------------- build
def build(ctx: Ctx) -> str:
    root = ctx.root
    spec = load_yaml(ctx.spec_dir / "model.yaml")
    lead = load_yaml(ctx.spec_dir / "leads.yaml")
    extracted = jload(ctx.spec_dir / "extracted.json") or {}
    decisions = (jload(ctx.spec_dir / "decisions.json") or {}).get("items", [])
    anchors = (jload(ctx.spec_dir / "anchors.json") or {}).get("items", [])
    gaps = (jload(ctx.spec_dir / "gaps.json") or {}).get("items", [])
    questions = (jload(ctx.spec_dir / "questions.json") or {}).get("items", [])
    clean = jload(ctx.results_dir / "clean.json") or {}
    stats = jload(ctx.results_dir / "stats.json") or {}
    backend = jload(ctx.results_dir / "backend.json") or {}
    predict = jload(ctx.results_dir / "predict.json") or {}
    wigner = jload(ctx.results_dir / "wigner.json") or {}
    fermi = jload(ctx.results_dir / "fermi.json") or {}
    sym = jload(ctx.results_dir / "symmetry.json") or {}
    anc_rows = (jload(ctx.results_dir / "anchors.json") or {}).get("rows", [])
    scale = jload(ctx.results_dir / "scaling.json") or {}
    gates = jload(ctx.reports_dir / "gates.json") or {"gates": [], "counts": {}}
    led_path = ctx.reports_dir / "ledger.jsonl"
    ledger = [json.loads(l) for l in led_path.read_text(encoding="utf-8").splitlines()
              if l.strip()] if led_path.exists() else []

    row0 = (clean.get("rows") or [{}])[0]
    plat = stats.get("plateau") or {}
    tgt = spec.get("targets") or {}
    leadcfg = tgt.get("leads") or {}
    lrows = clean.get("lead") or row0.get("lead") or {}
    gN = row0.get("gN") or row0.get("g_times_n_modes")
    verdict = gates.get("counts") or {}
    nconf = (plat.get("nconf") or stats.get("nconf")
             or (tgt.get("ensemble") or {}).get("nconf"))
    expect = None
    for a in anchors:
        if a.get("metric") == "delta_G" and _kind(a) == "paper":
            expect = a.get("expect")
            break
    dG = plat.get("delta_mean")
    rel = (abs(dG - expect) / expect) if (dG is not None and expect) else None
    figdir = root / "figures"
    figs = jload(ctx.reports_dir / "figures.json") or {}
    fig_names = [Path(f).stem for f in (figs.get("figures") or [])] or \
                sorted(p.stem for p in figdir.glob("*.png"))

    parts: list[str] = []
    A = parts.append

    # ---------------------------------------------------------------- head
    n_led = len(ledger)
    head_sha = (ledger[-1]["sha"][:12] if ledger else "—")
    A(f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(spec.get('meta', {}).get('id', 'CASE'))} · 专家评议页</title>
<style>
:root {{ --ink:#12151a; --dim:#5b6472; --line:#dfe3e9; --bg:#fff; --soft:#f6f7f9;
        --ok:#1a7f4b; --bad:#b42318; --inc:#a15c00; --na:#5b6472; --blk:#5b3ea8; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink);
        font:15px/1.65 -apple-system,"Segoe UI","Noto Sans CJK SC","Microsoft YaHei",sans-serif; }}
main {{ max-width:1120px; margin:0 auto; padding:32px 28px 80px; }}
h1 {{ font-size:26px; line-height:1.3; margin:0 0 6px; letter-spacing:-.01em; }}
h2 {{ font-size:18px; margin:38px 0 10px; padding-bottom:6px; border-bottom:2px solid var(--ink); }}
h3 {{ font-size:15px; margin:22px 0 6px; color:var(--dim); font-weight:600; }}
p, li {{ margin:8px 0; }}
code, .mono {{ font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:.92em; }}
code {{ background:var(--soft); padding:1px 5px; border-radius:4px; }}
.sub {{ color:var(--dim); font-size:13.5px; }}
.banner {{ display:flex; flex-wrap:wrap; gap:10px; margin:14px 0 0; }}
.chip {{ border:1px solid var(--line); border-radius:999px; padding:4px 12px; font-size:13px;
         background:var(--soft); }}
.chip b {{ font-weight:650; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin:18px 0 4px; }}
.kpi {{ border:1px solid var(--line); border-radius:10px; padding:12px 14px; }}
.kpi .v {{ font-size:22px; font-weight:650; font-variant-numeric:tabular-nums; }}
.kpi .k {{ font-size:12.5px; color:var(--dim); }}
table {{ border-collapse:collapse; width:100%; margin:10px 0; font-size:14px; }}
th, td {{ text-align:left; vertical-align:top; padding:7px 10px; border-bottom:1px solid var(--line); }}
th {{ background:var(--soft); font-weight:650; font-size:13px; }}
td.num {{ font-family:ui-monospace,Menlo,Consolas,monospace; font-variant-numeric:tabular-nums;
          white-space:nowrap; }}
.quote {{ background:var(--soft); border-left:3px solid #c8ced8; padding:10px 14px; margin:8px 0;
          font-family:Georgia,"Times New Roman",serif; font-size:14.5px; }}
.quote .loc {{ display:block; color:var(--dim); font-family:inherit; font-size:12.5px;
               margin-bottom:4px; font-style:italic; }}
.cmp {{ display:grid; grid-template-columns:1fr 1fr; gap:0; border:1px solid var(--line);
        border-radius:10px; overflow:hidden; margin:12px 0; }}
.cmp > div {{ padding:12px 14px; }}
.cmp > div:first-child {{ background:var(--soft); border-right:1px solid var(--line); }}
.cmp h4 {{ margin:0 0 6px; font-size:12.5px; letter-spacing:.04em; text-transform:uppercase;
           color:var(--dim); }}
.verdict {{ font-weight:650; }}
.ok {{ color:var(--ok); }} .bad {{ color:var(--bad); }} .inc {{ color:var(--inc); }}
.na {{ color:var(--na); }} .blk {{ color:var(--blk); }}
.pill {{ display:inline-block; min-width:96px; font-size:12px; font-weight:650; padding:2px 8px;
         border-radius:999px; border:1px solid; }}
figure {{ margin:16px 0; }}
figure img {{ width:100%; border:1px solid var(--line); border-radius:10px; background:#fff; }}
figcaption {{ color:var(--dim); font-size:13px; margin-top:6px; }}
.miss {{ padding:20px; border:1px dashed var(--line); border-radius:10px; color:var(--dim); }}
pre {{ background:var(--soft); border:1px solid var(--line); border-radius:8px; padding:12px 14px;
       overflow:auto; font-size:12.5px; line-height:1.5; }}
.excerpt {{ white-space:pre-wrap; font-family:Georgia,serif; font-size:14px; background:#fff;
            border:1px solid var(--line); border-radius:10px; padding:14px 16px; max-height:520px;
            overflow:auto; }}
ol.q > li {{ margin:14px 0; }}
ol.q b {{ display:block; margin-bottom:2px; }}
.foot {{ margin-top:44px; padding-top:14px; border-top:1px solid var(--line); color:var(--dim);
         font-size:12.5px; }}
@media print {{ h2 {{ page-break-after:avoid; }} .cmp, figure {{ page-break-inside:avoid; }} }}
</style></head><body><main>""")

    # ---------------------------------------------------------------- header
    if not ledger:
        A('<p class="sub"><b>注意：</b>这个 CASE 还没有 ledger（没跑过 register.py），'
          '所以下面的门禁表是空的——空不等于通过。</p>')
    A(f"""<h1>{esc(spec.get('meta', {}).get('title', ''))}</h1>
<div class="sub">CASE <code>{esc(spec.get('meta', {}).get('id', ''))}</code> ·
{esc(spec.get('meta', {}).get('source', {}).get('locator', ''))} ·
生成于 {esc((jload(ctx.reports_dir / 'numbers.json') or {}).get('generated', ''))}</div>
<div class="banner">
  <span class="chip">签收状态 <b class="{'ok' if not verdict.get('FAIL') and not verdict.get('INCOMPLETE') else 'bad'}">
    {'ADMIT' if not verdict.get('FAIL') and not verdict.get('INCOMPLETE') else 'REFUSE'}</b></span>
  <span class="chip">门禁 <b class="ok">{verdict.get('PASS', 0)} PASS</b>
    / <b class="na">{verdict.get('NOT_APPLICABLE', 0)} NA</b>
    / <b class="{'bad' if verdict.get('FAIL') else 'na'}">{verdict.get('FAIL', 0)} FAIL</b>
    / <b class="{'inc' if verdict.get('INCOMPLETE') else 'na'}">{verdict.get('INCOMPLETE', 0)} INCOMPLETE</b></span>
  <span class="chip">ledger <b>{n_led}</b> 条 · head <code>{esc(head_sha)}</code></span>
  <span class="chip">物理代码指纹 <code>{esc(physics_sha()[:12])}</code></span>
</div>""")

    # ---------------------------------------------------------------- KPIs
    cells = []
    if dG is not None:
        cells.append(("ΔG 平台值", f"{dG:.4f}",
                      f"注册期望 {expect} · 相对偏差 {100*rel:.1f}%" if rel is not None else ""))
    if tgt.get("leads", {}).get("mode") == "separate":
        cells.append(("清洁极限 T", f"{row0.get('T', float('nan')):.4f}",
                      f"N_lead {row0.get('n_modes')} / N_设备 {row0.get('n_modes_device')} · "
                      f"接触代价 {100*float(row0.get('contact_cost', 0)):.1f}%"))
    else:
        cells.append(("清洁极限 T/(gN)", f"{row0.get('T_over_gN', float('nan')):.6f}",
                      f"g·N = {fnum(gN)}（恒等式，门 K1）"))
    if backend.get("rel_diff") is not None:
        cells.append(("独立后端（Kwant）", f"{backend['rel_diff']:.1e}",
                      f"阈值 {backend.get('limit', '')} · {'PASS' if backend.get('status') == 'PASS' else backend.get('status')}"))
    if plat.get("mean_G_min") is not None:
        cells.append(("窗口内 ⟨G⟩ 最小", f"{plat['mean_G_min']:.2f}",
                      f"nconf {nconf} · 扩散区判据 ⟨G⟩ > 1"))
    A('<div class="kpis">' + "".join(
        f'<div class="kpi"><div class="v">{esc(v)}</div><div class="k">{esc(k)}</div>'
        f'<div class="k">{esc(sub)}</div></div>' for k, v, sub in cells) + "</div>")

    # ---------------------------------------------------------------- verdict line
    paper = [r for r in anc_rows if _kind(r) == "paper"]
    ctrl = [r for r in anc_rows if _kind(r) in ("theory", "algorithmic")]
    if paper or ctrl:
        pok = sum(1 for r in paper if str(r.get("status")) == "PASS")
        A("<p><b>一句话结论。</b>"
          + (f"论文侧锚点 <b>{pok}/{len(paper)}</b> 与本工具结果一致；" if paper else
             "本 CASE 暂无 kind=paper 的锚点；")
          + (f"控制锚点（theory/algorithmic）{len(ctrl)} 条单独报告，不与论文断言混计。"
             if ctrl else "")
          + f"门禁 <b>{verdict.get('PASS', 0)} PASS / {verdict.get('FAIL', 0)} FAIL / "
            f"{verdict.get('NOT_APPLICABLE', 0)} NA</b>。"
            f"未覆盖的部分见 §6，开放问题见 §7。</p>")

    # --------------------------------------------------------- claim by claim
    A("<h2 id='s1'>1 · 论文断言 → 本工具的结果（逐条）</h2>")
    A('<p class="sub">左栏是论文原文（逐字，来自 <code>spec/extracted.json</code>，'
      'R8：不可核验的引文不算证据）；右栏是同一件事在本工具里的落地位置与数字。'
      '数字全部由 <code>results/*.json</code> 读出，没有手写的数。</p>')

    def cmp(quote, loc, right_html, verdict_html):
        return (f'<div class="cmp"><div><h4>论文原文 · {esc(loc)}</h4>'
                f'<div class="quote" style="margin:0">{esc(quote)}</div></div>'
                f'<div><h4>本工具</h4>{right_html}'
                f'<p class="verdict">{verdict_html}</p></div></div>')

    ext = {i["claim"]: i for i in extracted.get("items", [])}

    # model / H(k)
    it = ext.get("model")
    terms = (spec.get("hamiltonian") or {}).get("terms") or []
    if it:
        A(cmp(it["quote"], it["locator"],
              "<p>编译进 <code>hamiltonian.terms</code>：" + "、".join(
                  f'<code>{esc(t.get("id"))}</code> ({esc(t.get("class"))})'
                  for t in terms) + "</p>" +
              f'<p class="sub">门 C2 查单位/出处/厄米性；门 B3 查格点模型的连续极限'
              f'（{esc(_detail(gates, "B3"))}）。</p>',
              f'<span class="pill ok">C2 / B3 {esc(_status(gates, "B3"))}</span>'))

    # lattice map
    it = ext.get("lattice map")
    if it:
        A(cmp(it["quote"], it["locator"],
              "<p>用保厄米的 sine-cosine 替换（<code>k² → (2−2cos k)/a²</code>），"
              "展开后与论文的 <code>V = Σ 2M<sub>α</sub>/a²</code> 一致；"
              "门 B2 查 <code>T_R = T_{−R}†</code>"
              f'（max 偏差 {esc(_detail(gates, "B2"))}）。</p>',
              f'<span class="pill ok">B2 {esc(_status(gates, "B2"))}</span>'))

    # fixed parameters / g
    it = ext.get("fixed parameters")
    if it:
        par = (spec.get("hamiltonian") or {}).get("params") or {}
        deg = (spec.get("basis") or {}).get("degeneracy") or {}
        A(cmp(it["quote"], it["locator"],
              "<p>中心区参数：" + "、".join(
                  f'<code>{esc(k)} = {esc((v or {}).get("value"))}</code>' for k, v in par.items()) +
              f'；<code>degeneracy.g = {esc(deg.get("g"))}</code>（2×2 基矢已含自旋，g 不重复计数）。</p>',
              f'<span class="pill ok">C1 {esc(_status(gates, "C1"))}</span>'))

    # lead
    it = ext.get("Fig 3 geometry")
    lpar = (lead.get("hamiltonian") or {}).get("params") or {}
    if it and leadcfg:
        mode = leadcfg.get("mode")
        if mode == "separate":
            right = (f'<p>引线是独立模型 <code>spec/leads.yaml</code>：'
                     + "、".join(f'<code>{esc(k)} = {esc((v or {}).get("value"))}</code>'
                                 for k, v in lpar.items())
                     + f'；引线费米能 <code>E_lead_F = {esc(leadcfg.get("EF"))}</code>，'
                       f'中心 <code>E_F = {esc(((tgt.get("energies") or {}).get("EF")))}</code>'
                       f'（接触势阶 {float(row0.get("step") or 0):+.3f} eV）；界面耦合 '
                       f'<code>coupling = {esc(leadcfg.get("coupling"))}</code>。</p>'
                       f'<p class="sub">清洁极限 T = {float(row0.get("T", float("nan"))):.4f}，'
                       f'上界 min(N_lead, N_设备) = {fnum(row0.get("n_modes_bound"))}，'
                       f'接触代价 {100*float(row0.get("contact_cost", 0) or 0):.1f}%；'
                       f'引线与中心区的相对差 ‖ΔT‖/‖T‖ = {fnum(lrows.get("anisotropy"))}。</p>')
            verd = (f'<span class="pill na">K1 {esc(_status(gates, "K1"))}</span> '
                    f'<span class="pill ok">K1b {esc(_status(gates, "K1b"))}</span> '
                    '<span class="sub">—— 有接触时 <code>T = N_modes</code> 不再是恒等式，'
                    '改由"上界 + 独立后端"签收。</span>')
        else:
            right = (f'<p>引线就是中心区第 0 块（<code>mode: same</code>），'
                     f'费米能 <code>E_F = {esc(((tgt.get("energies") or {}).get("EF")))}</code>，'
                     '没有接触势阶。</p>')
            verd = f'<span class="pill ok">K1 {esc(_status(gates, "K1"))}</span>'
        A(cmp(it["quote"], it["locator"], right, verd))

    # disorder
    it = ext.get("disorder")
    if it:
        dis = tgt.get("disorder") or {}
        A(cmp(it["quote"], it["locator"],
              f'<p><code>kind = {esc(dis.get("kind"))}</code>，'
              f'<code>{esc(dis.get("distribution"))}</code>，每个构型一个可复现种子'
              f'（门 E2：seed_base {esc((tgt.get("ensemble") or {}).get("seed"))}）。</p>',
              f'<span class="pill ok">E2 {esc(_status(gates, "E2"))}</span>'))

    # conductance formula
    it = ext.get("conductance formula")
    if it:
        A(cmp(it["quote"], it["locator"],
              '<p>零温 Landauer：<code>G = g·T</code>，<code>T = Tr[Γ<sub>L</sub>G<sup>r</sup>'
              'Γ<sub>R</sub>G<sup>a</sup>]</code>，RGF 精确解（非迭代近似）；'
              '另一条独立实现（Kwant）给出同一透射。</p>',
              f'<span class="pill ok">Q1 {esc(_status(gates, "Q1"))}</span>'))

    # UCF definition
    it = ext.get("UCF definition")
    if it:
        A(cmp(it["quote"], it["locator"],
              f'<p>ΔG = 构型间标准差；本 CASE 用 <code>nconf = {esc(nconf)}</code>。'
              f'窗口内 <code>ΔG = {fnum(dG)}</code>，'
              f'平坦度判定 {esc((plat.get("verdicts") or {}).get("flat"))}'
              f'（spread/mean = {esc(plat.get("delta_spread_rel"))}）。</p>',
              f'<span class="pill ok">E1 {esc(_status(gates, "E1"))}</span> '
              '<span class="sub">构型数与本论文的对照见 §6。</span>'))

    # paper anchors on the fluctuation quantity (generic: from this CASE's anchors)
    prows = [r for r in anc_rows if _kind(r) == "paper"
             and str(r.get("metric", "")).startswith("delta_G")]
    if prows and ext:
        cl = next((i for i in extracted.get("items", [])
                   if any(r.get("from_claim") == i.get("claim") for r in prows)),
                  next(iter(ext.values())))
        body = "".join(
            f'<p>注册锚点 <code>{esc(r.get("id"))}</code>（{esc(r.get("metric"))}）：'
            f'期望 <b>{esc(r.get("expect"))}</b>，实测 <b>{esc(r.get("measured"))}</b>，'
            f'判定 <b class="{"ok" if r.get("status") == "PASS" else "bad"}">'
            f'{esc(r.get("status"))}</b>。</p>' for r in prows)
        A(cmp(cl["quote"], cl["locator"], body,
              f'<span class="pill ok">A1/A2 {esc(_status(gates, "A2"))}</span>'))

    # finite size (rendered whenever this CASE actually ran stats.py sizes)
    srows = (scale.get("rows") or [])
    if srows:
        wsw = scale.get("w") or []
        tbl = "".join(
            f'<tr><td>{esc(r.get("label"))}</td>'
            f'<td class="num">{esc(r.get("L"))}</td>'
            f'<td class="num">{esc(r.get("W"))}</td>'
            f'<td class="num">{float(r.get("mean", float("nan"))):.3f}</td>'
            f'<td class="num">{float(r.get("delta", r.get("delta_G", float("nan")))):.4f}</td>'
            f'<td class="num">{len(r.get("per_w") or [])}</td></tr>'
            for r in srows)
        wrng = (f'W = {wsw[0]:.2f}–{wsw[-1]:.2f}（{len(wsw)} 个无序强度）'
                if wsw else '单点')
        body = (f'<p>尺寸阶梯（<code>nconf = {esc(nconf)}</code>，每档同一窗口的完整 W 扫描：'
                f'{esc(wrng)}）：</p>'
                f'<table><tr><th>器件</th><th>L</th><th>W（几何）</th>'
                f'<th>⟨G⟩</th><th>ΔG</th><th>W 点数</th></tr>{tbl}</table>'
                f'<p class="sub">`⟨G⟩`/ΔG 为窗口平均；逐 W 收敛：'
                f'<code>{esc(scale.get("per_w_converged"))}</code>；'
                f'趋势判据（门 T4）：{esc(_detail(gates, "T4"))}</p>')
        line = next((i for i in extracted.get("items", [])
                     if "size" in (str(i.get("claim", "")) + str(i.get("locator", ""))).lower()),
                    None)
        if line:
            A(cmp(line["quote"], line["locator"], body,
                  f'<span class="pill ok">T4 {esc(_status(gates, "T4"))}</span>'))
        else:
            A("<h3>有限尺寸收敛</h3>" + body)

    # ---------------------------------------------------------------- figures
    A("<h2 id='s2'>2 · 曲线</h2>")
    for name in fig_names:
        A(f'<figure>{img_tag(figdir / (name + ".png"))}'
          f'<figcaption><b>{esc(name)}.png</b> —— {esc(FIG_CAPTIONS.get(name, ""))}</figcaption></figure>')

    # ---------------------------------------------------------------- clean table
    A("<h2 id='s3'>3 · 清洁极限（求解器自检）</h2>")
    A('<p class="sub">弹道极限是恒等式而非精度问题。有接触时它退化为上界 + 独立后端。</p>')
    crow = [(k, row0.get(k)) for k in ("E", "T", "T_over_gN", "n_modes", "n_modes_device",
                                      "n_modes_bound", "contact_rel", "contact_cost",
                                      "e_lead", "step", "margin_E", "verdict")]
    def _fmt(v):
        return fnum(v, 6) if isinstance(v, float) else esc(v)
    A('<table><tr><th>量</th><th>值</th></tr>' + "".join(
        f'<tr><td><code>{esc(k)}</code></td><td class="num">{_fmt(v)}</td></tr>'
        for k, v in crow if v is not None) + "</table>")
    if lrows:
        A('<div class="cmp"><div><h4>本 CASE 的接触</h4>'
          f'<p><code>mode = {esc(lrows.get("mode"))}</code>，'
          f'<code>EF_lead = {esc(lrows.get("EF"))}</code>，'
          f'<code>coupling = {esc(lrows.get("coupling"))}</code>，'
          f'模型差异 {fnum(lrows.get("anisotropy"))}</p></div>'
          f'<div><h4>判据</h4><p>{esc(lrows.get("identity"))}</p>'
          f'<p class="sub">{esc(lrows.get("gate"))}</p></div></div>')

    # ---------------------------------------------------------------- gates
    A("<h2 id='s4'>4 · 全部门禁</h2>")
    A('<p class="sub">四态：PASS / FAIL / INCOMPLETE（没查）/ NOT_APPLICABLE（此处不可查）。'
      '只有 NA 与 BLOCKED_ENV 可以与 PASS 同时出现在签收里，且必须带理由。</p>')
    A('<table><tr><th>门</th><th>阶段</th><th>规则</th><th>状态</th><th>它查了什么 / 为什么 NA</th></tr>')
    for g in sorted(gates.get("gates", []), key=lambda g: (g.get("stage", ""), g.get("code", ""))):
        cls = STATUS_CLASS.get(g.get("status"), "")
        A(f'<tr><td class="mono"><b>{esc(g.get("code"))}</b></td><td>{esc(g.get("stage"))}</td>'
          f'<td class="mono">{esc(g.get("rule"))}</td>'
          f'<td class="{cls}"><b>{esc(g.get("status"))}</b></td>'
          f'<td>{esc(g.get("title"))}<br><span class="sub">{esc(g.get("detail"))}</span></td></tr>')
    A("</table>")

    # ---------------------------------------------------------------- decisions
    A("<h2 id='s5'>5 · 事前决策（跑数之前写下的，事后不可改）</h2>")
    A('<table><tr><th>id</th><th>分歧</th><th>选定</th><th>为什么</th></tr>')
    for d in decisions:
        A(f'<tr><td class="mono">{esc(d.get("id"))}</td><td>{esc(d.get("issue"))}</td>'
          f'<td><b>{esc(d.get("chosen"))}</b></td><td class="sub">{esc(d.get("why"))}</td></tr>')
    A("</table>")

    # ---------------------------------------------------------------- gaps (§6)
    #  Every row comes from THIS CASE's spec/gaps.json (or, in its absence, from the
    #  NA anchors of this CASE).  Never a literal from another paper.
    A("<h2 id='s6'>6 · 与论文的差异（未覆盖的部分）</h2>")
    A("<table><tr><th>项</th><th>论文</th><th>本 CASE</th><th>影响</th></tr>")
    if gaps:
        for g in gaps:
            A(f'<tr><td>{_fill(g.get("item"), rel, nconf)}</td>'
              f'<td class="num">{_fill(g.get("paper"), rel, nconf)}</td>'
              f'<td class="num">{_fill(g.get("case"), rel, nconf)}</td>'
              f'<td>{_fill(g.get("impact"), rel, nconf)}</td></tr>')
    else:
        nas = [r for r in anc_rows if str(r.get("status")) == "NOT_APPLICABLE"]
        for r in nas:
            A(f'<tr><td>锚点 <code>{esc(r.get("id"))}</code></td>'
              f'<td class="num">{esc(r.get("expect"))}</td><td class="num">NA</td>'
              f'<td>{esc(r.get("note") or r.get("control") or "")}</td></tr>')
        if not nas:
            A('<tr><td colspan="4" class="sub">本 CASE 未登记与论文的差异'
              '（<code>spec/gaps.json</code> 为空，且没有 NA 锚点）。</td></tr>')
    A("</table>")

    # ---------------------------------------------------------------- questions
    A("<h2 id='s7'>7 · 请专家裁定的问题</h2><ol class='q'>")
    for q, a in _questions(questions, rel, nconf, anc_rows):
        A(f"<li><b>{q}</b>{a}</li>")
    A("</ol>")

    # ---------------------------------------------------------------- excerpt
    exc = ctx.spec_dir / "paper_excerpt.txt"
    if exc.exists():
        A("<h2 id='s8'>8 · 附录：论文原文节选</h2>")
        A('<p class="sub">PDF 文本层抽取，仅合并断行、连字 ﬁ→fi；页码以 PDF 为准。'
          '完整原文：<code>' + esc(spec.get("meta", {}).get("source", {}).get("locator", "")) + "</code></p>")
        A('<div class="excerpt">' + esc(exc.read_text(encoding="utf-8")) + "</div>")

    # ---------------------------------------------------------------- reproduce
    A("<h2 id='s9'>9 · 复现</h2>")
    cmds = ["register.py", "model.py", "symmetry_check.py", "fermi.py", "solve.py clean",
            "ensemble.py", "stats.py plateau", "stats.py sizes", "predict.py wd",
            "anchors_check.py", "kwant_backend.py", "report.py", "audit.py --target report"]
    A("<pre>" + esc("\n".join(f"python3 scripts/{c}" for c in cmds)) + "</pre>")
    A(f'<div class="foot">CASE <code>{esc(root)}</code> · ledger head '
      f'<code>{esc(head_sha)}</code>（{n_led} 条，链式哈希，门 P2 逐行复核）· '
      f'物理代码指纹 <code>{esc(physics_sha())}</code> · '
      f'本页由 <code>scripts/review_html.py</code> 从 <code>results/</code> 与 '
      f'<code>reports/</code> 生成，不含手写数字。</div>')
    A("</main></body></html>")
    return "\n".join(parts)


def _status(gates: dict, code: str) -> str:
    for g in gates.get("gates", []):
        if g.get("code") == code:
            return str(g.get("status"))
    return "—"


def _detail(gates: dict, code: str) -> str:
    for g in gates.get("gates", []):
        if g.get("code") == code:
            return str(g.get("detail") or g.get("title") or "")
    return "—"


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    ctx = Ctx(a.root)
    out = Path(a.out) if a.out else ctx.reports_dir / "EXPERT_REVIEW.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(ctx), encoding="utf-8")
    kb = out.stat().st_size / 1024.0
    print(f"wrote {out} ({kb:.0f} KB, self-contained)")
    return out


if __name__ == "__main__":
    main()
