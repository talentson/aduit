# D5 报告：这套产品在它的领域里说的话是不是真的

题目那句可证伪的话：**一个把"审计轨迹不可篡改"与"高危结论必须人工复核"当作存在理由的产品，
今天是否真的把它的领域里最值钱的那些事实写进了那条链、并让"谁批的"这句话带上主语？**

派发方式：一个陌生 agent 做 verifications（V1/V2/V3），产物在
`.superpowers/d5/verify/`（`v1.md` / `v2.md` / `v3.md` / `findings.tsv` / 六个 lab 脚本 /
`scratch/v*/out_*.txt` 原始逐动作表）。它的结论我逐条回查：结构性的（哪些文件里有链写入、
`Resource.USER` 有几处引用、有没有改角色的端点）我用 grep 自己重量；
行为性的（22 个动作只有 3 行留痕）我引用它的原始表而不是它的转述。

**一句话结论：不成立。** 链今天保护的是次要物件；而"人工复核"这句话在两类形状上没有主语。

---

## 1. V2 是主发现：正式文书的一生不在链上

它的逐动作表（`.superpowers/d5/verify/scratch/v2b-20261025-010157/out_v2b.txt`）：

```
POST /reports/ (generate formal report)            http=200   new_chain_rows=[]
POST /reports/{id}/finalize (定稿)                  http=200   new_chain_rows=[]
POST /reports/{id}/archive                         http=200   new_chain_rows=[]
GET  /reports/{id}/download (export)               http=200   new_chain_rows=[]
DELETE /reports/{id}                               http=200   new_chain_rows=[]
...
SUMMARY privileged ops=22 ops_that_left_chain_row=3 chain_rows_this_run=3
```

21 个真执行成功的特权动作里 18 个零留痕，报告生命周期 5 个动作全灭。
我用两条**改前**的独立阅读 corroborate 了它，而不是只信这张表（改后这两处数字都变了，见 §1 末与 §5）：

- `grep -c "chain_logger|record_standalone_event|log_in_transaction" app/api/report_v2.py` = **0**
  —— 整个报告模块从来没有通向链的门；
- 通向链的门只有 4 扇（`record_standalone_event` / `log_in_transaction` /
  `log_action()→flush` 缓冲 / 直接 `get_chain_logger().log()`）。
  ⚠️ 我第一版在这里写过一句**被复审驳倒**的全称结论："调用者只有 auth.py + findings.py +
  audit_log.py 自己"。重量之后的事实是：调用者是 `auth.py`(6) + `findings.py`(4) +
  `admin.py`(1) + `knowledge_bulk.py`(2) + `report_v2.py`(2，本轮新加) ——
  我**漏数了缓冲门的两处**（`app/api/admin.py:64`、`app/api/knowledge_bulk.py:60,99`），
  而 `app/main.py:178` 那条只是注释里提到 `log_action()`、不是调用点。
  错因值得记下来：我 grep 的是"直接调链的那几种写法"，缓冲门走的是 `audit.log_action()`
  这个别名 —— **同一个性质有两条门，我只数了一条就写了全称结论。**
  结论本身不受影响（报告/证据/项目/系统设置改前确实没有门），但全称句子的强度已经被降级：
  见 §6。

**为什么这是 5 级**：这条链的对外承诺是「审计轨迹落库之后不能被悄悄改」，
而**正式文书**是被审计单位对外承担责任的物件。今天一个能写库的人可以生成一份报告、
明天把它硬删（`DELETE /reports/{id}` 是物理删除），库里与链上都找不到它存在过的证据 ——
这与 D1 抓到的"删链尾行不留痕"是同一族问题，只是发生在更值钱的物件上。

**已修**（本轮）：`app/api/report_v2.py` 里加了 `_log_document_event()` 一扇门，
六个动作各留一行 —— `report_generated`（两条生成路径都算，`via` 字段区分 manual / from-project）、
`report_finalized`、`report_archived`、`report_deleted` 走**与业务写同一事务**（与
`finding_reviewed` 同口径：要么都在、要么都不在）；`report_downloaded` 因为这个端点注入的是
只读 `get_db`、蹭不上请求事务，走 `record_standalone_event()` 那条独立短事务（D1-B 为登录失败造的门，
它绝不抛 —— 写不上留痕不许把一次成功下载变成 500）。
判据 `tests/test_privileged_actions_chain.py`（6 条），改前红
`.superpowers/evidence/d5_chain_red_before.txt`（`4 failed` 全是"链上没有那一行"），
改后 6 条全绿；行为退化（把 action 字符串改掉 = 链上少了那个动作、业务照常）三处各自
只红对应那条用例，还原 md5 一致。
最后一条用例钉的是**别把上一轮的修复废掉**：新写入之后
`audit_seq_counter.value` 必须仍等于链尾 `seq`，否则 D1 的 `tail_below_counter` 判据会把它
读成"尾部被人删过"。

