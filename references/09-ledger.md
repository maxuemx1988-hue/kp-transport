# 09 · ledger：让 R4–R8 变成可执行的东西

`reports/ledger.jsonl` 是 append-only 的哈希链。一行一个事件：

```json
{"kind":"ensemble","n":12,"time":"...","sha_prev":"e9ae...","sha":"7c1f...",
 "sha_code":"...","sha_code_all":"...","sha_model":"...","sha_thresholds":"...",
 "sha_anchors":"...","status":"PASS","nconf":120,"wall_s":48.8,...}
```

`sha = sha256(去掉 sha 字段的整行)`，`sha_prev` 指向前一行。
读链时逐行验证，任何插入/删除/改数都会断链（门禁 P2）。

---

## 1. 每个事件自动带上的指纹

| 字段 | 内容 | 作用 |
|---|---|---|
| `sha_code` | 物理生产者代码的 sha（`common.PHYSICS`） | P6：改了求解器，旧数字失效 |
| `sha_code_all` | 全部 `PRODUCERS` 的 sha | 仅信息（改报告模板不失效） |
| `sha_model` / `sha_thresholds` / `sha_anchors` | 三份关键 spec 文件的 sha | 改阈值/锚点即 stale |
| `sha_leads` | `spec/leads.yaml` 的 sha（`mode: same` 时为空） | 改引线 = 改器件：旧的 `G`/`ΔG` 不能拿来解释新的接触 |
| `sha_prev` / `sha` | 链 | P2 |

**基线条目只算 `ensemble` / `stats` / `predict`**。`result`（清洁极限）不算：
否则改完求解器只要重跑那条很便宜的 `solve.py clean`，旧的系综数字就会被"重新盖章"成
当前指纹——这是 R7 最隐蔽的一个洞。同理，`ensemble.py` 的 resume 会比对
`physics_sha + model_sha`，不一致就**拒绝复用**缓存（日志里写 `resume refused`），
因为把旧代码算出的 `G` 换成今天的指纹，比重新算一遍便宜得多、也危险得多。

为什么不把 `plateau.json`、`budget.json` 也算进冻结集：
它们必须在 **pilot 之后**才能定（窗口要看扩散区位置），
冻结它们会把合法的"pilot → 注册"流程变成违规。
它们各自的"先注册后使用"由 P3/P5 单独检查。

`spec/leads.yaml` 进的是 **hard stale** 集（`HARD = code, model, leads, thresholds, anchors`）：
引线决定边界条件，换引线得到的 `T` 是另一个器件的 `T`，不能只算"soft"。
改 `leads.yaml` 想保留旧数字只有一条路——重开 CASE（R4 的同一逻辑）。

## 2. 事件种类

| kind | 写入者 | 关键字段 |
|---|---|---|
| `register` | `register.py` | 三份文件的 sha、anchors 摘要、`after_pilot` |
| `pilot` | `ensemble.py --pilot` | `per_config`、`projected_cpuh`（永不作为结果） |
| `result` | `solve.py clean` | `T_over_gN`、`n_modes`、`status` |
| `ensemble` | `ensemble.py` | `nconf`、`wall_s`、`seeds` 摘要 |
| `stats` | `stats.py` | `window`、`delta_mean`、`verdicts`、`status` |
| `predict` | `predict.py` | `beta`、`pred`、`meas`、`verdict` |
| `report` | `report.py` | 引用条目数、`figures` |
| `decision` | 手工（`ledger.py` 命令行） | `id`、`chosen`、`why`（追加，不可编辑） |

## 3. 查询接口

```python
import ledger
ledger.entries(ctx)                       # 全部，验证链
ledger.first(ctx, "register"), ledger.last(ctx, "ensemble")
ledger.of(ctx, "pilot")                   # 某一类的全部
ledger.registered_before(ctx, "ensemble") # 第一条 ensemble 之前的 register
ledger.stale(ctx)                         # [(字段, 旧sha, 新sha)] 门禁 P6 用
```

`registered_before` 就是 R4 的实现：它取"目标事件之前**最后一次** register"，
所以 pilot → register → ensemble 合法，ensemble → register 不合法（P3 红）。

## 4. 三条不可违反的操作纪律

1. **永不编辑 `ledger.jsonl`**。改一行就断链；想改历史只能开新 CASE
   （`init.py --reset` 把整个 `reports/` 与 `results/` 移进 `archive/<stamp>/`）。
2. **`--fresh` 不清空 ledger**，它只清 `results/*.json` 里的数据并重新开始记
   （新的 ensemble 条目追加在后面）。历史可见，这是刻意的。
3. **决策只能追加**。要改 `decisions.json`：先 `init.py --reset`（新 CASE），
   或者在 ledger 追加一条 `decision` 说明"推翻哪一条、为什么"。

## 5. 报告里的每个数字都指回这里

`report.py` 的 `Num` 类：

```python
n = Num(ctx)                     # 每个 f-string 里的数字都走这里
f"<dG> = {n(p['delta_mean'], '.4f', 'results/stats.json')}"
```

每一处返回 `text` 并登记 `(text, source, value, ledger_n)` 到 `reports/numbers.json`。
门禁 F1 拿 `numbers.json` 对 REPORT.md 里的所有数字做反查：
有任何一个凑不上 → 红。这就是 R7 的机械实现（"数字不许手写"）。

## 6. 记录一次决策（示例）

```bash
python3 - <<'PY'
import ledger, common
ctx = common.Ctx(common.find_root("."))
ledger.append(ctx, "decision", {"id": "g_convention",
    "chosen": "显式自旋基矢, g=1", "why": "2x2 含 |up>,|down>"}, tag="manual")
PY
```

`decisions.json` 是"当前有效"的视图，ledger 是它不可篡改的历史。
两者不一致时，以 ledger 为准，并把 `decisions.json` 补写成一致（并记录原因）。

## 7. 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| `chain broken at n=...` | 手工改过 jsonl | 从 `archive/` 恢复，或 reset |
| P6 红的字段是 `code` | 改了求解器 | 重跑该数字（`--fresh`），或接受 stale |
| P6 红 `thresholds` | 改了阈值 | 阈值是判据：reset 开新 CASE |
| P3 红 "anchor registered after result" | 先跑后注册 | reset，按 register → 生产的顺序重来 |
