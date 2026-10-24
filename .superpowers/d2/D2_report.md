# D2 报告：复核门禁的状态机不变量

题目那句可证伪的话：**是否存在一串合法调用，让一条结论在没有人被拒的情况下变成"已复核"，
或者让"谁批的"这个事实由竞态顺序决定？**

跑法：`.venv/Scripts/python.exe -X utf8 .superpowers/d2/lab_d2.py`
原始反例输出：`.superpowers/evidence/d2_race_red_before.txt`（scratch 副本上，主库未动）。
复审（独立派发，6 问）：`.superpowers/d2/D2_review_R1.md`；它的原始输出逐份落在
`.superpowers/evidence/` 下、以 `d2rev_` 开头（`d2rev_q2_busylock.txt`、
`d2rev_q2_rerun_b_c.txt`、`d2rev_race_lab.txt`、`d2rev_race_lab2.txt`、
`d2rev_q4_sql.txt`、`d2rev_q5_paths.txt`、`d2rev_reject_paths.txt`、
`d2rev_nf2_gate_red_before.txt`、`d2rev_mut_cas_round2.txt`、`d2rev_collect_only.txt`、
`d2rev_mixed_actors.txt`、`d2rev_mixed_4rounds.txt`、`d2rev_mixed_5rounds.txt`、
`d2rev_mutation_inprocess.txt`、`d2rev_q2_rowcount.txt`）。通配写法会让"引用的工件必须
可见可查"这条台账判据读出半个文件名，所以这里逐条列。

第一轮全量同口径套件（`tests/ -m "not slow"`）：**1784 passed / 9 skipped / 8 deselected /
0 failed / 0 error rc=0**（21:57），与上一趟的 1780 差正好是本轮 4 条新用例。
⚠️ 这个数字**只有我的口头读数，没有落盘的原始工件**；`--collect-only` 能对上
（1801 collected − 8 deselected = 1793 = 1784 + 9 skipped），但那是收集数不是通过数。
第二轮改动之后的套件读数见文末，落了盘。

## 抓到什么（8/8 轮稳定复现，不是偶发）

同一个项目里造一条未复核的高危结论，两个都有 `(DATA, APPROVE)` 权限的主体**同时**
`POST /api/v1/findings/{id}/review`：

```
[轮0] a=200 b=200 落库归属=6d93a4cd… 链事件/去重归属=2/2
[轮3] a=200 b=200 落库归属=10dadf9e… 链事件/去重归属=2/2   ← 赢家换了
```

- 反例 A：**两个都 200**。`findings.py` 承诺的「已由他人复核 ⇒ 409」没有拦住任何一边，
  落库的 `reviewed_by` 由竞态顺序决定（8 轮里两个赢家各 4 轮）。
- 反例 B：状态只有**一位**归属，链上却有**两条** `finding_reviewed` 留痕、两个不同 actor。
  留痕说"批了两次"，状态说"一人批的" —— 两份各自自洽的记录放在一起就矛盾，
  而这条链存在的唯一理由就是"批准这件事可追溯"。
- 附带形状：同一人重复提交会把 `reviewed_at` 往后挪（docstring 说这是刻意的幂等，
  本轮没改它；要留意的是"何时批准"因此不是一个稳定事实）。

## 成因与修法

成因不是逻辑写错，是**判断的形状**：`if row.reviewed and row.reviewed_by != actor: 409`
是"先读后写"，两次请求可以都通过读。修法是把这条判断做成**比较-交换**：
`UPDATE … WHERE id=? AND (未批过 OR 无归因 OR 本人)`，用 `rowcount` 定输赢；
`rowcount=0` 的一方重新读一次拿赢家归属并报 409（`details.reason=lost_update_prevented`）。

### 「两个引擎上都成立」这句被复审改写了（原话是推理，不是读数）

复审 Q2 用**另一个连接** `begin immediate` 握着写锁不放，在服务端发真请求（副本库），
我自己重跑了一遍（只跑 B/C 两情形），两趟读数一致：

