# references/ — 按需读取

SKILL.md 是流程；这里的文件是"为什么"和"细节"。不用一次读完，
每条门禁红的时候最多需要其中一篇。

| 文件 | 什么时候读 |
|---|---|
| `01-checklists.md` | 开始一个新 CASE、写 `spec/model.yaml` 之前。**四张清单的权威版本** |
| `02-spec-format.md` | 每个 YAML/JSON 字段的含义与默认值 |
| `03-lattice-mapping.md` | **k·p → 紧束缚格点模型**：动量→格点映射、块结构、磁场 Peierls 相位、`T = g·N` 为什么是恒等式 |
| `13-principal-layer-geometry.md` | **square/honeycomb/自定义晶格 → H00/H01**：实空间几何、跃迁壳层、主层重建及 H1 门禁 |
| `04-solver-rgf-qep.md` | 求解器细节、lead 自能、`G_11` 与模基 S 矩阵、为什么不用 decimation |
| `05-disorder-ensemble.md` | 无序种类、种子链、预算、pilot/生产分界、多轴扫描、局域化长度 |
| `06-plateau-scaling.md` | 电导平台/涨落幅度：三种"平台"的区别、四个判定、尺寸收敛、`L/xi` |
| `07-rmt-ucf.md` | **电子涨落/UCF**：三重分类、UCF 常数 δG、P(s)、β 只能由对称性定 |
| `08-gates.md` | 门禁完整表：每道门防什么、NA 什么时候合法 |
| `09-ledger.md` | 哈希链、事件种类、R4–R8 的机械实现、reset 纪律 |
| `10-faq-troubleshooting.md` | 症状 → 原因 → 怎么证实（先怀疑模型与自己） |
| `11-auto-iteration.md` | agent 自动纠错循环、停止条件、CASE 迭代档案和报告接口 |
| `12-task-acceptance-provenance.md` | 任务契约、入口/最终验收、逐数字出处、Var(G)目标/网页输入与兼容 |
| `15-ucf-platform-objective.md` | 新默认研究目标、shape family自动选择、独立选窗确认、扩散与方差门禁 |
| `17-web-validation-replay.md` | 独立本地验证求解、严格条件匹配、后验残差、W2离线审计与有界诊断 |
| `16-model2-fullflow-takeover.md` | 终止任务的 model2 新CASE全流程接管、预算继承、审批和恢复限制 |
| `14-assurance-runtime-statistics.md` | Mira 五项改进：结构化诊断、reference 独立性、进程/发布恢复、不可变样本、bootstrap 与峰位网格限制 |

## 给专家看的页面

`scripts/review_html.py --root <CASE>` 生成 `<CASE>/reports/EXPERT_REVIEW.html`：单文件、
图以 base64 内嵌、无外链。它把每条论文断言（`spec/extracted.json`，逐字 + 定位）与
本工具的结果并排放，再附门禁表、事前决策表、与论文的差异清单、开放问题。
数字全部从 `results/` 读，手写的只有散文——所以它证明"我们照这个做的"，
不证明"这个数是对的"：后者只认 `audit.py`。

## 最少必读的三篇

1. `01-checklists.md`：四张清单，写 spec 之前。
2. `08-gates.md`：红门意味着什么，不要靠猜。
3. `06-plateau-scaling.md` 或 `07-rmt-ucf.md`：取决于你要报的是 `G(W)` 还是 `ΔG`。

## 一条口径

所有 reference 里的数字要么是**解析常数**（如 `sqrt(2/15) = 0.3651`），
要么是**示例 CASE 的实测值**（`examples/toy2band`）。示例值不会被写进任何模板，
也不会被其它 CASE 继承——新 CASE 的锚点必须自己注册、自己比对（R4）。
