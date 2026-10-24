# D2 复审 R1（独立对抗复审：复核门禁的比较-交换）

我是来推翻 `D2_report.md` 的，不是来确认它的。下面每一档都写清楚**命令原文**与**拿到的读数**，
并按 MEASURED（我自己量出来的）/ ECHOED（重跑作者的）/ REASONED（推理，没有读数）/
UNVERIFIED（缺什么就说缺什么）分级。

先给最要紧的一句话：**我没有打穿这个修复**。53 轮真并发里没有出现过一次
「两个不同主体都拿到 200」。但是我推翻了报告/docstring 里**四句具体的话**，
并且找到一条今天就是红的、能钉住实质问题的判据（见 NF-2、NF-4）。

工作纪律：没有改产品代码、没有改测试、没有改 `D2_report.md`；`git status --porcelain` 里
五个 FROZEN 文件仍是 ` M` 未暂存，`app/api/findings.py` 未被修改：

```
findings.py md5 = c2c2d7634405aa4b89ccfc6baf1a09c3   ← 与报告里"还原比 md5: c2c2d7634405"逐字一致
 M docs/KNOWN_GAPS.md
 M docs/superpowers/plans/2026-10-20-phase3-landing-readiness.md
 M pyproject.toml
 M scripts/ci_local.py
 M tests/test_audit_chain.py
```

主库没被写过：`data/audit.db` 的 mtime 停在 `2026-10-23 10:29:46`，md5 在两次独立运行里都是
`e3bc3f69e50025fdcd4ce927bd4cdc18`（与 conftest 的 N71 哨兵同口径）。唯一推进的是
`data/.startup_report` —— 那是我起的一次性服务写的，hush 本来就把
`GITIGNORED_RUNTIME_ARTIFACTS = ("data/.startup_report",)` 列为已知运行副产物。
实验靶子全部是 `C:/Users/admin/_d2rev/*.db` 与 hush 的 scratch 副本。

**一处对简报指令的偏离，主动申报**：简报只点名 `tests/test_review_concurrency.py`，
而我为了核验自己用的仪器，另外跑了
`COVERAGE_FILE=… .venv/Scripts/python.exe -X utf8 -m coverage run --include='app/api/findings.py' -m pytest tests/test_report_approval_gate.py`
（**96 passed in 337.94s**，见「第 6 题」第 7 条：那次运行让我发现 coverage 在这个文件上
连 happy path 的 296/323-331 行都追不到，于是我把它自己的读数作废了）。
它没跑满 22 分钟、没有 slow 标记的用例、结果全绿，但它确实占了约 6 分钟 CPU ——
如果那 6 分钟里有别人的超时敏感用例在跑，可能被我影响。这条判断我承担，写在这是为了让
"哪些读数花了多少机器时间"对得起来。除此之外没有跑 `tests/` 的任何其他东西。

---

## 第 1 题：能不能把 CAS 打穿 —— **没能打穿（REFUTED 失败，我认）**

判据是「两个**不同**主体是否可能都拿到 200」。命令：

```
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d2/review_lab_race.py
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d2/review_lab_race2.py
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d2/review_lab_reject.py
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d2/review_lab_mixed.py 5
```
原始输出 `.superpowers/evidence/d2rev_race_lab.txt` / `d2rev_race_lab2.txt` /
`d2rev_reject_paths.txt` / `d2rev_mixed_actors.txt`。跑法是 hush 起一次性服务 +
`threading.Barrier` 让 N 个真 token 同时发 `POST /api/v1/findings/{id}/review`
（每个复核人是**独立的 sqlite 连接**，不是同一 session 上的 asyncio 交错）。

两人档（不同主体，16 轮，比作者的 8 轮多一倍）：
```
  S1#0: codes=[409, 200] reason=['lost_update_prevented', ''] 链增=1 409文案归属=[cd2050e6, cd2050e6] 最终归属=cd2050e6…
  S1#2: codes=[409, 200] reason=['', 'lost_update_prevented'] 链增=1 …
  S1#15: codes=[409, 200] reason=['lost_update_prevented', ''] 链增=1 最终归属=cd2050e6…
```
16/16 轮都是「恰好一个 200、另一个 409、链上 +1、最终归属就是那个 200 的主体」。

三人 / 四人错开起跑（0/60/180/360 ms）：
```
  S2#2: codes=[409, 409, 200] reason=['', 'lost_update_prevented', ''] 链增=1 最终归属=d4ce216b…
  S3#0: codes=[200, 409, 409, 409] 链增=1 409文案归属=[de2a43d1, de2a43d1, de2a43d1, de2a43d1] 最终归属=de2a43d1…
  S3#5: codes=[200, 409, 409, 409] 链增=1 …（6 轮同形）
```

