# D3 复审 R1（独立量测，目标是推翻）

复审人：R1 子代理。日期 2026-10-24。被审物：`.superpowers/d3/D3_report.md`、
`.superpowers/d3/lab_d3.py`、`.superpowers/evidence/d3_lab_run1.txt`。

## 0. 硬约束自证（我自己量的，不是引用你的）

| 项 | 值 |
|---|---|
| 开始时 `md5sum < data/audit.db` | `e3bc3f69e50025fdcd4ce927bd4cdc18` |
| 结束时（3 次 lab + 3 次探针 + 只读巡检之后） | `e3bc3f69e50025fdcd4ce927bd4cdc18` |
| `ls data/ \| grep -- "-shm\|-wal" \| wc -l` | `0`（开始与结束各一次） |
| `ls output/data_collection/databases/` | 只有 `default.db`（无 `-shm/-wal`；我用 `mode=ro&immutable=1` 读它） |
| 新建文件 | 仅 `.superpowers/d3/D3_review_R1.md`；探针在 `%TEMP%`（`rv_probe1/2/3.py`），未进仓库 |
| git | 未执行任何 add/commit/stash/checkout/clean |
| 进程 | 只跑 `.venv/Scripts/python.exe … lab_d3.py`（前台阻塞，自己退场）与探针（`hs.remove_scratch_dir` 拆场）；没杀过任何进程 |
| 凭据 | 全文无口令/token；项目句柄只留前 8 位 |

你的脚本我**原样跑通**（3 次，exit 0 各一次，没有改过它一行）。

## 1. 「缺哪 1000 行由 SQLite 的任意返回顺序决定」——**这句过头，要收回来**

命令与读数：

1. `for i in 1 2 3; do .venv/Scripts/python.exe -X utf8 .superpowers/d3/lab_d3.py; done`
   三次都是 `[profile/t_d3_fixture] … total_rows=6000 amount: total=5000 sum=10000.0`
   与 `[profile-fast/…] sum=12000.0`。**`amount.sum` 没有一次不同。**
2. 自建一次性副本（`%TEMP%`，`UniversalDataCollector(work_dir=临时目录)`，不碰仓库）：
   造 6000 行、`amount = 行号`（设计真值 `18003000.0`）。
   - `get_data_profile` 连跑 3 次：`sum=12502500.0` ×3。
     `12502500.0` 恰是 `sum(1..5000)` —— **样本 = 导入顺序的前 5000 行**，不是任意 5000 行。
   - 裸 SQL 连跑 5 次 `SELECT MIN(_row_id), MAX(_row_id), COUNT(*), SUM(amount) FROM (SELECT * FROM t LIMIT 5000)`
     → 5 次全等 `(1,5000) n=5000 sum=12502500.0`。
   - `sqlite_master` 里 DDL：`CREATE TABLE "t_rv_a" ("_row_id" INTEGER PRIMARY KEY AUTOINCREMENT, …)`；
     `PRAGMA index_list` = `[]`（除 pk 外无索引）。→ 全表 b-tree 扫描按 rowid 升序，`LIMIT` 取到的就是 rowid 最小那 5000 行。
   - 扰动：`DELETE … WHERE _row_id <= 50` + `INSERT` 一行 → 再跑 3 次仍全等 `(51,5050) sum=12752500.0`，
     画像 `sum=12752500.0`。→ 缺的是"当前 rowid 序的尾部 1000 行"，会随数据增删**移动**，但同数据下可复现。

判定：你报告里 `由 SQLite 的任意返回顺序决定` 与 `同一个 CSV 重跑两次可能给出不同的` 两句，**我推翻**。
25 次读数（3×端点 + 3×画像 + 5×裸 SQL + 3×扰动后）没有一个不同值。
保留的部分：`缺的那 2000.0 是整整 1000 行的金额` 成立（实测 6000×2.0 给 10000.0）；
`SELECT * … LIMIT 5000` 不带 `ORDER BY` 在 SQLite 语义上仍是"未指定"，所以**不能**把"稳定"当契约写进测试断言之外——
但"重跑可能变"不是事实陈述，是修辞。缺陷本身（把样本和印成 `sum`、与 `total_rows` 并排）不受影响。

## 2. `/profile-fast` 的 12000.0 **不是**"一定对的那一份"

我自己的独立 SQL（同一份临时副本）：`SELECT COUNT(*), COUNT(amount), SUM(amount) FROM t`。
读数（列 `amount` 声明 REAL、无 NULL 的那张）：`fast.sum=18003000.0` == 我的 `SUM` == 设计真值。这一列上你没错。