### 1b. 我自己第一版就漏掉的东西（写下来，因为它正是这类修复的典型失败模式）

我写完 `report_deleted` 之后，注释写着"硬删之前先取回可指认的字段"，代码里传的却是
`project_id=None` 且 payload 只有一个 uuid。⇒ 那一行留痕**证明不了它证明过什么**：
一年后拿到链上这条 `report_deleted`，没人知道那个 uuid 是哪份文书、属于哪个项目、
是什么状态时被删的 —— 而这正是"硬删之后唯一剩余证据"必须承担的工作。
是准备派复审、逐条读自己的断言时发现的，不是跑测试发现的（测试当时是绿的：它只断言
"链上有 report_deleted 这一行"）。

补法：删除前先 `svc.get_report()` 取快照，把 `title / project_id / format /
status_before_delete / byte_size / version` 一并写进 payload；断言从"有这一行"升级成
"这一行能指认那是哪份文书"。可红性做了退化证明：把 payload 退回薄版本 ⇒ 该用例
`1 failed`、rc=1，写回后 md5 一致（`.superpowers/evidence/d5_chain_mutation.txt` 末段）。

教训一句话：**"有没有写"是一个太弱的问题，"写了的那一行能不能干成它被指派的工作"才是问题。**

同轮补的两条同类留痕：**被 403 拒绝的自批尝试**（`finding_review_denied`，独立短事务）与
**登出**（`logout`，它是"这段时间是谁在用这个账户"的右端点）。

⚠️ 这两条走的是**尽力而为**的独立门（写不上只报错、不把请求变成 500）——复审实测它在并发下
会**静默丢**（12 次被拒自批只留下 7 行），所以我这里不许诺"每一次拒绝都有痕"，
只承诺"写不上的时候有 `[ERROR]` 日志、且答复仍是 403"。修法与判据见 §6 的 N-R1-1。

## 2. V1：制衡的前提是"每条结论都有产出者"，而今天没人要求它

它的实测：产品的四个写入点建的 12 行，`created_by` 12/12 有值 ⇒
**"单人 admin + 无产出者"这条路今天不能通过受支持的端点走到**（这条我信，因为它同时
逐条 grep 了构造点与所有 `insert into audit_findings`，我复核过调用面：四个写入点都从
`get_current_user` 查出来的身份取 `user_id`）。

但它接着量到另一半：`record_findings()` / `record_raw_finding()` 的 `user_id` 默认值是 `None`，
而唯一构造路径 `_new_finding()` 对 `created_by` **一个字符都没校验**（同一处对 `project_id`
却有 `_normalize_project_id()` 这道闸）。一旦那种行存在（DBA 手写、导入脚本、将来某个忘了传参的
调用点），`app/api/findings.py` 那句"产出者不得批准自己产出的结论"就**永远不会触发**：
它自己实测就是同一个 admin —— 复核 200、出文书 200、定稿 200，而对照（产品建的行）是 403。
⇒ 「产出者≠批准者」是**产品写出来的那些行的性质**，不是这张表的性质。

**已修**（本轮）：`_normalize_creator_id()` —— 空 / 纯空白 / `None` 一律 `ValueError`，
超列宽沿用 `project_id` 的既有口径（截断 + 警告，不静默丢）。两条写路径共用它，
所以不存在"一条严一条松"。判据 `tests/test_finding_creator_required.py`（7 条，含四种空值参数化、
两条写路径、一条"合法产出者必须原样落库"的反向保护、一条截断），改前红 / 行为退化都做过了。

**没做**（登记，`.superpowers/d5/verify/findings.tsv` 的 R1）：库端 `created_by` 仍是
nullable、无外键、无 CHECK —— 要真闭合得加迁移，而且"恢复出来的老库里有 NULL 行"这个形状
需要一起判（加了 NOT NULL 之后老库恢复会不会直接失败），不在本轮预算。

