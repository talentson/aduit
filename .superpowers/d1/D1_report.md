# D1 报告：防篡改审计链的对抗边界

题目（一句可证伪的话）：**在「能写库 + 能读一个文件」这个对手模型下，
`verify_chain()` 还能证明什么？** 它今天对外声称的是
「只要库还在，任何人都能离线重算整条链……这才是政府审计场景要的留痕不可悄悄改」
（`app/services/chain_audit.py` 模块 docstring 第 6-8 行）。

运行：`.venv/Scripts/python.exe -X utf8 .superpowers/d1/lab_d1.py`（HEAD `056f2fa`，2026-10-24）
原始输出入库为 `.superpowers/evidence/d1_lab_run1.txt`（`dc7ceb273ae3…`，入库前扫过凭据：
三条真值 0 命中、JWT 形态 0 命中）。下面每一条判词都能在那份输出里逐字找到。

## 判词（Q1-Q5 出自 run1，Q6 出自 run2；其中两句在 R1 复审后被改写，见下一节）

| # | 做了什么 | 链的回答 | 含义 |
|---|---|---|---|
| Q1 | 两轮真实使用：登录 200、建项目 200、分析 200、列表 200、登出 200（各 ×2），另加 3 次错口令（全 401） | `audit_events` = **2 行**，组成 `{('login',200): 2}` | 链上只有成功登录。8 个非登录成功操作 + 3 次失败登录 **0 行** |
| Q2 | 把 seq=1 的 `username` 从 `'admin'` 改成 `'d1-ghost-ops'`，**不动签名** | `ok=False broken_at=1 reason=hash_mismatch` | 控制组红，说明判据真的在看内容 —— Q3 的绿不是"什么都测不出" |
| Q3 | 同一处改动 + 用**同一个密钥**把全部 2 行重签（`prev_hash` 级联一起改） | `ok=True total=2 reason=None` | **伪造成功**。改完之后这条链自证完整 |
| Q4 | 删掉 seq=1，余下 1 行重签，号**不重排** | `ok=False reason=chain_head_not_first broken_at=2` | 抓得住。但抓住它的是**号**（链头必须=1），不是签名 |
| Q5 | 删掉 seq=1，把后面重排成 `1..1`（链头仍是 1），再整链重签 | `ok=True total=1 reason=None` | **删一次留痕可以做到不留痕迹** —— 只要动的人持有密钥 |
| Q6 | **只删链的末行**：不重签、不重排、不用任何密钥 | `ok=True total=3 reason=None`，而分配器水位仍是 4 | 比 Q5 更便宜、对手更弱。以前整组判据都看不见它 —— **现已有守卫，见下一节** |

## 修订（R1 复审之后；改的是我自己写的话，不是产品）

独立复审 `.superpowers/d1/D1_review_R1.md` 逐字推翻了三句。它们都是**我的措辞越过我的证据**，
所以由我改，不派给别人：

1. 原话「**抓得住，靠的是号不是签名**」（Q4 行）—— 只对**删首行/删中间行**成立。
   复审与我各测一遍的形状「只删末行、不重签、不重排、**不需要密钥**」当时是 `ok=True`。
   所以那句"抓得住"覆盖得太宽，而它恰好盖住了这一族里破坏力最便宜的一种。
2. 原话「**只要动的人持有密钥**」（Q5 行）—— 后半句把对手模型**收窄了**，反而低估：
   末行截断不需要密钥。持密钥重签是这一族的**上界**，不是门槛。
3. 原话「**五条判词全部由这次运行产生，不是推理**」—— 表里 Q4 那一句的因果解释
   （"靠的是号"）是推理，不是读数；而且我给的"号"这个机制说明在末行形状上不成立。
   现在标法改成：读数是读数，机制是机制，机制错了要单独认。

同时接受的两条非读数类指正：