但三条口径瑕疵是我量出来的，不是推的：

- **列类型在词表外就静默不算数**：`t_rv_b(text_num TEXT)` 全是 `"2.0"`、只有 1 行是 `"N/A"`。
  `/profile` 给 `sum=9998.0`（= 样本里 4999×2.0，且静默跳过 `N/A`），
  `profile-fast` 对该列**根本没有 `sum` 键**（只回 `{'null_rate': 0.0}`）。
  ⇒ "两个同名指标谁更可信"取决于列被声明成什么类型，不是恒定 fast 对。
- **`fast` 的 `sum` 没有配套分母**：numeric 列只给 `null_count/null_rate/distinct_count/min/max/avg/sum`，
  没有 `count`/`non_null`。实测 `t_rv_b.amount`：我的 SQL = `(6000, 5000, 5000.0)`，fast 报 `sum=5000.0`、
  `null_rate=0.1667`，但没有任何字段说"这个 sum 只覆盖 5000/6000 行"。你的 NULL 语义那条批评（分母少 1 行没声明）
  **对 fast 同样成立**，你在报告里只对 `/profile` 说了这事。
- **`null_rate` 两边分母不同**：fast 用全表 `total_rows`（0.1667，对），`/profile` 用样本（0.0，错）。
  ⇒ 修正你的措辞：fast 不是"另一套全量聚合"这么干净——`同名指标两份口径` 这句成立，
  但"`才是 SQL 全量聚合那一套`"要限定成"在被声明为数值类型的列上，fast 是全量"。

未测出反例的（诚实登记）：浮点漂移。两列 `0.1 × 6000` 的 SQL `SUM` = `600.0`，与 `Decimal("0.1")*6000` 相等；
单列样本先被 §附 那条导入缺陷毁了，所以我**没有**拿到 fast 的 float 反证。

## 3. `issue_count` 复用 `evidence_count`：不是"有意的历史契约"，但你的定性偏重

- 前端文案我亲自看了：`frontend/src/modules/audit/pages/Projects.tsx:336-338` 是 `title: '问题数'` 配 `dataIndex: 'issue_count'`；
  `grep -rn "证据数" frontend/src | wc -l` = **0**。⇒ "前端那本来就叫证据数"这个反命题不成立，
  你"`「问题数」就是「证据数」`"在界面层没有被反驳掉。
- 成文契约：`grep -rn "issue_count|document_count" docs README.md` = **0 命中**；`docs/` 里根本没有这个字段的定义。
  所以它不是"有意的历史契约"——**没有任何成文契约**。
- 但要降级一半：本仓把"证据行"当"问题行"是**一以贯之**的实现，不是这一处的笔误。
  `app/api/audit.py:104`（`_project_to_dict`）与 `:423` 两处同一写法；`CreateEvidenceRequest.issue` 的
  description 就是 `问题描述`；文书侧我把 1 条证据喂进 `/from-project` 得到 `issues_count=1`。
  ⇒ 正确定性是"命名/契约缺失 + 一个表的行被当两个指标印"，**不是**"数据错误"；
  仍然站得住的是 `document_count` 写死 0：`grep -rn "__tablename__" app/infrastructure/*.py | grep -i document` = 0 命中、
  `grep -rn "create_table.*documents" alembic/versions/*.py` = 0 命中 ⇒ 无处可算（我自己量的，没引用你的 `sqlite_master` 说法）。

## 4. 画像那条的爆炸半径：**界面可达、文书不可达、本机数据量今天触发不了**

- 库在哪：`settings.upload_dir` 默认 `./output`（`app/core/config.py:413`）→
  `app/services/data_collector.py:182-188` 拼出 `output/data_collection/databases/default.db`。
  它存在（36864 B，mtime 10-20）。只读巡检：表 = `t_vouchers`(5 行)、`t_合同`(2)、`t_b`(3)、`t_a`(3)。
  ⇒ **今天本机没有任何一张表过 5000 行**，截断在真实数据上不可达；要一张 >5000 行的凭证/台账导入才触发。
- 消费点（有，但只在一处）：`frontend/src/modules/audit/pages/DataCollection.tsx:704` 调 `getGlobalProfile()`，
  渲染里 `:800` 是 `{ title: '合计', dataIndex: 'sum' }`，同一视图 `:748` 是 `{ title: '记录数', dataIndex: 'total_rows' }`
  ⇒ 全表行数与样本合计**并排印在同一个界面**，比你写的"两个分母并排放着"更具体、更可读。