## 3. V3：能给"批准"这件事的，产品里一个端点都没有

它量到 0 个端点能改 `role` / `is_active`（11 条探测 404/405；`PUT /auth/profile` 200 但什么都不改），
`register` 把 `role` 静默丢掉；矩阵里 `(Resource.USER, *)` 四行**声明了却没有任何端点把它们传进去**
（我复核：4 处命中全部在 `app/core/permissions.py:121-124`，`app/` 别处 0 命中）。
⇒ 一个真部署要加第二个复核账户，唯一路径是裸 SQL，而那个动作**自己不入链**（它实测 0 行留痕），
"如何开第二个能批准的人"在 DEPLOYMENT/OPERATIONS/USER_MANUAL 里 0 命中，只在
`docs/KNOWN_GAPS.md` 的一句括号里存在。

这是上一轮 R-H 系列说过的同一族形状：**词表里有条目、代码里没人执行**（`ActionType` 里
`logout/update/view/export/download/permission_denied/suspicious` 全都在，0 个调用点）。
登出这条本轮已经补上；其余登记。

## 4. 本轮的缺陷预算用在哪

| | 现象 | 判据 | 状态 |
|---|---|---|---|
| F1 | 报告生命周期 5 个动作 0 留痕 | `test_report_lifecycle_writes_one_chain_event_per_action` 等 6 条 | 已修 |
| F2 | 无产出者的结论让 403 永远不触发 | `tests/test_finding_creator_required.py` 7 条 | 写入边界已修；库端约束登记 |
| F3 | 被拒绝的自批尝试不留痕 | `test_denied_self_approval_is_recorded` | 已修 |
| F4 | 登出不留痕 | `test_logout_ends_the_session_on_the_chain` | 已修 |
| F5 | 改角色/启停账户在产品里无路可走，唯一路径是裸 SQL 且自己不留痕 | 无（需要功能与迁移） | **登记** |

超预算只登记、不修的其余项在 `verify/findings.tsv` 的「只登记」段：证据改写与删除不入链（N43 同一族）、
缓冲门写的行 `ip/user_agent` 为 null 且 >5s 或满 50 条才落链、`app/security/audit.py` 那套同名
`AuditLogger` 仍被中间件调用但 sink 只有内存（注入尝试 0 落库）、`USER_MANUAL` 的角色表里没有
`reviewer`、`bootstrap` 的演示口令写死（仅 development/test 或 `debug=True` 创建）、
PG 侧本轮未测。

## 5. 读数与没测到

- 改后落盘：`tests/test_privileged_actions_chain.py` + `test_finding_creator_required.py` = **13 passed**；
  回归面 `test_audit_chain / test_chain_concurrency / test_chain_failure_trail / test_chain_truncation_guard /
  test_privileged_actions_chain / test_report_approval_gate / test_report_severity_projection /
  test_reports / test_security_authorization / test_finding_creator_required` = **270 passed / 9 skipped / 0 failed**
  （8 分钟；其中那 22 条先红过一次，原因不是产品性质而是我自己写错：`_log_document_event()`
  少一个 `via` 形参 ⇒ 报告端点 500 —— 记在这里是因为"改对了性质"与"改坏了服务"在同一次跑里都长得像红）；
  HUSH 三文件 **375 passed**（登出新增留痕没有把旅程断言带歪）；
  `ruff check app/ tests/ scripts/ alembic/` All checks passed；
  `mypy` 四个改动文件 exit 0；N71 哨兵全程 CLEAN，`data/audit.db` md5 未动。
- **没测到**：PG 侧（按约定未拉起 5433）；生产量级数据上这些新增链写的吞吐；
  `knowledge_bulk` 那条缓冲门本轮没跑通（只证明 `admin.py` 那扇能落链）；
  崩溃/硬杀时缓冲里未 flush 的留痕会不会丢（N50 那一族）；
  以及"这些新留痕真的被运维看见"—— 链上有了行，不等于有人在用 `/audit-events/verify`。

## 6. 复审 R1 改写了什么（`.superpowers/d5/verify/D5_review_R1.md`，2026-10-25）

独立复审跑完，六问里驳倒/降级我三处、并实测到我本轮修复的**一个真实缺陷**。它给的每条我都自己重量过：

