"""Figures from result files only.  No figure ever computes a number of its own.

Each function reads one results/*.json and writes one figure; if the input is
missing it writes nothing and says so, so that a missing figure is a visible
absence rather than an empty axis that looks like a null result.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import argparse

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from common import Ctx, jdump, jload, sha_file  # noqa: E402

FIGS = []


def _setup_cjk():
    """Register a CJK font if one is installed, so Chinese figure titles render.

    Falls back silently to the default font: a figure with boxes in one title is
    ugly, a figure that cannot be drawn at all is worse.
    """
    import os
    from matplotlib import font_manager
    for cand in (os.path.expanduser("~/.fonts/NotoSansSC-Regular.otf"),
                 "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                 "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"):
        if not os.path.exists(cand):
            continue
        try:
            font_manager.fontManager.addfont(cand)
            name = font_manager.FontProperties(fname=cand).get_name()
            plt.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
            plt.rcParams["axes.unicode_minus"] = False
            return name
        except Exception:
            continue
    return None


_CJK = _setup_cjk()


def _fresh(ctx, d, name):
    """A figure from a stale result file is worse than no figure: refuse it."""
    cur = sha_file(ctx.build_dir / "model.json")
    if d.get("model_sha") and cur and d["model_sha"] != cur:
        ctx.log(f"{name}.json was computed from a different build/model.json: no figure",
                tag="[plots] ")
        return False
    return True


def _save(fig, ctx, name):
    ctx.figures_dir.mkdir(parents=True, exist_ok=True)
    path = ctx.figures_dir / name
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)
    FIGS.append(name)
    return name


def _size_curves(ctx):
    """Per-rung (L, W, <G>, Delta G) from results/scaling.json, smallest L first.

    All rungs share the same W list (and seeds), so overlaying them on the main
    ensemble curve shows how the amplitude moves with size without introducing a
    second W grid.  The smallest rung is dropped when overlaying because it is the
    same geometry as the production ensemble.
    """
    d = jload(ctx.results_dir / "scaling.json")
    out = []
    for r in (d or {}).get("rows", []):
        pw = [q for q in (r.get("per_w") or []) if q.get("delta") is not None]
        if pw:
            out.append({"label": r["label"], "L": r["L"],
                        "W": [q["W"] for q in pw],
                        "mean": [q["mean"] for q in pw],
                        "delta": [q["delta"] for q in pw]})
    return sorted(out, key=lambda x: x["L"])


def te(ctx):
    d = jload(ctx.results_dir / "te.json")
    if not d:
        return None
    E = [r["E"] for r in d["rows"]]
    T = [r["T"] for r in d["rows"]]
    N = [r["n_modes"] for r in d["rows"]]
    g = d["rows"][0]["g"] if d["rows"] else 1
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.plot(E, T, "o-", ms=3, label="T(E)")
    ax.plot(E, [g * n for n in N], "--", lw=1, label=f"g*N_modes (g={g})")
    ax.set_xlabel("E (model units)")
    ax.set_ylabel("T")
    ax.set_title(f"clean transmission, {d['geometry']['label']}")
    ax.legend(frameon=False, fontsize=8)
    return _save(fig, ctx, "te_clean.png")


def _w_label(ctx):
    import spec as S
    disorder = (S.load(ctx.root).get('targets') or {}).get('disorder') or {}
    if disorder.get('paper_mapping'):
        return 'W_tool  (' + str(disorder['paper_mapping']) + ')'
    return 'W'


def g_vs_w(ctx):
    d = jload(ctx.results_dir / "ensemble.json")
    if not d:
        return None
    w = [float(x) for x in d["w"]]
    mean = [np.mean([v for v in d["G"][f"{x:.6f}"] if v is not None]) for x in w]
    err = [np.std([v for v in d["G"][f"{x:.6f}"] if v is not None], ddof=1) / np.sqrt(d["nconf"])
           for x in w]
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    ax.errorbar(w, mean, yerr=err, fmt="o-", ms=4, capsize=2, label="main ensemble")
    big = _size_curves(ctx)[1:]
    for r in big:
        ax.plot(r["W"], r["mean"], "s--", ms=3, lw=1, alpha=0.85, label=r["label"])
    ax.set_xlabel(_w_label(ctx))
    ax.set_ylabel(r"$\langle G\rangle$ $(e^2/h)$")
    ax.set_title(f"EF={d['EF']}, nconf={d['nconf']}" + ("  (dashed: larger L)" if big else ""))
    if big:
        ax.legend(frameon=False, fontsize=7)
    return _save(fig, ctx, "G_vs_W.png")


def dg_vs_w_and_g(ctx):
    d = jload(ctx.results_dir / "stats.json")
    if not d:
        return None, None, None
    rows = [r for r in d['per_w'] if r.get('delta') is not None]
    w = [r['W'] for r in rows]
    dg = [r['delta'] for r in rows]
    g = [r['mean'] for r in rows]
    win = d["window"]
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    uncertainty_rows=(d.get('uncertainty') or {}).get('rows') or []
    if uncertainty_rows and len(uncertainty_rows)==len(rows):
        intervals=np.asarray([r['delta_interval'] for r in uncertainty_rows])
        # Draw percentile endpoints directly; observed estimate can lie outside percentile CI.
        ax.vlines(w,intervals[:,0],intervals[:,1],color='C0',lw=1,alpha=.8,
                  label='bootstrap sampling interval')
    ax.plot(w, dg, "o-", ms=4, label=r"$\Delta G$ (main ensemble)")
    big = _size_curves(ctx)[1:]
    for r in big:
        ax.plot(r["W"], r["delta"], "s--", ms=3, lw=1, alpha=0.85, label=r["label"])
    ax.axvspan(min(win), max(win), color="0.85", zorder=0, label="registered window")
    p = d["plateau"]
    if p.get("expect"):
        ax.axhline(p["expect"], ls="--", lw=1, color="C3",
                   label=f"RMT expect {p['expect']:.3f}")
    ax.axhline(p["delta_mean"], ls=":", lw=1, color="C0",
               label=f"window mean {p['delta_mean']:.3f}")
    ax.set_xlabel(_w_label(ctx))
    ax.set_ylabel(r"$\Delta G$ $(e^2/h)$")
    ax.set_title("Delta G vs W" + ("  (dashed: larger L)" if big else ""), fontsize=10)
    ax.legend(frameon=False, fontsize=7)
    a = _save(fig, ctx, "dG_vs_W.png")

    fig, ax = plt.subplots(figsize=(4.6, 4.0))
    ax.plot(g, dg, "o-", ms=4, label="main ensemble")
    for x, y, W in zip(g, dg, w):
        if min(win) - 1e-9 <= W <= max(win) + 1e-9:
            ax.plot([x], [y], "s", ms=7, mfc="none", mec="C3")
    for r in big:
        ax.plot(r["mean"], r["delta"], "x--", ms=4, lw=1, alpha=0.85, label=r["label"])
    ax.set_xlabel(r"$\langle G\rangle$ $(e^2/h)$")
    ax.set_ylabel(r"$\Delta G$ $(e^2/h)$")
    ax.set_title("plateau check (squares: registered window)", fontsize=10)
    if big:
        ax.legend(frameon=False, fontsize=7)
    b = _save(fig, ctx, "dG_vs_G.png")
    var_name=None
    if d.get('platform'):
        v=np.asarray([r['var'] for r in rows],dtype=float)
        vrows=(d.get('uncertainty') or {}).get('rows') or []
        fig,ax=plt.subplots(figsize=(5.2,3.6))
        if vrows and len(vrows)==len(rows):
            intervals=np.asarray([r['variance_interval'] for r in vrows])
            ax.vlines(w,intervals[:,0],intervals[:,1],color='C2',lw=1,label='bootstrap sampling interval')
        ax.plot(w,v,'o-',color='C2',ms=4,label=r'$Var(G)$')
        ax.axvspan(min(win),max(win),color='0.85',zorder=0,label='registered window')
        q=d['platform'];ax.axhline(q['variance_mean'],ls=':',color='C2',label=f"window mean {q['variance_mean']:.4g}")
        ax.set_xlabel(_w_label(ctx));ax.set_ylabel(r'$Var(G)$ $(e^2/h)^2$')
        ax.set_title('UCF variance plateau vs disorder strength')
        ax.legend(frameon=False,fontsize=7)
        var_name=_save(fig,ctx,'varG_vs_W.png')
    return a, b, var_name


def wigner(ctx):
    d = jload(ctx.results_dir / "wigner.json")
    if not d:
        return None
    fig, ax = plt.subplots(figsize=(4.6, 3.8))
    ax.bar(d["hist"]["s"], d["hist"]["p"], width=0.045, alpha=0.5, label="data")
    for b, style in (("1", "-"), ("2", "--"), ("4", ":")):
        ax.plot(d["grid"], d["curves"][b], style, lw=1.2, label=f"WD beta={b}")
    ax.set_xlabel("s (mean spacing 1)")
    ax.set_ylabel("P(s)")
    ax.set_xlim(0, 4)
    ax.set_title(f"best beta={d['best_beta']} (declared {d['declared_beta']})", fontsize=9)
    ax.legend(frameon=False, fontsize=7)
    return _save(fig, ctx, "wigner_ps.png")


def scaling(ctx):
    d = jload(ctx.results_dir / "scaling.json")
    if not d:
        return None
    ws = d.get("w") or []
    variance=(d.get('internal_convergence') or {}).get('metric')=='variance_G'
    value='var' if variance else 'delta'
    fig, ax = plt.subplots(figsize=(6.6, 4.1))
    for r in d['rows']:
        pw = [q for q in (r.get('per_w') or []) if q.get(value) is not None]
        if ws and pw:
            line, = ax.plot([q['W'] for q in pw], [q[value] for q in pw], 'o-',
                            ms=3, label='computed ' + r['label'])
            curves = (d.get('paper_curve') or {}).get('curves', [])
            paper = next((c for c in curves if c['label'] == r['label']), None)
            if paper and paper.get('points'):
                ax.plot([p['W'] for p in paper['points']],
                        [p['paper_delta_G']**2 if variance else p['paper_delta_G'] for p in paper['points']],
                        'x--', color=line.get_color(), ms=4, lw=1,
                        label='paper numerical ' + r['label'])
    ax.set_xlabel('W (disorder strength)')
    ax.set_ylabel(r'$Var(G)$ $(e^2/h)^2$' if variance else r'$\Delta G$ $(e^2/h)$')
    ax.set_ylim(bottom=0)
    ax.set_title('Internal fixed-shape size convergence (paper curves optional)')
    if ws:
        ax.legend(frameon=False, fontsize=7, ncol=2)
    fig.tight_layout()
    return _save(fig, ctx, "scaling.png")


def fermi(ctx, data=None):
    """DOS(E) from results/fermi.json (the k-grid DOS, not a smoothed sketch)."""
    d = data or jload(ctx.results_dir / "fermi.json")
    if not d or not d.get("grid") or not _fresh(ctx, d, "fermi"):
        return None
    E = np.asarray(d["grid"]["E"])
    dos = np.asarray(d["grid"]["dos"])
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    ax.plot(E, dos, lw=1.2, label="DOS")
    ax.axvline(d["EF"], color="k", ls="--", lw=1.0, label=f"EF={d['EF']}")
    for edge in (d["band_min"], d["band_max"]):
        ax.axvline(edge, color="0.6", ls=":", lw=0.8)
    ax.set_xlabel("E")
    ax.set_ylabel("DOS (arb.)")
    ttl = f"dos(EF)={d['dos_EF']:.3g}, sheets={d['n_sheets']}"
    if d.get("anisotropy") is not None:
        ttl += f", anis={d['anisotropy']:.2f}"
    ax.set_title(ttl, fontsize=9)
    ax.legend(frameon=False, fontsize=7)
    return _save(fig, ctx, "dos.png")


def localization(ctx):
    """xi(W) on a log axis: the transfer-matrix answer is 1/mean(gamma), not mean(xi)."""
    d = jload(ctx.results_dir / "localization.json")
    if not d or not d.get("rows") or not _fresh(ctx, d, "localization"):
        return None
    rows = [r for r in d["rows"] if r.get("xi_min_sites")]
    if not rows:
        return None
    W = [r["W"] for r in rows]
    xi = np.asarray([r["xi_min_sites"] for r in rows])
    fig, ax = plt.subplots(figsize=(4.8, 3.4))
    ax.loglog(W, xi, "o-")
    ax.set_xlabel("W")
    ax.set_ylabel(r"$\xi$ (sites)")
    for r in rows:
        ax.annotate(f"L/xi={r['L_over_xi']:.2f}", (r["W"], r["xi_min_sites"]),
                    fontsize=6, xytext=(3, 3), textcoords="offset points")
    ax.set_title("localization length (1/mean gamma)", fontsize=9)
    return _save(fig, ctx, "localization.png")


def scan(ctx):
    """<G> and dG along the first declared axis, one panel per axis value."""
    d = jload(ctx.results_dir / "scan.json")
    if not d or not d.get("points") or not _fresh(ctx, d, "scan"):
        return None
    axes = d.get("axes") or []
    if not axes:
        return None
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    for p in d["points"]:
        if not p.get("complete"):
            continue
        ws = sorted(float(k) for k in p["G"])
        g = [float(np.mean(p["G"][f"{w:.6f}"])) for w in ws]
        label = ", ".join(f"{a['name']}={p['axes'][a['name']]}" for a in axes)
        ax.plot(ws, g, "o-", ms=3, label=label)
    ax.set_xlabel("W")
    ax.set_ylabel(r"$\langle G\rangle$ $(e^2/h)$")
    ax.legend(frameon=False, fontsize=6)
    ax.set_title("axis scan: " + ", ".join(a["name"] for a in axes), fontsize=9)
    return _save(fig, ctx, "scan.png")


def subbands(ctx):
    """E_n(k_parallel) of the quasi-1D strip, with the Fermi levels marked."""
    d = jload(ctx.results_dir / "wire.json")
    if not d or not d.get("bands_E") or not _fresh(ctx, d, "wire"):
        return None
    ks = np.asarray(d["bands_k"], dtype=float)
    E = np.asarray(d["bands_E"], dtype=float)          # (nk, N)
    lo, hi = d["window"]
    fig, ax = plt.subplots(figsize=(6.0, 3.8))
    for n in range(E.shape[1]):
        ax.plot(ks, E[:, n], lw=0.7, color="C0", alpha=0.75)
    for i, lv in enumerate(d.get("ef_levels") or []):
        ax.axhline(lv["E"], color=f"C{i + 1}", ls="--", lw=1.1,
                   label=f"{lv['label']} = {lv['E']:.3g}  ({lv['n_channels']} ch)")
    ax.axhline(d["EF"], color="k", ls=":", lw=1.0,
               label=f"E_F = {d['EF']:.3g}  ({d['n_channels_at_EF']} ch)")
    ax.set_ylim(lo, hi)
    ax.set_xlim(float(ks.min()), float(ks.max()))
    ax.set_xlabel(r"$k_\parallel a$")
    ax.set_ylabel("E (model units)")
    ax.set_title(f"准一维子能带：{d['geometry']['label']}，g={d['g']}")
    ax.legend(frameon=False, fontsize=6.5, loc="upper left")
    return _save(fig, ctx, "subbands.png")


def quantized_conductance(ctx):
    """G(E_F) at W=0: ballistic, aligned leads -- the conductance staircase."""
    d = jload(ctx.results_dir / "wire.json")
    if not d or not d.get("G") or not _fresh(ctx, d, "wire"):
        return None
    E = np.asarray(d["energies"], dtype=float)
    ch = np.asarray(d["G"], dtype=float)            # G is already in units of G0 (= g*T)
    fig, ax = plt.subplots(figsize=(6.0, 3.8))
    auxiliary = bool((d.get('validation') or {}).get('auxiliary'))
    ax.step(E, ch, where='post', color='C0', lw=1.5,
            label='Matched-lead auxiliary G(E)' if auxiliary else 'Matched-device G(E)')
    counts = d.get('mode_counts') or []
    if len(counts) == len(E):
        ax.step(E, d['g'] * np.asarray(counts), where='post', color='0.25',
                ls=':', lw=1, label='Independent strip mode count: g N(E)')
    contact = d.get('contact_curve') or {}
    if auxiliary and contact.get('G'):
        ax.plot(contact['energies'], contact['G'], color='C3', lw=1,
                label='Actual paper contact (lead EF fixed; not quantised)')
    for b in (d.get("clusters") or []):
        ax.axvline(b, color="0.85", ls=":", lw=0.6, zorder=0)
    for i, lv in enumerate(d.get("ef_levels") or []):
        ax.axvline(lv["E"], color=f"C{i + 1}", ls="--", lw=1.0)
        ax.annotate(lv["label"], (lv["E"], 0.02), xycoords=("data", "axes fraction"),
                    rotation=90, fontsize=7, color=f"C{i + 1}", va="bottom", ha="right")
    ax.axvline(d["EF"], color="k", ls=":", lw=1.0,
               label=f"E_F = {d['EF']:.3g}  ({d['n_channels_at_EF']} ch)")
    ax.set_xlabel("E_F (model units)")
    ax.set_ylabel(r"$G$ $(e^2/h)$")
    ax.set_title("测试电导量子化")
    ax.text(0.975, 0.06, ('Auxiliary matched leads; not the paper contact\n' if auxiliary else '')
            + 'W = 0 (clean), ballistic, aligned leads\n'
            + f"one channel = g e^2/h = {d['g']:g} e^2/h",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=7,
            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="0.7", alpha=0.85))
    ax.legend(frameon=False, fontsize=7, loc='upper left')
    return _save(fig, ctx, 'quantized_conductance.png')


# Source-backed output contract. Missing computations are explicit; no placeholder
# plot is manufactured to make the delivery checklist appear complete.
FIGURE_SOURCES = {
    'te_clean.png': 'te.json', 'G_vs_W.png': 'ensemble.json',
    'dG_vs_W.png': 'stats.json', 'dG_vs_G.png': 'stats.json',
    'varG_vs_W.png':'stats.json',
    'wigner_ps.png': 'wigner.json', 'scaling.png': 'scaling.json',
    'dos.png': 'fermi.json', 'localization.png': 'localization.json',
    'scan.png': 'scan.json', 'subbands.png': 'wire.json',
    'quantized_conductance.png': 'wire.json',
}


def figure_inventory(ctx):
    import spec as S
    sp = S.load(ctx.root)
    targets = sp.get('targets') or {}
    entries = []
    for name, source in FIGURE_SOURCES.items():
        data = jload(ctx.results_dir / source, {}) or {}
        enabled, reason = True, ''
        if source in ('fermi.json', 'localization.json'):
            enabled = bool((targets.get('fermi' if source == 'fermi.json' else 'localization') or {}).get('enabled')) or bool(data)
            reason = 'optional analysis disabled and no result exists'
        elif source == 'scan.json':
            enabled = bool((jload(ctx.spec('axes.json'), {}) or {}).get('axes')) or bool(data)
            reason = 'no scan axes declared and no result exists'
        elif name == 'varG_vs_W.png':
            task0=jload(ctx.spec('task.json'),{}) or {}
            enabled=(task0.get('status')=='ready' and task0.get('mode')=='ucf' and
                     (task0.get('study') or {}).get('objective')=='ucf_platform') or bool(data.get('platform'))
            reason='variance platform objective not requested'
        elif source == 'scaling.json':
            sizes = jload(ctx.spec('sizes.json'), {}) or {}
            import task_contract
            task = task_contract.load(ctx)
            enabled = (bool(data) or (isinstance(task, dict) and task.get('status') == 'ready'
                       and task.get('mode') in task_contract.MEASURING_MODES))
            reason = 'mandatory internal size study is missing or not yet calculated'
        elif source == 'wire.json':
            enabled = bool((targets.get('wire') or {}).get('enabled', True))
            nambu = bool(((sp.get('basis') or {}).get('factors') or {}).get('nambu'))
            if name == 'quantized_conductance.png' and nambu:
                enabled = False
                reason = 'BdG normal-state staircase is not applicable; V1 validates Andreev conductance'
            else:
                reason = 'wire analysis explicitly disabled'
        elif source == 'te.json':
            enabled = bool(data) or 'T_steps' in (targets.get('deliverables') or [])
            reason = 'optional clean energy sweep not requested and no result exists'
        # A frozen task determines requested work; existing source data still
        # requires its standard figure even when it came from extra diagnostics.
        import task_contract
        task = task_contract.load(ctx)
        if isinstance(task, dict) and task.get('status') == 'ready' and task.get('mode') in task_contract.MODE_FILES:
            requested = set(task_contract.MODE_FILES[task['mode']] + task.get('deliverables', []))
            if task['mode']=='ucf' and __import__('study').platform(ctx):
                requested.add('figures/varG_vs_W.png')
            if not data and 'figures/' + name not in requested:
                enabled, reason = False, 'outside declared task mode; no result exists'
            elif 'figures/' + name in requested:
                enabled, reason = True, 'explicit task deliverable'
        # A normal wire analysis always delivers both subbands and staircase,
        # including a separate-contact CASE's matched auxiliary. Old NA data
        # does not mean usable conductance data exists.
        if source == 'wire.json' and bool((targets.get('wire') or {}).get('enabled', True)):
            if name == 'subbands.png' or not bool(((sp.get('basis') or {}).get('factors') or {}).get('nambu')):
                enabled = True
        available = bool(data)
        if name == 'quantized_conductance.png' and enabled:
            available = bool(data.get('energies')) and bool(data.get('G'))
        required = enabled
        status = 'PENDING' if enabled and available else ('MISSING_DATA' if enabled else 'NOT_REQUESTED')
        sources = ['spec/model.yaml', 'results/' + source]
        if name in ('G_vs_W.png', 'dG_vs_W.png', 'dG_vs_G.png','varG_vs_W.png') and (ctx.results_dir / 'scaling.json').exists():
            sources.append('results/scaling.json')
        entries.append({'file': name, 'sources': sources, 'required': required,
                        'data_available': available, 'status': status,
                        'reason': ('source available: render and verify' if available and enabled else
                                   ('missing usable results/' + source if enabled else reason))})
    return entries


def check_figures(ctx):
    """Recheck image bytes and data/code provenance, including --no-figures runs."""
    manifest = jload(ctx.reports_dir / 'figures.json', {}) or {}
    recorded = {i['file']: i for i in manifest.get('inventory', [])}
    items, errors = [], []
    # Delivery contract: one standard figure per PNG, exact filenames. A montage or
    # contact sheet dropped next to them is an unregistered figure, not a shortcut.
    if ctx.figures_dir.is_dir():
        for path in sorted(ctx.figures_dir.glob('*.png')):
            if path.name not in FIGURE_SOURCES:
                errors.append(path.name + ': unregistered figure file (standard figures are '
                              'one plot per PNG with the listed names; no montages/composites)')
    for expected in figure_inventory(ctx):
        item = dict(expected)
        if item['required'] and item['data_available']:
            path = ctx.figures_dir / item['file']
            old = recorded.get(item['file'], {})
            problems = []
            if not path.is_file():
                problems.append('missing image')
            else:
                if old.get('image_sha256') != sha_file(path):
                    problems.append('image missing from manifest or bytes changed')
                try:
                    image = plt.imread(path)
                    if image.ndim < 2 or min(image.shape[:2]) < 32 or float(np.nanstd(image)) < 1e-4:
                        problems.append('empty or invalid image')
                except Exception:
                    problems.append('unreadable PNG')
            if manifest.get('plot_code_sha256') != sha_file(__file__):
                problems.append('plot code changed: regenerate')
            for source in item['sources']:
                if (old.get('source_sha256') or {}).get(source) != sha_file(ctx.root / source):
                    problems.append('source changed or not recorded: ' + source)
            item['status'] = 'FAIL' if problems else 'PASS'
            item['reason'] = '; '.join(problems) if problems else 'PNG and source/code hashes verified'
            errors.extend(item['file'] + ': ' + p for p in problems)
        items.append(item)
    return {'status': 'FAIL' if errors else 'PASS', 'errors': errors,
            'missing_data': [i['file'] for i in items if i['status'] == 'MISSING_DATA'],
            'items': items}


def all_figures(ctx):
    FIGS.clear()
    out = {"te": te(ctx), "g_vs_w": g_vs_w(ctx)}
    a, b, variance = dg_vs_w_and_g(ctx)
    out.update(dG_vs_W=a, dG_vs_G=b, varG_vs_W=variance, wigner=wigner(ctx), scaling=scaling(ctx),
               fermi=fermi(ctx), localization=localization(ctx), scan=scan(ctx),
               subbands=subbands(ctx), quantized_conductance=quantized_conductance(ctx))
    ctx.log(f"figures: {', '.join(FIGS) if FIGS else 'none'}", tag="[plots] ")
    entries = figure_inventory(ctx)
    for item in entries:
        path = ctx.figures_dir / item['file']
        if item['required'] and item['data_available'] and item['file'] in FIGS:
            item['status'] = 'WRITTEN'
            item['image_sha256'] = sha_file(path)
            item['source_sha256'] = {name: sha_file(ctx.root / name) for name in item['sources']}
    return {'figures': list(FIGS), 'written': out, 'inventory': entries,
            'plot_code_sha256': sha_file(__file__)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None)
    ap.add_argument('--check', action='store_true', help='verify existing images and source/code hashes')
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    if not a.check:
        res = all_figures(ctx)
        jdump(ctx.reports_dir / 'figures.json', res)
        print("figures: " + (", ".join(res["figures"]) or "none"))
    check = check_figures(ctx)
    jdump(ctx.reports_dir / 'figure_check.json', check)
    print('figure delivery: ' + check['status'])
    return 1 if check['status'] == 'FAIL' else 0


if __name__ == "__main__":
    raise SystemExit(main())
