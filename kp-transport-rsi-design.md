# kp-transport RSI 执行方案

**版本：v5（自动命令取证、diff 校验和归档准入）**
**依据**：[参考清单](./kp-transport-rsi-reference.md)；本项目的 RSI 目标由用户定义。  
**适用范围**：kp-transport skill 的跨任务经验记忆，以及基于多次任务反馈改进任务编排、工具调用策略、脚本和模板。  
**状态**：live skill v1.2.0 已接入 agent 自动诊断/修复规程、`enter` 入口、`run` 命令取证、自动 diff 和 F4 档案准入。`report.py` 自动附入 REPORT.md。旧只读分诊器仍为可选助手，不是循环执行器。

---

## 1. 目标与设计原则

### 目标

1. 将任务经验独立保存为长期记忆，在新任务或遇到相似问题时按需检索。
2. 根据多次任务成功与失败，持续改进 kp-transport 的编排、工具调用策略、脚本和模板。

### 设计原则

- **agent 执行，脚本取证**：活动 agent 根据任务授权自主调查和修复普通可逆实现缺陷；归档脚本不独立调用模型。涉及未授权科学裁决、注册承诺变化或超预算时停止并汇报。
- **记忆是有条件的经验，不是权威**：经验要带适用范围、证据和状态。未复核的观察只能提示，不能替代论文原文、CASE 结果或 gate。
- **修改要有明确收益和成本**：不是每个失败都需要改 skill；先判断它是模型/论文差异、环境问题、CASE 配置错误，还是可复用的工具/流程缺陷。
- **保留现有物理取证契约**：不改变 CASE 的 `spec/` 唯一入口、锚点预注册、append-only ledger、数字来源登记和四态 gate 语义。
- **按影响验证**：改文档不跑完整物理系综；改物理生产代码也不能只以普通单元测试证明正确。
- **历史可还原**：复用 Git 记录 skill 修改，CASE 的 `reports/ledger.jsonl` 仍记录物理任务历史；不再造一条平行哈希链。

---

## 2. 精简架构

最小系统包含两类长期记忆、一份使用规则、可选只读分诊器，以及 live skill 中的迭代归档接口。CASE 纠错沿用原 ledger；不建 Campaign 服务、第二套 ledger、RSI gate registry 或 dashboard。

建议目录：

```text
/public/home/maxue/RSI/kp-transport/
  README.md                 # 本方案的简短入口和状态
  policy.md                 # 何时检索、何时记忆、何时改 skill、验证等级
  memory/
    INDEX.md                # 主题、关键词、适用范围、条目路径
    entries/
      <topic>.md            # 一条可复用经验；避免把整份 CASE 复制进来
  changes/
    INDEX.md                # 改进记录状态索引
    YYYY-MM-DD-<slug>.md    # 一次改进的假设、改动、验证与结论
  templates/
    memory.md
    change.md
```

- `memory/` 回答：**以后遇到什么情况，可以复用哪条经验？**
- `changes/` 回答：**为什么改了 skill，改前预期什么，验证后观察到什么？**
- `policy.md` 是短操作规程，不是另一份知识库。
- 原始证据留在 CASE 的 `LOG.md`、`FINDINGS.md`、`reports/ledger.jsonl`、`results/`、测试和论文定位中；记忆只保存稳定结论及指针。
- 目录不需要和 skill 代码混在一起。skill 文件仍位于 `~/.pi/agent/skills/kp-transport/`。

### 版本基线（2026-11-30 已建立）

两个独立仓库，分别标识“可执行 skill”与“RSI 资产”：

| 仓库 | 路径 | commit | tag | remote |
|---|---|---|---|---|
| kp-transport skill | `~/.pi/agent/skills/kp-transport` | `6e1568e` | `v1.0.0` | `origin` GitHub（`origin/main` 同 commit） |
| RSI 资产 | `~/RSI` | `d450d2b` | `baseline-2026-11-30` | 无（仅本地） |

记录时两个工作树都干净。skill 仓库**就地**建在 live skill 路径上（而不是 RSI 侧符号链接），因此只有一个工作树，不存在源目录/部署目录分叉；Pi 加载器实测解析到 live `kp-transport`，0 个同名冲突。skill 的 `VERSION` 与 `SKILL.md` frontmatter 都是 `1.0.0`。

