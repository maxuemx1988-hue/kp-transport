#!/usr/bin/env python3
"""RSI × kp-transport 汇报站点生成器（只读）。

扫描 CASE，对每个 CASE 现跑当前 skill 的 `audit.py --json --no-write`，读取 results/、
ledger 迭代事件与 RSI 资产，产出 out/data.json 与静态 HTML。绝不写回 CASE 或 skill。

发现规则：`~/RSI/cases/*` 全部自动纳入；`~/ucf/<doi>/cases/**` 中带 v1.3.0 task 契约
（`spec/task.json`）的分支自动纳入；`archive/` 等目录跳过。历史无契约的 `~/ucf` CASE
由 `tasks.yaml` 显式选择。CASE id 由路径派生（去裸 `cases` 段，用 `__` 连接），因此
`.../cases/weyl-A2` 与 `.../cases/rsi-v13/weyl-A2` 不会互相覆盖；id 冲突直接非零退出。

    python3 ~/RSI/site/build.py            # 重建
    python3 ~/RSI/site/build.py --data     # 只打印 data.json
    python3 ~/RSI/site/build.py --check    # 构建 + 门禁校验（S1-S4）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
RSI = HOME / "RSI"
SITE = RSI / "site"
OUT = SITE / "out"
SKILL = HOME / ".pi/agent/skills/kp-transport"
SKILL_SCRIPTS = SKILL / "scripts"
RSI_ASSETS = RSI / "kp-transport"

TOKEN = re.compile(r"-?\d+\.\d+(?:[eE][-+]?\d+)?")

UCF = HOME / "ucf"
# 路径中带任一成分即不参与自动发现（归档/缓存/版本库）。
SKIP_PARTS = {"archive", ".git", "__pycache__", "node_modules", ".pytest_cache", ".mypy_cache"}


def _has_case(p: Path) -> bool:
    return (p / "spec/model.yaml").is_file()


def _skipped(p: Path) -> bool:
    return any(part in SKIP_PARTS for part in p.parts)


def case_id(case: Path) -> str:
    """稳定且唯一的 CASE id：相对 ~/RSI/cases 或 ~/ucf 的路径，去掉裸 `cases` 段。

    顶层 CASE 保持旧 id（basename），例如 `liu2014-agNR-v5`、`prb111-separate-leads`；
    DOI 项目下的分支得到 `<project>__<branch>`，因此旧 `.../cases/weyl-A2` 与新
    `.../cases/rsi-v13/weyl-A2` 不再互相覆盖（资产目录与页面文件名同用此 id）。
    """
    case = case.resolve()
    for base in ((RSI / "cases").resolve(), UCF.resolve()):
        try:
            rel = case.relative_to(base)
        except ValueError:
            continue
        parts = [p for p in rel.parts if p != "cases"]
        if parts:
            return "__".join(parts)
    return case.name


def discover_auto():
    """自动纳入：~/RSI/cases/* 全部；~/ucf/<doi>/cases/** 中带 v1.3.0 task
    契约（spec/task.json）的分支。历史无契约的 ~/ucf CASE 仍由 tasks.yaml 显式选择。"""
    found = []
    base = RSI / "cases"
    if base.is_dir():
        for d in sorted(base.iterdir()):
            if d.is_dir() and not _skipped(d) and _has_case(d):
                found.append(d.resolve())
    if UCF.is_dir():
        for spec in sorted(UCF.glob("*/cases/**/spec/model.yaml")):
            case = spec.parent.parent.resolve()
            if _skipped(case) or not (spec.parent / "task.json").is_file():
                continue
            found.append(case)
    seen, out = set(), []
    for c in found:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def discover_legacy():
    """~/ucf/<doi>/cases/** 下没有 task 契约的历史 CASE（不自动纳入，仅提示显式登记）。"""
    out = []
    if UCF.is_dir():
        for spec in sorted(UCF.glob("*/cases/**/spec/model.yaml")):
            case = spec.parent.parent.resolve()
            if _skipped(case) or (spec.parent / "task.json").is_file():
                continue
            out.append(case)
    return out


class Registry:
    """页面里的每个数字都必须登记来源；渲染后反查，凑不上即构建失败。"""

    def __init__(self):
        self.items = []

    def num(self, value, fmt=".4f", source=""):
        if value is None:
            return "--"
        text = format(float(value), fmt)
        self.items.append({"text": text, "value": float(value), "source": source})
        return text

    def raw(self, text, source=""):
        self.items.append({"text": text, "value": None, "source": source})
        return text