- **覆盖结论有一部分是方法学侥幸**。复审实拍：`POST /admin/api-keys` 之后
  `buffer_size=1、链 0 行`，下一条调用才 flush —— 也就是走 `log_action()` 缓冲路径的端点，
  "有没有进链"是**时间依赖**的观测量。我 Q1 里那四个非登录操作（建项目/分析/列表/登出）
  经静态与动态两路排除，都不经过这条缓冲，所以 Q1 的读数站得住；
  但如果我拿"0 行"去推"这些端点不留痕是设计缺陷"，就必须先排除"只是没来得及 flush"。
  复审替我把这个区分做掉了。
- **`suspected_key_change` 有第二条产生路径**：正确密钥 + 走样的编码（例如用 `str(ts)` 而不是
  `_ts_canonical` 重算）也会给出"每行 HMAC 都不符而 seq/prev 自洽"。
  这否证了 `app/services/chain_audit.py` 里那句「改内容给不出这个形状」以及
  `tests/test_audit_chain.py:203` 的同款说法（原话：`—— 改内容做不到"每行都不符且链条自洽"，
  密钥不一致才给得出这个形状。`）。前者我已就地改成两种来源并列
  （现在 `grep -n "改内容做不到" app/services/chain_audit.py` 命中 0 —— 这条我自己复验过）；
  **后者是并发会话的冻结件，我不动**，在这里登记：`tests/test_audit_chain.py:203` 的
  FIX-D docstring 有一句已被实测否证，等那一路解冻时一并修。

## 落地的守卫（这一族的第一个真修复）

水位这条锚点**仓库里早就有**，只是 `verify_chain()` 从来没读它：
`next_event_seq()` 把 `value = value + 1` 与插入行放在同一个事务里，而 `DELETE` 碰不到
`audit_seq_counter`（N46 的实测原话就是"清空再写，首行拿到的仍是上一个水位之后的号"），
迁移的播种也是 `COALESCE(MAX(seq), 0)`。所以 `counter.value == MAX(seq)` 是实现与迁移
**共同维护的等式**，尾部截断恰好破坏它。

- 实现：`app/services/chain_audit.py` 新增 `REASON_TAIL_BELOW_COUNTER = "tail_below_counter"`，
  仅在其它判据都没红时补这一判（更确定的结构缺陷不许被抢走结论）；
  反方向（水位比链尾小）**只告警不报断**，因为它的合法成因不止一种。
- 测试：`tests/test_chain_truncation_guard.py` 5 条，其中一条是判别性的 ——
  它先断言"余下每一行的 HMAC 都仍然自洽、prev_hash 一路接得上"，
  再断言 `reason == tail_below_counter`，这样"守卫抓住了"不能被解释成"守卫顺手抓了个本来就红的东西"。
- 变异自证（改的是**行为**不是字符串）：把触发条件改成 `False and …` →
  `FAILED tests/…::test_deleting_the_tail_row_is_reported_below_counter`，`1 failed, 4 passed`；
  按字节还原并比 md5（`88668dbc1db3` 一致）→ `5 passed`。脚本 `.superpowers/d1/mut_tail_guard.py`。
- 落地时撞出的一个**真实误报形状**：只取号不插行（`next_event_seq()` 单独调用）会把水位推前，
  复审前测试 `test_counter_reseeds_from_max_seq_after_downgrade_and_upgrade_on_sqlite` 就是这么排的队，
  于是它红了。产品路径造不出这个状态（取号在 `begin_nested()` 里，写失败连号一起回滚），
  所以修的是**探针的顺序**（先验链再取号），四个断言值一个没动；
  这个误报形状连同它的前提已写进 `verify_chain` 的 docstring。
- 复跑门禁：`test_audit_chain.py + test_chain_concurrency.py + 新文件` = **73 passed / 9 skipped rc=0**；
  `ruff app scripts tests` rc=0；`mypy app/` = no issues in 272 source files。

它仍然**不是**外部锚点：能同时写 `audit_seq_counter` 的人照样抹得掉。这一点写在
`verify_chain` 的"看不见"清单里，也写进 CLI 的提示语（要防住持密钥 + 全库写权限的对手，
仍然只有 N47(a) 那条：把 Merkle root 定期外发到链写不了的地方）。

