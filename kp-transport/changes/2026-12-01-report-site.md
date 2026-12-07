# RSI × kp-transport 汇报站点（P0/P1）

- id: CHG-20261201-report-site
- status: accepted（视图工具；不改变物理结论）
- date: 2026-12-01
- target: `~/RSI/site/{DESIGN.md,build.py,tasks.yaml}`、`~/RSI/.git/hooks/post-commit`、`/kp` 提示
- related_memory: MEM-20261130-copied-case-consistency（输入一致性）、iteration-evidence-automation 记录
- evidence: `~/RSI/site/out/{index.html,rsi.html,cases/*,data.json}`

## 问题

RSI 与 kp-transport 的产出分散在各 CASE 的 `results/`、`ledger.jsonl`、`iterations/` 与
RSI 的 `memory/`、`changes/`、git 历史里，缺少一个“每次新增任务就更新”的统一视图，
难以同时看到物理结果与 RSI 成果。

## 方案与实现

只读静态站点：`build.py` 逐 CASE 现跑 `audit.py --json --no-write`，读
results（clean/ensemble/stats/predict/wire/backend）、ledger 迭代事件、spec/model.yaml，
以及 RSI 的记忆/改进/评审与 skill facts/git 时间线，产出总览、单任务、RSI 三页与 data.json。

- 中文；图引用原图（相对路径）；包含 `~/ucf` 历史 CASE 与 `~/RSI/cases` 自动发现。
- 每个数字经 Registry 登记来源，渲染后自检（181 个登记数字全部出现）。
- 输出按输入内容寻址（signature），确定性可复现。
- 自动跑：RSI `post-commit` 钩子重建 `out/`（递归守卫，只重建不提交）；`out/` gitignore。
- 明确“视图而非签收”：实时重审与历史快照并列，历史 CASE 在更严门禁下的额外 FAIL 标为协议漂移。

## 观察到的问题与修正

1. 初始钩子用 `--no-verify` 试图阻止递归，但 `post-commit` 不受其影响，配合时间戳导致
   6 次噪声提交；已改为递归守卫 + 只重建不提交，并软重置清理噪声提交。
2. 页面含 git 时间线 + 构建时间戳 → 每次提交后页面都变（自引用）；已改为内容寻址签名，
   并把站点自身提交排除出时间线，`out/` 转为生成物忽略。

## 验证

- `python3 ~/RSI/site/build.py`：7 任务、181 登记数字、integrity ok；重复构建字节一致。
- 图片相对路径经 `os.path.isfile` 校验全部可达（g4、prb111 各 4 张）。
- 钩子提交后 `git status` 对 `site/` 干净（无 auto-rebuild 噪声提交）。

## 限制

页面是**视图**，不参与签收（签收只认 `audit.py --target report`）；历史 CASE 的“协议漂移”
不代表新物理发现；RSI 活动量（记忆条数、迭代次数）不等于成功。未做 P2（图内嵌、时间线美化、
本地服务器、导出）。

## Revision history

- 2026-12-01: 初始化 P0/P1，含自动构建钩子与确定性输出。
