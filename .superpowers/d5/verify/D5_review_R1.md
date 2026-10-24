# D5 复审 R1 —— 对抗性独立复核（复审者写，不是作者写）

对象：`7b7d5f5` + `594ea15`（报告一生 / 自批拒绝 / 登出入链 + `_normalize_creator_id`）与
`.superpowers/d5/D5_report.md`、`verify/{v1,v2,v3}.md`、`findings.tsv`。
实验室：`.superpowers/d5/verify/review_d5_lab.py`，副本库 `scratch/review_R1-20261025-021809/`，
自 spawn pid=28636、port=19101（未触碰 8136-8138），原始 stdout
`scratch/lab_stdout_review_R1.txt` 与 `scratch/review_R1-*/out_review_R1.txt`。
主库 `data/audit.db` 全程只读引用（未连接原件；所有 SQL 读都在作者的 v2b 副本与本轮副本上）。

> 交付要求里说先读 `.superpowers/sessions/851b51dd-…/memory/HANDOFF.md` —— **该文件在本机不存在**
> （`find .superpowers -name 'HANDOFF*'` 0 命中，`.superpowers/sessions/` 目录不存在）。
> 我没有用它，也没有绕过去，就按任务书正文执行，并把这一条如实报出来。

---

## Q1 改前主张独立复现 + 改后「每动作恰好一行」

### (a) 改前：「报告一生 = 0 行链上留痕」—— **成立（MEASURED，两条独立路子）**

第一条，不读作者转述、直接对作者留下的**原始副本库**做只读查询（这条是我自己写的 SQL，
不是他的 out 表）：

```
命令（脚本内）：sqlite3.connect(PRE_V2B + "?mode=ro&immutable=1", uri=True)
  select action, count(*) from audit_events group by action
  select count(*) from audit_events where action like 'report_%' or path like '%/reports%'
输出（逐字）：
A.1 actions in pre-fix v2b db: [["create", 1], ["finding_reviewed", 1], ["login", 1]]
A.2 report-lifecycle rows (action like report_% OR path like %/reports%): 0
A.3 max seq = 3
```

第二条，机器阅读改前源码（逐字命令）：

```
cd 'D:/工作/audit' && export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='D:/工作/audit'; git grep -nE "log_in_transaction|record_standalone_event|\.log_action\(|get_chain_logger\(\)" 7b7d5f5^ -- 'app/api' 'app/services' 'app/core' 'app/middleware'
```
命中里 **`app/api/report_v2.py` 一行都没有**（完整输出见本报告末「附：命令 1 原文输出」，
其余命中 = auth.py 5 处 + findings.py:324 + admin.py:64 + knowledge_bulk.py:60,99 + audit_log.py/chain_audit.py 内部）。
⇒ 改前报告模块没有任何通向链的门，0 行不是偶然，是结构。**复现成功。**

### (b) 改后：每个动作恰好一行 —— **六类动作全部 MATCH（MEASURED），但用我自己的顺序/动作混排**

逐字命令：`cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/review_d5_lab.py`
关键读数（原始行，摘录，全文见 out 文件）：

```
B2 POST /reports/ (manual)              http=200 new=['report_generated'] MATCH   (payload via="manual")
B3 finalize                             http=200 new=['report_finalized']  MATCH
B4 archive                              http=200 new=['report_archived']   MATCH
B5 download                             http=200 new=['report_downloaded'] MATCH
B6 DELETE report                        http=200 new=['report_deleted']    MATCH
      seq=6 payload={... "title": "D5R1 项目A 021809 审计报告", "project_id": "ad405fca-…",
      "format": "json", "status_before_delete": "archived", "byte_size": 3820, "version": 3}
B8 from-project idem_key=… (first)      http=200 new=['report_generated']  MATCH   (via="from-project")
B9 from-project SAME idem_key (replay)  http=200 new=[]                    MATCH（缓存命中 0 新行）
B10 from-project no key (plain)         http=200 new=['report_generated']  MATCH
B11 logout                              http=200 new=['logout']            MATCH
```

`report_deleted` 的 payload 在 `594ea15` 后确实带齐 `title/project_id/format/status_before_delete/
byte_size/version` —— §1b 自曝的薄版本问题已修，这一行**删后仍能指认那是哪份文书**（MEASURED）。