注意事项：

- `origin/main` 在本地指向同一个 commit，说明曾 fetch 或 push；本轮没有再 push，也不断言远端已是最新。
- baseline tag 只标识“当时的状态”，不表示代码经过重新科学审查。
- 后续每次接受的 skill 改动都追加新 commit；不改写历史，不用 `reset --hard` 覆盖有用户数据的工作树。

---

## 3. 经验记忆

### 3.1 条目格式

每个条目一页 Markdown。不要再维护 `fact / observed / verified / convention` 多轨状态机：这些标签把知识类别和证据强度混为一谈。使用一个清晰的状态字段即可：

- `candidate`：从一条任务记录提炼，尚未确认可迁移。
- `active`：证据、适用条件清楚，值得后续检索；这不等于物理定律或 gate。
- `retired`：已过期、被反例推翻或不再适用，保留用于避免重复踩坑。

条目模板：

```markdown
# <短标题>

- id: MEM-YYYYMMDD-<slug>
- status: candidate | active | retired
- topics: <gate / solver / statistics / paper-reading / workflow 等>
- applies_when: <模型、边界条件、算法版本、症状或任务阶段>
- last_reviewed: YYYY-MM-DD

## 经验
<一句到三句，可执行、带条件的结论。区分 observation 与解释。>

## 怎么用
<遇到什么触发条件时采取什么行动；必要时明确“不要据此改变什么”。>

## 证据
- <CASE 路径 + 文件 + ledger n / JSON pointer / 行标记 / 测试名 / 论文页式号>

## 限制与反例
<尚未验证之处、已知反例、依赖版本；没有则写“尚无已知反例”，不要留空。>

## 修订历史
- YYYY-MM-DD：创建/确认/修订/退役；原因与新证据。
```

**关键约定**

- `applies_when` 必填且可用来判断是否检索；范围不清就保持 `candidate`。
- 将“看到的现象”和“认为的机制”分开写。相关性不能直接写成因果结论。
- `active` 至少有一条可定位证据；涉及物理事实时优先引用论文原文、解析关系、独立后端或可运行测试。只引用单次 run 时，条目仍应明确是一次观察。
- `active` 不是可信级别的自动晋升，也不能单独支撑 gate、论文断言、锚点或报告数字。
- 发现矛盾时更新条目状态与索引，并记录反例；不删除旧经验。
- 不把大量原始日志、完整 JSON 结果或可重建图表复制进记忆。

### 3.2 什么时候写

**值得记忆**：能改变后续任务的判断、排错顺序、工具选择、解释边界或预防措施。

**不值得单独记忆**：一次性路径、纯粹任务进度、没有复用条件的琐事、尚未定位的数字、已有程序输出的原样转录。

在以下时机检查是否有新经验：

- CASE 得到最终 `audit.py --target report` 结果后；
- 关键问题通过便宜判别实验解决后；
- 某项尝试被证明无效、被回滚，或与旧经验矛盾时。

无新经验是有效结果，不必为了增长条目数而写记忆。

### 3.3 按需检索

开始新 CASE、切换阶段遇阻，或准备更改判断/工具策略时检索。先在 `INDEX.md` 查关键词，再搜索条目：

```bash
cd "$HOME/RSI/kp-transport"
rg -n -i '关键词|gate code|症状' memory/INDEX.md memory/entries/
```

只读最相关的少数条目，并核对 `applies_when`、skill 版本、CASE 几何/引线/操作定义是否匹配。把检索结果当作行动建议；遇到物理结果时仍回到原论文和当前 CASE 的机器证据。

每次使用后，在相应任务记录或记忆修订历史标注 `used`、`not applicable`、`contradicted` 之一及原因。不要仅凭使用者自评就宣称记忆提升了成功率。

### 3.4 如何判断检索是否有用

初期不另造量化系统。每次出现明显命中时，在改进/任务记录留一个轻量结果：

- 命中且避免了具体错误或重复试验：`useful`，并指向证据；
- 命中但不适用：`not applicable`，说明哪个条件不匹配；
- 命中后被反例否定：`contradicted`，更新或退役条目；
- 没有相关记忆：`miss`，若经验值得复用则新增候选。