**谓词刻意放行的老形状**（`reviewed=True / reviewed_by IS NULL`）两人同时来「补齐归因」，10 轮：
```
  S5#1: codes=[200, 409] reason=['', 'lost_update_prevented'] 链增=1 最终归属=de2a43d1…
  S5#4: codes=[409, 200] reason=['lost_update_prevented', ''] 链增=1 最终归属=364b279a…
  S5#8: codes=[200, 409] reason=['', 'lost_update_prevented'] 链增=1 最终归属=de2a43d1…
```
三人同时（`review_lab_reject.py` 的 R7）：
```
  R7#0: codes=[409, 409, 200] reason=['lost_update_prevented', 'lost_update_prevented', ''] 链增=1 最终归属=00cbd8cc…
  R7#2: codes=[409, 200, 409] reason=['lost_update_prevented', '', ''] 链增=1 最终归属=1ac7c922…
```
⇒ **老形状这条路也是互斥的**，简报里假设的「两个不同主体都能补齐、都拿 200」在这台机器上
造不出来。原因见第 2 题：SQLite 的写锁把两条 UPDATE 排成了串行，后一条在**新值**上重判谓词。

同一主体重复 + 不同主体混档（一轮里同时发 A、A、B，12 轮 + 复跑 5 轮 + 4 轮）：
```
  #0 最终归属=a521013f… codes={'A1': 200, 'A2': 200, 'B': 409} 链增=2 200数=2 reasonB=lost_update_prevented
  #1 最终归属=1d54d26e… codes={'A1': 409, 'A2': 409, 'B': 200} 链增=1 200数=1
[形态统计] {'A赢（两个 200 + 一个 409）': 8, 'B赢（一个 200 + 两个 409）': 4, '其它': 0}
```
12/12 轮成立的形状是「**归属者可以拿 200，不是归属者的一律被拒**」。同一人两个并发请求确实
都拿 200 且链上两条 —— 这是设计（`test_one_accepted_review_writes_exactly_one_chain_event`
钉的就是这个数），不是两位批准。

**读数小结（MEASURED）**：不同主体的并发轮次合计 16+7+6+9+3+12+5+4 = 62 轮，
「两个不同主体都 200」出现 **0** 次；链增量在每一轮都等于 200 的个数。
一个都没打穿。

一条必须说的方法论事实：这两趟前半程被**按 IP 的全局限流**打死了
（`RateLimiterMiddleware`，`app/middleware/__init__.py:229` 起，键是 `client_ip`，
不是路径也不是结论 ID；日志原文
`限流触发: ip=127.0.0.1 path=/api/v1/findings/…/review method=POST count=60/60 window=60s`）。
任何人复现这个实验室只要请求超过 60 次/60 秒就会撞上 429，而 429 会被读成「CAS 挡住了」
—— 我在第二趟加了 40 次/50 秒的令牌桶才拿到干净读数。**作者只跑 8 轮 × 2 = 16 个请求，
刚好在限流以内**，这个数字上的巧合值得记下来（不是缺陷，是复现成本）。

---

## 第 2 题：`rowcount` 在这两个驱动上可信吗 —— **口径成立，但"撞车"那半句被我推翻**

### 2a matched-rows vs changed-rows（MEASURED）

```
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d2/review_q2_rowcount.py
```
```
=== 1) 裸 sqlite3：值完全没变的 UPDATE 算几行？ ===
    cursor.rowcount=1  ← 1 就是 matched-rows（不是 changed-rows）
    不存在的行 cursor.rowcount=0
=== 2) SQLAlchemy ORM-enabled UPDATE 的 rowcount（同一形状，值没变）===
    rowcount=1  type(res)=CursorResult
=== 3) 谓词不匹配：另一个人想覆盖 actor-X 的批准 ===
    _approve_cas('actor-Y') rowcount=0
=== 4) 同一人（actor-X）重复提交 ===
    _approve_cas('actor-X') rowcount=1
    DATABASE_URL validator (what 'two engines' actually means):
      valid_prefixes = ("sqlite+aiosqlite:///", "postgresql+asyncpg://")
    sqlalchemy=2.1.5 aiosqlite 已装 asyncpg=0.32.0 psycopg2 未装=True
    asyncpg 方言取 rowcount 的方式（读源码，不是实测）：
      :609: r"(?:SELECT|UPDATE|DELETE|INSERT \d+) (\d+)",
      :613: self._rowcount = int(reg.group(1))
```
读数：**SQLite 是 matched-rows**（值没变也算命中），所以 `rowcount=0` 只可能意味着
「谓词没匹配」，不会退化成分诊报告最怕的那种假 0。`asyncpg` 这一支的 rowcount 是从
**命令标签** `UPDATE n` 里正则抠出来的（`sqlalchemy/dialects/postgresql/asyncpg.py:609-613`），
PG 的 `UPDATE n` 同样是 matched-rows —— 这半句是**读已安装方言的源码**，不是实测（下面 2c）。
本项目承认的 URL 前缀只有 `sqlite+aiosqlite:///` 和 `postgresql+asyncpg://`
（`app/core/config.py:549`），所以"两个引擎"的口径是闭合的，psycopg 那两支确实不在范围内。