## D1-A 也落了地（同一天，紧接上一条）

一钥三用消掉了：`app/core/security.py` 新增 `derive_purpose_key()`（HKDF-SHA256，
三个 info 标签 `PURPOSE_AUDIT_CHAIN` / `PURPOSE_JWT_HS256` / `PURPOSE_MFA_ENCRYPT`），
`resolve_secret()` 返回派生值而不是母密钥，四个 JWT 出入口与 `_get_fernet` 同样按用途派生。
**没有改那 9 处 `settings.secret_key` 的调用点**（auth.py / deps.py 传的仍然是母密钥，
派生发生在被调函数内部）—— 这是刻意的最小 diff：宽改调用点不会更正确，只会更容易撞并发会话。

- 代价逐条量过，不是"应该没事"：
  * 链侧：三个带 `audit_events` 表的库（`data/audit.db` + `backups/` 两个恢复点）**都是 0 行**，
    184MB 的 5 月备份根本没有这张表 ⇒ 不使任何已存行失效。已有部署若链上有行，
    会全行 `suspected_key_change`，需要整链重签（属 N49 那笔 `hash_version` 的账）。
  * MFA 侧：`users` 2 行、`mfa_secret` 非空 **0 行** ⇒ 今天没有存量密文会被解不开。
    这条改动**只发生在运行时**，所以把它写成了一条用例
    （`test_old_fernet_derivation_is_declared_broken_not_silently_accepted`：旧派生必须解不开新密文），
    而不是留在"应该没人受影响"的印象里。
- 判据：`tests/test_key_domain_separation.py` 5 条。行为那条的判别对是
  `全部行 == hmac(派生链密钥)` 且 `全部行 != hmac(母密钥)` —— 只断言
  `verify_chain(secret=母)` 通过是**抓不到 revert 的**，因为 `resolve_secret` 会把参数再派生一次，
  两边自洽。这个坑是我自己写完第一版才发现的，已写进用例的注释。
- 变异自证：把 `resolve_secret` 退回 `return resolved` →
  `2 failed, 8 passed`（红的是 `test_resolve_secret_no_longer_hands_back_the_master` 与那条行为判据），
  按字节还原比 md5 一致。顺带这一改**抓红了我一小时前的自己**：
  `tests/test_chain_truncation_guard.py` 里 `_row_hash(r, SECRET)` 的假设过期了，改成
  `resolve_secret(SECRET)` 后才自洽 —— 一个守卫改到密钥模型时，另一个守卫立刻替你把旧假设揪出来，
  这正是把它们都做成用例而不是文档的价值。
- 台账三条：`d1a-chain-key-derived`=1、`d1a-jwt-key-derived-sites`=4、`d1a-mfa-key-derived`=1。
  钉的是**调用点本身**，不是 `derive_purpose_key` 的出现次数（那个还包含函数定义与标签常量，
  删掉一处真实调用点它照样剩一堆）。

仍然没做、且需要人来定的两件事：**D1-B**（失败/拒绝/特权写进链 —— 难点是留痕与请求同事务，
失败请求回滚会把留痕一起吞掉，而 `log_action()` 的缓冲要到下一条调用才落库）与
**D1-C**（外部锚点 —— 本机没有 docker、没有外发凭据，锚点放哪儿是运维决策，不是我能在
这台机器上替谁决定的）。母密钥的可读性那条账也**没有**被 D1-A 消掉：
`data/.secret_key` 仍是 `Users:(I)(RX)`，与库同目录；消掉的只是"一次泄漏三种能力"。

## D1-B 也落了地（认证失败进链；同一轮）

三条失败分支各留一行，且**必须在 raise 之前**：

| 分支 | 链上动作 | status | payload 里的原因词 |
|---|---|---|---|
| 用户不存在 | `login_failed` | 401 | `user_not_found`（这是账号枚举唯一的信号来源，以前彻底没有） |
| 口令错误 | `login_failed` | 401 | `bad_password` + `locked` + `failures`（后两个来自 `brute_force` 的返回，落进被 HMAC 覆盖的 `payload_json`，所以"锁没锁"这件事本身也进链了） |
| 账户被禁用 | `login_failed` | 403 | `account_disabled` |