| 情形 | 第一轮我写的 | 实测（复审 `d2rev_q2_busylock.txt` + 我的重跑 `d2rev_q2_rerun_b_c.txt`） |
|---|---|---|
| 握锁 8s 后提交（赢家已批） | "输的一方 `rowcount=0`" | 请求**先阻塞**，8.03s（我重跑）/8.04s（复审）后返回 **409**，归属仍是赢家 `HOLDER`；链上 app 侧留痕 **0 条** |
| 握锁 35s（> `busy_timeout=30000`，`app/infrastructure/database.py:71`） | 没写过 | 两趟都是 32.56s 后 **HTTP 500 `OperationalError`**；那一行仍 `reviewed=0`，链上**没有**新增留痕 |

（B 情形里"链上 0 条"要说清：赢家是**外部裸 SQL** 写的，本来就不产生链事件；我重跑时只跑
B/C、跳过了复审里那条会产生事件的 A 情形，所以两趟的累计数分别是一个 1 和一个 0 ——
**这个数不是 CAS 的证据，409 才是**。复审原始行里 `链事件=` 那一列是
`count(*) … where action='finding_reviewed'`，**不带 finding 过滤**，是跨轮累计。）
| PG | "READ COMMITTED 会在新值上重判谓词，更强" | **UNVERIFIED**：5433 便携集群按约定没拉起；只有源码阅读（`sqlalchemy/dialects/postgresql/asyncpg.py:609-613` 的 rowcount 取服务端计数） |

结论要分开说：CAS **没有把两位都批上**（这一点在 SQLite 上是被锁的串行化保证的，
不是被 `rowcount` 保证的），但"输的一方立刻拿到 409"在 SQLite 上不成立 —— 它拿到的是
**一次慢等待**，等待超过 30 秒就退化成"服务暂时不可用"。答案没写错（没有任何一行被
错误批准，也没有留下假留痕），但把一个并发冲突伪装成了可用性故障。要不要把
`busy_timeout` 调小、让它在撞车时早点返回可解释的错误，属于部署口径，登记在下面。

### 另一处：被钉住的分支不是 CI 里唯一在跑的分支（复审 NF-1，数字我自己重算）

路由里原先**还留着**那段"先读后判"的 409（`if row.reviewed and row.reviewed_by …`）。
`tests/` 里 `lost_update_prevented` 这个字符串 **0 命中**（我量过：
`git grep -l lost_update_prevented -- tests | wc -l` = 0），也就是说带这个 `reason` 的那一支
在 CI 里一次都没被走到。它是不是真能走到？我从复审的**原始行**重新数了一遍
（`bash`：`awk '/===== S1/,/===== S2/' .superpowers/evidence/d2rev_race_lab.txt | grep -c …`）：

| 复现场景 | 409 行数 | 其中带 `reason=lost_update_prevented` |
|---|---|---|
| 两人同时（S1，16 轮） | 16 | **12** |
| 三人同时（S2，8 轮） | 13 | **6** |
| 四人错开起跑 0/60/180/360ms（lab2 S3） | 18 | **0** |
| 老形状两人（lab2 S5，10 轮） | 9 | **6** |

⇒ 走哪一支取决于**赢家是否在输家的"先读"之前提交**：真同时打进去 → CAS 拦；错开几百毫秒 →
早读那段拦。两支都是活的，而 CI 只钉住了后者。现在 CAS 是**唯一**判决点（早读那段删掉了），
响应形状不变、多带 `reason`，用例改走端点 —— 被测的那一支就是真正在跑的那一支。

⚠️ 对复审文档本身的保留意见：它自己的 `S8` 小计写着"16 轮真并发里 rowcount==0 那条分支
**一次都没被走到**"，与同一份文件里 S1 的原始行（12/16 带 `reason`）直接矛盾；它的
chat 汇报又写"11/16、6/10、3/3"，这三个数在证据里 grep 不到。所以上表**不引用它的任何
结论与小计**，只用它的原始输出重新数 —— 派出去的复审也会算错，这不是我这一侧的特许。

还有一条要交接给下一个读这份证据的人：`review_q2_busylock.py` 的 **A 情形是空转对照**。
那趟里外部连接报 `ProgrammingError: Incorrect number of bindings supplied. The current
statement uses 2, and there are 1 supplied.`（见 `d2rev_q2_busylock.txt` 第 10 行），锁没握上，
于是 A 拿到的是"没人撞车"的 200/0.05s —— **别把它读成"CAS 让撞车方拿到 200"**。
脚本又先打印"[锁] 外部连接已握上（Nones 拿到）"、末尾才补报错，打印顺序会误导。
为什么错我没有独立读数：现在文件里 A 那条是 2 个 `?` 配 2 个参数（看起来是对的），
而我只重跑了 B/C，没重跑 A —— 要么那次运行用的是更早版本的脚本，要么另有原因（UNVERIFIED）。
B/C 两情形不受影响（各 1 个绑定，实测 0.0s 握上、真阻塞）。