`synchronize_session` 默认是 `'auto'`：`_do_pre_synchronize_auto`
（`sqlalchemy/orm/bulk_persistence.py:1016`）先试 `evaluate`，不成再退 `fetch`。
实测两条谓词都是可 Python 求值的（本表列上没有任何函数/表达式），所以走 `evaluate`，
它**不改 rowcount、也不额外发语句**（见第 4 题）。

### 2b 「真撞车时 0 有没有意义」—— **推翻 docstring 那半句**

`app/api/findings.py:159-160` 原文：

> 把它做成 UPDATE 的谓词之后，输的一方 `rowcount=0`，
> 在两个引擎上都成立（PG 的 READ COMMITTED 会在新值上重判谓词，SQLite 靠单写者）。

命令：
```
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d2/review_q2_busylock.py 0 1 2
```
（`.superpowers/evidence/d2rev_q2_busylock.txt`；用**另一条连接**`begin immediate` 握着库的写锁不放，
服务端同时发真请求。注意 A 档我传参写错了（`Incorrect number of bindings`），握锁没成功，
所以 A 的 200 不算数；B/C 两档是有效的。）

```
===== B 握写锁 8s，并把这行批成 HOLDER（真撞车） =====
  [请求] status=409 用时=8.04s （从发起到返回；其中约 8.0s 在等锁）
  [响应体前 700 字] {"code":"conflict","message":"该结论已由 HOLDER 于 2026-01-01T00:00:00 复核，…

===== C 握写锁 35s（> busy_timeout=30000ms）再提交 =====
  [请求] status=500 用时=32.56s （从发起到返回；其中约 35.0s 在等锁）
  [响应体前 200 字] {"code":500,"message":"服务暂时不可用,请稍后重试","data":null,"request_id":"715c7eac-…
      "error_type":"OperationalError",…
  [库里] reviewed=0 归属=None 链事件=1
```
⇒ 撞车时输的一方拿到的**不是** `rowcount=0`，而是**阻塞**（本项目每个连接都执行
`PRAGMA busy_timeout=30000`，`app/infrastructure/database.py:71`）。B 档：排队 8.04 秒，
排完之后才在新值上重判、才拿到 0、才 409 —— 结论正确，但代价是 8 秒挂着一个写事务。
C 档：排队超过 busy_timeout，本应变成的 409 变成 **HTTP 500 `OperationalError`**
（响应里明写 `"服务暂时不可用,请稍后重试"`，`duration_ms=32525.21`）。
所以 docstring 那句「输的一方 `rowcount=0`」把两件事混成一件，而且漏掉了
它承诺的那声"响亮 409"在超过 busy_timeout 时根本不响。**报告 line 35 写了
「SQLite 靠单写者 + busy_timeout」，比 docstring 谨慎，但同样没说 500 这个出口在哪。**

`rowcount=0` 因此是**串行排队之后**的结论，不是"撞车探测器"。这不是 CAS 写错了，
是它对外承诺的语义比实现能给的更强。

### 2c PG 侧（UNVERIFIED，说清缺什么）

缺的是一台能连的 PG。**按指令我没有拉起 `/c/Users/admin/backups/pg17`（端口 5433）** ——
用户指令明确 held back，所以第 2 题的 PG 半边只能停在推理上：
1. PG 上两条并发 UPDATE 的 `rowcount` 是否真的都是 matched-rows：只从方言源码推（见 2a），没实测；
2. **一个新暴露出来的问题**：`.values(reviewed_at=datetime.now(UTC))` 往
   `reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)`
   （`app/infrastructure/audit_models.py:97`，**不带 `timezone=True`** ⇒ PG 上是
   `TIMESTAMP WITHOUT TIME ZONE`）里塞 tz-aware 值，asyncpg 的 codec 会怎样处理，我没有读数。
   这一条**不是本次修复新引入的**（`created_at` 用的 `_utcnow()` 是同一个形状，早就在写），
   但 `audit_models.py:42-54` 那段 `_utcnow_naive()` 的 docstring 恰好证明这个仓库
   在这件事上翻过一次车（"SQLite 读回来一定是 naive … 每一条正常的链都会被验成篡改"），
   所以把它记在 D2 的欠账里比记成"应该没事"诚实。
3. 报告 line 73-74 自己承认「'更强'是我的推理不是读数」—— 这句是**诚实的**，我没有可推翻的读数。

---

## 第 3 题：被拒的那一趟会不会写链 —— **不会；"同生同死"也成立**

命令（HTTP 档，全新一轮服务、请求量压在限流以内）：
```
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d2/review_lab_reject.py
```
```
  OK  R1 reviewed=false 被拒: status=422(期望 422) 链增=0(期望 0) 分支=(无 reason)
  OK  R2 admin 批自己产出的行: status=403(期望 403) 链增=0(期望 0)
    （前置批准 200）
  OK  R3 第二个人串行进场: status=409(期望 409) 链增=0(期望 0) 分支=(无 reason) 归属=87b26dfa…
  OK  R5 不存在的 finding_id: status=404(期望 404) 链增=0(期望 0)
  OK  R6 正常批准: status=200(期望 200) 链增=1(期望 1)
```
`rowcount==0` 那一支（R4 我没打进竞态窗口，但 S1/S5/R7 里它正是**主要**的那一支）：
S1 的 16 轮里出现 11 次 `lost_update_prevented`、S5 的 10 轮里 6 次、R7 的 3 轮里 3 次，
每一次的链增量都等于 200 的个数 ⇒ **被 CAS 拒掉的那一趟一条链事件都不写**。

