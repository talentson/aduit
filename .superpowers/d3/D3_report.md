# D3 报告：审计数字对不对（差分实现）

题目（可证伪的那句）：**产品对外报告的每一个数字，是否与"用另一条路径独立算出来的同一个数"相等？**
端点返回 200 与"那个金额/比例/条数是对的"是两件事；审计产品里数字错就是整体失败。

三份读数互相独立：A = 产品端点；B = 我自己算两遍（纯 SQL 与 pandas，先互相对账）；
C = **构造出来的真值** —— 我写一份 6000 行、`amount` 恒为 2.0 的 CSV，从产品自己的
`/data-collection/upload` 进去，于是"这张表该有多少行、合计该是多少"不由任何实现决定。

跑法：`.venv/Scripts/python.exe -X utf8 .superpowers/d3/lab_d3.py`（HEAD `6412437`，2026-10-24）
原始输出：`.superpowers/evidence/d3_lab_run1.txt`（md5 `406de3bf5285…`；入库前扫凭据：
三条真值 0 命中、JWT/Bearer 形态 0 命中）。全程只读 scratch 副本，主库
`data/audit.db` 跑前跑后 md5 均为 `e3bc3f69e500…`（钉值），未留 `-shm/-wal`。

## 一、B 层：两份独立重算先对账

`SQL=(10, 9, 66940750.0)` 与 `pandas=(10, 9, 66940750.0)` 一致（行数 / 有金额行数 / 金额和）。
这一步的意义是把"我的实现"从等式里消掉：后面凡是产品值与这个三元组不符，就不是我又算错了一遍。

## 二、C 层：画像的 `sum` 是**任意前 5000 行的和**，实测

| 读数 | 值 |
|---|---|
| 我构造的真值 | 6000 行 × 2.0 = **12000.0** |
| `GET /api/v1/data-collection/tables/t_d3_fixture/profile` 的 `amount.sum` | **10000.0** |
| 同一响应里该列的 `total`（分母） | **5000** |
| 同一响应里该表的 `total_rows` | **6000** |
| `GET .../profile-fast` 的 `amount.sum`（SQL `SUM` 全量） | **12000.0** |

- 机制（读代码 + 读数共同确认）：`app/services/data_collector.py:1910` 以 `limit=5000` 调
  `get_table_preview()`，后者在 `:1699` 执行 `SELECT * FROM "<t>" LIMIT 5000`**不带 `ORDER BY`**，
  在内存里逐列算统计；`:1701` 另有一条 `SELECT COUNT(*)` 给出全表 `total_rows`；
  `:1919/:1920` 把分母设成 `len(rows)`（样本）、`:1933` 把 `sum` 设成样本和、
  `:1937` 又把全表 `total_rows` 放进同一条目。
- 所以这不是"精度小差异"：**缺的那 2000.0 是整整 1000 行的金额**。
- **收回我原来的两句**（复审证伪、我自己复测确认）："缺哪 1000 行由 SQLite 的任意返回顺序
  决定"与"重跑两次可能给出不同的 sum"不成立。导入表带 `_row_id INTEGER PRIMARY KEY AUTOINCREMENT`
  且无索引，我在临时库里对 6000 行的同构表跑 5 次 `LIMIT 5000` 无排序求和，五次都是 10000.0
  （复审端点是 3 次 + 裸 SQL 5 次 + 扰动后 3 次，共 25 次读数全等）。
  也就是说它是**稳定的前缀**——稳定的错，不是随机错。缺陷本身不变，而且「每次都一样」更危险：
  重复读数一致会让人误以为它是对的那一份。
- 响应里这个字段就叫 `sum`，没有任何一处写"样本"。同一份响应还把 5000 与 6000 两个分母并排放着。
- 两个端点都活着、都 200、都返回叫 `sum` 的字段，值相差 2000.0 —— `/profile-fast`
  才是 SQL 全量聚合那一套。**"同名不同口径"比"算错"更难被发现**，因为它每次都很自洽。

## 三、A 层：业务数字与口径分叉（都能从证据里指到实现）