## 立住的判据

`tests/test_review_concurrency.py`（6 条）。可红性用行为退化的方式证明 —— 把整条
`or_(…)` 摘掉、跑、写字节还原、md5 比对（`.superpowers/d2/mut_cas.py`，
原始输出 `.superpowers/evidence/d2rev_mut_cas_round2.txt`，两趟读数一致）：

```
[取块] 10 行，谓词形状如下（去掉它将退回无条件覆盖）
去掉 CAS 谓词之后：
FAILED ::test_late_approver_cannot_overwrite_the_winner
FAILED ::test_second_reviewer_gets_a_loud_conflict
FAILED ::test_rejected_review_paths_write_no_chain_event
======================== 3 failed, 3 passed in 25.21s =========================
还原比 md5: 7e5dda8278b4 -> 一致
还原之后：6 passed in 25.37s
```

比第一轮多红一条：`test_second_reviewer_gets_a_loud_conflict` 现在**走端点**，
所以它随谓词一起红（第一轮它只调 helper，摘掉谓词也不红 —— 那正是 NF-1 说的"被测的
不是真在跑的那一支"）。不红的 3 条守的不是这个（幂等、NULL 老形状、空串老形状的补齐），
写在这里免得有人把"3 红"读成"6 条都依赖谓词"。

⚠️ 这个 harness 自己**过期过两次**：它把整段 `or_(…)` 逐字钉在脚本里当锚，第二轮谓词
加了空串一支、那一支前面又插了四行注释，于是锚点失配。守卫按设计拒绝动手（返回 2），
但**拒绝动手不是证据**。现在改成按结构取块（从 `or_(` 配平到它自己的 `)`），注释与
换行都不影响；取到的块若不含"未批过"那一支就拒绝。改的过程中还踩过一次括号深度
从 0 起数的错 —— 那取出来只有 2 行、替换完是语法错，表现为 `collected 0 items / 1 error`，
什么都证明不了；`run()` 现在同时收 FAILED / ERROR / error 三种词，就是为了让这种
"整趟没跑起来"不会被读成"没有红"。

覆盖的不变量（第二轮改后）：①迟到者走**端点**拿到 409 且带 `reason=lost_update_prevented`、
归属不变、链上**不新增**留痕；②一次被接受 = 链上一条留痕（同一人重复提交留两条是设计，
把这个数钉死，将来谁把它"优化"成静默吞掉就会红）；③`reviewed=True` 而
`reviewed_by` 为 **NULL 或空串**的老行仍可补齐归因（谓词只放行"未批过"、或只认 NULL，
都会把那些行永久钉在文书门外 —— 那是用修复制造的死锁，见上面"修复自己制造的死锁"一节）；
④三条被拒的路（422 撤销 / 403 自批 / 409 他人已批）**都**不许在链上留痕。

## 第二轮：复审 NF-2 —— 「已复核」原来可以没有主语

复审给的形状，我独立量到同样的结果：`report_gate.assert_reportable()` 数的是
`COUNT(*) FILTER (WHERE reviewed)` —— **只看一位**。于是
`reviewed=True / reviewed_by IS NULL` 的行**足以放行正式文书**：
"高危结论已经人工复核"这句话可以没有任何主语地印在对外报告上。
改前的红（`.superpowers/evidence/d2rev_nf2_gate_red_before.txt`，两条用例都在
断言"门禁该拦住"那一行 `DID NOT RAISE`）：

```
D:\工作\audit\tests\test_report_approval_gate.py:302: Failed: DID NOT RAISE <class 'app.core.exceptions.AppError'>
D:\工作\audit\tests\test_report_approval_gate.py:321: Failed: DID NOT RAISE <class 'app.core.exceptions.AppError'>
2 failed, 96 deselected in 0.79s
```

三条支撑让它不是"新加一道闸"（R4 禁止臆造阻断条件）：

1. 产品自己**写不出**这种行 —— 复核端点拿不到 actor ID 就 409（`app/api/findings.py`
   里 `if not actor: raise conflict(...)`），所以"批了但没人"不是一个内部可达状态；
