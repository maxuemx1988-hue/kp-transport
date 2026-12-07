# RSI × kp-transport 汇报网页 — 设计方案（v1，待评审）

目标：一个**每次新增任务就自动更新**的静态汇报站点，同时体现
（A）kp-transport 的**物理结果**（电导、台阶、无序系综、UCF 涨落、门禁状态），
（B）RSI 的**成果**（记忆、改进记录、自动迭代会话、护栏命中、skill 版本/测试）。

原则：页面是**只读视图**，不是第二真相源。所有数字必须能追回原文件；签收只认
`audit.py --target report`。不用页面数字替代门禁，不手写任何物理数字。

---

## 0. 非目标

- 不做在线编辑器、不做后台服务、不引入数据库。
- 不把页面当作签收依据；不做“全绿”美化（FAIL/INCOMPLETE/NA 原样显示）。
- 不修改 skill、CASE spec 或任何门禁；生成器只读。
- 不重跑物理解算；生成网页的开销应与算力预算无关。

## 1. 数据来源（全部已存在，无需新增手写数字）

| 数据 | 来源 | 用途 |
|---|---|---|
| 门禁四态 | `audit.py --json --no-write`（每个 CASE 现跑） | 结果卡片、阶段、FAIL/NA |
| 结果数字 | `results/*.json`（clean/ensemble/stats/predict/wire/ef_sweep/backend） | G(W)、ΔG、台阶、UCF、后端一致性 |
| 签收快照 | `reports/gates.json`、`reports/numbers.json`、`reports/REPORT.md` | 与实时 audit 对账、staleness 提示 |
| 不可篡改历史 | `reports/ledger.jsonl` | 时间线、provenance、迭代事件 |
| 自动迭代档案 | `reports/iterations/*` + iteration_* ledger 事件 | RSI 迭代成果、停止原因 |
| 专家页 | `reports/EXPERT_REVIEW.html`（`review_html.py`） | 每 CASE 详情，直接链接，不重复造 |
| 图 | `figures/*.png` | 结果图（可选内嵌或引用） |
| 长期记忆 | `~/RSI/kp-transport/memory/INDEX.md` + entries | RSI 记忆成果 |
| 改进记录 | `~/RSI/kp-transport/changes/*.md` | RSI 改进成果 |
| 分诊工作表 | `~/RSI/kp-transport/reviews/*` | 评审留痕 |
| skill 元数据 | `VERSION`、`facts.py`、`git log` | 版本、门禁数、测试数、提交历史 |
| RSI 仓库历史 | `~/RSI` 的 `git log` | RSI 时间线 |

任务发现：自动纳入 `~/RSI/cases/*`（含 `spec/` 的目录）与 `~/ucf/<doi>/cases/**`
中**带 v1.3.0 任务契约**（`spec/task.json`）的分支（跳过 `archive/` 等目录）；
历史无契约的 `~/ucf` CASE 由可选清单 `site/tasks.yaml` 显式选择并补注标题/分组/系列/标签。
CASE id 由路径派生（去裸 `cases` 段，`__` 连接），顶层 id 不变、DOI 项目分支不会因同名
basename 互相覆盖；id 冲突由生成器非零退出。未注册或损坏的 CASE 标注而不是隐藏。

## 2. 站点结构

```
index.html          总览：skill 版本/47 门禁、任务数、各 CASE 一行摘要、RSI 成果卡、时间线
cases/<id>.html     单任务页：门禁表、结果表与图、锚点、迭代档案、provenance、EXPERT_REVIEW 链接
rsi.html            RSI 成果：记忆/改进/迭代统计、护栏命中、版本沿革
data.json          生成器产出的机器可读汇总（供页面与外部消费）
```
全部离线、单文件可看（内联 CSS，少量原生 JS 只做筛选/折叠，不依赖 CDN）。中文为主，字段名英文。

## 3. 数据模型

`site/tasks.yaml`（人工只写标注，不写数字）：

```yaml
tasks:
  - case: ~/RSI/cases/liu2014-agNR-g4
    title: "Liu2014 扶手椅石墨烯纳米带：g=4 修正"
    kind: kp-to-tb            # kp-to-tb | tb-given | method
    tags: [graphene, UCF, degenerate-g]
    notes: "T1 未平、T4 预算受阻；历史输入保留"
```

生成器为每个任务产出一个由文件推导的 `TaskSummary`（存进 `data.json`）：