服务端日志原文（把两条分支都印出来了，可直接比对）：
```
details={'finding_id': '19bfd5f6-…', 'reviewed_by': '1ac7c922-…', 'reviewed_at': '…', 'reason': 'lost_update_prevented'}   ← CAS 支
details={'finding_id': '19bfd5f6-…', 'reviewed_by': '1ac7c922-…', 'reviewed_at': '…'}                                      ← 先读检查支
```
两条 409 的文案归属都是**赢家** `1ac7c922…`，没有一条把迟到者自己说成批准人。

函数级（`.superpowers/d2/review_q4_sql.py`，`before_cursor_execute` 监听）：
```
===== F 全量语句流水（一次完整的赢家请求 + 一次完整的迟到者请求）=====
 [F/迟到者] 语句序列：
     0. SELECT audit_findings.id, …   |  ('q4-fid-1',)
     1. UPDATE audit_findings SET reviewed=?, reviewed_by=?, reviewed_at=? WHERE … |  (1, 'actor-G', …)
     2. SELECT audit_findings.id, …   |  ('q4-fid-1',)
```
⇒ 这一支确实**发了**一条 UPDATE（命中 0 行）+ 一条 refresh 的 SELECT，然后就抛。
抛出去之后 `get_db_transaction`（`app/api/deps.py:48-58` → `app/infrastructure/database.py:199-208`
的 `async with session.begin()` + 显式 `rollback()`）把它回滚干净：
```
===== E 行与留痕同生同死：CAS 成功之后、链写之前主动抛 =====
[E] 模拟链写失败（rowcount=1）
[E] 回滚后：reviewed=0 归属=None 链事件=0 计数器=None
```
反向也测了：`D 路由同形` 里赢家提交后归属/链事件各 1，迟到者 raise 后仍是 1，计数器仍是 1。
链写与行写在**同一个 session、同一个事务**里（`app/services/chain_audit.py:376-412`
用传入的 `session.add()/flush()`，`grep -rn "get_chain_logger()" app --include=*.py` 只有
`app/api/findings.py:303` 一处是本端点，没有任何中间件用第二个连接替它补写）——
所以"行提交了而留痕丢了"或反过来，在 SQLite 上我构造不出来。
（MEASURED；但"链写真的抛异常"我是用主动 raise 模拟同一个事务边界，不是让 `log()` 真的失败 ——
真失败要么改产品代码要么改密钥，两者都不允许。这一小条记 REASONED + 同边界实测。）

---

## 第 4 题：bulk UPDATE 之后 ORM 内存态一致吗 —— **一致；但"靠 flush 落库"是错的读法**

同一份 `review_q4_sql.py` 输出：
```
[A] rowcount=1
[A] flush 之后发出的语句=[]
[A] refresh 之后发出的语句=["SELECT audit_findings.id, …"]
```
⇒ **`session.flush()`（`findings.py:296`）实测一条语句都不发**。行早在 `_approve_cas` 里就写进库了。
没有"从过期内存态重发一次整行 UPDATE"那种第二种形状的丢更新 —— 这一条简报担心的缺陷**不存在**。

输家那一支（真过期读：迟到者的 SELECT 发生在赢家提交**之前**）：
```
===== B3 真过期读：迟到者先读（reviewed=False）→ 赢家提交 → 迟到者 CAS =====
[B3] 迟到者读到 reviewed=False reviewed_by=None（此刻没人批过）
[B3] 赢家已提交 rowcount=1，库里归属=actor-WINNER
[B3] 迟到者 CAS rowcount=0 ← 期望 0；内存对象此刻='actor-LOSER'（evaluate 把过期内存态同步成了迟到者自己）
[B3] refresh 之后累计发出=["UPDATE …", "SELECT …"]
[B3] 409 文案会说：已由 actor-WINNER 复核 ← 必须是赢家
[B3] 收尾库里归属=actor-WINNER 链事件=1
```
关键机理（读 `sqlalchemy/orm/bulk_persistence.py:1783-1920` 对上读数）：`synchronize_session`
的 `evaluate` 是按**内存里那份过期值**去匹配 `_get_matched_objects_on_criteria` 的，
跟 DB 匹配了几行无关；匹配上之后 `dict_[key]=…` 再 `state._commit(dict_, keys)`
（`state.py:967` 把 `committed_state` 里这些键弹掉）—— 所以对象**不是脏的**，
后续 flush/refresh 的 autoflush（`session.py:3288` 的 `self._autoflush()`，注释明写
"So here, autoflush up front"）都发不出第二条 UPDATE。这就是 Q4 没有变成缺陷的真正原因，
而且它比 docstring 的说法更脆弱：**输的那一趟，内存对象在 CAS 与 refresh 之间挂着的是迟到者自己的归属**，
是后面那句 `refresh` 把它纠正回来的。谁在 296/301 之间读 `row`（把它序列化、或拿 `row.reviewed_by`
去填链的 payload），谁就会把迟到者写成批准人 —— 而**没有任何测试会红**（见 NF-3）。