积累足够多、且确实有决策价值后，再抽样做**同一任务/同一条件**下的有记忆与无记忆对比，记录错误数、重复计算或完成时间。没有对照证据前只报告使用记录，不称“检索带来了增益”。

---

## 4. Skill 改进记录与工作流演化

### 4.1 不是每个失败都要改 skill

先把结果归入下面一类，再决定行动：

| 类型 | 例子 | 默认动作 |
|---|---|---|
| 论文/模型事实不一致 | 论文几何、简并、引线或统计量定义尚未厘清 | 查文献、解析极限或做判别实验；更新 CASE 决策/候选记忆，不因结果不符就改 gate |
| CASE 配置或输入错误 | 轴、基矢、锚点、预算或操作定义写错 | 修当前 CASE；仅当同类错误有可推广的预防方式时再提 skill 改进 |
| 环境问题 | 依赖不可用、BLAS 线程或硬件问题 | 记录环境与可复现命令；不要把环境限制编码成物理规则 |
| 可复用工具/流程缺陷 | 静默 no-op、报错信息不足、下一步命令错误、反复手工排错 | 创建改进记录，设计测试或 trace replay，再改 skill |
| 单纯策略低效 | 多次调用不必要工具、反复读取无关文件、任务编排走弯路 | 收集跨任务例子，先改流程文字或提示，再比较执行成本与正确性 |

**出现一次也可修复**确定的软件缺陷或可能破坏数字正确性的严重问题。要求“重复两次才许改”会让已知缺陷继续伤害任务。跨任务重复证据是把局部修复推广成通用策略的依据，不是修 bug 的前置条件。

### 4.2 受监督分诊器（已实现初版）

入口：`kp-transport/rsi/review.py`。示例：

```bash
python3 ~/RSI/kp-transport/rsi/review.py --case /path/to/CASE
python3 ~/RSI/kp-transport/rsi/review.py --case /path/to/CASE --json
```

行为边界：

- 调用已安装 skill 的 `audit.py --json --no-write`，读取 audit 和 CASE ledger；
- 输出 gate 分类、需要检查的证据、不能采取的自动动作，以及关键词匹配的 RSI memory；
- 默认只写 `/public/home/maxue/RSI/kp-transport/reviews/<case>/` 下的审阅工作表；拒绝把输出写进 CASE；
- 非零退出码表示存在 FAIL/INCOMPLETE/BLOCKED gate，不表示分诊器本身崩溃；JSON 可供上层 agent 读取；
- 不推断 root cause，不改 CASE/spec/skill，不运行修复命令，不自动提交。memory 命中是建议，不是依据充分性的判决。

`RULES` 表是旧分诊器的提示，不是第二套 gate registry；未映射 gate 不会被忽略或放行。该工具仍只读。正式迭代由 live skill `references/11-auto-iteration.md` 指挥活动 agent 执行：普通可逆修复无需反复请求确认；未授权科学裁决和注册承诺变化是停止条件。

### 4.3 每个改进一份记录

一次改进聚焦一个**问题/假设**，可合理触及多个相关文件；“单变量”指能解释清楚的行为变化，不等于只能改一个文件。使用模板 `changes/YYYY-MM-DD-<slug>.md`：

```markdown
# <改进标题>

- status: proposed | testing | accepted | rejected | reverted
- date: YYYY-MM-DD
- owner: <人/agent>
- target: <脚本、模板、文档或流程>
- related_memory: <MEM id 或 none>
- evidence: <CASE/trace/test/ledger 定位>

## 问题与适用范围
<发生了什么？在哪类任务/阶段/环境出现？>

## 假设与预期
<拟议改动如何解决问题？预期改善什么，不能降低什么？>

## 改动
<commit hash / diff 路径；记录所有相关文件。>

## 验证计划与实测
<改前基线、命令、CASE、输出位置；预期/实测并列。>

## 结论
<接受/拒绝/回滚及原因；是否新增或修订记忆；后续限制。>
```