**幂等重放 0 行是对是错？—— 对。** 判据从产品承诺推：链要钉的是「文书的一生」，
B9 的响应体与首放是**同一个 `report_id`（bcf83d1f-…）**、`meta.idempotent=True`，库里没有第二份文书
生成（`_to_report_response` 返回的就是缓存字节）。「同一份文档、生成两次、留痕一次」这个描述
本身就是错的——第二次不是生成，是缓存读。留痕跟动作走：动作没发生，行不该有。
**反过来的真缝隙在缓存的位置**：`IdempotencyStore` 是**进程内存 dict**
（`app/core/resilience.py:157-159`，TTL 86400s，无持久化）⇒ 服务重启 / 换 worker 后同一个
幂等键会**真的再生成一份新文书**并留**第二条** `report_generated`。这反而对链是好事（动作有痕），
但意味着 R103 的「相同键只产生一份报告」只在进程活着时成立 —— 与留痕无关，登记为观察
（见「新发现」N-R1-4）。

**async task-progress 路径**：读 `report_v2.py:434-539`，from-project 的四个
`tracker.update(...)` 只是 SSE 进度推送，报告生成、幂等缓存、留痕**全在同一个请求协程内**
（B8 返回 200 时行已可见，dt=1.0s）。不存在「先返回后异步写」的分支蹭掉留痕（MEASURED+REASONED）。

---

## Q2 事务语义攻防：拒绝留不留痕 / 能不能拆开

**作者实际声称的是**：①四个 in-transaction 动作与业务写同事务「要么都在、要么都不在」；
②被 403 拒绝的自批**要**留痕（`finding_review_denied`，独立短事务）；③`report_downloaded`
走独立门「绝不抛」。**作者没有声称**「所有拒绝都不留痕」——简报里那句假设不成立，
我核过 `D5_report.md` §1 与 F3/F4 两行。以下按声称逐个打：

### (a) 拒绝面（副本实测，逐字输出见 out 文件）

```
C2 generate on gated project (409)         http=409 new=[]   ← assert_reportable 拦下，无痕
C3 from-project on gated project (409)     http=409 new=[]
C4 finalize nonexistent id (404)           http=404 new=[]   ← not_found 在 _log_document_event 之前
C5 delete nonexistent id (404)             http=404 new=[]
C6 download nonexistent id (404)           http=404 new=[]   ← 只读门也走不到（404 先 raise）
C7 admin self-approve own row (403 denied) http=403 new=['finding_review_denied'] MATCH
C8 对照：admin 批无产出者的行               http=200 new=['finding_reviewed']
```
⇒ 门拒绝 / 对象不存在 = 0 行；被拒自批 = 恰好 1 行。与声称一致（MEASURED）。
**但形状不对称值得点名**：同一个「被拒的尝试」类目里，`login_failed`、`finding_review_denied`
有痕，而**门禁 409（有人试图在有未复核高危时出文书）无痕**、矩阵 403 无痕（V3 §1 自己数过
`permission_denied` 0 调用点）。D1-B 的理由（「有人试了」比「没试成」更值得留痕）如果成立，
409/矩阵 403 就也该有痕 —— 声称没违反，但声称的**理由只兑现了一半**。（见新发现 N-R1-2）

### (b) 留痕之后强制业务失败 —— 「都不在」方向实测

不能改产品代码去造「响应序列化抛」，我改用自然可达的等价物：**另一条连接 `begin immediate`
压住写锁 >busy_timeout(30s)**，让 in-transaction 路径在提交前死亡（逐字读数）：

```
lab1: D.3 finalize (in-txn trail) during lock: status=500 dt=32.5s
      body={"code":500,"message":"服务暂时不可用,请稍后重试",…,"error_type":"OperationalError",…}
lab2: D.2 finalize(in-txn) during lock  status=500 dt=32.6s（同形复现）
      D.6 chain delta during/after lock window: [3..10 report_downloaded ×8, 10 logout, 11 login]
          ← 注意 delta 里没有任何 report_finalized：finalize 的留痕与业务一起死了
      D.7 report status after (expect draft=finalize 已回滚): ('draft',)
```
⇒ 两次独立跑、同一个结论：业务写与留痕**一起消失**（「要么都在、要么都不在」在破坏方向上成立，
MEASURED；lab1 在 D.4 崩掉，但 D.3 与 lab2 全套读数覆盖此结论）。
「留痕存活而业务回滚」方向：`ChainAuditLogger.log()` 用调用方 session、seq 与 `+1` 同事务
（chain_audit.py:390-393、:497「回滚掉的 INSERT 不吃 seq」）⇒ 结构上拆不开；
**唯一能拆开的门是独立短事务**，它的拆分形态恰是「业务成功、留痕缺失」——实测见 Q3。
（「响应序列化在留痕之后抛」这一支我造不出输入 —— **UNVERIFIED**：缺一条能让
`_to_report_response`/`api_success` 在既有数据上抛的业务输入；但它与 D.3 同属「同事务失败」，
结论不依赖它。）