- 反向发现：按表那个 `数据画像` 按钮（`:514`）的结果存进 `_tableProfile`，全文件**没有一处读取**（`:78`）
  ⇒ `/tables/{table_name}/profile` 这条端点路径今天没有渲染点——我三次 lab 跑的那个读数，界面上看不见。
- 文书/结论链路：**没有**画像消费点。`grep get_data_profile app --include=*.py` 只命中
  `app/api/data_collection.py:264/271/431`；`report_generation_service.py`、`report_v2.py` 里 0 命中。
  ⇒ 你的"审计员会读到"若指正式文书，**降级**为"审计员在数据画像页会读到，但不在文书里"。
  并且：`审计员会读到` 这 6 个字在 `D3_report.md` 和 `d3_lab_run1.txt` 里 grep **各 0 命中**——
  它只出现在复审题目里，所以我**不引**它，也不替它辩护。

## 5. `risk_level=high` 而 `high_severity_count=0`：**不撤回**，但成因比你写的多一条

- 成文语义我找了：`docs/USER_MANUAL.md`、`README.md`、`docs/KNOWN_GAPS.md` 里**没有** report `risk_level=high` 的定义
  （`grep -rn risk_level docs README.md` 只命中 `KNOWN_GAPS.md:81/188` 的"投影丢字段"与 plans 里的 LLM schema）。
  ⇒ 没有文档说"high 是或关系"，也没有文档说"high 必须 ≥1 条高危"。
- 实现与**仓内既定意图**一致地矛盾：`app/services/report_generation_service.py` 的 G4 注释直接把
  `这里数成 0` 写成人所共知的缺陷，`tests/test_report_approval_gate.py` 里 6 条 `high_severity_count == 1` 的钉子
  （`:1280/:1304/:1326/:1561/:1665/:1706`，我 grep 到的）。⇒ 你的期待有代码注释 + 测试做依据，不是个人直觉。
  所以我**推翻不了**这条；`等级与计数自相矛盾` 可以留着。
- 但你要改一处：`成因是实现里 high 的判据是` + `high_count>0 或 total_amount>1_000_000` 只解释了
  **为什么是 high**，没解释 **0**。见 §6：`from-project` 那条路径上 `high_severity_count` 结构上恒为 0。

## 6.（加分题）三条高危计数路径的差分

**题面第三条不存在**：`grep -n "high\|HIGH\|risk" app/api/dashboard.py` = **0 命中**。
`dashboard.py:153` 的 `by_sev[r.severity.value]` 数的是规则引擎的规则条数，与证据/结论无关。
⇒ "按枚举比较的那一支"我只能记为**不存在**，差分在两支 + 我的独立判据之间做。

谓词级读数（`%TEMP%` 里直接问产品代码，`HIGH_SEVERITY_VALUES` = `['high','严重','重大','高']`）：

| 取值 | `normalize_severity()`（文书那一支） | SQL 精确成员（门禁 `report_gate.py:75` 那一支） |
|---|---|---|
| `high` | `high` | 命中 |
| `HIGH` | `high` | **不命中** |
| `HIGH `（尾空格） | `high`（docstring 里 `都是 \`high\`` 那一行明写大小写与首尾空白不参与判断） | **不命中** |
| `重大` | `high` | 命中 |

端到端（hush_server 一次性副本，`项目 20decd7c…`，原有证据 0 行）：

1. `POST /api/v1/projects/{pid}/evidences` body `severity="HIGH "` → HTTP 200，
   响应 `severity='HIGH '`，库里 `('HIGH ', length 5, amount 7.5)` ⇒ **尾空格经产品写入口可达**
   （`evidences.severity` 不过 `normalize_severity`；`audit_findings` 那侧才过）。
2. `POST /api/v1/reports/from-project/{pid}` → HTTP 200
   `high_severity_count=0  issues_count=1  risk_level=low  total_amount=7.5`。
   机制（`app/api/report_v2.py:416-426`）：投影只带 `id/issue/amount/regulation_basis/status/created_at`，
   **没有 `severity` 键** → `generate_from_project` 里 `ev.get("severity")` 恒 `None` → 退回 `_severity_from_status`，
   而该函数 docstring 自陈 `永远不可能推出 high`。
3. 门禁那一支：我往 `audit_findings` 插两条（`high`/`HIGH `，`reviewed=0`）**失败了**——
   我用 `contextlib.suppress(Exception)` 把它吞了，读数 `[库里两条结论] = []`，
   所以 409 的 `high_total` 我**没端到端量到**（见 §8）。谓词级读数仍有效。