```json
{
  "id": "liu2014-agNR-g4", "path": "...", "title": "...",
  "stage": "report", "counts": {"PASS":35,"FAIL":2,"INCOMPLETE":1,"NOT_APPLICABLE":8},
  "blockers": [{"code":"G3","status":"FAIL","detail":"..."}, {"code":"T1", ...}],
  "model": {"basis_dim":4, "g":4, "transport_axis":"x", "geometry":"L50W98"},
  "physics": {"clean": {...}, "conductance": [...], "delta_G": 1.429, "delta_G_sem": 0.101,
              "paper_anchor": {...}, "backend_rel": 8.9e-7},
  "items": [{"text":"1.429","source":"results/stats.json","ledger_n":16}, ...],
  "iterations": [{"reason":"needs_scientific_decision","rounds":1,"evidence_mode":"legacy_supplied"}, ...],
  "provenance": {"audit_sha":"...", "generated_utc":"...", "stale": false},
  "links": {"report":"reports/REPORT.md", "expert":"reports/EXPERT_REVIEW.html",
            "ledger":"reports/ledger.jsonl"}
}
```

## 4. 生成器（`~/RSI/site/build.py`）

只读、确定性、幂等。流程：

1. 读 `tasks.yaml` + 自动发现 CASE；校验存在 `spec/model.yaml`，否则标注。
2. 每个 CASE：`subprocess` 调 `~/.pi/agent/skills/kp-transport/scripts/audit.py --root <CASE> --json --no-write`，
   取四态（**用实时 audit，不读可能过期的 gates.json**）。
3. 读 `results/*.json` 提炼结果数字，**每个数字记录 source 指针**；与 `reports/numbers.json` 对账，
   不一致或缺失则在该数字旁标 stale。
4. 从 ledger 提炼 iteration_* 事件与停止原因；从 `reports/iterations/` 校验证据哈希。
5. 汇总 RSI：memory 状态分布、changes 状态分布、迭代停止原因分布、护栏命中、
   skill 版本/提交/测试数、RSI 提交时间线。
6. 渲染 `data.json` 与 HTML（Jinja 风格但用标准库 `string.Template` 也可，避免强依赖）。
7. 输出审计：`generated_utc`、每个 CASE 的 audit 指纹、生成器版本；写入 `out/` 与 `out/data.json`。

`--check` 在构建后跑只读门禁 S1–S4（标注路径存在 / id 唯一 / 渲染数字完整性 /
图链接可解析），任一失败退出码非零，可挂到 hook 或收尾流程。

命令：

```bash
python3 ~/RSI/site/build.py            # 增量、只重建变更的 CASE 页面
python3 ~/RSI/site/build.py --all      # 全量
python3 ~/RSI/site/build.py --open     # 打印本地文件路径
```

## 5. 更新机制

- **每次任务后**：在 `/kp` 提示的收尾步骤加一行 `python3 ~/RSI/site/build.py`；
  或在 `iterate.py stop` 之后手动跑。生成器失败**不得**影响 CASE 与 skill。
- **自动发现**：新 CASE 放进 `~/RSI/cases/<id>` 即自动出现在总览；历史 `~/ucf/*` 由 `tasks.yaml` 选择纳入。
- **可选**：给 `~/RSI` 加 git `post-commit` 钩子触发构建并提交 `out/`；或做只读本地服务器
  （`python3 -m http.server`）仅在需要时启用。默认不常驻。

## 6. 如何体现 kp-transport 的结果

- 总览每行：任务名、类型、阶段、`PASS/FAIL/INCOMPLETE/NA`、关键物理量
  （如 `G_clean`、`n_modes`、`δG ± sem`、`paper anchor rel`）。
- 单任务页：门禁表（47 行四态 + detail）、结果表、锚点三态、台阶/涨落图、
  `ΔG(W)` 与尺寸收敛、后端交叉验证、provenance（ledger n、指纹、stale 标记）。
- 诚实呈现：G3 = 复制残留、T1 = 未平、T4 = 预算受阻等原样显示，附“停止≠签收”提示。

## 7. 如何体现 RSI 的成果

- **长期记忆**：条目数（active/candidate/retired）、主题分布、最近更新、链接到原文。
- **改进记录**：每条的状态（accepted/rejected/reverted/proposed）、关联提交、关联 CASE。
- **自动迭代**：会话数、轮次数、停止原因分布、每轮假设→实验→结果→停止的摘要，
  以及“机器捕获 vs 历史自报”标记。