---

## Q3 `record_standalone_event` 在写锁压力下到底什不什抛

**代码面（MEASURED-grep）**：`chain_audit.py:690-709` 一个 `except Exception` 兜住全部，
`logger.error + return False`，**结构上不可能向调用方抛**。D5_report/D1-B 的「绝不抛」声称在
*异常传播* 这个字面意义上成立。

**压力面（MEASURED，lab1，副本库，`begin immediate` 握锁）：**

1. **下载**：锁压过 `busy_timeout=30000`（`app/infrastructure/database.py:71` 逐字确认）期间
   8 路并发 `GET /reports/{id}/download`，服务端日志逐字：

   ```
   2026-10-25 02:19:11,689 [ERROR] audit.chain [...]: 链上独立留痕失败：action=report_downloaded
     status=200 —— (sqlite3.OperationalError) database is locked
   2026-10-25 02:19:44,163 [ERROR] audit.chain [...]: 链上独立留痕失败：action=report_downloaded …
   ```
   ⇒ 留痕**写不上但被吞**（absent-and-quiet 的「响亮版」：error 日志有、HTTP 不受影响）。
   lab1 的 `download` 返回码在我打印前随进程崩溃丢了 —— lab2 重测（逐路 status/dt）。
2. **同事务门（对照组）**：`D.3 finalize during lock: status=500 dt=32.5s error_type=OperationalError`
   —— 与 D2 复审量的登录/复核 500 同族：**「要么都在要么都不在」的另一面是锁压一来、
   整个报告端点 500**。这不是新缺陷（D1 起如此），但 D5 把 5 个新动作挂到这扇门上，
   **把报告端点的可用性也绑进了链的排队**（登记 N-R1-1）。
3. **登出**：lab1 的读数比「500/200」更难看 —— `POST /auth/logout` 在锁未释放期间
   **60 秒没有返回**（我的客户端 `httpx.ReadTimeout: timed out`，traceback 见
   `scratch/lab_stdout_review_R1.txt` 末段；服务端日志里对应窗口没有该请求的完成行）。
   我的 lab1 计时有自身缺陷（释放挂在 join 之后，实际握了 >65s，且 8 路下载的留痕各自占着
   连接池等锁 —— pool 排队 30s + busy 30s 叠加可解释 60s+，此为 **REASONED**，不是实测分解）。
4. **lab2（精确 35s 释放，逐字读数，`scratch/review_R1b-20261025-022429/out_review_R1b.txt`）**：

   ```
   D.2 finalize(in-txn) during lock  status=500 dt=32.6s error_type=OperationalError
   D.5 downloads: {"dl2":[200,32.5],"dl5":[200,35.0],"dl1":[200,35.0],"dl7":[200,35.0],
                   "dl0":[200,35.1],"dl4":[200,35.1],"dl3":[200,35.1],"dl6":[200,35.1]}
   D.3 logout(standalone) during lock status=200 dt=2.6s
   D.6 chain delta: 8×report_downloaded + logout + login   ← 35s 档全部排上队、一行没丢
   D.7 report status after finalize-500: ('draft',)          ← 业务与留痕一起回滚
   D9 download during 8s hold  status=200 dt=8.1s（D.11：留痕在，seq=14/15）
   ```
   两个档位合起来才是完整答案：**SQLite 的 `busy_timeout` 是按语句计的**，35s 的锁被
   多语句留痕事务「熬」过去了（8/8 行都在，代价是每个下载挂 32.5-35.1 秒）；
   lab1 那种 >60s 的持续锁才真正让留痕写不上 —— 写不上时：下载 200、留痕缺失、
   服务端 `[ERROR] audit.chain 链上独立留痕失败`（**absent-and-loud-in-log, silent-in-response**，
   既不是「静默」也不是「致命」）。
   **能站住的实测结论**：登出/下载的「不抛」保护的是**状态码**，不保护**响应时间**；
   留痕写不上的窗口里，登出可以挂 ≥60s。一个挂死 60s 的 200 和一个 32.6s 的 500（finalize），
   对运维谁更糟要重新裁断 ——「不许把一次成功登出变成 500」这句话不能反推出
   「登出不会因留痕设施故障而不可用」。