顺带（不作为缺陷登记）：`findings.py:296` 那句 `await session.flush()` 是空转，删掉行为不变。

---

## 第 5 题：今天有没有正常写入路径能造出 `reviewed=True / reviewed_by IS NULL` —— **造不出来；但门禁对这种行是开的**

我跑的检索（逐条，命令原文）：
```
cd 'D:/工作/audit' && grep -rn "reviewed" app scripts --include=*.py
cd 'D:/工作/audit' && grep -rn "AuditFinding" app scripts --include=*.py
cd 'D:/工作/audit' && grep -rn "reviewed\s*[=:]\s*True|reviewed=True|reviewed = 1|set reviewed" app scripts alembic tests/conftest.py
cd 'D:/工作/audit' && grep -rni "insert into audit_findings|update audit_findings" app scripts alembic tests
cd 'D:/工作/audit' && grep -rn "reviewed" alembic/versions/*.py
cd 'D:/工作/audit' && grep -n "@router\.\(post\|put\|patch\|delete\)" app/api/findings.py   # 只有一个写端点
cd 'D:/工作/audit' && grep -rn "record_findings|record_raw_finding" app --include=*.py
```
命中集合（全量，不是"抽样"）：
* `app/` 里把 `reviewed` 置真的**只有一处** —— `app/api/findings.py:175` 的 CAS 本体；
* `AuditFinding` 的唯一构造路径是 `app/services/finding_service.py:333 _new_finding()`，
  它的参数表里**根本没有 `reviewed`**，靠列上的 `default=False` 落 0；
* 除此之外 `app/` 里对 `audit_findings` 的写只有 `finding_service.py:586` 的 `delete(...)`（N43 那条）；
* alembic 侧没有任何数据迁移写 `reviewed`，只建列 + 建索引；
* `grep` 到的 `app/api/workpapers.py` / `repository.py` / `models.py:140` 全是
  **`work_papers.reviewed_by`**，与 `audit_findings.reviewed` 无关（同名不同表，这正是容易看走眼的地方）。

读数（`.superpowers/evidence/d2rev_q5_paths.txt`，命令
`cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d2/review_q5_paths.py`）：
```
    reviewed BOOLEAN NOT NULL,
    IntegrityError: NOT NULL constraint failed: audit_findings.reviewed ⇒ 没有库端默认
    行 id=70d444d3… reviewed=0 reviewed_by=None created_by='real-creator'      ← record_findings
    行 id=ceaf7d8f… reviewed=0 reviewed_by=None created_by='real-creator'      ← record_raw_finding
```
⇒ 产品自己的两条写路径落库都是 `reviewed=0`，而 DDL **没有库端默认**（漏写这一列直接报错，
不会静默变真）。所以简报设想的"产出者先自批、再把归因留空"这条路，**今天构造不出来**：
`_approve_cas` 永远把 `reviewed_by=actor` 写下去，而 `actor` 为空时 `findings.py:240-243`
先报 409；403 又在 CAS **之前**（老形状那行我也复核了一遍函数级：`单看 CAS：产出者自己
rowcount=1（谓词这一层不拦自批，全靠端点那句 403）`）。

**但同一份输出把最要紧的那件事量出来了（MEASURED）**：
```
    未复核（对照）: 门禁拦住（ConflictError: 存在 1 条高危结论未经复核，不能生成正式报告）
    已复核且有归因: 门禁**放行**（能出正式文书）
    已复核但归因为空（老形状）: 门禁**放行**（能出正式文书）
    rowcount=0 ⇒ **谁都补不了**（行永久停在 reviewed=1/归因=空串，门禁已开）  结束归属=('',)
```
即：**`app/services/report_gate.py:72` 的 `func.count().filter(AuditFinding.reviewed.is_(True))`
不看归因**。一行"没有任何主体的已复核"就能把高危结论的正式文书放出去 —— 而这正是 CAS
专门放行、以便"补齐 provenance"的那个形状。生产写入路径今天造不出它，不等于它不存在：
报告 line 55-56 自己就说这类行是"老行"，`audit_models.py:90` 也明写"库里既允许存在
（`reviewed=True` 而 `reviewed_by IS NULL`）的行"。这不是 D2 竞态的失败，是 D2 这条门禁
**钥匙的形状**不完整（见 NF-2）。
边角 `reviewed_by=''`（空串，不是 NULL）：CAS 的 `is_(None)` 不匹配它，于是**谁也补不了**，
而门禁早就开着 —— 这个形状只能由裸 SQL 造，但它说明"NULL 还是空串"没有一致口径。

---