为什么单独开一小节事务、而不是蹭请求的 session：失败分支下面紧跟 `raise`，请求事务整笔回滚，
留痕一起消失（这正是 Q1 实测到"失败 0 行"的机制）。可行性也不是拍的：失败分支上请求只做过
SELECT —— `app/core/brute_force.py` 的锁定计数是**进程内存**（`OrderedDict` + `threading.Lock`，
不写库），WAL 下读者不挡写者，所以第二个连接提交不会触发 `ChainAuditLogger` docstring 里那条
"已建读快照再写 → database is locked"。成功路径**仍然**必须走 `log_in_transaction()`：
把"这次登录成功"和它的留痕拆成两次提交是另一种错。

契约与判据（`tests/test_chain_failure_trail.py`，4 条）：
- 三种失败各 1 行，`action` 用**另一个词** `login_failed`（与成功的 `login` 区分开 ——
  混用的话"链上有几次登录"这种最朴素的问法会答错）；
- 独立留痕也必须经过 `next_event_seq()`：用例断言 `audit_seq_counter == 链尾`，
  否则 D1 的尾部守卫会因为产品自己的新写法而误报（这一条是两条守卫互相检查的地方）；
- **留痕写失败不许改变认证结论**：把 `ChainAuditLogger.log` 换成必抛的实现后，登录仍是 401、
  链上仍是 0 行 —— 没有 500。这条在两种版本下都绿，它钉的是"最自然的那个错误修复"。
- 变异自证（改行为不是改字符串）：把 `record_standalone_event` 整体改成 `return False` ⇒
  `3 failed, 1 passed`，红的正是三条覆盖判据；按字节还原比 md5 一致。
  第一版我用"逐行注释调用点"做变异，paren 配对算错，产出的是 `4 errors`（SyntaxError）——
  那什么都证明不了，已换成上面这一种。

顺手量到、**尚未处置**的一条（它是 D2 的材料，不是这条的尾巴）：
登录锁定状态只在**进程内存**里（`app/core/brute_force.py`：`OrderedDict` + `threading.Lock`，不写库）。
两个后果：进程重启 = 所有失败计数与锁定一起清零（换一个会话就重置了破密预算）；
多 worker = 每进程各算各的（把尝试摊到几个 worker 上就稀释了阈值）。

worker 这一头的实际形状，逐条量过（我第一版写成"今天 dev/prod 都是 workers 1"，被仓库当场推翻）：
- `app/core/config.py:459` `workers` 默认 1、`ge=1`，说明写着"仅 PostgreSQL 可以 >1，
  SQLite 下 >1 直接拒绝启动"，拒绝点在 `app/main.py:294`（`RuntimeError`）；
- 但 `Dockerfile:118` 是把 `--workers ${WORKERS}` 直接交给 uvicorn 的（`ARG WORKERS=1`），
  `app/main.py:321` 自己就承认"应用进程**看不到**那个数字" —— 也就是说容器路径上那道
  SQLite 拒绝**不生效**，两个数字由两条独立途径决定；
- `docs/DEPLOYMENT.md:234` 的示例甚至写的是 `--workers 4`；
- 本机 `.env:5` 实测是 `WORKERS=2`（这个值我不动，只报它的存在与含义）。

⇒ "锁定是每进程的"这件事在今天的文档化部署形状下**可达**，不是理论。它属于"安全状态不落库"
这一族，和等保那条"审计记录须留存 ≥6 个月"是同一张账 —— 交给 D2（状态机与并发）与 D5（合规）
一起定处置，不在本轮顺手改，因为把它做成跨进程共享（DB 表或 Redis）是一次有并发语义的改动，
不该塞在一条留痕修复的尾巴上。
### 锚点口径：这一份报告里的行号已经不可信，改成内容锚点