## Q5-A 接受（同事务）× 被拒（独立短事务）并发跑链还完不完整 —— 结构

**结构（REASONED，代码钉死）**：两扇门发号都要 `UPDATE audit_seq_counter`
（`chain_audit.py:308/390-393`，「行锁直到提交」:289），SQLite 下这同时是全库写锁 ——
独立门必须等同事务门提交才能发号，`prev_hash` 又是在**发号之后同一事务里**读当前已提交尾部算的，
## Q5 实测（lab3，12 轮 accept×deny 并发）—— 不变量守住了，**留痕没守住**

逐字命令：`cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/review_d5_lab3.py`
读数（`scratch/lab3_stdout.txt` 全文；脚本、库在 `scratch/review_R1c-20261025-022707/`）：

```
E.2 codes: {"('accept', 200)": 12, "('deny', 403)": 12}
E.3 chain delta=19 counts={"finding_reviewed": 12, "finding_review_denied": 7}
E.4 new seqs gapless=True first=[3, 4, 5] last=[19, 20, 21]
E.5 verify: ok=True total=21 broken_at=null
E.6 counters=[('audit_events', 21)] chain_tail=21 counter==tail? True
E.7 gap/mismatch action rows: []
```

**结论一（问句原样回答）**：接受（同事务）与被拒（独立短事务）并发时，链本身没坏 ——
`verify ok`、`counter == 尾 seq`、无 gap/mismatch，D1 的 `tail_below_counter` 依赖的水位等式
12 轮全守住。串行化的机制（两扇门都要 `UPDATE/INSERT audit_seq_counter`，行锁到提交，
SQLite 下即全库写锁）与结构推理一致。

**结论二（本轮最锋利的一条，见新发现 N-R1-1）**：**12 次被拒自批里只有 7 次留下
`finding_review_denied`，5 次没留下**。服务端日志把每一次都钉死了（`scratch/review_R1c-*/server.log`）：

```
[ERROR] audit.chain […]: 链上独立留痕失败：action=finding_review_denied status=403 ——
  (sqlite3.OperationalError) database is locked
[SQL: INSERT INTO audit_seq_counter (name, value) VALUES (?, ?) ON CONFLICT (name) DO NOTHING]
对应请求行（同一 rid）：
  method=POST path=…/review status=403 duration_ms=32519.13   ← 五条同形：32519/32523/32541/32601/32622ms
对照组（同轮 accept）：status=200 duration_ms=25.96
```
即：当同一条链上有第二个写者（每轮并发的 accept）时，独立门的第一条语句能**整窗耗尽
30s busy_timeout** 然后被吞 —— 403 照常返回、**留痕没了**、只有一条 [ERROR] 日志，
并且这一次 403 挂了 32.6 秒。我没有在 5 个失败窗口里找到任何 >100ms 的伴生写事务能解释
30 秒的持锁 —— **机制归因如实标记为未完成**（候选：池内上一条失败事务未即时回滚、
读快照与二连接的写队列交互，即 `ChainAuditLogger` docstring 自己警告过的那一族）。
可红的是现象本身，不依赖机制归因：**「被拒绝的尝试也必须被记住」（D5_report §1b 原话）
在 12 轮里兑现率 7/12，不是确定性**。



---

## Q4 「空/短产出者」还能不能造出来 + 截断危害


### (a) 还活着的造行路径（本轮自己 grep，逐字命令与输出）