1. **`/dashboard/summary` 的 `evidences.total_amount` 与我的全表和相等**（66940750.0）——
   但它**跨所有项目求和且没有 project 过滤参数**（`app/api/dashboard.py:125-127`）。
   按项目分解实测：`70a8706d…`=66930500.0、`5d9e75e6…`=10000.0、`1c52ef19…`=150.0、
   `3dcf0420…`=100.0 ⇒ 把它当某个项目的「涉及总金额」用，就会把别的项目的钱算进来（本机差 10150.0）。
2. **`draft = total − active` 是减法，不是计数**（`app/api/dashboard.py:110`）。
   本库 11 行 status 全是 `draft`、`in_progress` 0 行 ⇒ 减法**恰好**等于真值，
   这个巧合把它掩盖了：只要存在第三种状态（closed/archived/已归档），它就会被算成 draft，
   而没有任何一处声明"非 in_progress 即 draft"。
3. **项目列表里「问题数」就是「证据数」**：`app/api/audit.py:422-423` 把
   `document_count` 写死 0、`issue_count` 复用 `ev_counts` 同一个字典（实测 1/1 行两值相等）。
   库里根本没有 `documents` 表（`sqlite_master` 实测），所以那个 0 是"无处可算"而不是"确实是 0"。
4. **`/projects/stats` 的 `pending_reviews` 与成文定义指向两张表**：
   实测返回 `{'total_projects': 11, 'active_projects': 0, 'total_evidences': 10, 'pending_reviews': 2}`，
   而 2 来自 `evidences.status='pending'`；`docs/USER_MANUAL.md:207` 写的是
   「待审核**问题**数」⇒ 文档口径是结论表，代码口径是证据表（本副本 `audit_findings` 为 0 行，
   两个口径必然给出不同的数）。这是这个仓库里少数几个**有**成文定义的指标之一，仍然与实现分叉。
5. **库里已经存在自相矛盾的成品行**，不用跑任何端点就能看到：
   `reports` 三行里有两行 `risk_level='high'` 而 `high_severity_count=0`
   （`75647235…`、`4be3ab2f…`，`total_amount` 66930500.0、`issues_count` 6、`byte_size` 3531 完全相同）。
   成因是实现里 high 的判据是 `high_count>0 或 total_amount>1_000_000`（或关系，
   `app/services/report_generation_service.py:877-879`）；而这两行内容逐字段相同 ⇒
   同一批证据被重复生成、重复计入"报告数/问题数"。
6. **门禁判的表与文书印的表不是同一张**：复核门禁数 `audit_findings`（本副本 0 行 ⇒
   「没有未复核的高危」恒成立），文书正文汇总的是 `evidences`/`work_papers`
   （`app/api/report_v2.py:25-26` 自己承认）。所以"门禁通过"与"报告里有 6 个问题"可以同时为真。
7. **NULL 金额的语义**：全库 10 行、有金额 9 行，`SUM` 静默跳过缺金额的那一行，条数照常算；
   响应里没有任何字段说明「金额合计的分母比条数少 1 行」。金额全程 `float`
   （`evidences.amount`、`reports.total_amount` 都是 `Float` 列），
   `Decimal` 在整个 `app/` 里只命中 **1 次**，而且是一条 JSON 序列化注释
   （`app/services/bid_artifact_service.py:116`）；含税/不含税、元/万元**无成文约定** ——
   `app/api/report_v2.py:546` 的模板样例一句话里同时出现「300 万元」与 `:552` 的
   `"total_amount": "1,500,000.00"`，正式渲染又是元刻度
   （`app/services/report_generation_service.py:287` 印 `…元`），没有一处声明输入单位。