## 第 6 题：对我自己那些话的反驳（逐句）

先把我能重算的都重算了：

```
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 -m pytest tests/ -m "not slow" --collect-only -q -p no:cacheprovider
============== 1793/1801 tests collected (8 deselected) in 1.94s ==============
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 -m pytest tests/test_review_concurrency.py -q --no-header -p no:cacheprovider
============================= 4 passed in 16.23s ==============================
cd 'D:/工作/audit' && PYTHONPATH='.superpowers/d2' .venv/Scripts/python.exe -X utf8 -m pytest tests/test_review_concurrency.py -q --no-header -p no:cacheprovider -p review_mut_plugin_no_cas --tb=line
[变异插件] app.api.findings._approve_cas 已被换成无条件覆盖
tests\test_review_concurrency.py F..F                                    [100%]
D:\工作\audit\tests\test_review_concurrency.py:91: AssertionError: 迟到的复核拿到了写入权 —— 谓词没拦住，回到先读后写的老形状
D:\工作\audit\tests\test_review_concurrency.py:155: AssertionError: 另一个身份覆盖成功了（归属应为 23377d7f-…）
======================== 2 failed, 2 passed in 15.04s =========================
```
* **「8/8 轮稳定复现」、「8 轮里两个赢家各 4 轮」**：对着 `evidence/d2_race_red_before.txt`
  逐行数 —— 轮 0/1/2/6 归属 `6d93a4cd`、轮 3/4/5/7 归属 `10dadf9e`，确实 4:4，8/8 都两个 200。**成立（MEASURED-重算）**。
* **变异档「去掉 CAS 谓词之后：2 failed（正是那两条"迟到者改不动"）, 2 passed」**：**成立**，
  而且我用**另一种机制**独立复现了（内存里替换 `_approve_cas`，不写文件）—— 红的正是 line 91/line 155 那两条。
  我没有跑作者的 `mut_cas.py`：它会在那几十秒里真的把 `app/api/findings.py` 改坏，而这台机器上
  还有另外六个会话的进程在读同一个仓库。这是我与作者唯一的方法差异，结论一致。
  `还原比 md5: c2c2d7634405 -> 一致` 也逐字对上了（现在仍是 `c2c2d7634405aa4b89ccfc6baf1a09c3`）。
* **「1784 passed / 9 skipped / 8 deselected / 0 failed / 0 error」**：**UNVERIFIED** ——
  按指令我没跑全量套件。但集合数对得上：1784+9 = **1793** selected、**1801** collected、
  **8** deselected，与 `--collect-only` 完全一致；「与上一趟的 1780 差正好是本轮 4 条新用例」
  的算术也成立。**所以这个数的分母是真的，"全部通过"这一半我没有读数**（也没有 raw 工件：
  `.superpowers/evidence/` 里没有任何 d2 全量套件的输出文件）。

下面是我推翻或必须降级的句子（引用逐字照抄）：

1. **`findings.py:159-160`「把它做成 UPDATE 的谓词之后，输的一方 `rowcount=0`，
   在两个引擎上都成立（PG 的 READ COMMITTED 会在新值上重判谓词，SQLite 靠单写者）。」**
   → **推翻（SQLite 那一半）**。真撞车时输的一方先是**阻塞**（B 档实测 8.04s），
   排队超过 `busy_timeout=30000` 之后是 **500 OperationalError**（C 档实测 32.56s），
   根本不是 409。这句把"排队之后的重判结果"写成了"撞车的响应"。PG 那一半是**推理不是读数**，
   应标 UNVERIFIED（作者自己在报告 line 73-74 承认了这一点，docstring 里没有承认）。

2. **`D2_report.md:71`「`reviewed=False` 一律 400（不许把批准擦掉）」**
   → **推翻**。实测 **422**，`code=validation_error`（`app/core/exceptions.py:80` 的
   `ValidationError(status_code=422)`）。讽刺的是本任务简报里也写的"400"，
   而 `findings.py:69` 的 docstring 写的"422 `validation_error`"才是对的 ——
   报告里那句是笔误，但它是唯一一个状态码数字，会误导下一个复现的人。

3. **`app/services/report_gate.py:5`「这一列**只由人工复核端点置真**：」**
   → **推翻**（这句是无限定句）。`scripts/run_human_journey.py:997`
   就是裸 SQL 置真：`update audit_findings set reviewed=1, reviewed_by='hush-seed', …`。
   对照：`app/api/findings.py:24` 那句写的是「`reviewed` 在 `app/` 里没有任何置真的写入路径」，
   **限定了 `app/`，所以那句没事** —— 同一个事实，一处限定一处不限定，不限定的那处就是错的。