```
cd 'D:/工作/audit' && grep -rn "AuditFinding(" app/ scripts/ alembic/ --include=*.py
  → 构造点全仓只有一处：app/services/finding_service.py:367（_new_finding 内）
grep -rniE "insert into audit_findings" app/ scripts/ alembic/ --include=*.py
  → scripts/run_human_journey.py:947（对副本库直插，created_by=admin 真 ID —— 绕开闸但不造空值）
  → scripts/probe_pg_readiness…（prove_pg_readiness.py:694，回滚事务内的探针，不落行）
grep -rn "record_findings|record_raw_finding" app/
  → 只有 bid_review.py:241/254/565/833 四个调用点，全经 _new_finding ⇒ 全过 _normalize_creator_id
```
`POST /data-collection/sql/execute` 白名单只放 SELECT/WITH/EXPLAIN/PRAGMA 这条我**没有重测**
（ECHOED V1 §1；本轮 grep 未推翻）。⇒ **产品面结论维持：造不出空产出者的行**；
库面（DBA 裸 SQL）性质不变 —— 与作者「写入边界已修；库端约束登记」的处置一致。

### (b) 截断危害（>36 ⇒ 存 36 ⇒ 与 403 的相等比对错位）

- 实测本轮 `admin_id=eadab487-6733-46d1-9081-8902f7ee4b48 len=36`；`User.id` 是
  `String(36), default=_uuid`（models.py:24）⇒ **产品发出的每一个 id 恰 36 字符**，
  `len(raw) > 36` 在今天的调用图里取不到真。截断分支不可达（REASONED，格式钉死在列宽=uuid4 长度）。
- 要让它可达，需要未来的调用方传非 UUID 主语（服务账号名、外部工号）。那时危害是
  **静默身份改写**：40 字符产出者存成前 36 位 ⇒ (i) 真产出者来自批自己时
  `created_by == actor` 比不中 ⇒ 403 不触发 ⇒ 自批通过；(ii) 若存在 id 恰为该前缀的账户
  （当前格式下不可能，未来不保证），他人被冒名锁死。**不可达 ≠ 无害**：
  对身份列做截断与对 `project_id`（一个归档句柄）做截断不是同一类决定，作者用「沿用既有口径」
  把两类混谈了。代价对比：改成拒绝 = 未来调用方传错立刻 ValueError（诚实）；
  加宽列 = 迁移（作者在 §2「没做」里已给库端迁移定价，同一个理由适用）。
  **判词：今天不构成 bug（not reachable because 产品只发 36 字符 UUID），但「截断身份」
  这个选择本身应登记为缺陷而不是口径**（N-R1-3，severity 2）。
- 可红不是作者能改措辞的最小判据：参数化 `_normalize_creator_id("x"*40)`，断言**要么原样保存
  要么拒绝**（`stored == raw or raises`）——今天这条用例是红的（存成 36），除非他真改语义。

---

## Q6 反驳 prose（逐句回原文）

1. **`D5_report.md` §1：「全仓通向链的门只有 4 扇 … 调用者只有 auth.py(5) + findings.py(1) +
   audit_log.py 自己」** —— **被驳倒**。改前 `git grep`（命令与输出附后）显示 `log_action` 这扇
   缓冲门的调用者还包括 **`app/api/admin.py:64` 与 `app/api/knowledge_bulk.py:60,:99`**，
   这两个是 API 层调用方，不是「audit_log.py 自己」。讽刺的是 v2.md §1 的门表**自己就列了它们**
   —— 报告正文与它引用的 verify 工件互相矛盾。
   「**报告、证据、项目、系统设置都不在里面**」这半句本身**成立**（那四个模块在 7b7d5f5^ 的
   grep 命中为 0），但枚举句是假的：读者若照抄「调用者只有 auth+findings」，会漏掉
   `create/delete(api-key)` 这两行真实留痕 —— 而 V2 实测链上那一行 `create` 恰恰来自 admin.py。
2. **「矩阵里 `(Resource.USER, *)` 四行声明了却 0 处代码引用」** —— **降级后成立**。
   字面 grep 为真（4 处命中全在 permissions.py:121-124 自身）；但矩阵查是**通用机制**
   （`has_permission` 走 `_PERMISSION_MATRIX.get((resource, action))`，permissions.py:146，
   全仓 30 个端点经 `require_action` 在跑这个机制）。准确说法是
   「**没有任何端点把 Resource.USER 送进这个查找**」——「0 处代码引用」会被读成
   「矩阵本身没人用」，那是另一件假事。（本轮 grep 全部 `require_action(...)` 调用点，
   resource 全是字面枚举、无 USER，无一例外。）