8. **画像的异常路径把"读不到"印成"是 0"**：`app/services/data_collector.py:1707`
   在 `except` 里返回 `{"error": str(e), "columns": [], "rows": [], "total_rows": 0}`，
   而端点仍包成 `api_success` 给 HTTP 200。我 v2 就是这样撞上的：对 ORM 的
   `evidences` 调 `/data-collection/tables/evidences/profile` 得到
   `total_rows=0`、各列统计全空 —— 真实含义是"采集器那个库里没有这张表/取数抛错了"，
   但响应读起来像"这张表是空的"。同一仓库里 `app/api/knowledge.py:302-303` 明确处理过这一族
   （"图谱统计取不到 ≠ 图谱是空的"），说明这个区分是**已知**的，只是画像这条没做。
   ⇒ 对审计产品，这一条比数值差异更阴：它让"没有数据"与"数据都是 0"共用一个读数。

## 三点五、独立复审（`D3_review_R1.md`）之后的更正与新增

复审是**跑过的**：我的 `lab_d3.py` 原样跑通 3 次，主库 md5 前后一致、无 `-shm/-wal` 残留。
下面每条都标明是谁量的。

**被推翻/降级的（都是我的修辞，由我改）**

| 我原来说 | 现在改成 | 谁量的 |
|---|---|---|
| "缺哪 1000 行由任意顺序决定、重跑可能不同" | 撤回：稳定的前缀，每次都一样 | 复测量 25 次；我复测量 5 次 |
| "`issue_count` 是张冠李戴/数据错误" | 降级为**命名与契约缺失**：本仓一路把证据行当问题行用 | 复审查 `frontend/src/pages/Projects.tsx:336` 显示「问题数」、`docs/` 无定义 |
| "审计员会读到画像的数字" | 收窄：**界面可达**（`DataCollection.tsx:704/748/800` 把「记录数」=全表 与「合计」=样本并排渲染），**文书链路不可达**（`get_data_profile` 在报告生成里 0 调用点）；且采集器库今天最大表 5 行 ⇒ 真实数据触发不了，只有 fixture 能触发 | 复审 |
| "成因是 `high_count>0 或 total_amount>1_000_000`" | 只解释了 high 为什么能出现，**没解释 0** —— 见下面第二条 | 复审指出 |

**复审新量到、我原来没写的（都指向更严重的问题）**

1. **CSV 分隔符嗅探会静默改写输入数据**（这是本轮最严重的一条，已在下一节修掉）。
   `import_csv` 里 `sniffer.sniff(content[:4096])` **不限候选集**，单列文件会被嗅出
   **数字当分隔符**：复审实测 `0.1×6000` 整列存成 `0.0`、`2.0/10.1×6000` 整列存成 NULL，
   全程返回成功。机制在 `app/services/data_collector.py` 的 `import_csv` 内
   （改前是 `:373-377`：调用方传进来的 `delimiter` 被无条件覆盖，嗅探失败 `except: pass` 静默沿用；
   本轮修完后同一块在 `:372-389` —— 行号因这次插入而移动，所以这里以函数名 + 那句代码为准）。
   修法与被引用的先例见下面 2b 条。
   数据在进入任何指标**之前**就被改写，而且我的画像差分恰好因为 fixture 有第二列才没被它污染。
2. **`reports.high_severity_count` 在 `from-project` 主路径上结构恒为 0**：
   复审端到端造了一条 `severity='HIGH '` 的证据 → `POST /api/v1/reports/from-project/{pid}`
   得 `high_severity_count=0, issues_count=1, risk_level=low`；机制是
   `app/api/report_v2.py:416-426` 的投影**根本没带 `severity`**，退回
   `_severity_from_status` 而它自陈"永远不可能推出 high"。属 N56 家族的一笔未清账。
3. **我说的"三条高危计数路径"只有两条**：`app/api/dashboard.py` 里没有 high/风险计数
   （`:153` 数的是规则条数）。我的题面把调研给的清单当已知转述了，没逐条核。
4. **`/profile-fast` 也不是"对的那一份"**（复测量得，**我未复测 ⇒ ECHOED**）：
   TEXT 声明的"数字"列它不给 `sum`（`profile` 反而给），numeric 列它不给分母
   （NULL 被 `SUM` 静默跳过），只有 `null_rate` 它比 `profile` 对（0.1667 vs 0.0）。
   ⇒ 结论要写成"两份口径各有缺陷"，不是"换用 fast 就对了"。