4. **`D2_report.md:53`「覆盖到的三条不变量：①迟到者 `rowcount=0` 且归属不变」**
   → **降级**。四条用例测的是**函数**（`_approve_cas` 返回 0），
   端点在被抢那一趟对外说的话（`findings.py:283-295`：那条 409、`details.reason`、
   以及"文案里的归属必须是赢家"）**没有任何测试走到过**：
   `grep -rn "lost_update_prevented" tests/` 命中 **0**（`app/` 里只有 `findings.py:293` 一处）。
   而真实并发里这条分支恰恰是**主要**的那一支（S1 16 轮 11 次 / S5 10 轮 6 次 / R7 3 轮 3 次）。
   我把这条当缺陷登记（NF-3），因为它让 line 283-295 整段成为"改坏了没人报"的死代码形状。

5. **`D2_report.md:26`「同一人重复提交会把 `reviewed_at` 往后挪」** 与
   **`findings.py:280-281`「此时重新读一次拿赢家的归属，报 409 … 这次请求没有任何写入」**
   → 前者成立（S4 六个轮次都是 2×200 + 链上两条）；后者**措辞必须降级**：
   语句流水显示那一趟**发了**一条 UPDATE（命中 0 行），准确说法是
   "没有任何**持久**写入（同一事务回滚）"。

6. **报告 line 60-67 的 D5 结转（"18 张表里没有成员/归属关系表"、"读路径没有一处按 actor 过滤"）**
   → 我复核了，**成立**：`data/audit.db` 实测 `table count = 18`，
   按 `member|ship|access|user_proj|proj_user|acl|grant` 过滤表名命中 0；
   `grep -rniE "class .*(Member|Membership|ProjectUser|ProjectAccess)" app --include=*.py` 0 命中；
   `grep -n "created_by ==\|project_id == actor" app/api/findings.py app/api/audit.py` 0 命中。
   （顺手补一句：`audit_findings` 与 `audit_events` 在主库里的**行数都是 0** ——
   开发库根本没有历史数据，所以任何"按存量数据判断影响面"的说法在这台机器上都是空的。）

7. 一份**我自己的仪器要降级**的读数，写在这里免得被当成第 4 条的证据：我试过用 coverage 证明
   lines 283-296 没被执行，`coverage report -m` 报
   `app\api\findings.py … 143-151, 177, 237-273, 283-296, 323-331`（missing）。
   但 `177`（`return int(res.rowcount or 0)`）和 `296`、`323-331` 是 happy path 必经的，
   连跑 96 条 `tests/test_report_approval_gate.py` 也照样"missing" ——
   **TestClient 的 app 线程/greenlet 里的语句没被 trace**，所以这个仪器在这个文件上不可信。
   第 4 条的结论我只建立在两个独立、不依赖 coverage 的读数上：`tests/` 里 `lost_update_prevented` 0 命中，
   以及 409 响应里 `reason` 字段确实来自 293 行。

---

## 新发现（按缺陷预算 ≤5 登记，不修代码）

**NF-1 ｜中｜写-写撞车超过 busy_timeout 时，承诺的响亮 409 变成 500（`error_type=OperationalError`），
而且请求挂 32 秒。**
读数：`d2rev_q2_busylock.txt` 的 C 档 `status=500 用时=32.56s`；B 档 `status=409 用时=8.04s`。
最小可伪判据：**另开一条连接 `begin immediate` 握住建表写锁超过 `busy_timeout`，
再发一次真复核请求，断言响应状态码 ∈ {409, 503}（要么"有人比你先到"，要么明确"稍后再试"），
且断言 `error_type != "OperationalError"`**。今天的实现给 500 ⇒ **这条判据今天就是红的**。
它红在生产代码身上，不是红在测试自己的拷贝上，所以没法被"改一下断言"糊掉。

**NF-2 ｜中｜正式报告门禁只数 `reviewed`，不要求归因；一行没有任何主体的"已复核"就能出文书。**
读数：`d2rev_q5_paths.txt` 的 3b —— `已复核但归因为空（老形状）: 门禁**放行**`，
而对照组 `未复核: 门禁拦住`。
最小可伪判据：`assert_reportable()` 里"已复核"数成
`reviewed IS TRUE AND reviewed_by IS NOT NULL`；造一行 `reviewed=1 / reviewed_by=NULL` 的高危结论后
调门禁，断言它**拦**。今天它放行 ⇒ **红的**。这条不制造死锁：端点的 CAS 本来就允许任何人
（非产出者）去补齐这种行的归因，补上之后门禁自然开 —— 也就是"要么有主体，要么出不了纸"。

**NF-3 ｜中｜端点的 `rowcount==0 → 409` 分支（`findings.py:283-295`）零测试覆盖，
而它是真实并发里主要的那一支。**
读数：`grep -rn "lost_update_prevented" tests/` → 0 命中（`app/` 内仅 `findings.py:293`）；
S1 16 轮里 11 次、S5 10 轮里 6 次、R7 3 轮里 3 次该分支被走到。
最小可伪判据（这条是**变异敏感度**，不是"今天红"，我如实标出来）：
用两个真 token 并发打同一行，断言 (a) 恰好一个 200，(b) 另一个是 409 且
`data.reason == "lost_update_prevented"`，(c) 409 文案里的 `reviewed_by` 等于**赢家**的 id，
(d) 链上只 +1。今天的实现对 (a)-(d) 全绿，而把 `await session.refresh(row)` 删掉、
或把 289 行的 `row.reviewed_by` 写成 `actor`，(c) 立刻红 —— 现在这两个变异**四条用例全绿**，
这就是缺口的形状。同一份判据顺带覆盖 NF-1 的排队语义（(b) 若被换成 500 也会红）。