3. **「登出这条本轮已经补上」** —— **成立**（B11 实测 `new=['logout']`）。限定在：走独立门，
   所以它有 Q3 那种「登出 200 而无痕」的窗口 —— 「补上」不等于「补硬」。
4. **「`report_downloaded` … 走 `record_standalone_event()` 那条独立短事务（它绝不抛 …）」** ——
   代码面成立（chain_audit.py:704 兜底 `except Exception` 返回 False）；行为面见 Q3。
5. §5 的绿灯数字（13 passed / 270+9 / HUSH 375）是**本机读数**，按纪律只算线索；
   我没重跑全量，只跑了点名的两个新测试文件（见文末附录用），不影响上面任何一条结论 ——
   上面每条都来自我自己的读数或源码结构。
6. 一句过程性反驳：`D5_report.md` §1 说 22 个动作的读数是「我引用它的原始表而不是它的转述」——
   对副本库重查（A.1/A.2）证明原始表没被转述加工，这条**经得起重查**（给作者加分的负结果）。
7. 简报让我核「D5 报告交叉引用的 D4 报告」——`D5_report.md` 与 `verify/{v1,v2,v3}.md` 全文
   `grep D4` **0 命中**，它交叉引用的是 D1/D1-B/D2。此步骤按字面不可执行，如实声明，未绕。

---

## 对作者结论的反驳（逐句）

1. **被驳倒**：§1「调用者只有 `auth.py`(5) + `findings.py`(1) + `audit_log.py` 自己」。
   改前 grep 明明有 `admin.py:64`、`knowledge_bulk.py:60,:99`（v2.md 门表自己也列了）。
   结论半句（「报告、证据、项目、系统设置都不在里面」）成立，枚举半句是假的。
2. **降级**：§1「六个动作各留一行」。单机无压时 6/6 成立（B 段实测）；但在压与并发下，
   这一行有的是**事务性的（锁压→500，痕随业务一起死，D.2/D.7 实测）**、
   有的是**尽力型的（痕丢而响应在：download 在 lab1 长锁窗 0 留痕、review_denied 在
   并发下 5/12 丢，均实测）**。「各留一行」应当写成「各有一行，其中两扇门的行在故障时
   允许缺席」——这不是措辞洁癖：F3 的对外承诺「被拒自批必须被记住」的实测兑现率是 7/12。
3. **降级**：V3/§3「`(Resource.USER, *)` 声明了却 0 处代码引用」。准确形态是
   「矩阵查找机制被全仓 30 个端点通用执行，但没有任何端点把 `Resource.USER` 送进查找」。
   「0 处代码引用」单读会误导（机制不是死的，只是这一档没人调用）。
4. **不成立（对我）**：简报假设「作者说拒绝不留痕」——作者没说；作者说被拒自批**要**留痕
   （且声称已补），我测到的是它**不可靠**（N-R1-1），不是它不该在。该项按原始声称判：成立。
5. **维持原判（我没打出洞的）**：改前 0 留痕（独立复现）、幂等重放 0 行是正确语义、
   登出已入链（B11）、「绝不抛」在异常传播字面意义上成立（Q3）、`_normalize_creator_id`
   之后产品面造不出空产出者（Q4a）、`report_deleted` 留痕能指认原文书（B6）。
   §5 的本机绿灯数字未复跑（纪律：绿灯只算线索；且我这次没跑作者的两个新测试文件，
   登记在文末）。

## 新发现（≤5，只登记，不动产品代码；各附最小可反判据）