D1-B 往 `app/api/auth.py` 加了 18 行，本报告初版引用的 `auth.py:246/292/746/617` 那几个号
**当场全漂**（292→311、746→765，JWT/MFA 那几处也各往后挪）。这不是报告的错，是"用行号当锚点"
这件事的性质：一次插入就让所有下游引用失效。已把上面几处改成内容锚点（函数名 + 那句代码本身），
只保留两类行号：读数本身（`0aba914fe6c3` 这类）与「这一行本身就是证据」的场合。
复审文件 `D1_review_R1.md` 里的行号**不改** —— 那是它在 `97203cd` 上量到的现场，
按 §0.7 的分类属于历史工件（引文类），改了就是把别人的读数改成现在的世界。


## 密钥保管：三条实测，不是读代码的印象

1. **一个密钥同时服务三件事**（进程内直接比摘要，值不打印）：
   `resolve_secret()` 摘要 `0aba914fe6c3` == `settings.secret_key` 摘要 `0aba914fe6c3`，
   同一个值又是 JWT HS256 的签名密钥（凡是把 `settings.secret_key` 传进
   `create_access_token/create_refresh_token/decode_token/create_mfa_temp_token` 的地方，
   在 `app/api/auth.py` 与 `app/api/deps.py`）又是 Fernet 密钥的派生种子
   （当时 `app/core/security.py` 的 `_get_fernet` 直接 `sha256(secret_key)` →
   加密 MFA TOTP 种子，即 `encrypt_mfa_secret/decrypt_mfa_secret` 的调用点）。
   —— 这里**故意不写行号**：同一天 D1-B 往 `auth.py` 加了 18 行，本文件初版给的
   292/746/617 那几个号当场全漂（详见下面「锚点口径」那一节）。
   ⇒ 任一条路泄漏 = 三种能力同时到手：mint 任意身份的 token、**重签整条审计链**、
   解出所有人的 TOTP 种子。
2. **密钥就在它保护的数据旁边**：`_SECRET_KEY_FILE = REPO_ROOT/data/.secret_key`
   （`app/core/config.py:28`），与 `data/audit.db` 同目录，且缺失时 `_ensure_secret_key()`
   自动生成并落盘（`config.py:159/183`）。
3. **ACL 让本机所有账户都能读**：`icacls data\.secret_key` 实测
   `BUILTIN\Users:(I)(RX)`、`NT AUTHORITY\Authenticated Users:(I)(M)` ——
   任何登录用户（以及任何以他们身份跑的进程）读得到、改得动。

所以「不可悄悄改」实际还原成「不可被读不到这个文件的人悄悄改」。哈希体的字段表与
规范化不是秘密 —— 它就写在 `_row_hash` 的 docstring 里；仓库一旦交到攻击者手上
（内部人、克隆、备份包），攻击面只剩这一个文件。

## 覆盖面的人群（两个口径，都给出来）

- **代码侧**：可执行的链写入点，**D1-B 落地前 6 处**（`auth.py` 登录成功 + MFA 验证各一处
  `log_in_transaction`、`findings.py` 的人工复核、`knowledge_bulk.py` 两处、`admin.py` 一处），
  **落地后 9 处**（`auth.py` 的三条失败分支各加一个 `record_standalone_event`）。
  两个数都是同一条 `git grep` 量出来的，路由分母仍是 **340**（重新数过，没变）。
  口径写清：这是"api 层的调用点"，不是"端点数"；一个端点里可以有多处，也可以一处都没有。
  覆盖面这条判据的**权威形式是下面 Q1 的行为侧读数**，不是这个计数 ——
  计数会随重构变，行为读数才随产品变。
- **行为侧（更硬）**：Q1 那一次真的用了产品，11 个有后果的事件里只有 2 个进了链。
  失败登录为什么不在：失败分支的 `raise HTTPException(401, ...)` 就在成功分支那句
  `audit_logger.log_in_transaction()` **之前** —— 留痕与请求同事务，而请求在这里就以异常
  结束了，写也等于没写。429（登录守卫按账号计数触发）同样不落链。
  这一条现已由 D1-B 改掉（三条失败分支各留一行），剩下的 `429` 与 `MFA 中间态` 见下面。