**NF-4 ｜低-中｜`scripts/run_human_journey.py:997` 用裸 SQL 把 `reviewed` 置真，并写入
`reviewed_by='hush-seed'` —— 一个不是任何账户的字符串；它同时绕开 403 与哈希链，
而 `report_generation_service.py:176` 会把这个串当成"复核人"印进文书。**
读数：`d2rev_q5_paths.txt` 3b 证明这种行让门禁放行；`scripts/run_human_journey.py:987-994`
的 `_assert_scratch_db` 只拦"写进 `data/`"，不拦"归属不是一个账户"。
最小可伪判据：一条断言"**所有** `reviewed=1` 的行的 `reviewed_by` 都能在 `users.id` 里查到"
（或列上真 FK）。对 `seed_reviewed_finding()` 跑完之后的副本库执行它 ⇒ **红的**。
这条同时把 report_gate.py:5 那句无限定的"只由人工复核端点置真"钉住。

**NF-5 ｜低｜CAS 之后 `await session.flush()`（`findings.py:296`）是空转；
而输家那一趟的内存对象在 CAS 与 `refresh` 之间挂着的是**迟到者自己**的归属，
靠 `refresh` 才纠正回来 —— 顺序一变（先序列化/先写链 payload）就会把迟到者写成批准人，且没有测试会红。**
读数：`d2rev_q4_sql.txt` 的 `[A] flush 之后发出的语句=[]`（赢家不发第二条 UPDATE）与
`[B3] … 内存对象此刻='actor-LOSER'`、`[B3] 409 文案会说：已由 actor-WINNER 复核`。
最小可伪判据：函数级用例——先读行（拿到 `reviewed=False` 的过期态），让另一会话提交批准，
再调 `_approve_cas` 取 0，然后**在 refresh 之前**读 `row.reviewed_by` 并断言它不等于迟到者
（今天等于 ⇒ **红的**，如实指出这是实现依赖"refresh 必须紧跟"的脆弱顺序）；
或者退一步：把 296 行的空转 flush 删掉、断言全量行为不变，把"行是靠 flush 落库的"这个假读法从注释里清掉。

---

## 400 字总结

**推翻/降级**。(1) docstring「输的一方 `rowcount=0`……SQLite 靠单写者」——推翻：真撞车时输的一方先
**阻塞**（实测 8.04s 才 409），超过 `busy_timeout=30000` 变成 **500 OperationalError**（实测 32.56s），
承诺的响亮 409 不响。(2) 报告「`reviewed=False` 一律 400」——推翻，实测 **422**。(3) report_gate
「这一列**只由人工复核端点置真**」——推翻，`run_human_journey.py:997` 裸 SQL 置真并写入
`'hush-seed'` 这个不是账户的归属（限定 `app/` 的那句没事）。(4)「①迟到者 `rowcount=0` 已被覆盖」——降级：
`lost_update_prevented` 在 `tests/` 里 0 命中，端点那条 409 分支零覆盖，而它正是真并发里的主要分支
（16 轮 11 次）。(5)「1784 passed」——**UNVERIFIED**：没跑全量；`--collect-only` 的
1793/1801/8 与它自洽，但"全通过"我没有读数，evidence 里也没有对应工件。

**推不翻的**：CAS 本体。62 轮不同主体真并发（2/3/4 人、错开起跑、同主体混档、以及谓词刻意放行的
`reviewed=1/归因为空` 老形状）里一次都没出现两个不同主体同拿 200；链增量每轮等于 200 数；
四条拒绝路径链上都是 +0；行与留痕同生同死。第 4 题担心的过期整行重发不存在（`flush()` 实测零条语句）；
第 5 题那条路也构造不出来（产品写路径都落 `reviewed=0`，DDL 无库端默认，403 在 CAS 之前）。

**最尖的新发现**：门禁只数 `reviewed`、不看 `reviewed_by`，而 CAS 专门放行"无主体的已复核"——
一行 `reviewed=True/reviewed_by=NULL` 就能把高危结论放成正式文书（实测放行，对照组拦住）。见 NF-2。

**测不了的**：PG 全侧（用户指令禁止拉起 5433）——asyncpg 的 matched-rows 只有方言源码依据，
tz-aware 值写进 `TIMESTAMP WITHOUT TIME ZONE` 会怎样是 UNVERIFIED（非本次引入）。
"链写真的抛异常"是用同事务边界主动 raise 模拟的，没改产品代码去制造真失败。
方法论上必须记一句：本机按 IP 全局限流 60 次/60 秒会把复现请求打成 429，而 429 极易被读成
"CAS 挡住了"——作者 8 轮恰好在窗口内，我 62 轮必须自带令牌桶。