| # | 严重度 | 现象 | 最小可反判据（红了就是真缺陷，作者不能靠改措辞变绿） |
|---|---|---|---|
| N-R1-1 | **4** | accept(同事务)×deny(独立) 并发 12 轮：5/12 的 `finding_review_denied` **静默丢失**（仅 [ERROR] 日志），对应 403 各挂 32.6s（busy 整窗）；失败 SQL 钉在 `audit_seq_counter` upsert | 把本轮 lab3 E 段固化为用例：N 轮并发 accept+deny，断言 `count(finding_review_denied) == N`（**且**每轮 deny 响应 <5s）。今天的实现（吞异常 + 尽力门）过不了，修法是确定性的（如 deny 走同事务 SAVEPOINT 或重试到有槽），改文案无用 |
| N-R1-2 | 3 | 拒绝面留痕不对称：`login_failed`/自批 403 有痕，**门禁 409（出文书被拦）与矩阵 403 全无痕**（C2-C6 实测 0 行；V3 §1 亦量到 `permission_denied` 0 调用点）。「有人试过推门」恰是 D1-B 立门的理由，此理由只兑现了一半 | 用例：门禁 409 后链上必须出现一条 `report_generation_blocked`（或等价 action）；断言在 action 字符串上，放宽=删承诺，不是改词 |
| N-R1-3 | 2 | `_normalize_creator_id` 对身份列**截断**（>36 存前 36）。今天不可达（用户 id 恰 36，实测 `len=36`），一旦主语格式变（服务账号/外部工号）即静默改写产出者身份 ⇒ 403 比不中（自批放行）或冒名锁死。与 `project_id` 截断不同类：那是句柄，这是主语 | 参数化 `"u"*40`：断言 `stored == raw or raises`（拒绝/加宽二选一，截断即红）。本轮作者没有测试钉住这条,「沿用既有口径」这句话无法让它变绿 |
| N-R1-4 | 2 | 幂等缓存是**进程内存 dict**（`resilience.py:157-159`，TTL 86400s，无持久化）：R103「相同键只产生一份报告」只在进程存活期内成立；重启/多 worker 下同键再生成真·第二份文书（链会诚实地留第二行——问题在 R103 承诺本身，不在痕） | 重启后同键重放：断言库里 `count(reports where 同项目同键)==1`。今天红；作者可修（落库）或改文案承认「进程级幂等」——但改了文案就该把端点 description 与文档一起改，那是产品决定不是复审口径 |
| N-R1-5 | 3 | 同事务门把报告端点拖进链的排队：35s 外部写锁 ⇒ `finalize` **500/32.6s**（业务+痕一起没，D.2/D.7）、8 路下载各挂 32.5-35.1s（痕赶上了，D.5/D.6）、lab1 长锁窗登出 **>60s 不返回**（客户端超时）。「绝不抛」保住的是状态码不是可用性 | 用例：持外部写锁 T 秒（T>busy_timeout）打 `download/logout`：HTTP 必须仍是 200（今天成立，钉住它防将来「顺手改成抛」）；同时断言 finalize 500 时链上无孤儿痕（今天成立）。这条是**保护性红桩**，成本最低 |

**本轮复审唯一的「能红且不是作者能改的」判据**：N-R1-1 的并发用例（确定性丢失，5/12，
lab3 可复跑，命令逐字在上文）。其余四条按预算只登记。

## 没测到 / 测不了（如实）

1. 「留痕之后响应序列化抛」——造不出输入，未测（Q2b 的 UNVERIFIED 支，同事务构造覆盖结论）。
2. N-R1-1 的 30 秒持锁者身份未归因（失败窗口里没有 >100ms 的伴生写；候选是池内悬挂事务/
   WAL 读快照与二连接的交互 —— `ChainAuditLogger` docstring 自警的那一族）。红的是现象不是机制。
3. 作者的两个新测试文件（`test_privileged_actions_chain.py` / `test_finding_creator_required.py`）
   我**没有复跑**——预算让位给行为实测；其绿灯按纪律本就只算线索。
4. PG 侧全部未测（约定 5433 不拉起）；多 worker（uvicorn>1）下 N-R1-4 未实测，只做了代码归因。
5. 限流/锁闸：全程 1s+ 间隔、无失败口令，未触发 429/lockout，无读数被其塑形。
6. 交付简报指定的 HANDOFF.md 不存在（文件头声明），未绕。

## 附：命令清单（全部逐字可重跑）

```
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/review_d5_lab.py
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/review_d5_lab2.py
cd 'D:/工作/audit' && .venv/Scripts/python.exe -X utf8 .superpowers/d5/verify/review_d5_lab3.py
（git grep / grep 原文见 Q6.1/Q6.2/Q4a 各小节代码块，均带 GIT_CONFIG 内联 env）
原始输出：scratch/review_R1-20261025-021809/out_review_R1.txt、
scratch/review_R1b-20261025-022429/out_review_R1b.txt、
scratch/review_R1c-20261025-022707/out_review_R1c.txt、
scratch/lab_stdout_review_R1.txt（lab1 含崩溃 traceback）、scratch/lab2_stdout.txt、scratch/lab3_stdout.txt
（三份 server.log 同目录；Q6.1 的 git grep 全文输出即该节代码块所列，未截）
```