2. `_approve_cas` 的谓词第三个分支**专门放行**这种行，目的是让它们被补齐 ——
   写入侧承认它们需要被修，读取侧却把它们当成凭据，两边口径不一样时弱的那边说了算；
3. `report_gate.py` 自己的模块 docstring 原先写着"这一列**只由人工复核端点**置真"，
   而这句话在仓库层面是**假的**：`scripts/run_human_journey.py:997` 用一条裸 SQL
   把 `reviewed=1, reviewed_by='hush-seed'` 写进副本库（`hush-seed` 不是一个账户），
   既绕过 403 也绕过链。**复审 REFUTED #3 成立。**

修法：门禁的凭据改成两位（`reviewed` 为真 **且** `reviewed_by` 非空，空串同样不算），
409 的 `details` 增加 `high_unattributed` 与 `reviewed_credential`，message 在存在这种行时
单说一句"其中 N 条已标记复核但无人归属，需由另一名有权主体重新复核以补齐归因"。
给这个数不是为了好看：被拦的人如果在界面上看到一条"已复核"却被告知"未经复核"，
他能想到的出路只有把它删掉重来 —— 那正是 N43 的无痕删除路径。

用例：`test_gate_requires_an_attributed_reviewer`（NULL）、
`test_gate_treats_blank_attribution_as_no_subject`（空串，防"只挡 IS NULL"的后门）、
`test_writing_skill_passes_the_gate_and_says_so` 等原有"放行"用例的造数助手
`_mark_reviewed` 现在默认带归属（`reviewed_by=None` 要显式传）。

⚠️ 这次改动**修订了 N51 里那句"判断维度只有 project_id + 高危 + reviewed"**，
而 `docs/KNOWN_GAPS.md` 此刻有并发会话的未提交改动（R-H9），所以本轮只把口径落进
代码与用例，**入册待解冻**。

## 修复自己制造的死锁（复审证据里我自己发现的第二条）

`d2rev_q5_paths.txt` 的 4a 那一段读的是：`reviewed=True / reviewed_by=''`（空串，不是 NULL）
的行，CAS 谓词当时只认 `IS NULL` ⇒ `rowcount=0` ⇒ **任何人都补不了归因**。
第一轮这个形状是"悄悄放行"（门禁只看 `reviewed`），所以它危险但不停摆；
第二轮我把门禁凭据改成两位之后，它立刻变成**永久拦住文书且没人能修** ——
那正是本报告在不变量③里警告过的"用修复制造的死锁"，而且是我自己刚造出来的。

修法：补齐分支同时覆盖 NULL 与空串（`or_` 里加 `reviewed_by == ""`）。
可红性用行为退化证明（临时删掉那一行、跑、写字节还原、md5 比对，全程不碰 git）：

```
[退化] 删掉空串分支；md5 300fddc76c68873363fd66c5903c396f -> 560d7dcf71ee8ad64b813cdbaca63507
  test_blank_attribution_row_can_still_be_completed: rc=1  FAILED
  test_legacy_row_without_attribution_can_still_be_completed: rc=0  1 passed   ← 对照：NULL 那支不受影响
[还原] md5 300fddc76c68873363fd66c5903c396f 与改前一致
```

对照用例在同一趟里保持绿，说明红的是新分支不是整套夹具。两趟的 N71 哨兵都是 CLEAN。

**第二轮的落盘读数**：`tests/test_review_concurrency.py` + `tests/test_report_approval_gate.py`
= **104 passed / 0 failed / 0 error**（4:19，`-o addopts="" -q`），N71 哨兵 CLEAN。
全量套件这一轮**没有落盘读数**：同一命令（`tests/ -m "not slow"`）跑到 11% 用了 18 分钟，
比第一轮同命令的 1793 项/21:57 慢约 7 倍（本机当时另有负载），我把自己的后台任务停了 ——
**留下的中断产物不当口径**，全量绿灯要重跑；按题目第⑤条，本机绿灯本来也只算线索。

## 登记（不修，超预算或需要外部条件）

