# M7（门禁改读库）实施证明

- 日期：2026-11-11
- 范围：`auditengine/`（M7-A 门禁项目行改读库、M7-B 等价证明）
- 口径：每条判据都给命令与原始输出；数字取本机实跑，不抄计划里的预估
- 状态：**不依赖账本的部分已完成**；Task 3（`claims` 落账）因文件被另一会话持有而顺延，
  该节留空并注明，不写成已完成

---

## 1. 回滚点与三段读数

| 点 | 哈希 | 内容 | 命令 | 原始读数 |
|---|---|---|---|---|
| R0 | `da489ab` | 承接并发会话的归档门禁增量（`gates.py` +144 / `test_check_project.py` +106），只做落盘与回滚点 | `pytest tests/engine -m "not slow" -q` | `571 passed in 148.36s` |
| R1 | `c95ff89` | M7-A：`store.read_only_rows` + `gates._ledger_row` 改读库 + 2 条判据 | 同上 | `573 passed in 151.29s` |
| R2 | `b23e581` | M7-B：读盘 vs 读库等价证明（合成案 + 19 文件真案夹具） | 同上 | `575 passed in 202.62s` |

> R0 的 571 与既有登记值 562 的差（+9）来自并发会话那批增量：它们自带用例，
> 本笔只是承接，不评价其判据强弱。

静态检查：

```
.venv/Scripts/python.exe -B -X utf8 -m ruff check auditengine/ tests/engine/
→ All checks passed!            (rc=0)
```

---

## 2. 判据清单（M7-A）

| 判据 | 钉住什么 | 改前 | 改后 |
|---|---|---|---|
| `test_ledger_row_reads_the_database_when_the_csv_is_stale` | 库里 `阶段=实施`、盘上 CSV 被写回 `准备` 时，`gates._ledger_row` 必须答 `实施` | **红**（`实施` vs `准备`） | 绿 |
| `test_read_only_rows_never_creates_a_database` | 纯 CSV 的根上 `read_only_rows` 返回 `None`，且**不新建** `.db` | **红**（`AttributeError`：函数还不存在） | 绿 |

这两条的价值在于它们**先红后绿**：第一条红在语义（不是缺函数），说明它测的是行为而非实现。

## 3. 等价证明（M7-B）

| 判据 | 输入 | 比什么 |
|---|---|---|
| `test_disk_and_db_agree_on_a_synthetic_root` | bootstrap 建根 + 一次 `store.enabled({"project"})` 写阶段（库盘已对齐） | `Finding(code, level)` 多重集 + `gates.exit_code`，且**两臂非空** |
| `test_disk_and_db_agree_on_the_desensitized_case` | `tests/engine/fixtures/case_desensitized`（19 文件 / 3 案 / 34 行），先 `open_conn` 建库再比 | 同上，逐案比 |

`2 passed in 2.25s`。

---

## 4. 变异证据（判据有牙）

做法：把 `gates._ledger_row` 里读库那一行改成 `rows = None`（等价于退回读盘），**不动**其他任何代码：

```
.venv/Scripts/python.exe -B -X utf8 -m pytest tests/engine/test_gates_read_db.py -q
→ 1 failed, 1 passed in 3.49s
→ FAILED tests/engine/test_gates_read_db.py::test_ledger_row_reads_the_database_when_the_csv_is_stale
→ 断言差异：- 实施 / + 准备
```

还原后：

```
git status --porcelain auditengine/gates.py     # 空
.venv/Scripts/python.exe ... pytest tests/engine/test_gates_read_db.py -q
→ 2 passed in 3.16s
```

**为什么只红一条**：第二条钉的是 `read_only_rows` 不建库，与"门禁是否调它"无关，所以变异
在位时仍绿。这正是两条判据各管一件事的证据，不是漏测。

---

## 5. M7 的实际边界（量出来的）

| 表 | 门禁读哪里 | 依据 |
|---|---|---|
| `issue` / `evidence` / `item` | **已经是库** | `ledger._rows` 按 `store.is_switched(table)` 分支（`ledger.py:31-35`），M5 起如此 |
| `project` | **本次改为库**，库不可用时回落 CSV | `gates._ledger_row` → `store.read_only_rows` |
| `dict_item` / `dict_category` / `dict_aux` / `dict_data_category` | **仍读盘** | 属 N106（需 `0003` 违规表把"跨文件重号"做成库层显式违规），本轮不做 |

`store.read_only_rows` 的三条拒绝条件（文件不存在 / 版本不等于包内 head / 打不开）都返回
`None`，由调用方回落 —— 回落是行为，不是异常，也**不发日志**（理由：`check` 只写门禁报告与
变更日志，为一条回落再写一行会让每次只读检查都改变更日志，副作用大于问题本身）。

---

## 6. 已知例外（如实标注，不掩盖）

`mypy app/` 仍 **exit 1**，4 条错误全在本轮未改动文件：

```
app/services/_backup_20261027_122901.py:827   var-annotated
app/services/_backup_20261027_122901.py:1191  func-returns-value
app/services/_backup_20261027_122901.py:1202  func-returns-value
app/services/system_settings_store.py:66      assignment
```

`Found 4 errors in 2 files (checked 287 source files)` —— 与批 3 提交前后**同数同位置**，
不是本轮引入。`auditengine/` 不在 `mypy app/` 的口径内（N93 已登记）。

---

## 7. 未完成（不得读成已完成）

1. **Task 3 账本落账**：`.superpowers/claims/{hush.tsv,hush.tsv.expected,refactor.tsv.expected}`
   仍为 `M`。补丁已在副本上验证（上限 7→2、新增 `refactor-probability-label-ceiling=0`、
   显式 `newline="\n"`），**待释放后落账**。届时 `claims-check.sh` 预期仍 rc=1
   （7 条既有漂移 + 上限行落账后消失）。
2. **`app/api` 上限仍为 2**：`audit.py` / `workpapers.py` 由另一会话持有。
3. **Task 5 现成项目探测**：未开工（`schemathesis` / `import-linter` / `mutmut` 的许可证与
   可达性未核，不得写成"已采用"）。

---

## 8. 复跑（按顺序，逐条独立读 rc）

```bash
git -c safe.directory='*' log --oneline -4
.venv/Scripts/python.exe -B -X utf8 -m pytest tests/engine/test_gates_read_db.py -q
.venv/Scripts/python.exe -B -X utf8 -m pytest tests/engine/test_gates_disk_vs_db.py -q
.venv/Scripts/python.exe -B -X utf8 -m pytest tests/engine -m "not slow" -q        # 期望 575 passed
.venv/Scripts/python.exe -B -X utf8 -m ruff check auditengine/ tests/engine/
.venv/Scripts/python.exe -B -X utf8 -m mypy app/                                   # 既有 4 条例外
```