改动前写完“问题与适用范围、假设与预期、验证计划”。结果出来后补实测，不得倒填成事前预测。失败提案和回滚原因也保留；Git 负责代码 diff 和恢复，记录负责实验理由与结果。

### 4.4 比较策略是否有效

对任务编排或工具策略，基线不是物理数字相同，而是在**同一组任务条件**下比较：

- 任务能否完成并通过现有物理 gate；
- 是否触发相同的审计结论；
- 无效/重复的工具调用、返工轮次、手动介入；
- 墙钟时间或算力（只有这些指标确实重要时才记录）。

尽量用相邻、相似的 CASE 或保留的 trace 做成对比较。样本少、任务条件变了或工作流同时改了多个方面时，结论标为初步证据，不声称因果收益。

---

## 5. 按风险分级验证

物理数字“变化”不是通用失败条件。文档/编排改动不应影响结果；物理 bug 修复可能应该改变结果。检查重点是：差异是否可解释、旧结果是否标为 stale、相关物理判据是否得到独立支持。

### V0：记忆或文档

适用：新增/修改记忆条目、使用说明、目录索引，不改可执行流程。

1. 检查条目有适用条件和证据指针，`INDEX.md` 与文件一致；
2. 检查没有把一次 observation 写成物理事实、没有手写/改写 CASE 数字来源；
3. 对文档里的命令和路径做基本核对。

### V1：任务编排、工具调用策略、模板、报告呈现

适用：`next.py` 的建议/排序、skill 说明、模板、非物理的报告或界面逻辑。

1. 改前记录一个相似的基线任务或 trace；
2. 运行相关定向测试，再运行适当的 skill 测试；
3. 对同一 trace/相近任务按新旧策略比较行动选择、无效调用、返工和人工介入；
4. 对受影响的 CASE 运行相应 `audit.py` 阶段，确认没有改变既有 gate 判定或遗漏审计。

### V2：物理生产者、统计分析、门禁或数字来源链

适用：`common.PHYSICS`、`model.py`、离散化/lead/RGF/ensemble/stats/predict、`checks.py`、锚点逻辑、`report.py` 数字登记等。

1. 先记录旧代码指纹、受影响 CASE、预期的数值/状态变化和判别依据；
2. 跑定向测试、相关测试文件和完整 `pytest tests -q`；环境限制要明确记录，不得将未运行当作通过；
3. 在隔离 CASE 或独立工作树验证，不直接覆盖唯一可用结果；
4. 跑相关 CASE 的 `audit.py`，检查解析极限、清洁极限、独立后端或论文锚点中适用的部分；
5. 若修复会改变物理结果，说明旧数字为何 stale，并按 CASE 协议重跑相关生产阶段；不要要求数值完全不变；
6. 若修改 gate/阈值/评估逻辑，另找未参与改动设计的检查路径（例如独立解析解、后端或冻结的历史 trace）核查，避免被测代码与唯一评估器一起变化。

**验证原则**：测试绿色证明代码通过这些测试；只有独立物理判据与事前注册的 CASE/论文锚点能支持物理结论。策略改进要有工作流指标，不能拿单元测试通过代替效用。

### 回退与接受

- 失败、预期收益不见、出现不能解释的回归：撤回代码改动或另开修复；记录状态设为 `rejected`/`reverted`，不删历史。
- 通过适用级别的验证：记录状态设为 `accepted`，合并/发布，并新增或更新对应记忆条目。
- 高风险改动无法取得必要独立证据：保持未接受，不用主观判断绕过。

---

## 6. 日常操作步骤

### 新任务开始

1. 确认使用的 skill 版本与 CASE 目录；
2. 按关键词检索相关记忆；
3. 检查记忆的适用条件和证据来源；
4. 不匹配时不套用，必要时记 `not applicable`。

### 任务结束或遇到关键失败

1. 保留当前 CASE 的 `LOG.md`、`FINDINGS.md`、`reports/ledger.jsonl` 和 gate 输出；
2. 判断问题类别（§4.1）；
3. 有可复用知识就新增/更新 `memory/entries/`，同步 `memory/INDEX.md`；
4. 若需改 skill，先创建 `changes/` 记录，再编辑；
5. 按 §5 选择 V0/V1/V2 验证级别；
6. 补齐改进记录的实测与结论；接受的改动合并后，更新 memory 状态和索引。

