# 站点视觉重做：安装并使用 ui-ux-pro-max

- id: CHG-20261202-ui-ux-pro-max-site
- status: accepted（视觉/令牌；不改数据与物理结论）
- date: 2026-12-02
- target: `~/.pi/agent/skills/ui-ux-pro-max`（安装）；`~/RSI/site/{build.py,DESIGN.md,design-system/}`
- evidence: `~/RSI/site/design-system/rsi-x-kp-transport/{MASTER.md,tokens.css,tokens.json}`

## 背景

站点卡片“丑、字体字号混乱”，且此前两版样式一次未生效（旧 CSS 未替换成功）、一次被并发会话的
新结构（`.cols2`）与我的旧 CSS（`.tgrid/.metric`）叠加，导致布局与字号不统一。

## 操作

1. 安装 skill：`git clone` 后复制 `.claude/skills/ui-ux-pro-max`（含 `scripts/`、`references/`、
   `data/`）到 `~/.pi/agent/skills/ui-ux-pro-max`；pi 加载器已能识别，无重名冲突。
2. 用其设计系统：`search.py "internal analytics report dashboard data-dense editorial"
   --design-system --density 7 --variance 4 --persist --tokens css`，令牌落盘到 `site/design-system/`。
3. 按其输出重写 `build.py` 的 CSS：Data-Dense Dashboard 风格；primary `#1E40AF`、
   accent `#D97706`、bg `#F8FAFC`、border `#DBEAFE`；正文 Fira Sans、数字/代码 Fira Code
   （离线回退系统字体，不引 CDN）。
4. 修并发叠加：恢复 `tile()` 兼容函数；CSS 覆盖全部真实 class（36/36）。

## 验收与限制

- 生成器重建正常（15 任务、420 登记数字），类名覆盖自检 0 个未样式化。
- 基准 16px、行高 1.6、语义化 CSS 变量、`:focus-visible`、`prefers-reduced-motion`、
  响应断点 768/900px、暗色模式。
- 无障碍微调：小字强调色改用 `#B45309`（满足 4.5:1），`#D97706` 仅作品牌强调。
- 字体未从 Google Fonts 拉取（保持离线）；若允许联网可改为 `@import` 以获得真正的 Fira。

## 备注

本次提交同时包含并发会话在工作区里的任务契约改动（`tasks.yaml`/`build.py`/`DESIGN.md`），
按其现状一并提交，未改动其 RSI 记录文件。