判定：**同一个项目可以同时给出两个高危计数**，而且比你 §三.5/§三.6 写的更糟：
文书侧 `high_severity_count` 在 `from-project` 这条**产品主路径**上恒为 0（无论证据标什么严重度），
门禁侧只认四个精确字面量（`HIGH`/`HIGH ` 这类大小写/空白变体它看不见，而产品自己的写入口能把 `'HIGH '` 存进 `evidences`）。
两支对同一条"高危"各说一套，且各自都"自洽"。附带修正：`app/api/report_v2.py:25-26` 你已引用过，
这一族在 `docs/KNOWN_GAPS.md` 有编号（N56 讲"重投影把字段丢了"）——所以新写的部分应是
"N56 家族在 `from-project` 的 severity 上**仍然开着**（你实测 0），它不是新缺陷而是旧账的一处未清"。

## 附：我自己撞出来的两条（不在你题目里，也不在你的报告里）

**单列 CSV 的分隔符嗅探会静默改数/清值（我认为比画像截断更 P0，因为它在数据源头）。**
`app/services/data_collector.py:372-377` 无条件采纳 `csv.Sniffer()` 的结果并**覆盖**调用方给的 `delimiter=","`，
而 Sniffer 的首块只有 4096 字节、单列纯数字文件的候选分隔符里含数字本身。读数（`%TEMP%`，6000 行一份）：

| CSV 内容 | 嗅出的分隔符 | 存进去 | `SUM` |
|---|---|---|---|
| `amount` 列全 `0.1` | `'1'` | `typeof=real`，值全 `0.0`，6000 行**非 NULL** | `0.0`（真值 600.0） |
| `amount` 列全 `2.0` | `'2'` | 列被声明 `TEXT`、6000 个 `NULL` | `NULL`（真值 12000.0） |
| `amount` 列全 `10.1` | `'1'` | 同上，全 `NULL` | `NULL`（真值 60600.0） |
| **两列** `item_name,amount`（你 fixture 的形状） | `','` | `real` 0.1 | `600.0` == `Decimal` 真值 |

⇒ 对你的 C 层意味着什么：`/profile`=10000.0 vs `/profile-fast`=12000.0 这两个读数我复现了，结论不动；
但你写"这张表该有多少行、合计该是多少**不由任何实现决定**"——在单列形状上它**恰好由实现决定**，
你的 fixture 只是因为带了第二列才躲过这条。钉判据时要么固定两列，要么把嗅探器这条先修掉。

## 7. 我推翻不了 / 我不同意的

- 推翻不了 §2 的"两个分母并排、字段名叫 `sum`"：实测在界面 `合计` + `记录数` 上直接成立（§4）。
- 推翻不了 §三.1 的跨项目求和：`app/api/dashboard.py:124-127` 我读了，`func.sum(Evidence.amount)` 无 project 过滤。
- 推翻不了 §三.2 的 `draft = total − active`（`dashboard.py:110` 原文如此）。
- 推翻不了 §三.4 的 `pending_reviews`：`docs/USER_MANUAL.md:207` 我逐字看了是 `待审核问题数`，代码数 `evidences.status='pending'`。
- 推翻不了 §三.5 的"自相矛盾"（§5）；只推翻它的"成因"独占性。
- **不同意一处措辞**：`同名指标两份口径` 后面接"`/profile-fast` 才是 SQL 全量聚合那一套"过于干净（§2 前两条）。

## 8. 我没能验的、以及缺什么

1. **门禁端到端的 `high_total`**：我的 `INSERT INTO audit_findings` 失败且被我自己 `suppress` 吞了
   （`String(10)`/必填列/时间戳之一）。缺：把异常打出来重跑一次，或改走 `POST /api/v1/findings` 的产品写入口
   （但那条会 `normalize_severity`，`'HIGH '` 落库就变 `high`，反而**造不出**尾空格行——这个悖论本身就值得写进下一轮）。
2. **`/api/v1/reports/v2` 那支（调用方自报 issues）没跑成**：openapi 里我没匹配到该路径（我的 `endswith("v2")` 猜错前缀）。
   缺：从 openapi 里把 `operationId` 列出来再选。
3. `app/reports/` 是否真无产品调用点：我没复核你那句 UNVERIFIED 的 grep。
4. `risk_score → risk_level` 四套阈值对账：没跑。
5. dashboard 60 s 缓存与 `draft` 减法的关系：没跑。
6. 画像 5000 上限的**跨版本**稳定性：我只在本机这一版 SQLite 上取到 25 次恒等；"顺序稳定"不等于"契约稳定"，
   我没有第二个版本的对照读数。
7. `reports` 表那两行逐字段相同（`byte_size` 3531 等）：我**没有**独立复量，只引了你的读数。