| 它的判定 | 我的复核 | 处置 |
|---|---|---|
| 「调用者只有 auth.py+findings.py+audit_log.py」为假（漏了缓冲门两处） | 我重跑去重 grep：`admin.py`(1)、`knowledge_bulk.py`(2) 确实在里面；`main.py` 那条是注释 | 已改写 §1，并把错因写进去：**同一个性质有两条门，我只数了一条就写全称结论** |
| 「`(Resource.USER,*)` 0 处代码引用」应降级为「0 个端点把它传进去」（矩阵查找是通用机制） | 成立：`require_action` 是通用查表，"引用为 0"混淆了"没人查"和"没人带这个参数来查" | 已改写 §3 |
| **N-R1-1（最锋利）**：12 轮 accept×deny 并发下 `('accept',200)=12 / ('deny',403)=12`，但链上 `finding_review_denied` 只有 **7 行** —— 被拒自批的留痕**静默丢 5 次**，每次那个 403 挂 32.5-32.6 秒（`busy_timeout=30000` 整窗），失败 SQL 钉在 `audit_seq_counter` upsert；三次跑的 `server.log` 里 `链上独立留痕失败` 分别是 2 / 1 / 5 条，与丢失数一一对上 | 我从它的逐轮原始表 `verify/scratch/review_R1c-*/out_review_R1c.txt`（E.2/E.3）与三份 server.log 的错误计数重数了一遍，数字自洽；**我没有自己重跑那三个实验室**，所以这条记 ECHOED 而不是 MEASURED | 我那句「被拒的自批也留痕」**降级**为：「尽力而为的留痕：并发下实测 5/12 丢失，且丢的时候响应还挂 32 秒」——下一轮的第一件修法就是它（不许静默丢：要么写不上就响亮降级标记、要么换一条不会与 accept 抢同一行的路径），判据用 N-R1-1（并发用例，红在"少写了一行"而不是"链断了"） |
| 链的不变量在 12 轮并发下守住（gapless、`counter==tail`、`verify ok=True`） | 与 §1b 那条水位用例同向 | 记为"修得对但不够"：不变量守住了，**留痕却没守住** |
| 幂等重放 0 新留痕是**正确**语义（缓存命中不是第二次生成，返回同一 report_id） | 同意：给缓存命中补一行会把"取回上次结果"写成"又生成了一份" | 不改，记在这里免得下一轮有人"顺手补上" |
| 改前"报告生命周期 0 留痕"独立复现成立；改后 6 动作各恰 1 行 | 与 §1/§5 一致 | — |
| 「拒绝面不写留痕」与声称一致（409/404 无痕、被拒自批 1 行）——并指出简报里"作者说拒绝不留痕"这个假设在我报告中**并不存在** | 核对：我写的是"被拒自批要留痕"，两件事不冲突 | 无需改 |

一句总评（它的，我接受）：**「六个动作各留一行」应降级为「四行事务性 + 两行尽力型（实测会丢）」。**
"留痕写不上就静默吞掉"在审计产品里不是健壮性，是**新的无痕**——它保护的是响应码，牺牲的是账。

## 7. N-R1-1 已经修掉了（同一晚的第二轮，2026-10-25 02:4x）

复审给的这条我没有留到下一轮 —— 它说的不是「性能可以更好」，而是「我的修复在压力下会**静默少账**」。
三层处置：

1. **写不上不再只有日志**：`record_standalone_event` 返回 False 时，两个新调用方各自把这件事
   翻进响应 —— 403 的 `data.trail`、登出的 `data.trail`，值是 `ok` 或 `degraded`。
   响应结论仍然优先（不把 403/200 变成 500，这是 D1-B 定下的口径，没变），
   但「少了一条账」现在坐在响应体里，客户端和取证的人都看得见。
   顺带补了一个一直没透传的形状：`ForbiddenError` 本来就支持 `details`，
   而 `errors.py` 的 `forbidden()` 助手没往下传（所以 403 的 `data` 一直是空）——
   加可选形参即可，向后兼容（`conflict()` 早就是这么做的）。
2. **有界重试**（`_STANDALONE_ATTEMPTS = 3`，退避 150/300ms）：并发 accept 持
   `audit_seq_counter` 行锁的窗口通常以毫秒计，重试能把「恰好撞上」的那部分救回来。
   它只是缩小窗口，真正闭合「静默」的是第 1 层 —— docstring 里写明了这一点，
   不许下一个人把重试当成保证。