- **护栏命中**：例如 G3 抓到 `L50W62` 残留、`g` 2→4 修正被发现的过程。
- **skill 沿革**：版本、门禁数、测试数、提交时间线。
- **Caveat**：明确写出“活动量/条目数不等于成功”；不设“命中率必须上升”这类记分板，
  只呈现可核验证据（沿用 RSI 方案 §8 的口径）。

## 8. 可信度与防伪（关键）

- 页面数字一律来自 `data.json` 且带 source 指针；生成器拒绝渲染“无来源数字”。
- **C-site 自检**：构建时比对页面数字集合与 `data.json`；不一致则构建失败。
- 显示 `audit.txt` 指纹与生成时间；CASE 结果文件时间晚于页面时显示“可能过期”。
- 不隐藏 FAIL/NA/stale；不把 F4/报告级检查说成通过除非实时 audit 确实通过。
- 页面顶部固定声明：**签收只认 `audit.py --target report`，本页只是视图。**

## 9. 分期实施与验收

- **P0（约半天）**：`build.py` 生成 `data.json` + `index.html` + 单任务页（无图、无时间线美化）。
  验收：g4 CASE 正确显示 35/2/1/8 与 G3/T1/T4；数字可点回源文件；构建幂等。
- **P1（约半天）**：RSI 页 + 迭代/记忆/改进/护栏；`tasks.yaml`；增量构建；C-site 自检。
  验收：新增一个 CASE 后重跑只多一行；RSI 页显示 4 条记忆、多条改进、3 次停止会话。
- **P2（可选）**：图内嵌、时间线、筛选、git hook/本地服务器、导出 PDF。

## 10. 目录

```
~/RSI/site/
  DESIGN.md        本文件
  tasks.yaml       任务标注（人工，只写元数据）
  build.py         只读生成器
  templates/       页面模板
  out/             产物（index.html, cases/, rsi.html, data.json）可 git 管理
```

## 12. 实施状态（2026-12-01）

已实现 P0/P1：`build.py` 只读扫描，逐个 CASE 现跑 `audit.py --json`，读
results/ledger/spec 与 RSI 资产，产出 `out/index.html`、`out/cases/<id>.html`、
`out/rsi.html`、`out/data.json`。当前 7 个任务（含 `~/ucf` 历史）、181 个登记数字、
完整性自检通过。

- **中文**；图**引用原图**（不内嵌）：生成时在 `out/assets/<case>/` 建立指向 CASE `figures/` 的**符号链接**（失败则拷贝），页面用相对路径 `../assets/<case>/<name>`，因此 `file://` 与任意 http 服务器根都可用。
- **含历史**：`tasks.yaml` 列出 `~/ucf/liu2014-agNR[-v2..v5]` 与 `prb111-separate-leads`；
  `~/RSI/cases/*` 自动纳入。页面同时显示“当前 skill 重审”与“当时报告快照”，并标注协议漂移。
- **确定性**：输出按输入内容寻址（`signature`），相同输入重建字节一致，便于钩子自动跑。
- **自动跑**：`~/RSI/.git/hooks/post-commit` 每次 RSI 提交后重建 `out/`（带递归守卫，
  只重建不提交）；`out/` 作为生成物 gitignore（含构建时间只写 `site/.build.log`）。
  新任务在 `~/RSI/cases/<id>` 出现即自动入站；`/kp` 收尾也会重建。

设计参考由 `review_html.py` 生成的每 CASE `EXPERT_REVIEW.html`；站点只做聚合，不替代审计。

### 局域网发布

```bash
~/RSI/site/serve.sh 30001 0.0.0.0     # 后台：setsid nohup ~/RSI/site/serve.sh 30001 &
```

以 `out/` 为根（图/报告已在 `out/assets/` 下符号链接），局域网访问
`http://<本机IP>:30001/index.html`。无认证，仅限可信局域网；端口必须是 1..65535。

## 11. 风险与红线

- 页面可能与实时 audit 不一致 → C-site 自检 + stale 标记；不取代门禁。
- 大 CASE 图片过大 → 默认引用/缩略，P2 再内嵌。
- 与 `review_html.py` 重复 → 站点只做聚合与索引，详情链接现有专家页。
- 不能让生成器写回 CASE 或 skill；只读挂载，输出只进 `out/`。
- 不追求“全绿”叙事：FAIL/停止/回滚必须可见。

## 视觉设计系统 v2（unslop，2026-12-03）