### 建议的 Git 操作

在独立的 kp-transport skill Git 工作树中：

```bash
git status --short
git diff --check
git diff -- <changed-paths>
# 验证通过后，由维护者审阅并提交
```

不要用 `reset --hard`、`checkout --` 或清理命令回滚有用户数据的工作树。回滚应针对明确的改动，通过反向补丁、人工恢复或 Git commit 完成，并保留原因。

---

## 7. 首次落地计划

以下记录从手工记忆到只读分诊的落地阶段；当前 agent 自动迭代规程见本文件末尾以及 live skill `references/11-auto-iteration.md`。自动记忆晋升和后台模型服务尚未启用。

### 第 0 步：建立基线（已完成 2026-11-30）

1. 已检查 live skill 版本、目录内容、缓存/生成物和现存改动；
2. 已建立两个仓库：skill 就地基线 `6e1568e`/`v1.0.0`，RSI 资产基线 `d450d2b`/`baseline-2026-11-30`；
3. 已确认 Pi 实际加载 live `kp-transport`，0 个同名冲突；
4. 已在 `changes/INDEX.md` 与 `kp-transport/README.md` 记录 baseline commit、tag、remote 与部署路径。

**验收**：当前 skill 路径 `~/.pi/agent/skills/kp-transport`、版本 `1.0.0`、commit `6e1568e`、工作树干净；无文件被静默覆盖。基线 tag 只标识状态，不代表重新科学审查。

### 第 1 步：建立手工记忆库

1. 先使用已建立的资产目录 `/public/home/maxue/RSI/kp-transport/`，不重复建第二套库；
2. 已从两个 CASE 建立初始条目：`memory/entries/delta_G-operation.md`、`separate-leads.md`、`size-rungs.md`，并保留一个关于报告一致性的 `candidate` 条目；
3. 从已存在的 CASE 日志、FINDINGS、tests 和 reports 中挑选候选经验；先用 `candidate`，核对原始证据后才设为 `active`；
4. 每条条目都保留来源路径、适用条件、限制和反例。不能只从总结复制结论；必须回到机器结果、决策文件或测试核对。

**当前验收状态**：`delta_G` 操作定义、独立引线验证、size rung 一致性已写成 `active` 条目；报告一致性保持 `candidate`，因为 v5 的 F2 FAIL 需要进一步确认报告生成时序，不能仅凭一个快照归因。

### 第 2 步：记录一次真实 skill 改进

已基于两个历史 CASE 建立回顾性记录：`changes/2026-11-30-liu2014-agNR-v5.md` 与 `changes/2026-11-30-prb111-separate-leads.md`。它们将无法从当时文件证明的事前预测标为未重建，不伪造 proposal 时间线；现有日志有改动摘要，但 skill 的 `v1.0.0` 基线建立于这些历史改动**之后**，所以这些回顾性记录无法用 commit 定位当时的真实 diff。

**后续验收**：从下一次真实 skill 修改开始，编辑前建立记录，保存实际 diff/commit，并关联实测结果；不追补或虚构旧 commit。

### 第 3 步：跨下一轮任务检索和更新

在下一个不同 CASE 开始时检索第 1 步的条目；按适用条件判断采纳与否；结束后记录命中结果并检视是否出现反例。

**验收**：记忆确实在任务决策前被查看；其采用/不采用有简短理由；若有差异，索引和条目被更新。

### 第 4 步：受监督分诊（已实现初版）

只读脚本 `kp-transport/rsi/review.py` 执行 `audit.py --json --no-write`，按 gate 分类红灯，匹配少量 memory 条目，并把审阅工作表写到 RSI 资产目录。它不修改 CASE、不执行修复命令、不改锚点/预算/阈值，也不把记忆提升成事实。

```bash
python3 ~/RSI/kp-transport/rsi/review.py --case ~/RSI/cases/liu2014-agNR-g4
```

输出 `reviews/<case>/triage-<UTC>.md`；退出码 1 表示仍有 blocker。当前只是确定性分诊，不会从摘要自动推断 root cause。每项建议都必须人工核对 CASE 的 JSON、原文和 ledger；关键词记忆命中只作线索。