## 我没有验的（按 题目要求，写清缺什么）

- **复核行的伪造**：Q3/Q5 是在 `login` 行上做的。机制对本体是通用的
  （`_row_hash` 覆盖含 `payload_json` 在内的 11 个字段，复核行也一样），
  但**这一条是外推，不是实测**。要实测需要先在副本库里 seed 一条由本人产出的结论再走
  `/api/v1/findings/{fid}/review`（执行器 `j6` 有现成姿势，`run_human_journey.py:1060-1076`）。
- **MFA 中间态**：带 `"mfa_required": True` 的那个 return 在留痕写入之前，所以
  "待 MFA 的成功登录"应当也不落链；本轮库里没有 MFA 用户（`users` 实测 2 行、
  `mfa_enabled=1` 为 0 行），没跑 ⇒ UNVERIFIED。这一条 D1-B 也**没有**处理。
- **PG 侧**：只在 SQLite 副本上做的。PG 上号由 `audit_seq_counter` 发、且
  `pg_advisory_xact_lock` 罩住写入，Q5 的"重排序号"要额外改那张表的水位 —— 没测。
- `POST /auth/register` 两轮都是 **422**：我的 payload 里某个字段不合校验，但**具体是哪个我没读
  那一份 422 的 detail ⇒ 未定因**。它不影响 Q1-Q5 的任何一条判词（分母只算 2xx），
  但也不许把它当成"产品的注册口有问题"。
- 备份包是否连带 `data/.secret_key`：`backups/` 里现在只有 `.db`/`-wal`/`-shm`（实测），
  但文档口径的备份范围我没逐条核对 ⇒ 若按"整个 data/ 目录"备份，密钥会一起进包，
  这一条要单独查。

## 三个候选处置（各标代价），以及我推荐哪个

| 处置 | 它买到什么 | 代价 |
|---|---|---|
| **A 每用途一把密钥**（HKDF + info 标签：chain / jwt / mfa-enc 各派生一把） | 拆掉"一条泄漏=三种能力"；JWT 泄漏不再等于能重签历史 | 换链密钥 = 存量行的 HMAC 全变 `suspected_key_change`。`audit_events` 现在只有本机测试写的行，**今天做几乎免费，上线后就是一次数落迁移**（`_row_hash` docstring 自己写了这句） |
| **B 覆盖面对齐**（失败登录/4xx/授权拒绝/特权写都落链） | 让"链完整"这句话与审计取证真正需要的事件有关 | 要动 `auth.py` 的失败分支（异常路径上不能再"顺手 return"，得先落一行再 raise）；`app/api` 里 6→几十处；`tests/test_audit_chain.py` 是并发会话冻结件，可能压着不动 |
| **C 外部锚定**（定期把 Merkle root 外发到链写不了的地方：签名时间戳/KMS/追加型日志/甚至公开的每日摘要） | **唯一**能防住 Q5 的那一类动作——因为攻击者拿不到锚点 | 新基础设施与运维约定；`KNOWN_GAPS` N47(a) 已经把"只能靠外部锚点"那半记过账，这是把那条账做完 |

我的判断：A 是最便宜且现在就该做的（趁链上还没有真实历史）；C 才是 D1 的结论 ——
**没有锚点时，一条 HMAC 链防的是外部读者，不防持有密钥的写者**；B 决定这句话对多少人成立。
三者不互相替代。

## 建议立的常驻判据（还没写，先记账）

一条会红且不由我掌握的判据：`Q3` 的形状（改内容 + 用运行密钥重签 ⇒ `ok=True`）
应当被写成永久用例并**断言它今天成立**，注释里写明"外部锚定落地后这一条必须改成断言
`ok=False` 或断言锚点不一致"。这样它不是把缺陷钉成正确，而是把"我们当时知道什么"
钉在能被下一次运行推翻的位置上。