- **`data/.generated_admin_password` 里是一个"生效形状"的口令值**（复审 Q5 顺带读到，
  原始输出第 1 行）：它缺 HUSH 那次的前缀、长度对不上本次生成的格式，怀疑是修复前旧代码
  轮转值或有人手写的值。风险是**下一次 development 启动会把它当成新生成的口令写回 admin 的
  哈希**，于是钉住的库 md5 变化（N71 哨兵、OPERATIONS §8.6、DEPLOYMENT 的
  original_db_anchor_check 都会报红）。本轮**没有读它的值**（口令不进日志/报告/提交物），
  也不动它：处置要么显式给 `DEFAULT_ADMIN_PASSWORD`，要么人工确认内容无损失后重锚。
  归 D4（可部署与可恢复）的账。
- **R1（复审建议，未采纳）**：给 `(DATA, APPROVE)` 加"这一行所属项目该主体能不能碰"的
  项目级谓词。复审自己在实验 6 里证了它**不是**可利用的越权（跨项目批准同样落 403/409、
  同样进链），所以这条没有缺陷账可记；真正待做的是 D5 那条"本系统没有项目级访问控制"。
- **`reviewed_by` 是无约束自由文本列**，没有指向 `users` 的外键，`'hush-seed'` 这种
  不存在的账户名照样能满足新的门禁（门禁只要求"非空"）。这不是偶然写错的字符串：
  `tests/test_human_journey_findings.py:2211,2220` **断言**的就是 `reviewed_by == 'hush-seed'`，
  所以"假主语"是被用例钉住的形状。要闭合得加 FK + 批量重建表，并让那个 seed 助手改用一个
  真账户（连带改它的两条断言）—— 超出本轮 5 项预算，且那两条断言属于并发会话刚收尾的
  HUSH 工具面，不在这里顺手改。连同"裸 SQL 可以造出批准"一起归 D5/Phase 2。
- **`busy_timeout=30000` 下的撞车退化**：写锁等待超过 30 秒，一次并发冲突报成
  HTTP 500 而不是 409。改小它（或换 PG）是部署口径，需要真实多用户负载数据，本轮不动。
- **PG 侧谓词与 `TIMESTAMP WITHOUT TIME ZONE`**：tz-aware 的 `datetime.now(UTC)` 写入
  不带时区的列，在 PG 上会怎样，UNVERIFIED（集群按约定未拉起）。这是既有形状，不是本轮引入。
- **登录锁定是进程内存**那条（D1-B 发现的）仍属于"状态不落库"这一族，未处置。
- **`reviewed=False` 一律 422**（我第一轮写成 400；复审 REFUTED #2 成立：
  `bad_request()` 返回的是 `ValidationError`，对外信封是 `code=validation_error`、HTTP 422）。
- **限流口径**：全局 60/60s 按 IP 的 limiter 会把压轮次的并发实验静默变成 429，
  读数会伪装成"CAS 拦住了"。任何复审要跑多轮必须自带令牌桶（复审用了 55 req/s）。

## 本轮没做的（D2 还欠的部分）

- **跨项目越权这件事已经量完，结论是"不是 D2 的缺陷，是 D5 的事实"**：
  `data/audit.db` 实测 18 张表里**没有**任何成员/归属关系表（`class *Member*|*Membership*|`
  `*ProjectUser*|*ProjectAccess*` 在 `app/` 里 0 命中），读路径也没有一处按 actor 过滤
  （`created_by ==` / `project_id == actor` 在 `app/api/findings.py`、`app/api/audit.py` 里 0 命中）。
  ⇒ 本系统的授权是**角色全局**的：任何持 `(DATA, APPROVE)` 的人可以复核**任何**项目的结论，
  "某项目的复核人"这个概念不存在。把它报成"越权缺陷"是给一个不存在的模型挑错；
  它真正的问题是**这套产品没有项目级访问控制**，多部门/多单位共用一套部署时就变成实质缺陷 ——
  这属于 D5（领域与合规：等保要求访问控制粒度到主体-资源）的账，去那里登记。
- **重放与撤销**：改判/撤销没有端点（N51），本轮没有新账。
- **今天有没有正常写入路径能造出 `reviewed=True / reviewed_by IS NULL`**：复审 Q5 的答案是
  **没有**（端点之外只有裸 SQL/脚本；`scripts/` 与 `app/` 里对 `reviewed` 的写入点逐一查过），
  所以"产出者先自批再把归因留空、绕过 403"这条路今天不成立。但 NF-2 说明**门禁本身**
  承认那种行，而脚本可以写出那种行 —— 两头一接就是下一轮的题。