样式只存在于 `build.py` 的 `CSS` 块（内联、离线、无 CDN）。改视觉只改那一块，不要散进各渲染函数。
v1 的 ui-ux-pro-max 令牌保留在 `design-system/rsi-x-kp-transport/`（`MASTER.md`/`tokens.css`/`tokens.json`）
作为历史；与 v2 冲突时以 `build.py` 的 CSS 为准。

- 风格：仪表面板（instrumented, quiet）。中性冷灰墨一阶到底，装饰性强调色 0 个。
- 中性阶：`--bg #F7F8FA`、`--surface #FFFFFF`、`--surface-2 #EFF1F5`、`--surface-3 #E4E8EF`；
  文字三级 `--ink #17181A` / `--ink-2 #4B515E` / `--ink-3 #7D8493`；
  hairline `rgba(23,24,26,.10)`，强 `.18`，弱 `.055`；暗色模式另给一套（`prefers-color-scheme`）。
- 唯一有颜色的地方是语义四态：`--pass #1F6F45`、`--fail #A82222`、`--warn #8A5A0B`、`--na #7D8493`。
  计数行里常见态（PASS / NA）是安静的灰，只有 FAIL / INCOMPLETE / BLOCKED_ENV 带色，红色只表示真异常。
- 字体：正文 Fira Sans（离线回退系统字体 / Noto / PingFang），数字与代码 Fira Code；
  字重只用 400/500；数字一律 `tabular-nums`；全站无大写宽字距、无小字负字距。
- 唯一的“时刻”：首页数据链 `chain_block`（k·p → TB → E_F → G/⟨ΔG⟩ 四段的真实 CASE 计数 + 刻度条），
  以及每个 CASE 页的 `gate_bar`（实时 vs 当时快照两条构成条）。
- 版本折叠：`series` 相同的任务只展开一张卡，取 `role: current` 的那版（没标注时按门禁 PASS 最多、
  再 FAIL 最少兜底，纯视图侧排序）；其余版本收进卡片底部的 `<details>`（默认折叠），
  每行是「标题 + 文件夹路径」，点进去是各自的详情页。
- 自动合并：`~/ucf/<doi>/cases/**` 下自动发现的分支，若与已标注 CASE 同处一个 DOI 项目目录，
  默认继承那条标注的 `series`（项目里没有已标注 series 时退回 DOI 目录名），所以同一篇论文
  新开的分支不会再多出一张“自动发现”卡；`~/RSI/cases/<id>` 的顶层 CASE 不受影响。
- 文件夹路径一律放在标题正下方（卡片与详情页都如此，等宽小字、可整体选中），
  方便对着文件系统核对这张卡到底来自哪个目录。
- 圆角三档（4 / 8 / 12 / 16，内层 = 外层 − padding）；阴影只留 1px 软阴影，浮层用 `--shadow-overlay`。
- 动效只有命名属性过渡（`--dur-1/2` + 一条 ease）：无 hover 位移、无循环动画、无 `transition-all`；
  `prefers-reduced-motion` 全关。
- 不变量：页面数字仍全部经 `Registry.num` 登记来源；样式改动不得触碰 `data.json` 的
  `cases/rsi/skill/timeline`；`--check` 的 S1–S4 必须 PASS。

### 改样式时的验收

1. `python3 build.py --check` → S1–S4 全 PASS。
2. 数字等价性：拿改动前的 `build.py` 与一份冻结的 `out/data.json`，用同一份 data 分别渲染新旧两版
   （`render_index`/`render_rsi`/`render_case`），要求 `旧页数字 − 新页数字 = ∅`；
   新增的只能是聚合计数、条带百分比这类几何值。
3. 截图核对 5 张：首页 / 任一 CASE 页 / RSI 页 / 420px 窄屏 / 暗色模式（headless chrome `--screenshot` 即可）。

### story 视频

`unslop-story/story.html` + `unslop-story/unslop-story.mp4`（2160×2160，9.2s，4 步 morph：Spacing /
Color and surfaces / Type and copy / Details）。渲染需要 `~/bin/ffmpeg`（带 libx264）与
`playwright-core`，命令：

```bash
cd /tmp/storyrun && PATH="$HOME/bin:$PATH" \
CHROME_PATH=$HOME/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome \
node ~/.agents/skills/unslop/scripts/story.mjs ~/RSI/site/unslop-story/story.html ~/RSI/site/unslop-story/unslop-story.mp4
```

story 里的数字是 2026-12-03 构建的快照，仅用于演示；站点数字一律以 `out/data.json` 为准。
