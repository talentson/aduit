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
- 全仓通向链的门只有 4 扇（`record_standalone_event` / `log_in_transaction` /
  `log_action()→flush` / `findings.py` 直接调 `get_chain_logger().log()`），
  调用者只有 `auth.py`(5) + `findings.py`(1) + `audit_log.py` 自己 —— 报告、证据、项目、
  系统设置都不在里面。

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
`register` 把 `role` 静默丢掉；矩阵里 `(Resource.USER, *)` 四行**声明了却没有任何代码引用**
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