3. **改掉那句把我带偏的注释**：`record_standalone_event` 原来写着「失败分支只做过 SELECT，
   WAL 下读者不挡写者，所以第二连接提交不会 database is locked」。
   挡住它的从来不是本请求的读，而是**另一个写者**（并发那趟被接受的复核也要 upsert 计数器行，
   行锁持到提交）—— 复审那 5 次丢失正是钉在这条 SQL 上。原句已换成实测口径。

判据：`test_denial_reports_whether_its_own_trail_was_written` 与
`test_logout_reports_whether_its_own_trail_was_written`（把门换成可控桩：返回 False 必须看见
`degraded`，返回 True 必须是 `ok`）。
**为什么不测「真把锁抢下来」那种时序**：CI 里它会 flaky，而 flaky 的判据最后一定被人关掉；
这条性质真正要钉的是「门没写成时响应诚不诚实」，用桩测正好测到。
行为退化（把两处标记改回永远 ok）：两条各自红、还原 md5 一致
（`.superpowers/evidence/d5_trail_degradation_mutation.txt`）。

落盘读数：`tests/test_privileged_actions_chain.py` **8 passed**；回归面
`test_review_concurrency + test_report_approval_gate + test_finding_creator_required +
test_api + test_hush_executor + test_human_journey_findings` = **464 passed / 0 failed**（5:15）；
`ruff` All checks passed；`mypy` 四个改动文件 exit 0；N71 哨兵 CLEAN、主库 md5 未动。
全量同口径套件（D4 + D5 两轮改动之后一起跑，`HEAD 7755bc9`，落盘
`.superpowers/evidence/d5_suite_round1.txt`）：**1810 passed / 9 skipped / 8 deselected /
0 failed / 0 error rc=0**（23:53），N71 哨兵 CLEAN。
算术对得上：上一份入库基线是 1788 passed（`d2rev_suite_round2.txt`），
本轮新增 5 个测试文件、收集 **22** 条（3+2+2+8+7，`--collect-only` 实测），
1788 + 22 = 1810 ⇒ 没有用例在中途消失。
⚠️ 但这仍然是**混树读数**：工作树里此刻还有并发会话未提交的 `tests/test_audit_chain.py`
等五个文件，所以这句话只能读成"这台机器此刻这棵树跑成 1810 绿"，不能读成"D5 的 HEAD 是绿的"。
要拿后一个数，得把我的提交单独 `git archive` 导出干净树再跑一次。

**复审其余各条的处置**：N-R1-2/3/4/5 与「证据改写与删除不入链」仍登记未修；
幂等重放 0 留痕按复审的判断**不改**；`Resource.USER` 那句已降级（§6 表第 2 行）。

## 第三轮开工登记（2026-10-25 04:4x，状态逐条标清）

复审给的五条判据都在这里，**每条标"已改/已跑/未跑"**，没跑的绝不算结论：