**验收**：在 g4 CASE 上得到 T1 FAIL、T4 INCOMPLETE 的分诊；CASE 文件未改变；`tests/test_review.py` 覆盖保护 gate、E3、memory retired 过滤和只读约束。

---

## 8. 衡量方案是否值得继续

前几轮先做定性记录，不预设“命中率必须上升”或“坏改动必须被拦下”等目标。每完成一个可比任务，回顾：

- 是否找到过往相关经验，适用条件是否正确；
- 是否避免重复排错/无效调用，或减少重新查文献的工作；
- skill 修改是否改善策略表现，同时保留物理验证质量；
- 记录、检索与验证自身用了多少时间，是否值得。

积累一批可比任务后再设阈值。RSI 不追求记忆条目数、gate 数、拦截数或自动化模块数；目标是降低重复错误和无效工作，并保持每个物理数字的证据链。

---

## 9. 与参考材料的取舍

保留参考清单中直接服务两项目标的机制：

- **EviSkill / FGSE**：经验绑定证据、写清条件与验证办法；
- **ACE / Memp**：将成功与失败整理成可复用过程知识，允许修订和退役；
- **ExpGraph**：记忆价值最终要看检索是否改善后续任务；先用轻量有/无记忆比较，不先建学习型检索器；
- **SIM / AHE / HarnessFix**：累积 harness 改动理由与结果，按具体问题局部修订；
- **SkillAA / VERSE / ELITE**：关键改动要定向验证、回归验证并可恢复；
- **WikiSkill**：原始 CASE 证据与可编辑的知识摘要分离。

暂缓：独立 Campaign 管理器、第二套哈希链、全套 M/H gate 编号、强制所有改动 holdout、固定零容差、收缩编辑预算、记忆效用打分器和 RSI dashboard。只有真实摩擦证明必要时再引入。

---

## 10. 参考路径与注意事项

- 方法分类与摘要：[kp-transport-rsi-reference.md](./kp-transport-rsi-reference.md)。该清单基于站点摘要整理，未逐篇复核原文；是设计线索，不是性能证据。
- skill 一页摘要：`~/.pi/agent/skills/kp-transport/knowledge/rsi-playbook.md`。
- RSI 初始资产：`/public/home/maxue/RSI/kp-transport/README.md`；目录含记忆索引、3 条 active 经验、1 条 candidate 经验和两条回顾性改进记录。
- 案例证据：`/public/home/maxue/ucf/liu2014-agNR-v5/` 与 `/public/home/maxue/ucf/prb111-separate-leads/`；使用前应重新检查当前文件、gate 状态和代码版本。
- archive v0.15.5 的 `knowledge/books.json` 与 `scripts/books.py` 是历史实现，可借鉴其证据意识；不要把旧代码或旧路径视为当前 live skill 的接口。

**当前可用闭环**：活动 agent 读取 live skill 的 `references/11-auto-iteration.md` 后，检索 memory、执行 audit、登记假设、运行判别实验、做可逆修复、验证并保留/回滚；每轮使用 `iterate.py start/begin/end/stop` 在 CASE ledger 与 `reports/iterations/` 归档。`report.py` 自动附上档案；无法归因、无进展、预算耗尽、需要科学裁决或满足注册预期/容差时结束并说明结果。停止不会覆盖 gate 判决。

默认最多三轮、连续两轮无进展停止；计算仍受原注册预算约束。v1.2.0 新会话要求 `iterate.py run --timeout SECONDS -- executable args...` 捕获实际输出、退出码及源码指纹，`end` 自动生成快照 diff；修改后声称 improved 必须有当前源码的成功捕获检查。每轮最多八个命令、会话最多一小时捕获墙钟；重复假设/证据/源码的尝试被拒绝。F4 检查归档完整与会话结束，阻断未完成报告准入；历史手工日志标为自报证据。实现与模板见 live skill 的 `scripts/iterate.py`、`templates/iteration/` 和 `references/11-auto-iteration.md`。本次 g4 CASE 已完成诊断归档演示，报告保留 T1 FAIL/T4 INCOMPLETE。
