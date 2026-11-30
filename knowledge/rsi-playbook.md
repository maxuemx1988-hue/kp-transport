# RSI 执行摘要（一页版）

> 面向 kp-transport 的两条自演化目标。来源：Awesome RSI methods（`~/RSI/kp-transport-rsi-reference.md` 为完整版）。
> 本页只给「做什么、抄谁、接到哪个文件」。

## 两条目标

1. **记忆**：任务经验**独立**写入长期记忆，后期任务**按需检索**。
2. **编排演化**：按**多次任务**的成功/失败，持续改 `scripts/`、`next.py` STEP 顺序、工具调用策略、`references/`、`templates/`。

二者是**两种产物、两套门禁**，混在一起必出事故。

## 三条护栏（违反则落到红灯侧）

- **记忆不是数字来源**：数字仍须追到 `results/` + `reports/ledger.jsonl`（R7）。记忆只给线索。
- **记忆可证伪、可退役**：经验写成「前置条件 + 预期效果 + 验证器」的假设，反馈来了要能撤回；否则污染后续任务。
- **编排改动必须**：限定可编辑面 + 确定性门控（`audit.py`）+ 回归探针 + 回滚 + 事前注册预期（R4）。

## 两轴的门禁

| | ① 记忆 | ② 编排/工具/脚本/模板 |
|---|---|---|
| 产物 | Non-parametric（Context/Memory） | Harness code / Skill / Parametric |
| 判据 | 可溯源 + 可证伪 + 检索时对「无记忆基线」有增益 | 门控全绿 + 无回归 + 独立 CASE 选型 |
| 风险 | 污染、过期、检索不到 | 过拟合本 CASE、泄漏、退化、破红线 |
| 动作 | 写入→链接→检索→退役 | 归因→局部改→门控→回滚/晋升回归 |

## 两轴交界：一次任务喂两条轴，且分离

```
run trace ──┬──> 记忆条目（软、可检索、可退役）      → 后期 CASE 检索
            └──> harness 补丁（硬、过 audit 才生效） → 后续任务编排
```

抄这四条交界设计：
- **WikiSkill 2608.27454**：原始 trace 层**不可变** + 派生 wiki 可改写；**被拒的 skill 编辑不丢证据**
  → 对应 `reports/ledger.jsonl`（不可篡改）与 `REPORT.md`（可重建）分离。
- **SIM 2611.18856**：给编排器一份**编辑记忆**，按「反复出现的 harness 问题」分组，记 rationale/预测/实测；跨 CASE 继续 → 目标②自己的记忆。
- **TTSE 2609.24289**：环境事实与条件过程**分轨**，反馈来了退役误导规则 → `knowledge/` 与 `decisions.json` 分家。
- **AHE 2604.25850**：分层诊断→文件级编辑→用**下一轮结果**确认或回滚每个预测改动。

## 目标① 该抄谁

**写入/组织**：EviSkill 2610.05030（编辑绑定可重放证据）｜FGSE 2611.14326（假设=前置条件+补丁+预期+验证器）｜Memp 2508.06433（过程记忆的加/改/废弃）｜ACE 2510.04618（playbook 增量+去重）｜A-MEM 2502.12110（结构化 note + 链接修订）。

**检索**：ExpGraph 2605.30712（用「相对无记忆基线的实测增益」学检索）｜HyperSkill 2608.16114（超图双路径 + 按效用剪枝）｜ReasoningBank 2509.25140。

**证伪/退役（必须有）**：FGSE 2611.14326（超违例上限自动停用）｜TTSE 2609.24289｜EvoBelief 2610.12789｜TRACE 2608.22793（对比成功/失败行为再重写）。

> 现成的落地形态：旧分支 `_archive/kp-transport-v0.15.5/knowledge/books.json` 的知识阶梯
> （`observed / verified / convention`）+ `scripts/books.py check`——那正是目标①的机制，值得复活。

## 目标② 该抄谁

**门控/验证**：ELITE 2611.21056（无下游评测，确定性门控 + 编译/接口/冒烟）｜VERSE 2610.02616（验证草稿、重放失败、跟踪回归、独立任务选型）｜HarnessBank 2607.13683（过门控才接纳）｜SpecForge 2610.15708（从失败测试反推规格）。

**归因/局部改/回滚**：HarnessFix 2606.06324（归因到具体步骤/组件）｜SkillAA 2609.20455（归因到节点+定向验证+回滚）｜ModularRSI 2609.14857（分模块演化）｜SkillCompiler 2610.39508（明确逻辑编译成程序，隔离重放才入库）。

**预算/防退化**：RRSI 2609.24972（收缩编辑预算+泄漏检查）｜SkillAdam 2609.08944（issue tracker+自适应预算）｜SkillRevise 2606.01139｜EvoGuard 2611.06444（文本改动也过成对选择器+格式门控）｜SkillEvoReg 2609.30861。

**工程骨架**：Proteus（声明可编辑面+验证后激活+版本快照）｜Reef（回执+胜过当前才发布+版本历史）。

**评测自评**：HarnessOpt-Bench 2608.06301（昂贵+随机评测）｜Evo-Bench 2608.09096｜RSIGym 2610.10310｜PATH-Bench 2608.01149。

## 接进 kp-transport 的位置

| 组件 | 目标 | 抄谁 | 动作 |
|---|---|---|---|
| `knowledge/`（本目录，跨 CASE） | ① | EviSkill+TTSE+EvoBelief | 每条经验带 `source=` 与 `applies_when`；事实/过程分轨；矛盾即退役 |
| 检索 | ① | ExpGraph+HyperSkill | 证明「对无记忆基线有增益」才保留；按效用剪枝 |
| `reports/ledger.jsonl` | ①/② | WikiSkill | 保持不可变；派生报告可重建；被拒改动也留 trace |
| `next.py` 的 STEP 顺序 | ② | ModularRSI+AHE | 分模块演化；每改一步要有预测→下轮确认/回滚 |
| `scripts/*.py` | ② | ELITE+HarnessFix+SkillCompiler | 只改门控实现，改完必过 `audit.py`；归因到具体脚本 |
| `references/*.md`、`templates/*` | ② | EvoGuard+SpecForge | 文本改动也走成对/格式门控；从失败门禁反推规格 |
| `spec/`（anchors/decisions/budget/thresholds） | ② | FGSE+SkillAA+RRSI | 预期先注册；单变量归因；编辑预算收缩；不通过回滚 |
| 整个 loop | ② | Proteus+Reef | 声明可编辑面；版本快照；候选胜过当前才发布 |

## 阅读顺序

1. 两轴骨架：**ELITE**（②）+ **EviSkill**（①）。
2. 交界与编辑记忆：**SIM**、**WikiSkill**、**TTSE**、**AHE**。
3. 记忆入库/检索：**Memp**、**ACE**、**ReasoningBank**、**ExpGraph**。
4. 防退化与预算：**RRSI**、**SkillAdam**、**EvoGuard**、**SkillEvoReg**。
5. 工程/评测：**Proteus**、**Reef**、**HarnessOpt-Bench**。

---
*完整版（含论文 ID、维度分类、四档原始清单、数据解析说明）：`~/RSI/kp-transport-rsi-reference.md`。*