| 项 | 改了什么 | 跑了吗 |
|---|---|---|
| N-R1-3 `created_by` 超长 | 从"截断 + 警告"改成**一律拒绝**（`app/services/finding_service.py:189-198`），并把我自己那条口径写反的用例翻成 `test_overlong_producer_is_refused_not_truncated`，含边界：正好 36 字符必须放行 | **已跑**：`pytest tests/test_finding_creator_required.py` 7 条绿，并在全量里 `1821 passed / 0 failed / rc=0`（`.superpowers/evidence/d6_pinned_full_main2.txt`） |
| N-R1-6 前端丢掉服务端原话 | `frontend/src/utils/errorHandler.ts`：401/403/404/500/503/default 六支统一走 `serverMessage()`，服务端没说话才退回写死串；新增 `frontend/src/utils/errorHandler.test.ts` 13 条 | **已跑**：eslint EXIT=0（0 errors）、`tsc --noEmit` EXIT=0 且 `--listFiles` 列出 2109 个文件（空输出不算证据）、`vitest run` 86 passed / 1 skipped（基线 73+1，+13 正是新增那条） |
| N-R1-2 门禁 409 / 矩阵 403 不留痕 | **门禁这一半已写**：`app/services/report_gate.py::assert_reportable_traced` 写 `report_generation_blocked`（独立短事务，因为 409 会让请求事务回滚），四个调用点改走这层；新用例 `test_gate_refusal_leaves_a_chain_row` 把断言落在 action 字符串上。**矩阵 403 那一半登记未做**：它的闸在 `app/core/permissions.py:181` 的 `require_action`（403 抛在 :194），是所有端点共用的依赖，改动半径远大于本轮预算，且它需要自己的一组权限用例 —— 按『超出只登记不放宽标准』留给下一轮 | **已跑**：定向 `pytest tests/test_privileged_actions_chain.py tests/test_report_approval_gate.py` → **108 passed / EXIT=0**（4:39，含新增两条）；全量 `pytest tests/ -m "not slow"` → **1823 passed / 9 skipped / 8 deselected / 0 failed / rc=0**（23:07，= 上一轮 1821 + 这 2 条）；`tests/test_report_approval_gate.py:387`/`:413` 那两条逐键比对 409 body 的用例仍绿 ⇒ 留痕没把 `trail` 漏进成功路径 |
| N-R1-1 残留（拒绝条数=链上条数、每条拒绝的耗时上限）+ N-R1-5 保护性桩 | 新增 `tests/test_trail_atomicity_and_lock.py` 三条：①拒绝 5 次 ⇒ 链上恰好多 5 条 `finding_review_denied`，且不许多出「已批准」痕，单条 <5s（无人抢时）；②业务写 `IntegrityError` 回滚 ⇒ 链上行数**一动不动**（孤儿痕 = 痕迹与事实分家）；③真持锁时登出仍 200 且 `trail` 如实（先用第三条连接拿 `database is locked` **证过锁真的在**，再测 —— 复审那台仪器就红在没做这一步） | **已跑**：`pytest tests/test_trail_atomicity_and_lock.py` → 3 passed / EXIT=0（9.87s）。另外那条**最坏等待**不再是我算的数：见下面一节，实测 97.69s |
| N-R1-4 进程内幂等 vs R103 的承诺 | 产品决定，未动 | — |

### N-R1-1 那句话：先算出上界，再拿一把真写锁量它（两个数都要，别只留一个）

复审写的是"每条拒绝 < 5s"。本仓库的数对不上这句话，而且是**设计上**对不上：

- `app/infrastructure/database.py:59` `connect_args={..., "timeout": 30}`，
  同文件 `:71` 又对每个连接下 `PRAGMA busy_timeout=30000`；
- `app/services/chain_audit.py:654` `_STANDALONE_ATTEMPTS = 3`，`:722-723` 重试间隔
  `0.15 * (attempt + 1)`（总睡眠 0.45s）。

⇒ 由常数算出的上界是 **3 × 30s + 0.45s ≈ 90.45s**。

**实测（一次性仪器，跑完即删，读数存 `.superpowers/evidence/d5_lock_budget_lab.txt`）**：
另开一个 sqlite 连接 `BEGIN IMMEDIATE` 压住写锁、hold 100s，再打一次登出：

```
LAB held_lock_for=100s status=200 waited=97.69s trail='degraded'
2026-10-25 06:32:51 [ERROR] audit.chain: 链上独立留痕失败（已试 3 次）：action=logout status=200
                            —— (sqlite3.OperationalError) database is locked
```

三个结论按证据强度排：
1. **状态码站住了**：一个 97 秒的请求仍然回 200，并且 `data.trail='degraded'` 说出"这次没写上"。
   这正是 D5 第二轮那条"绝不抛"要保的东西 —— 认证结论比留痕成功重要。
2. **上界 underestimated 自己**：97.69s > 我算的 90.45s，多的 7.2s 是三次尝试各自排队
   （`pool_timeout` 与 `_write_lock`）的开销。⇒ 只报"常数相加"会把可用性说得比实际好，
   这句改由实测承担。
3. **"<5s" 不能写成无条件判据**：交互路径上有一个**外部写者**就能把它拖成一分半以上。
   判据因此钉成两条能真的：无人抢时单条 <5s（用例①），有锁时 200 且如实（用例③）。

登记成待裁（本轮不动，理由要说清）：要不要给"尽力而为的旁路写"一条**更短的** busy_timeout。
不在本轮顺手改的原因是半径：那个 PRAGMA 长在**每个连接**上（`app/infrastructure/database.py:71`
是 connect 事件监听器），按次改写会污染池子里下一个借用者；
真要修得给留痕单独一个引擎/池，那不是 5 行能安全收口的改动，而且它改的是
**可用性形状**（把 97s 变成"3 次 × 短超时"），需要一个决定而不是一个补丁。