复审自己声明没做完的一条：门禁 409 那一支没端到端量到
（它的 `audit_findings` INSERT 失败且被 `suppress` 吞掉）。这条留在待办里，不算已完成。

## 四、这一轮我没有做的（以及各自缺什么）

- **P0-4 / P0-5 的三条高危计数路径没有跑成差分**：本副本 `audit_findings`、
  `bid_review_artifacts` 都是 0 行 ⇒ "归一后比较 vs 精确字面量集合比较"分不出胜负。
  缺的是一条能落库的结论行 + 一条 `severity='HIGH '`（带尾空格）的对照行 ——
  这是可造的，配方写在下面"下一轮"。
- **`risk_score → risk_level` 四套阈值未逐一对账**：已确认四套存在
  （`bid_collusion.py:219-227` 40/20/10、`bid_review.py:1039-1046` 50/25/10、
  `bank_flow_analyzer.py:756-764` 50/25/10、`app/reports/risk.py:48-57` 50/30/15/5），
  但"同一份输入在四套下分别给什么等级"没跑。
- **`app/reports/` 这一套评分没有任何产品端点会返回**（调研给的证据是 `grep -rn "app\.reports"`
  在 `app/api`、`scripts` 等 0 命中，只有 `tests/test_reports.py` 引用）。**我没复核这条 grep**，
  所以它现在是 UNVERIFIED —— 如果为真，那是一个"测试全绿但产品从不使用"的整模块。
- 银行流水/抽样/知识库/同步/skills 那几组（P1-6~P2-17）**本轮没碰**，只登记了实现点。
- 本轮**没有**验证 dashboard 缓存（60 s TTL）与实时值的关系，`draft` 那条减法在缓存命中时
  可能与真值差一个项目。

## 五、下一轮（按能不能立刻证伪排序）

1. **画像的 `sum` 仍未修**（本轮只把它变成读数，没改实现）：要么改成 SQL 全量聚合，
   要么把字段改名 `sample_sum` 并在响应里声明样本口径。二者都要动 `get_data_profile`，
   并连带处理"两个分母并排"这一件事。
2. ~~跑三条高危计数路径的差分~~ → 改成两条（第三条不存在，复审量的）。**`from-project` 的 `severity` 投影已补**（同日 `fix(reports)` 一条）：
   改前先跑新用例 ⇒ `3 failed`（原始输出 `.superpowers/evidence/d3_severity_red_before.txt`），
   改后 ⇒ `3 passed`，报告簇 209 passed rc=0。剩下的同类账只有一处：`workpaper_service.py:229-237`
   的投影同样不带 severity，但它的渲染器只读 findings 的 severity（实测该文件 `severity` 只出现在
   `:68`/`:73`），所以今天不修 —— 若将来让底稿按证据级别印东西，这一处要一起补。
2b. **已修（本轮）**：CSV 嗅探的候选集限制 —— `import_csv` 里
   `sniff(content[:4096], delimiters=",;\t|")` 且 `if dialect.delimiter in (",", ";", "\t", "|")` 才采纳（改后实测块在 `:372-389`）
   与 `tests/test_data_collector_csv.py`（4 条，其中**单列那条是判别性的**：把实现退回旧版
   ⇒ `1 failed, 3 passed`，按字节还原 md5 `5a352bbe8787` 一致 ⇒ `4 passed`，
   脚本 `.superpowers/d3/mut_sniffer.py`）。
   两条如实登记的局限：①`test_used_delimiter_is_recorded_in_metadata` **不是**判别用例
   （旧实现下它也绿），它只是元数据回归；②签名 `delimiter: str = ","` 仍无法区分
   "调用方显式要 `;`"与"没人传参"，所以显式值还是可能被嗅探覆盖 —— 换成哨兵默认值
   要检查所有调用点，是另一笔账。
3. 复核 `app/reports` 是否真的无产品调用点；若是，按死代码处理（删或接上），别留一套
   只有测试在守的评分。
4. `pending_reviews` 的定义与实现对齐（改代码或改手册，两者都行，但不能继续两份真相）。
