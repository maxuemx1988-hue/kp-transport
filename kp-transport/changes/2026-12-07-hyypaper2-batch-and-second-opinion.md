# 2026-12-07 hyypaper2 五篇批量 + 条件性 model-2 第二意见

## 背景

用户要求用 RSI kp-transport 依次处理 `/public/home/maxue/hyypaper2` 的五篇论文，每篇都要有
输出；失败要给出理由并继续。全程 model-1 主流水线 + 配置 image-OCR；不允许中途暂停。

## 结果（截至本次记录）

| # | 论文 | CASE | 状态 |
|---|---|---|---|
| 1 | EPL 79, 57003 | `ucf/10.1209_0295-5075_79_57003/cases/hyypaper2-routeA-v240` | 报告已出；B4 线成本、P5 预算、K1b 后端、H1 证书未决 |
| 2 | JPSJ 87, 034701 | `ucf/10.7566_JPSJ.87.034701/cases/hyypaper2-bhz-ucf` | **COMPLETE task**（37 PASS / 12 NA / 3 可选 INCOMPLETE） |
| 3 | J. Comput. Electron. 13, 950 | `ucf/10.1007_s10825-014.0613-9/cases/armchair-derivation` | F2/F4/F5 PASS；D1/D2/B4 未决 |
| 4 | PRB 85, 155308 | `ucf/10.1103_PhysRevB.85.155308/cases/ti-bulk-ucf` | **COMPLETE task** |
| 5 | PRB 54, 11602 | `ucf/10.1103_PhysRevB.54.11602/cases/hyypaper2-fullflow` | **COMPLETE task** |

Paper 2 新 CASE 的物理：干净极限 G=2.0 e²/h（QSHI 平台），金属相 δG 在 W≥0.1 eV 饱和到
0.5513，对预先注册的 β=2 UCF √(4/15)=0.5164 为 6.8%（flat spread 0.0024）。

## 流程修复

1. 批量驱动 `drive.py`：某个 phase `run` 失败即调用官方 `iterate.auto`，只归档 proposal，
   不执行；`KP_NO_AUTO_ON_FAIL=1` 可关闭。
2. 复盘确认：物理 FAIL 默认仍由 model 1 诊断；model 2 只在 model 1 连续两次调用失败时接管。
3. 条件性第二意见（opt-in）：`second_opinion.py <CASE> [--dry-run]`，仅限软件/报告类
   阻塞（F1/F2/F3/F5/D2）、model 1 轮次已 no_progress/reverted、每 CASE 最多 1 次；运行时从
   共享 key 派生 model-2 配置到 0700 临时文件并删除。已同步到
   `skill references/11-auto-iteration.md`。
4. 实测：Paper 3 的第二意见正确诊断报告/图过期，重生成后 F2/F5 FAIL→PASS；Paper 1 的
   “迭代历史数字未注册”假设被 `REPORT.md`（明写无迭代会话）证伪。结论：对报告/provenance
   有用，对科学/范围/算力阻塞无用，默认不接管。

## 站点

`~/RSI/site/build.py` 重建：23 个任务、664 个登记数字；新 CASE
`10.7566_JPSJ.87.034701__hyypaper2-bhz-ucf` 页面已生成。站点只读，签收只认 `audit.py`。

## 发布

- skill 仓库提交 `b64a418` 并推送到 `origin/main`（`6e1568e..b64a418`）；`pytest tests` 289 passed。
- 提交前扫描无 `sk-` 密钥；`scripts/wire.py.bak-p4` 被 `.gitignore` 排除。
- RSI 资产仓库仅本地提交（无 remote）。key 与私有 session/scratch 不进入版本库。
