# 134201：标准图交付规范明确化（一张图一个 PNG）

用户指出：输出图片规范没有写清“每张图一个 PNG”，而 134201 把多张图汇总成了一个 PNG。

## 规范缺口（原状）

SKILL.md 只写了“不能用自定义汇总图替代标准图”并列出各图名，未明确“一张标准图一个
独立 PNG 文件”，也未禁止 contact sheet / montage / 多面板合并图。F5 逐文件核验
FIGURES 清单，但忽略 CASE `figures/` 中的额外 PNG，所以放进一张汇总图不会被发现。

## 已修

- SKILL.md 图片交付核对：明确每张标准图 = 一个独立单图 PNG，文件名与清单逐一对应；
  一个文件只放一张图；禁止 contact sheet / montage / 九宫格 / 双面板合并充当交付，
  禁止用汇总名覆盖标准图名；CASE `figures/` 出现未登记 PNG 即 F5 FAIL。项目级索引图
  只能放项目 `reports/`（如 `reports/figures-index/`），用不重名文件名，标注为辅助索引。
- `scripts/plots.py::check_figures` 新增未登记 PNG 检查；多面板文件按“未登记图”或
  “字节变更”被拒。新增回归 `test_figure_delivery.py::test_montage_or_contact_sheet_is_not_a_deliverable`。
- references/12 新增“2b. One standard figure per PNG”；08-gates F5 行、02-spec-format
  `figures/` 说明、11-auto-iteration 收尾步骤同步。
- 134201 整理：删除根目录所有汇总 PNG（`diagnostic_transport.png`、`fermi_sections.png`、
  与标准图同名的双面板 `subbands.png`、两个 7 面板 contact 图）；`standard_figures_contact_sheet.png`
  移到 `reports/figures-index/coverage_index.png` 并标注可选索引。summarize.py 改为输出
  单面板索引图（mean / fluctuation / 每 CASE Fermi section），不再在多面板 figure 上画两个子图。
  各 CASE 仍为 7 个独立标准 PNG。
- 因 plots.py 改动，plot-code 哈希变化曾被 F5 正确判为需重生成；用 `plots.py` 重渲染两 CASE
  后 F5 PASS。科学结果文件未改动。

## 验证

- 完整套件：**219 passed**（新增 1 项）。
- 134201：两 CASE F5 PASS，各 7 张单图 PNG；项目 `project_report.py` PASS；README/REPORT/
  FIGURE_COMPLETION/VALIDATION 链接无断链；根 `figures/` 目录已移除。
- 134201 历史 CASE 结果哈希未改；旧 schema-1 报告在新规则下仍显示为未核验（预期兼容行为）。

## 仍需注意

F5 能阻止汇总图冒充交付和覆盖标准名，但不能从像素判断一张已由 plots.py 生成的图是否
“语义上多子图”。该约束靠 producer 代码（每个函数一个 fig、一个 `_save` 文件名）保证；
新增标准图时应保持“一个函数一个文件”。项目级索引图按定义是可选附加物，不参与 CASE 验收。