def jload(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def jlines(path):
    out = []
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
    except (OSError, json.JSONDecodeError):
        pass
    return out


def _run(cmd, cwd=None, timeout=120):
    try:
        p = subprocess.run(cmd, cwd=cwd, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, "", f"{type(exc).__name__}: {exc}"


def audit(case: Path):
    """当前 skill 的实时 audit；返回 None 表示无法读取。"""
    rc, out, err = _run([sys.executable, str(SKILL_SCRIPTS / "audit.py"),
                         "--root", str(case), "--json", "--no-write"], timeout=180)
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return {"error": (err or "audit 无 JSON 输出").strip()[-400:], "counts": {}, "gates": []}
    data["_rc"] = rc
    return data


def skill_facts():
    rc, out, err = _run([sys.executable, str(SKILL_SCRIPTS / "facts.py"), "--json"], timeout=60)
    return jload_text(out) or {}


def jload_text(text):
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


def load_listed():
    """tasks.yaml：人工标注层（标题/分组/系列/角色/标签/备注），可指向任何 CASE。"""
    listed, order = {}, []
    path = SITE / "tasks.yaml"
    if path.is_file():
        import yaml
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for item in data.get("tasks", []):
            case = Path(os.path.expanduser(str(item["case"]))).resolve()
            listed[case] = item
            order.append(case)
    return listed, order


def project_dir(case: Path):
    """~/ucf/<doi>/cases/[<sub>/]<branch> 的 <doi> 项目目录；其它（如 ~/RSI/cases/<id>）返回 None。"""
    p = case
    while p.name and p.name != "cases":
        p = p.parent
    if p.name != "cases" or p.parent.parent.name != "ucf":
        return None
    return p.parent


def load_tasks():
    """标注层 + 自动发现层；显式标注永远优先于默认元数据。

    自动发现的分支若与已标注 CASE 同处一个 DOI 项目目录，默认继承那条标注的 series：
    同一篇论文的多个版本落进同一张卡（只展开最接近正确的一版），不再单独开“自动发现”卡；
    项目目录里没有已标注 series 时，用 DOI 目录名兜底。
    """
    listed, order = load_listed()
    series_of = {}
    for case, meta in listed.items():
        proj = project_dir(case)
        if proj is not None and meta.get("series"):
            series_of[proj] = meta["series"]
    for case in discover_auto():
        if case in listed:
            continue
        meta = {"case": str(case), "group": "自动发现", "kind": "kp-to-tb"}
        proj = project_dir(case)
        if proj is not None:
            meta["series"] = series_of.get(proj) or proj.name
        listed[case] = meta
        order.append(case)
    tasks = []
    for case in order:
        if _has_case(case):
            tasks.append((case, listed[case]))
    return tasks


def discover_untracked():
    """自动发现层里、tasks.yaml 未显式标注的 CASE（会纳入，但用默认元数据）。"""
    listed, _ = load_listed()
    return [c for c in discover_auto() if c not in listed]


CSS = """
/* ===== 令牌：冷灰墨中性阶 + 语义四态；无装饰强调色 ===== */
:root{
 --bg:#F7F8FA;--surface:#FFFFFF;--surface-2:#EFF1F5;--surface-3:#E4E8EF;
 --ink:#17181A;--ink-2:#4B515E;--ink-3:#7D8493;
 --hairline:rgba(23,24,26,.10);--hairline-2:rgba(23,24,26,.055);--hairline-strong:rgba(23,24,26,.18);
 --pass:#1F6F45;--fail:#A82222;--warn:#8A5A0B;--na:#7D8493;
 --radius:12px;--radius-lg:16px;--radius-sm:8px;--radius-xs:4px;
 --shadow:0 1px 2px rgba(23,24,26,.05);
 --shadow-overlay:0 1px 2px rgba(23,24,26,.05),0 16px 40px rgba(23,24,26,.08);
 --font-body:"Fira Sans",-apple-system,BlinkMacSystemFont,"Noto Sans SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif;
 --font-mono:"Fira Code",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
 --sp-1:4px;--sp-2:8px;--sp-3:12px;--sp-4:16px;--sp-5:20px;--sp-6:24px;--sp-8:32px;--sp-10:40px;--sp-12:48px;
 --t-11:11px;--t-12:12px;--t-13:13px;--t-15:15px;--t-17:17px;--t-20:20px;--t-26:26px;--t-34:34px;
 --dur-1:.12s;--dur-2:.2s;--ease:cubic-bezier(.2,.7,.3,1)
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--font-body);
 font-size:var(--t-15);line-height:1.65;-webkit-font-smoothing:antialiased;counter-reset:sec}
:focus-visible{outline:2px solid var(--ink);outline-offset:2px;border-radius:var(--radius-xs)}
@media(prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
a{color:var(--ink);text-decoration:none;border-bottom:1px solid var(--hairline);
 transition:border-color var(--dur-1) var(--ease),color var(--dur-1) var(--ease)}
a:hover{border-bottom-color:var(--ink);color:var(--ink)}
code{font-family:var(--font-mono);font-size:.92em;background:var(--surface-2);
 padding:1px 5px;border-radius:var(--radius-xs);color:var(--ink-2)}
.wrap{max-width:1120px;margin:0 auto;padding:var(--sp-8) var(--sp-6) 96px}

/* nav */
.nav{display:flex;align-items:center;gap:var(--sp-6);padding:0 0 var(--sp-8);
 font-size:var(--t-13);color:var(--ink-3);border-bottom:1px solid var(--hairline-2);margin-bottom:var(--sp-10)}
.nav a{color:var(--ink-2);border-bottom:0}
.nav a:hover{color:var(--ink)}
.nav .brand{font-family:var(--font-mono);font-size:var(--t-12);color:var(--ink);letter-spacing:0}
.nav .spacer{flex:1}
.nav .mode{font-family:var(--font-mono);font-size:var(--t-11);color:var(--ink-3)}

/* masthead：安静的一整块，不用渐变卡 */
.hero{padding:0 0 var(--sp-10)}
.kicker{display:block;font-family:var(--font-mono);font-size:var(--t-11);
 letter-spacing:0;color:var(--ink-3);margin-bottom:var(--sp-4)}
.hero h1{font-size:var(--t-34);line-height:1.25;letter-spacing:0;margin:0 0 var(--sp-4);font-weight:500;max-width:24em}
.hero .lede{color:var(--ink-2);font-size:var(--t-17);line-height:1.7;margin:0 0 var(--sp-3);max-width:68ch;font-weight:400}
.hero .sub{color:var(--ink-3);font-size:var(--t-13);margin:0;max-width:76ch}

/* 数据链：全站唯一的“时刻”，用真实 CASE 计数 */
.chain{background:var(--surface);border:1px solid var(--hairline);border-radius:var(--radius-lg);
 padding:var(--sp-6) var(--sp-6) var(--sp-5);margin-bottom:var(--sp-10)}
.chain-head{display:flex;justify-content:space-between;gap:var(--sp-4);
 align-items:baseline;margin-bottom:var(--sp-5)}
.chain-head .kicker{margin:0}
.chain-legend{font-family:var(--font-mono);font-size:var(--t-11);color:var(--ink-3)}
.chain-step{display:grid;grid-template-columns:minmax(11em,15em) 1fr 5.5em;
 align-items:center;gap:var(--sp-4);padding:7px 0;border-top:1px solid var(--hairline-2)}
.chain-step:first-of-type{border-top:0}
.chain-name{font-size:var(--t-13);color:var(--ink-2)}
.chain-track{position:relative;height:10px;border-radius:var(--radius-xs);background:var(--surface-2);
 overflow:hidden}
.chain-track::after{content:"";position:absolute;inset:0;
 background:repeating-linear-gradient(to right,transparent 0 23px,var(--hairline) 23px 24px)}
.chain-fill{position:absolute;top:0;bottom:0;left:0;background:var(--ink);border-radius:var(--radius-xs) 0 0 var(--radius-xs)}
.chain-count{font-family:var(--font-mono);font-size:var(--t-12);color:var(--ink);
 font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap}
.chain-count .of{color:var(--ink-3)}

/* 读数行：宽度有节奏，不再是等高卡墙 */
.readouts{display:grid;grid-template-columns:repeat(12,1fr);gap:var(--sp-4);align-items:baseline;
 border-top:1px solid var(--hairline);border-bottom:1px solid var(--hairline);padding:var(--sp-5) 0}
.readout{grid-column:span 2;min-width:0}
.readout.wide{grid-column:span 4}
.readout .l{display:block;font-size:var(--t-11);color:var(--ink-3);margin-bottom:6px}
.readout b{display:block;font-family:var(--font-mono);font-weight:500;font-size:var(--t-26);
 line-height:1.2;color:var(--ink);font-variant-numeric:tabular-nums;letter-spacing:0;white-space:nowrap}
.readout b .u{font-size:var(--t-13);color:var(--ink-3);margin-left:4px}
.readout .l2{display:block;font-size:var(--t-11);color:var(--ink-3);margin-top:6px;
 font-family:var(--font-mono);font-variant-numeric:tabular-nums}
.readout b.fail{color:var(--fail)}.readout b.warn{color:var(--warn)}

/* 门禁构成条：仪表读数 */
.bar{display:flex;height:8px;border-radius:var(--radius-xs);overflow:hidden;background:var(--surface-2);margin:var(--sp-3) 0 var(--sp-2)}
.bar .seg{display:block;height:100%}
.seg.pass{background:var(--pass)}.seg.fail{background:var(--fail)}
.seg.warn{background:var(--warn)}.seg.na{background:var(--surface-3)}.seg.env{background:var(--fail)}
.bar-legend{display:flex;flex-wrap:wrap;gap:var(--sp-4);font-family:var(--font-mono);
 font-size:var(--t-12);font-variant-numeric:tabular-nums}
/* sections */
h2{counter-increment:sec;display:flex;align-items:baseline;gap:var(--sp-3);font-size:var(--t-20);
 font-weight:500;letter-spacing:0;color:var(--ink);margin:var(--sp-12) 0 var(--sp-5);
 padding-bottom:var(--sp-3);border-bottom:1px solid var(--hairline)}
h2::before{content:"0" counter(sec);font-family:var(--font-mono);font-size:var(--t-11);
 color:var(--ink-3);font-weight:400}
h3{font-size:var(--t-17);font-weight:500;margin:var(--sp-8) 0 var(--sp-3);color:var(--ink)}
h4{font-size:var(--t-12);margin:0 0 var(--sp-4);color:var(--ink-3);font-weight:400;letter-spacing:0}
.sub{color:var(--ink-3);font-size:var(--t-13);margin:5px 0}
.narr{font-size:var(--t-13);color:var(--ink-2);margin:var(--sp-3) 0;line-height:1.7}
.narr .k,.line .k{display:inline-block;min-width:4.4em;font-family:var(--font-mono);
 font-size:var(--t-11);color:var(--ink-3);letter-spacing:0}
.line{font-size:var(--t-13);margin:6px 0;line-height:1.7;color:var(--ink-2)}
.mono{font-family:var(--font-mono);font-size:var(--t-12);font-variant-numeric:tabular-nums}
.tight{margin:var(--sp-3) 0 var(--sp-5);padding-left:20px}.tight li{margin:5px 0}
.tight li .sub{margin-left:6px}
.note{background:var(--surface-2);border:1px solid var(--hairline);border-left:2px solid var(--warn);
 border-radius:var(--radius-sm);padding:var(--sp-3) var(--sp-4);font-size:var(--t-13);color:var(--ink-2)}

/* tasks */
.tasks{display:flex;flex-direction:column;gap:var(--sp-5)}
.task{background:var(--surface);border:1px solid var(--hairline);border-radius:var(--radius-lg);
 padding:var(--sp-6);transition:border-color var(--dur-2) var(--ease)}
.task:hover{border-color:var(--hairline-strong, rgba(23,24,26,.18))}
.task .thead{display:flex;justify-content:space-between;gap:var(--sp-5);align-items:flex-start;
 flex-wrap:wrap;border-bottom:1px solid var(--hairline-2);padding-bottom:var(--sp-4);margin-bottom:var(--sp-5)}
.task .t{font-size:var(--t-17);font-weight:500;color:var(--ink);border-bottom:0}
.task .t:hover{color:var(--ink-2)}
.chips{display:flex;flex-wrap:wrap;gap:var(--sp-3);align-items:baseline}
.tag{display:inline-block;border:1px solid var(--hairline);background:transparent;
 border-radius:var(--radius-xs);padding:1px 6px;font-size:var(--t-11);color:var(--ink-3);font-family:var(--font-mono)}

/* 语义四态：页面里唯一的彩色 */
.PASS{color:var(--pass)}.FAIL{color:var(--fail)}.INCOMPLETE{color:var(--warn)}
.NOT_APPLICABLE{color:var(--na)}.BLOCKED_ENV{color:var(--fail)}
.chips>span,.mono>.PASS,.mono>.FAIL,.mono>.INCOMPLETE,.mono>.NOT_APPLICABLE{
 font-family:var(--font-mono);font-size:var(--t-12);font-variant-numeric:tabular-nums}
/* 常见态安静，只有异常态带颜色 */
.chips>span.PASS,.chips>span.NOT_APPLICABLE{color:var(--ink-3)}
.gates{margin:var(--sp-5) 0 var(--sp-2)}
.metric-lab{font-size:var(--t-11);color:var(--ink-3);margin:var(--sp-4) 0 6px;font-family:var(--font-mono)}
td.PASS,td.FAIL,td.INCOMPLETE,td.NOT_APPLICABLE,td.BLOCKED_ENV{font-family:var(--font-mono);font-size:var(--t-12)}
td.active,td.accepted{color:var(--ink-2)}
td.unknown,td.candidate{color:var(--ink-3)}
td.rejected,td.reverted{color:var(--fail)}

/* columns */
.cols2{display:grid;grid-template-columns:1fr 1fr;gap:var(--sp-8);margin-top:var(--sp-5)}
@media(max-width:900px){.cols2{grid-template-columns:1fr;gap:var(--sp-6)}}

/* metric：标签在上、读数在下的仪表块 */
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));
 gap:var(--sp-5) var(--sp-6);margin:var(--sp-4) 0 var(--sp-5)}
.metric{min-width:0;border-top:1px solid var(--hairline);padding-top:var(--sp-3)}
.metric .l{display:block;color:var(--ink-3);font-size:var(--t-11);margin:0 0 4px}
.metric .v{display:block;font-family:var(--font-mono);font-size:var(--t-17);font-weight:500;
 line-height:1.3;color:var(--ink);font-variant-numeric:tabular-nums;
 white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.metric.good .v{color:var(--pass)}.metric.bad .v{color:var(--fail)}.metric.warn .v{color:var(--warn)}
/* tables：安静的表头，读数右对齐 */
table{border-collapse:collapse;width:100%;font-size:var(--t-13)}
th,td{border-bottom:1px solid var(--hairline-2);padding:8px 12px;text-align:left;vertical-align:top}
th{color:var(--ink-3);font-size:var(--t-12);font-weight:400;letter-spacing:0;
 border-bottom:1px solid var(--hairline)}
tr:last-child td{border-bottom:0}
tbody tr:hover td,table tr:hover td{background:var(--surface-2)}
td.num,th.num{text-align:right;font-family:var(--font-mono);font-variant-numeric:tabular-nums;white-space:nowrap}
td.na{color:var(--ink-3)}
tr.grouprow th{padding-top:var(--sp-5);border-bottom:1px solid var(--hairline-2);
 color:var(--ink);font-size:var(--t-12)}
td.mono{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:1px}

/* details */
details{border:1px solid var(--hairline);border-radius:var(--radius-sm);
 padding:var(--sp-3) var(--sp-4);margin-top:var(--sp-4);background:var(--surface-2)}
summary{cursor:pointer;font-size:var(--t-13);color:var(--ink-2)}
summary:hover{color:var(--ink)}
details[open] summary{margin-bottom:var(--sp-3)}
details table{margin-top:var(--sp-3);background:var(--surface);border-radius:var(--radius-xs)}

/* figures：图是这一页的主角，框住它，别动它 */
.figrow{display:grid;grid-template-columns:1fr 1fr;gap:var(--sp-5);margin-top:var(--sp-5)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:var(--sp-5)}
figure{margin:0}
img{width:100%;display:block;border:1px solid var(--hairline);border-radius:var(--radius-sm);
 background:var(--surface)}
figcaption{color:var(--ink-3);font-family:var(--font-mono);font-size:var(--t-11);margin-top:7px}
@media(max-width:768px){.figrow{grid-template-columns:1fr}}

/* footer band + history */
.tfoot{border-top:1px solid var(--hairline-2);margin-top:var(--sp-6);padding-top:var(--sp-4)}
.tfoot .narr{margin-top:0}
.hist{margin-top:var(--sp-5)}
.hist ul{margin:var(--sp-3) 0 0;padding:0;list-style:none}
.hist li{display:flex;justify-content:space-between;gap:var(--sp-4);flex-wrap:wrap;
 padding:8px 0;border-top:1px solid var(--hairline-2);font-size:var(--t-13)}
.hist li:first-child{border-top:0}
.hist li a{font-weight:400}
.hist li .sub{margin:0;text-align:right}
.hist>summary{font-size:var(--t-13);color:var(--ink-2)}
.hist[open]>summary{margin-bottom:var(--sp-3)}
/* 文件夹路径：放在标题下，方便对着文件系统核对 */
.path{display:block;font-family:var(--font-mono);font-size:var(--t-11);color:var(--ink-3);
 margin:3px 0 0;word-break:break-all;user-select:all}
.path-lg{font-size:var(--t-12);color:var(--ink-2);margin:0 0 var(--sp-2)}
.cur{font-family:var(--font-mono);font-size:var(--t-11);color:var(--ink-3);margin-left:var(--sp-3)}

/* responsive */
@media(max-width:768px){
 .wrap{padding:var(--sp-5) var(--sp-4) 72px}
 .nav{gap:var(--sp-4);margin-bottom:var(--sp-8)}
 .nav .mode{display:none}
 .hero h1{font-size:var(--t-20)}
 .chain-step{grid-template-columns:1fr 4.5em;row-gap:4px}
 .chain-name{grid-column:1/2}.chain-track{grid-column:1/2}.chain-count{grid-column:2/3;grid-row:1/3;align-self:center}
 .readout{grid-column:span 6}.readout.wide{grid-column:span 12}
 .task{padding:var(--sp-5)}
}
@media(prefers-color-scheme:dark){
 :root{--bg:#101214;--surface:#16181B;--surface-2:#1B1E22;--surface-3:#24282D;
  --ink:#E7E9EC;--ink-2:#AEB4BD;--ink-3:#79808B;
  --hairline:rgba(255,255,255,.12);--hairline-2:rgba(255,255,255,.06);
  --pass:#5CC08A;--fail:#E5837C;--warn:#D8A85C;--na:#79808B;
  --shadow:0 1px 2px rgba(0,0,0,.4);
  --shadow-overlay:0 1px 2px rgba(0,0,0,.4),0 16px 40px rgba(0,0,0,.5)}
 .chain-fill{background:var(--ink)}
 .note{border-left-color:var(--warn)}
}
"""


def _counts(gates):
    out = {}
    for g in gates:
        out[g.get("status", "?")] = out.get(g.get("status", "?"), 0) + 1
    return dict(sorted(out.items()))


def link_asset(root_for_links, case: Path, rel: str, name: str, cid: str | None = None):
    """把 CASE 内文件链接到 out/assets/<id>/，返回相对 href（http 与 file:// 均可用）。"""
    src = case / rel
    if not src.is_file():
        return None
    cid = cid or case_id(case)
    dest_dir = root_for_links.parent / "assets" / cid
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / name
    if not dest.exists():
        try:
            os.symlink(src.resolve(), dest)
        except OSError:
            shutil.copyfile(src, dest)
    return f"../assets/{cid}/{name}"


def summarize_case(case: Path, meta: dict, reg: Registry, root_for_links: Path):
    src = f"{case}"
    cid = case_id(case)
    a = audit(case)
    gates = a.get("gates", [])
    live = {"stage": a.get("stage", "?"), "counts": a.get("counts") or _counts(gates),
            "error": a.get("error")}
    snap = jload(case / "reports/gates.json", {}) or {}
    snapshot = {"counts": snap.get("counts"), "stage": snap.get("stage")}
    clean = (jload(case / "results/clean.json", {}) or {})
    ens = (jload(case / "results/ensemble.json", {}) or {})
    st = (jload(case / "results/stats.json", {}) or {})
    pr = (jload(case / "results/predict.json", {}) or {})
    wi = (jload(case / "results/wire.json", {}) or {})
    be = (jload(case / "results/backend.json", {}) or {})
    anch = (jload(case / "results/anchors.json", {}) or {})
    sp = None
    try:
        import yaml
        sp = yaml.safe_load((case / "spec/model.yaml").read_text(encoding="utf-8"))
    except Exception:
        sp = None
    model = {}
    if sp:
        b = sp.get("basis") or {}
        t = sp.get("targets") or {}
        model = {"dim": b.get("dim"), "g": (b.get("degeneracy") or {}).get("g"),
                 "axis": t.get("transport_axis"),
                 "geometry": (t.get("geometry") or {}).get("label"),
                 "source": (sp.get("meta") or {}).get("source", {})}
    ham = {"kp": [], "monomials": [], "mapping": None, "a": None,
           "hoppings": [], "max_range": None, "route_note": None}
    mj = jload(case / "build/model.json", {}) or {}
    if sp:
        h = sp.get("hamiltonian") or {}
        ham["kp"] = [{"expr": t.get("expr"), "class": t.get("class"), "role": t.get("role")}
                     for t in (h.get("terms") or [])]
        ham["hoppings"] = [{"R": x.get("R"),
                            "expr": re.sub(r"\s+", " ", str(x.get("expr", "")))[:110]}
                           for x in (h.get("hoppings") or [])]
        lat = sp.get("lattice") or {}
        ham["mapping"] = lat.get("mapping")
        ham["a"] = lat.get("a")
    ham["monomials"] = [m if isinstance(m, str) else (m.get("expr") or m.get("term") or str(m))
                        for m in (mj.get("monomials") or [])][:12]
    ham["max_range"] = (mj.get("checks") or {}).get("max_range")
    ham["route_note"] = ((mj.get("checks") or {}).get("continuum") or {}).get("note")
    if not ham["hoppings"]:
        ham["hoppings"] = [{"R": x.get("R"),
                            "expr": re.sub(r"\s+", " ", str(x.get("expr", "")))[:110]}
                           for x in (mj.get("hoppings") or [])]
    c0 = (clean.get("rows") or [{}])[0]
    physics = {
        "clean_T": reg.num(c0.get("T"), ".4f", f"{src}#results/clean.json"),
        "n_modes": c0.get("n_modes"),
        "gN": reg.num(c0.get("gN"), ".1f", f"{src}#results/clean.json"),
        "T_over_gN": reg.num(c0.get("T_over_gN"), ".6f", f"{src}#results/clean.json"),
        "nconf": ens.get("nconf"), "EF": reg.num(ens.get("EF"), ".3f", f"{src}#results/ensemble.json"),
        "backend_rel": reg.num(be.get("rel_diff"), ".2e", f"{src}#results/backend.json"),
        "wire_steps": wi.get("n_steps"), "wire_channels": wi.get("n_channels_at_EF"),
    }
    plateau = (st.get("plateau") or {})
    if plateau:
        physics.update({
            "delta_G": reg.num(plateau.get("delta_mean"), ".4f", f"{src}#results/stats.json"),
            "flatness": reg.num(plateau.get("delta_spread_rel"), ".3f", f"{src}#results/stats.json"),
            "mean_G_min": reg.num(plateau.get("mean_G_min"), ".2f", f"{src}#results/stats.json"),
            "verdicts": plateau.get("verdicts", {}),
        })
        stat = plateau.get("statistical") or {}
        if stat:
            physics["delta_G_sem_rel"] = reg.num(stat.get("dg_sem_rel"), ".3f", f"{src}#results/stats.json")
    if pr:
        physics["rmt_verdict"] = pr.get("verdict")
        physics["rmt_rel"] = reg.num(pr.get("rel_err"), ".3f", f"{src}#results/predict.json")
    anchors = [{"id": r.get("id"), "kind": r.get("kind"), "status": r.get("status"),
                "measured": r.get("measured"), "expect": r.get("expect")}
               for r in (anch.get("rows") or [])]
    events = [e for e in jlines(case / "reports/ledger.jsonl")
              if str(e.get("kind", "")).startswith("iteration_")]
    iterations = []
    by_n = {e["n"]: e for e in events}
    for e in events:
        if e["kind"] == "iteration_stop":
            starts = [x for x in events if x["kind"] == "iteration_start" and x["n"] <= e["n"]]
            begins = [x for x in events if x["kind"] == "iteration_begin" and x["n"] <= e["n"]]
            iterations.append({"reason": e.get("reason"), "time": e.get("time"),
                               "rounds": len(begins), "ledger_n": e["n"],
                               "fixed_point": e.get("fixed_point") is not None})
    figs, fig_links = [], {}
    fj = jload(case / "reports/figures.json", {}) or {}
    names = fj.get("figures") or ([p.name for p in (case / "figures").glob("*.png")]
                                  if (case / "figures").is_dir() else [])
    for name in names:
        p = case / "figures" / name
        if not p.is_file():
            continue
        # 站点自带引用：优先符号链接（引用原图、不复制），失败则拷贝。
        # href 相对 out/cases/ 固定为 ../assets/<id>/<name>，因此对 file:// 和
        # 任何 http 服务器根都成立，不再依赖 home 目录做 root。
        dest_dir = root_for_links.parent / "assets" / cid
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / name
        if not dest.exists():
            try:
                os.symlink(p.resolve(), dest)
            except OSError:
                shutil.copyfile(p, dest)
        fig_links[name] = f"../assets/{cid}/{name}"
    want = ["quantized_conductance.png", "subbands.png", "dG_vs_W.png", "G_vs_W.png",
            "scaling.png", "wigner_ps.png"]
    for name in [w for w in want if w in fig_links][:4] or list(fig_links)[:3]:
        figs.append({"name": name, "href": fig_links[name]})
    ef_check = {
        "EF": wi.get("EF"), "n_modes": wi.get("n_modes_at_EF"),
        "channels": wi.get("n_channels_at_EF"), "T": wi.get("T_at_EF"),
        "margin": wi.get("edge_margin_at_EF"),
        "curvature": wi.get("lowest_subband_curvature"),
        "residual": (wi.get("plateau") or {}).get("max_residual"),
        "steps": wi.get("n_steps"), "steps_matched": wi.get("n_steps_matched"),
        "applicable": wi.get("applicable"),
        "auxiliary": bool((wi.get("validation") or {}).get("auxiliary")),
        "band_fig": fig_links.get("subbands.png"),
        "stair_fig": fig_links.get("quantized_conductance.png"),
    }
    blocking = [{"code": g["code"], "status": g["status"], "title": g.get("title", ""),
                 "detail": (g.get("detail") or "")[:200]}
                for g in gates if g.get("status") in ("FAIL", "INCOMPLETE", "BLOCKED_ENV")]
    return {
        "id": cid, "path": str(case), "group": meta.get("group", "历史"),
        "kind": meta.get("kind", "kp-to-tb"), "title": meta.get("title", cid),
        "series": meta.get("series", cid), "role": meta.get("role", "current"),
        "tags": meta.get("tags", []), "notes": meta.get("notes", ""),
        "live": live, "snapshot": snapshot, "model": model, "physics": physics,
        "anchors": anchors, "iterations": iterations, "figures": figs, "blockers": blocking,
        "ham": ham, "ef_check": ef_check,
        "gates": [{"code": g["code"], "stage": g.get("stage"), "status": g["status"],
                   "title": g.get("title", ""), "detail": (g.get("detail") or "")[:160]} for g in gates],
        "links": {"report": link_asset(root_for_links, case, "reports/REPORT.md", "REPORT.md", cid),
                  "expert": link_asset(root_for_links, case, "reports/EXPERT_REVIEW.html", "EXPERT_REVIEW.html", cid),
                  "ledger": link_asset(root_for_links, case, "reports/ledger.jsonl", "ledger.jsonl", cid)},
    }


def rsi_overview(reg: Registry):
    mem = sorted((RSI_ASSETS / "memory/entries").glob("*.md")) if (RSI_ASSETS / "memory/entries").is_dir() else []
    mem_items = []
    for p in mem:
        t = p.read_text(encoding="utf-8")
        m = re.search(r"(?m)^- status:\s*(\w+)", t)
        title = next((l[2:].strip() for l in t.splitlines() if l.startswith("# ")), p.stem)
        mem_items.append({"title": title, "status": m.group(1) if m else "unknown", "file": str(p)})
    chg = sorted((RSI_ASSETS / "changes").glob("*.md")) if (RSI_ASSETS / "changes").is_dir() else []
    chg_items = []
    for p in chg:
        if p.name == "INDEX.md":
            continue
        t = p.read_text(encoding="utf-8")
        m = re.search(r"(?m)^- status:\s*(.+)$", t)
        title = next((l[2:].strip() for l in t.splitlines() if l.startswith("# ")), p.stem)
        chg_items.append({"title": title, "status": (m.group(1).strip() if m else "unknown"), "file": str(p)})
    reviews = [str(p) for p in sorted((RSI_ASSETS / "reviews").rglob("*.md"))] if (RSI_ASSETS / "reviews").is_dir() else []
    facts = skill_facts()
    return {"memory": mem_items, "changes": chg_items, "reviews": reviews,
            "skill": {"version": facts.get("version"), "n_gates": facts.get("n_gates"),
                      "n_tests": facts.get("n_tests"), "n_scripts": facts.get("n_scripts"),
                      "n_script_lines": facts.get("n_script_lines")}}


def esc(x):
    return (str(x if x is not None else "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def file_link(case_path, rel):
    return "file://" + str((Path(case_path) / rel).resolve())


def page(title, body, rel_home):
    nav = ("<div class='nav'><span class='brand'>RSI × kp-transport</span>"
           f"<a href='{rel_home}index.html'>总览</a>"
           f"<a href='{rel_home}rsi.html'>RSI 成果</a>"
           "<span class='spacer'></span><span class='mode'>只读视图 · 签收只认 audit.py</span></div>")
    return (f"<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
            f"<meta http-equiv='cache-control' content='no-cache, no-store, must-revalidate'>"
            f"<meta http-equiv='pragma' content='no-cache'><meta http-equiv='expires' content='0'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{esc(title)}</title><style>{CSS}</style><body><div class='wrap'>"
            f"{nav}{body}</div></body></html>")


COUNT_LABEL = {"PASS": "PASS", "FAIL": "FAIL", "INCOMPLETE": "INC",
              "NOT_APPLICABLE": "NA", "BLOCKED_ENV": "ENV"}


def counts_cell(reg, counts):
    if not counts:
        return "--"
    parts = []
    for k, label in COUNT_LABEL.items():
        if k in counts:
            parts.append(f"<span class='{k}'>{label} {reg.num(counts[k], '.0f', 'audit counts')}</span>")
    return " ".join(parts)


def load_about():
    p = SITE / "about.yaml"
    if not p.is_file():
        return {}
    import yaml
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def rsi_index(case_ids, rsi):
    """按 CASE id 子串关联改进记录/记忆；长 id 优先，避免前缀误匹配。"""
    ids = sorted(case_ids, key=len, reverse=True)

    def hits(text):
        found = [i for i in ids if i in text]
        return [i for i in found if not any(i != j and i in j for j in found)]

    mapping = {i: {"changes": [], "memory": []} for i in ids}
    glob = {"changes": [], "memory": []}
    for kind, key in (("changes", "changes"), ("memory", "memory")):
        for m in rsi.get(kind, []):
            try:
                body = Path(m["file"]).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                body = ""
            found = hits(body) or hits(m.get("title", ""))
            if not found:
                glob[key].append(m)
            for i in found:
                mapping[i][key].append(m)
    return mapping, glob


def render_about(reg, about, cases):
    sk = about.get("skill") or {}
    rsi = about.get("rsi") or {}
    notes = "".join(f"<li>{esc(x)}</li>" for x in about.get("caveats", []))
    return [
        "<div class='hero'>",
        "<span class='kicker'>kp-transport · RSI 汇报</span>",
        "<h1>从论文的低能哈密顿量，到可核验的电导与涨落</h1>",
        f"<p class='lede'>{esc(sk.get('one_liner'))}</p>",
        f"<p class='sub'>{esc(sk.get('not'))}　{esc(rsi.get('one_liner'))}</p>",
        "</div>",
        chain_block(reg, cases),
        "<h3>诚实声明</h3>",
        f"<ul class='tight'>{notes}</ul>",
    ]


def global_block(reg, data):
    about = data.get("about") or {}
    glob = data.get("rsi_global") or {}
    ch = "".join(f"<li>{esc(m['title'])}（{esc(m['status'])}）</li>" for m in (glob.get("changes") or []))
    mem = "".join(f"<li>{esc(m['title'])}（{esc(m['status'])}）</li>" for m in (glob.get("memory") or []))
    guard = "".join(f"<li>{esc(x)}</li>" for x in about.get("guardrails", []))
    out = ["<h2>RSI 全局记录（不针对单一任务）</h2>"]
    if guard:
        out.append("<h3>护栏命中：反复出错 → 固化成检查</h3><ul class='tight'>" + guard + "</ul>")
    if ch:
        out.append("<h3>跨任务的改进</h3><ul class='tight'>" + ch + "</ul>")
    if mem:
        out.append("<h3>跨任务的记忆</h3><ul class='tight'>" + mem + "</ul>")
    return out


def _short(text, n=70):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def stat(label, value, tone=""):
    cls = ("stat " + tone).strip()
    return f"<div class='{cls}'><span class='k'>{label}</span><span class='n'>{value}</span></div>"


def tile(label, value, tone=""):
    cls = ("metric " + tone).strip()
    return (f"<div class='{cls}'><span class='l'>{label}</span>"
            f"<span class='v'>{value}</span></div>")


def line(k, v):
    return f"<p class='line'><span class='k'>{k}</span>{v}</p>"


# 数据链：每个 CASE 沿 k·p → TB → E_F → 电导/涨落 展开；计数是真实字段聚合。
CHAIN = [
    ("低能有效哈密顿量 / 紧束缚输入", lambda c: bool((c.get("ham") or {}).get("kp")
        or (c.get("ham") or {}).get("monomials") or (c.get("ham") or {}).get("hoppings"))),
    ("紧束缚 H[R] 格点模型", lambda c: bool((c.get("ham") or {}).get("hoppings"))),
    ("E_F 通道与台阶校验", lambda c: (c.get("ef_check") or {}).get("EF") is not None),
    ("G/G0 电导与 ⟨ΔG⟩ 涨落", lambda c: bool((c.get("physics") or {}).get("delta_G"))),
]


def chain_block(reg, cases):
    total = len(cases)
    if not total:
        return ""
    rows = []
    for name, has in CHAIN:
        n = sum(1 for c in cases if has(c))
        pct = 100.0 * n / total
        rows.append(
            "<div class='chain-step'>"
            f"<span class='chain-name'>{esc(name)}</span>"
            f"<span class='chain-track'><span class='chain-fill' style='width:{pct:.1f}%'></span></span>"
            f"<span class='chain-count'>{reg.num(n, '.0f', 'site 聚合计数（CASE 字段）')}"
            f"<span class='of'>/{reg.num(total, '.0f', 'site')}</span></span></div>")
    return ("<div class='chain'><div class='chain-head'>"
            "<span class='kicker'>数据链：每个 CASE 沿这条线展开</span>"
            "<span class='chain-legend'>有数据的 CASE / 全部</span></div>"
            + "".join(rows) + "</div>")


def gate_bar(reg, counts, source):
    """门禁四态构成条；数字仍走 reg.num，来源指针随调用方给出。"""
    if not counts:
        return "<p class='sub'>无记录。</p>"
    order = [("PASS", "pass"), ("FAIL", "fail"), ("INCOMPLETE", "warn"),
             ("BLOCKED_ENV", "env"), ("NOT_APPLICABLE", "na")]
    tot = sum(counts.get(k, 0) for k, _ in order)
    if not tot:
        return "<p class='sub'>无记录。</p>"
    segs = "".join(f"<span class='seg {cls}' style='width:{100.0 * counts[k] / tot:.2f}%'></span>"
                   for k, cls in order if counts.get(k))
    legend = " ".join(f"<span class='{k}'>{COUNT_LABEL[k]} {reg.num(counts[k], '.0f', source)}"
                      f"</span>" for k, _ in order if counts.get(k))
    return f"<div class='bar'>{segs}</div><p class='bar-legend'>{legend}</p>"


def ham_block(reg, c):
    h = c.get("ham") or {}
    src = (c.get("model") or {}).get("source") or {}
    kp = [t.get("expr") for t in (h.get("kp") or []) if t.get("expr")]
    mono = h.get("monomials") or []
    exprs = kp or mono
    out = []
    if exprs:
        out.append(line("k·p", "；".join(esc(_short(e, 130)) for e in exprs)))
    else:
        note = "论文直接给出原子紧束缚" + (f"（{esc(src.get('locator'))}）" if src.get("locator") else "") + "，无 k·p 多项式"
        out.append(line("k·p", note))
    m = h.get("mapping") or {}
    if m or h.get("a"):
        out.append(line("映射", f"{esc(m.get('rule'))} · a={esc(h.get('a'))} · 声明幂次 {esc(m.get('declared_powers'))}"))
    hops = h.get("hoppings") or []
    if hops:
        out.append(line("跃迁", " ".join(f"R={esc(x.get('R'))}" for x in hops)))
        rows = "".join(
            f"<tr><td class='mono'>{esc(x.get('R'))}</td>"
            f"<td class='mono'>{esc(_short(x.get('expr'), 220))}</td></tr>" for x in hops)
        out.append(f"<details><summary>展开 H[R] 矩阵（{len(hops)} 块）</summary>"
                   f"<table><tr><th>R</th><th>H[R]</th></tr>{rows}</table></details>")
    if h.get("max_range") is not None:
        out.append(line("max_range", esc(h.get("max_range"))))
    return "".join(out)


def task_chain(reg, c):
    p = c.get("physics") or {}
    e = c.get("ef_check") or {}
    parts = []
    if p.get("clean_T") not in (None, "--"):
        parts.append(f"干净极限 T=g·N={esc(p['gN'])}（{esc(p.get('n_modes'))} 个模），T/(gN)={esc(p['T_over_gN'])}")
    if e.get("channels") is not None:
        parts.append(f"E_F 处开 {reg.num(e['channels'], '.0f', 'wire')} 个通道")
    if p.get("delta_G"):
        parts.append(f"无序系综 ⟨ΔG⟩={esc(p['delta_G'])} e²/h，平坦判定 {esc((p.get('verdicts') or {}).get('flat'))}")
    if p.get("rmt_verdict"):
        parts.append(f"UCF/RMT 对照：{esc(p['rmt_verdict'])}")
    return f"<p class='narr'>{'；'.join(parts) or '尚无生产结果（未走到求解阶段）'}。</p>"


def task_rsi(reg, c, rsi_map):
    r = (rsi_map or {}).get(c["id"], {})
    it = c.get("iterations") or []
    if it:
        reasons = "、".join(sorted({str(x.get("reason")) for x in it}))
        txt = f"{len(it)} 轮自动纠错迭代（停止原因：{esc(reasons)}）"
    else:
        txt = "无自动迭代记录（历史工作区，未经迭代流程）"
    ch = r.get("changes") or []
    mem = r.get("memory") or []
    if ch:
        txt += "；关联改进：" + "、".join(esc(x["title"]) for x in ch[:4])
    if mem:
        txt += "；相关长期记忆：" + "、".join(esc(x["title"]) for x in mem[:4])
    return f"<p class='narr'><span class='k'>RSI</span>{txt}</p>"


def task_metrics(reg, c):
    p = c.get("physics") or {}
    ver = p.get("verdicts") or {}
    out = []
    if p.get("T_over_gN") not in (None, "--"):
        try:
            tone = "good" if abs(float(p["T_over_gN"]) - 1.0) <= 1e-3 else "bad"
        except ValueError:
            tone = ""
        out.append(tile("T/(g·N)", esc(p["T_over_gN"]), tone))
    if p.get("n_modes") is not None:
        out.append(tile("干净模式数", esc(p["n_modes"])))
    if p.get("delta_G"):
        tone = "good" if ver.get("flat") == "PASS" else ("bad" if ver.get("flat") == "FAIL" else "warn")
        out.append(tile("⟨ΔG⟩ e²/h", esc(p["delta_G"]), tone))
    if p.get("flatness"):
        tone = "good" if ver.get("flat") == "PASS" else ("bad" if ver.get("flat") == "FAIL" else "warn")
        out.append(tile("flatness", esc(p["flatness"]), tone))
    if p.get("backend_rel") not in (None, "--"):
        out.append(tile("Q1 后端相对差", esc(p["backend_rel"])))
    return "<div class='metrics'>" + "".join(out) + "</div>" if out else ""


def ef_block(reg, c, source="results/wire.json"):
    e = c.get("ef_check") or {}
    if e.get("EF") is None:
        return "<p class='ham'>无 results/wire.json（未做子能带/台阶检查）</p>"
    tiles = "".join([
        tile("E_F (eV)", reg.num(e["EF"], ".3f", source)),
        tile("模式数", reg.num(e["n_modes"], ".0f", source)),
        tile("通道数", reg.num(e["channels"], ".0f", source)),
        tile("带边 margin", reg.num(e["margin"], ".2e", source)),
        tile("最低子带曲率", reg.num(e["curvature"], ".3f", source)),
        tile("台阶残留", reg.num(e["residual"], ".2e", source)),
    ])
    figs = ""
    if e.get("band_fig"):
        figs += (f"<figure><img src='{esc(e['band_fig'])}' alt='能带图'>"
                 f"<figcaption>能带图 / 子能带</figcaption></figure>")
    if e.get("stair_fig"):
        figs += (f"<figure><img src='{esc(e['stair_fig'])}' alt='测试电导量子化'>"
                 f"<figcaption>测试电导量子化</figcaption></figure>")
    scope = ("<p class='sub'>匹配引线的辅助量子线校验；模式数与整数台阶属于辅助器件。"
             "红线为实际论文接触器件扫描，后者不要求量子化，由 K1b 单独核验。</p>"
             if e.get("auxiliary") else "")
    out = scope + f"<div class='metrics'>{tiles}</div>"
    if figs:
        out += f"<div class='figrow'>{figs}</div>"
    return out


def render_index(reg, data):
    s = data["skill"]
    cases = data["cases"]
    about = data.get("about") or {}
    f = sum(c["live"]["counts"].get("FAIL", 0) for c in cases)
    inc = sum(c["live"]["counts"].get("INCOMPLETE", 0) for c in cases)
    cards = []
    groups: dict = {}
    for c in cases:
        groups.setdefault(c.get("series") or c["id"], []).append(c)
    for series, members in groups.items():
        # 一张卡只展开“最接近正确”的那一版：tasks.yaml 的 role=current；没标注时用门禁 PASS
        # 最多、再 FAIL 最少的那版兜底（视图侧排序，不写任何数字）。
        c = next((m for m in members if m.get("role") == "current"), None)
        if c is None:
            c = max(members, key=lambda m: (m["live"]["counts"].get("PASS", 0),
                                            -m["live"]["counts"].get("FAIL", 0)))
        block = " ".join(f"<span class='{b['status']}'>{b['code']}</span>" for b in c["blockers"][:6]) or "无"
        drift = " <span class='tag'>协议漂移</span>" if (
            c["snapshot"].get("counts") and c["snapshot"]["counts"] != c["live"]["counts"]) else ""
        note = f"<p class='sub'>{esc(c['notes'])}</p>" if c.get("notes") else ""
        hist = [m for m in members if m is not c]
        hist_html = ""
        if hist:
            rows = "".join(
                f"<li><div><a href='cases/{esc(m['id'])}.html'>{esc(m['title'])}</a>"
                f"<span class='path'>{esc(m['path'])}</span></div>"
                f"<span class='sub'>{esc(m['id'])} · 阶段 {esc(m['live']['stage'])} · "
                f"{counts_cell(reg, m['live']['counts'])}</span></li>" for m in hist)
            hist_html = (f"<details class='hist'><summary>同系列的其他 {len(hist)} 个版本"
                         "（已折叠，保留作证据；点开可对照，每行标题下是文件夹路径）</summary>"
                         f"<ul>{rows}</ul></details>")
        current = (" <span class='cur'>当前版本</span>" if hist else "")
        cards.append(
            "<article class='task'>"
            "<div class='thead'><div>"
            f"<a class='t' href='cases/{esc(c['id'])}.html'>{esc(c['title'])}</a>{current}"
            f"<span class='path'>{esc(c['path'])}</span>"
            f"<p class='sub'>{esc(c['id'])} · {esc(c['group'])} · {esc(c['kind'])} · 阶段 {esc(c['live']['stage'])}{drift}</p></div>"
            f"<div class='chips'>{counts_cell(reg, c['live']['counts'])}"
            + ("" if block == "无" else " " + block) + "</div></div>"
            f"{task_metrics(reg, c)}{note}{task_chain(reg, c)}"
            "<div class='cols2'>"
            f"<section><h4>有效哈密顿量 / 紧束缚模型</h4>{ham_block(reg, c)}</section>"
            f"<section><h4>E_F 校验（能带 / 测试电导量子化）</h4>{ef_block(reg, c)}</section>"
            "</div>"
            f"<div class='tfoot'>{task_rsi(reg, c, data.get('rsi_map'))}{hist_html}</div>"
            "</article>")
    chg = [m for m in data["rsi"]["changes"] if "report-site" not in m["file"]]
    chg_rows = "".join(f"<tr><td>{esc(m['title'])}</td><td>{esc(m['status'])}</td></tr>" for m in chg[:8])
    mem = data["rsi"]["memory"]
    nact = len([m for m in mem if m["status"] == "active"])
    body = render_about(reg, about, cases) + [
        "<h2>总览</h2>",
        "<div class='readouts'>",
        f"<div class='readout wide'><span class='l'>任务</span>"
        f"<b>{reg.num(len(groups), '.0f', 'site')}<span class='u'>组</span></b>"
        f"<span class='l2'>共 {reg.num(len(cases), '.0f', 'site')} 个 CASE，含保留的历史版本</span></div>",
        f"<div class='readout'><span class='l'>长期记忆 active</span><b>{reg.num(nact, '.0f', 'memory')}</b></div>",
        f"<div class='readout'><span class='l'>改进记录</span><b>{reg.num(len(data['rsi']['changes']), '.0f', 'changes')}</b></div>",
        f"<div class='readout'><span class='l'>当前 FAIL</span><b class='fail'>{reg.num(f, '.0f', 'audit')}</b>"
        f"<span class='l2'>含历史协议漂移</span></div>",
        f"<div class='readout'><span class='l'>当前 INCOMPLETE</span><b class='warn'>{reg.num(inc, '.0f', 'audit')}</b></div>",
        "</div>",
        "<h2>任务</h2>",
        "<div class='tasks'>" + "".join(cards) + "</div>",
        "<h2>RSI 全局记录</h2>",
        *global_block(reg, data)[1:],
        "<h2>近期 RSI 改进</h2>",
        "<table><tr><th>改进记录</th><th>状态</th></tr>" + chg_rows + "</table>",
        "<p class='sub'>完整列表见 <a href='rsi.html'>RSI 成果页</a>。</p>",
        timeline_html(reg, data["timeline"]),
        f"<p class='sub'>内容签名 {esc(data['signature'])}（输入变化才更新）· "
        f"skill v{esc(s.get('version'))} · {esc(s.get('n_gates'))} 门禁 · "
        f"{esc(s.get('n_tests'))} 个测试文件 · 本页为只读视图，签收只认 "
        f"<code>audit.py --target report</code></p>",
    ]
    return page("RSI × kp-transport", "".join(body), "")


def timeline_html(reg, events):
    if not events:
        return "<p class='sub'>无时间线。</p>"
    rows = [f"<tr><td>{esc(e['time'])}</td><td>{esc(e['scope'])}</td><td>{esc(e['text'])}</td></tr>"
            for e in events]
    return "<h2>时间线</h2><table><tr><th>时间</th><th>范围</th><th>事件</th></tr>" + "".join(rows) + "</table>"


def render_case(reg, c, rsi_map=None):
    g = [f"<tr><td>{esc(x['code'])}</td><td>{esc(x['stage'])}</td>"
         f"<td class='{esc(x['status'])}'>{esc(x['status'])}</td>"
         f"<td>{esc(x['detail'])}</td></tr>" for x in c["gates"]]
    ph = []
    p = c["physics"]
    # 按性质分组：干净极限 / 无序系综与 UCF / E_F 校验与后端；数字与来源不变。
    for gname, keys in (
        ("干净极限", (("clean T", "clean_T"), ("g·N_modes", "gN"),
                  ("T/(gN)", "T_over_gN"), ("n_modes", "n_modes"))),
        ("无序系综与 UCF 对照", (("⟨ΔG⟩ (e²/h)", "delta_G"), ("δG sem/δG", "delta_G_sem_rel"),
                            ("flatness", "flatness"), ("⟨G⟩ min", "mean_G_min"),
                            ("nconf", "nconf"), ("RMT", "rmt_verdict"), ("RMT rel", "rmt_rel"))),
        ("E_F 校验与后端一致性", (("EF (eV)", "EF"), ("台阶数", "wire_steps"),
                             ("EF 通道数", "wire_channels"), ("Q1 后端相对差", "backend_rel"))),
    ):
        rows = []
        for label, key in keys:
            v = p.get(key)
            if v in (None, "--"):
                continue
            txt = str(v)
            quiet = txt in ("NOT_APPLICABLE", "NA", "unknown", "--")
            cls = ("num na" if quiet else "num") if key != "rmt_verdict" else ("na" if quiet else "")
            rows.append(f"<tr><td>{label}</td><td class='{cls}'>{esc(txt)}</td></tr>")
        if rows:
            ph.append(f"<tr class='grouprow'><th colspan='2'>{gname}</th></tr>" + "".join(rows))
    anc = [f"<tr><td class='mono'>{esc(a['id'])}</td><td>{esc(a['kind'])}</td>"
           f"<td class='{esc(a['status'])}'>{esc(a['status'])}</td>"
           f"<td class='num'>{reg.num(a['measured'], '.4f', c['path'] + '#results/anchors.json') if isinstance(a['measured'], (int, float)) else '--'}</td>"
           f"<td class='num'>{reg.num(a['expect'], '.4f', c['path'] + '#spec/anchors.json') if isinstance(a['expect'], (int, float)) else '--'}</td></tr>"
           for a in c["anchors"]]
    it = [f"<tr><td>{esc(x['time'])}</td><td>ledger n={esc(x['ledger_n'])}</td>"
          f"<td>{esc(x['reason'])}</td><td>{esc(x['rounds'])}</td></tr>" for x in c["iterations"]]
    figs = "".join(f"<div><img src='{esc(f['href'])}' alt='{esc(f['name'])}'><p class='sub'>{esc(f['name'])}（引用原图）</p></div>"
                   for f in c["figures"])
    links = c["links"]
    linkrow = " ".join(
        f"<a href='{esc(links[k])}'>{label}</a>"
        for k, label in (("report", "REPORT.md"), ("expert", "专家页"), ("ledger", "ledger"))
        if links.get(k)) or "—"
    body = [
        f"<h1>{esc(c['title'])}</h1>",
        f"<p class='path path-lg'>{esc(c['path'])}</p>",
        f"<p class='sub'>类型 {esc(c['kind'])} · 来源 {esc((c['model'].get('source') or {}).get('locator', ''))}</p>",
        "<div class='readouts'>",
        f"<div class='readout wide'><span class='l'>当前阶段</span><b>{esc(c['live']['stage'])}</b>"
        f"<span class='l2'>{esc(c['id'])}</span></div>",
        f"<div class='readout wide'><span class='l'>模型</span>"
        f"<b>g = {reg.num(c['model'].get('g'), '.0f', c['path'] + '#spec/model.yaml')}</b>"
        f"<span class='l2'>基矢 dim {esc(c['model'].get('dim'))} · {esc(c['model'].get('geometry'))}</span></div>",
        "</div>",
        "<div class='gates'>"
        "<p class='metric-lab'>门禁构成 · 实时（当前 skill 重审）</p>"
        f"{gate_bar(reg, c['live']['counts'], c['path'] + '#audit.py')}"
        "<p class='metric-lab'>门禁构成 · 当时快照 reports/gates.json</p>"
        f"{gate_bar(reg, c['snapshot'].get('counts'), c['path'] + '#reports/gates.json')}</div>",
        "<div class='note'>实时列为当前 skill 重审；快照列为当时 <code>reports/gates.json</code>。"
        "两者不同多半是协议演进，不是新发现。</div>",
        "<h2>有效哈密顿量与 E_F 校验</h2>",
        task_chain(reg, c),
        ham_block(reg, c),
        ef_block(reg, c, c["path"] + "#results/wire.json"),
        task_rsi(reg, c, rsi_map),
        ("<h2>物理结果</h2><table><tr><th>量</th><th>值</th></tr>" + "".join(ph) + "</table>")
        if ph else "<h2>物理结果</h2><p class='sub'>尚无 results/*.json，未产生物理量。</p>",
        ("<h2>锚点</h2><table><tr><th>id</th><th>kind</th><th>状态</th><th class='num'>实测</th>"
         "<th class='num'>注册期望</th></tr>" + "".join(anc) + "</table>")
        if anc else "<h2>锚点</h2><p class='sub'>未注册锚点。</p>",
        ("<h2>自动迭代档案</h2><table><tr><th>时间</th><th>位置</th><th>停止原因</th><th>轮次</th></tr>" + "".join(it) + "</table>") if it else "<h2>自动迭代档案</h2><p class='sub'>无记录。</p>",
        ("<h2>图</h2><div class='grid'>" + figs + "</div>") if figs else "",
        f"<h2>原始文件</h2><p>{linkrow}</p>",
        "<h2>门禁明细</h2><table><tr><th>门</th><th>阶段</th><th>状态</th><th>说明</th></tr>" + "".join(g) + "</table>",
    ]
    return page(c["title"], "".join(body), "../")


def render_rsi(reg, data):
    r = data["rsi"]
    s = data["skill"]
    mem = "".join(f"<tr><td>{esc(m['title'])}</td><td class='{esc(m['status'])}'>{esc(m['status'])}</td></tr>"
                  for m in r["memory"])
    chg = "".join(f"<tr><td>{esc(m['title'])}</td><td>{esc(m['status'])}</td></tr>" for m in r["changes"])
    body = [
        "<h1>RSI 成果</h1>",
        f"<p class='sub'>skill v{esc(s.get('version'))} · {esc(s.get('n_gates'))} 门禁 · "
        f"{esc(s.get('n_scripts'))} 脚本 / {esc(s.get('n_script_lines'))} 行 · "
        f"{esc(s.get('n_tests'))} 个测试文件</p>",
        "<h2>长期记忆</h2><table><tr><th>条目</th><th>状态</th></tr>" + mem + "</table>",
        "<h2>改进记录</h2><table><tr><th>记录</th><th>状态</th></tr>" + chg + "</table>",
    ]
    if r["reviews"]:
        body.append("<h2>评审工作表</h2><ul>" +
                    "".join(f"<li><a href='{file_link(RSI, os.path.relpath(p, RSI))}'>{esc(Path(p).name)}</a></li>" for p in r["reviews"]) + "</ul>")
    body.append("<p class='sub'>活动量不等于成功；FAIL/停止/回滚是可接受的诚实结果。</p>")
    body.append(timeline_html(reg, data["timeline"]))
    return page("RSI 成果", "".join(body), "")


def git_events(repo, scope, limit=12):
    rc, out, _ = _run(["git", "-C", str(repo), "log", f"-{limit}", "--pretty=%ad|%s", "--date=short"], timeout=30)
    events = []
    if rc == 0:
        for line in out.strip().splitlines():
            if "|" in line:
                t, text = line.split("|", 1)
                if text.startswith("site:"):   # 站点自身提交不进时间线，避免自引用
                    continue
                events.append({"time": t, "scope": scope, "text": text})
    return events


def verify_rendered(pages, reg):
    joined = "\n".join(pages)
    missing = [i["text"] for i in reg.items if i["text"] and i["text"] not in joined]
    if missing:
        raise SystemExit(f"site self-check: {len(missing)} 登记数字未出现在页面: {missing[:8]}")
    return {"registered": len(reg.items), "ok": True}


def _check(data, listed_order):
    """只读门禁：S1 标注路径存在、S3 integrity、S4 图链接可解析（S2 id 唯一在构建前已查）。"""
    problems, notes = [], []
    for case in listed_order:
        if not _has_case(case):
            problems.append(f"S1 tasks.yaml 指向缺失/无 spec 的 CASE: {case}")
    integ = data.get("integrity") or {}
    if not integ.get("ok"):
        problems.append(f"S3 渲染数字完整性失败: {integ}")
    for c in data["cases"]:
        case = Path(c["path"])
        fj = jload(case / "reports/figures.json", {}) or {}
        names = fj.get("figures")
        if not names:
            fdir = case / "figures"
            names = [p.name for p in sorted(fdir.glob("*.png"))] if fdir.is_dir() else []
        for name in names:
            if (case / "figures" / name).is_file() and not (OUT / "assets" / c["id"] / name).exists():
                problems.append(f"S4 图未链接: {c['id']}/{name}")
    for c in discover_untracked():
        notes.append(f"自动发现但未在 tasks.yaml 标注（用默认元数据）: {case_id(c)}")
    listed_paths = set(listed_order)
    for c in discover_legacy():
        if c not in listed_paths:
            notes.append(f"历史无契约 CASE（未自动纳入，如需上线请写入 tasks.yaml）: {case_id(c)}  {c}")
    print(f"check: {len(data['cases'])} CASE, {integ.get('registered', '?')} 登记数字")
    for n in notes:
        print("  note:", n)
    if problems:
        for p in problems:
            print("  FAIL:", p)
        print("check: FAIL")
        return 1
    print("check: PASS (S1 标注路径 / S2 id 唯一 / S3 integrity / S4 图链接)")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--data", action="store_true", help="只打印 data.json")
    ap.add_argument("--check", action="store_true",
                    help="构建后做只读校验（S1 路径/S2 id 唯一/S3 integrity/S4 图链接）")
    a = ap.parse_args(argv)
    reg = Registry()

    listed, listed_order = load_listed()
    tasks = load_tasks()
    ids, dupes = {}, []
    for case, _meta in tasks:
        cid = case_id(case)
        if cid in ids:
            dupes.append((cid, str(ids[cid]), str(case)))
        ids[cid] = case
    if dupes:
        for cid, x, y in dupes:
            print(f"ERROR id 冲突 {cid}: {x} 与 {y}", file=sys.stderr)
        print("给分支一个不同的目录名，或在 tasks.yaml 里显式区分。", file=sys.stderr)
        return 2

    data = {}
    data["rsi"] = rsi_overview(reg)
    data["skill"] = data["rsi"]["skill"]
    data["cases"] = [summarize_case(case, meta, reg, OUT / "cases") for case, meta in tasks]
    data["timeline"] = sorted(git_events(SKILL, "skill") + git_events(RSI, "RSI"), key=lambda e: e["time"], reverse=True)[:20]
    data["about"] = load_about()
    data["rsi_map"], data["rsi_global"] = rsi_index(
        [c["id"] for c in data["cases"]], data["rsi"])
    data["signature"] = hashlib.sha256(
        json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    if a.data:
        data["registered_numbers"] = reg.items
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cases").mkdir(exist_ok=True)
    pages = [render_index(reg, data), render_rsi(reg, data)]
    for c in data["cases"]:
        pages.append(render_case(reg, c, data.get("rsi_map")))
        (OUT / "cases" / f"{c['id']}.html").write_text(pages[-1], encoding="utf-8")
    (OUT / "index.html").write_text(pages[0], encoding="utf-8")
    (OUT / "rsi.html").write_text(pages[1], encoding="utf-8")
    # 清理上一轮的陈旧页面/资产，使 out/ 与当前 CASE 集合一致（out/ 是生成物）。
    keep_html = {f"{c['id']}.html" for c in data["cases"]}
    for p in (OUT / "cases").glob("*.html"):
        if p.name not in keep_html:
            p.unlink()
    keep_assets = {c["id"] for c in data["cases"]}
    if (OUT / "assets").is_dir():
        for d in (OUT / "assets").iterdir():
            if d.is_dir() and d.name not in keep_assets:
                shutil.rmtree(d, ignore_errors=True)
    data["integrity"] = verify_rendered(pages, reg)
    data["registered_numbers"] = reg.items
    (OUT / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"site: {len(data['cases'])} 任务, {data['integrity']['registered']} 登记数字 -> {OUT}")
    print(f"index: file://{OUT / 'index.html'}")
    if a.check:
        return _check(data, listed_order)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

