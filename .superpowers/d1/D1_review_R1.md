# D1 复审 R1（独立复测：推翻或确认）

复审人：独立复审 agent。日期：2026-10-24。基线 HEAD：`056f2fa`（与被审报告同）。
原则：**所有数字都是我自己跑出来的**；引用被审文件的每句都经 `grep -F` 字节级核对，
跨行的我标注了行号，出自 evidence 文件的标注了文件。

## 0. 护栏与仪器声明

- `md5sum < data/audit.db` 在我每次运行前后各量一次，共 8 次，全部
  `e3bc3f69e50025fdcd4ce927bd4cdc18`，与钉值一致。**本体未被读写。**
- 我的探针脚本全部放在 `%TEMP%`（`d1_review_R1_probe.py` / `_cde.py` / `_xg.py`），
  **没有向仓库新增任何文件**（本 .md 除外）；工作树零改动，零 git 写操作。
- 进程纪律：两次端口实测（`:3307`、`:9455`/`:4455`）拆场后 `netstat` 均无 LISTENING 残留；
  我唯一一次 scratch 残留（`.superpowers/tmp/hush-d1r1-20261024-150743`，因我自己探针的
  bug 触发 `server_session` 报错）由我按 run-id 认领并用 `rm -rf` 清掉，未杀任何进程。
- **被审命令本身能跑通**：`.venv/Scripts/python.exe -X utf8 .superpowers/d1/lab_d1.py`
  一次通过，EXIT=0，无端口冲突。

## 1. 逐条判据：我复测到的值

### 1.1 复跑你的实验（判据 1 的前半）

你的 run1 与我这次复跑（证据：控制台实录，端口 3307）逐行同形，只有两处按设计不同
（端口 5735→3307；两个一次性密钥摘要 `3612b531e525/c085165e7374`→`219efdbe4fa2/bd485a733c0a`）：

```
[Q1] 做完 10 个 2xx 操作 + 3 次失败登录，链上共 2 行
      seq=1 action='login' status=200 user='admin' ...  seq=2 同
[基线] ok=True total=2 | [Q2] ok=False broken_at=1 reason=hash_mismatch
[Q3] 重签 2 行 → ok=True total=2 | [Q4] ok=False reason=chain_head_not_first broken_at=2
[Q5] 重排成 1..1 + 重签 → ok=True total=1
三次错口令 -> [401, 401, 401] | POST /auth/register -> 422（两轮）
```

**确认**：五条判词的现象层全部可复现。

### 1.2 判据 1：Q3 的绿是逻辑必然，我的仪器确实"自证"了一半——但结论仍然活着

- 纯函数性实测：`verify_chain(session,S)` 只读 `select(AuditEvent).order_by(seq)` 的行 +
  `resolve_secret(S)`（`chain_audit.py:534-537`），无时钟、无 RNG、无外部锚点。
  我用**两个独立 engine/session** 同密钥各验一遍：`E1 报告一致?=True`；服务拆掉、
  换全新进程/引擎（我的阶段 G 探针，不起服务）同样能复算出绿红——**跨进程确定**。
- **更强的测试**：我不信任被测系统的 `_row_hash`，照 `_row_hash` docstring 的字段表
  （`seq,ts,action,user_id,username,resource,path,method,status_code,payload_json,prev_hash`
  + JSON 数组 + 紧凑分隔符）**独立重写了一个 HMAC 实现**：
  - `P1 独立实现 vs _row_hash: 相等?=True`（逐行，真实库行 C0：`逐行摘要与 _row_hash 一致?=True`）；
  - 用这个**独立实现**改内容后全链重签 → `C5' ok=True total=5`。
  ⇒ Q3 的绿**不是仪器自证**：一个从不 import 产品代码、只读过仓库文本的攻击者照样伪造成功。
- 回答"逻辑必然还是偶然事实"：给定 (a) 攻击者按**规范化后的读回表示**算体、
  (b) 结构自洽（seq 从 1 连续、prev 相接），"持 S 重签必 ok=True"是**代码结构的逻辑必然**——
  你不可能用同一密钥、同一函数算出验证器不认的摘要。它**不是**需要实测的经验发现。
  实测买到的是两个附属事实而非主结论：
  (i) 当前 build 没有偷加输入（我独立实现相等，恰好排除了这一点）；
  (ii) 规范化本身是要测的偶然事实：我故意用 `str(ts)`（空格分隔）替代 `isoformat` 重签，
  全部行不符 → `C6 ok=False broken_at=1 reason=suspected_key_change`。
  **你被误当成经验结论的东西**：把这条逻辑必然后缀进"五条判词全部由这次运行产生，不是推理"
  的框里（见 §2 第 1 条）。另外 C6 顺带证明 `suspected_key_change` 的"只有换密钥才这样"
  不成立（见 §2 第 6 条）。

### 1.3 判据 2：控制组的红是必然的；我造了 5 个不同形状，reason 逐个量了

先回答"是不是必然"：是的——11 个字段全在哈希体内，改任一字段值必改 JSON 体，HMAC 检不过
是该行的**定义级后果**；红不是偶然。所以控制组的真实功能只有一个：证明"这台仪器知道自己在看什么"
（以及排除 no-op 篡改——你 lab docstring 里自己留的那个坑是对的）。

我的变体（全部：改完不重签，立刻 `verify_chain`）：

| 形状 | 我量到的 reason / broken_at |
|---|---|
| username 'admin'→'d1-ghost-ops'（你的形状，复跑） | hash_mismatch / 1 |
| **ts 后移 1 小时** | `C1 hash_mismatch / broken_at=1` |
| **user_id 置 NULL**（可空列） | `C2 hash_mismatch / broken_at=2` |
| **payload_json 改一个字符**（"z":2→"z":3） | `C4 hash_mismatch / broken_at=4` |
| **username ''→NULL**（先造一行 username='' 的链上行再翻 NULL） | `C3 hash_mismatch / broken_at=4` |
| 反向：NULL→'' | `C3b hash_mismatch`（断点停在更早的坏行，仍红） |

- **`None` 与 `""` 同形专项**：内存级直接比摘要 `C3c 相同=False`
  （digest(None 行)≠digest('' 行)，P2 同结论）。docstring 说的"曾被修过"（`_hash_field`
  取代 `_s`，`chain_audit.py:83-98`）**实测确实修了**：''→NULL 的静默互换在今天做不到。
- 附带：还原 ts（改回原值、不重签）链立刻回绿 `C1' ok=True`——对称性也成立。

### 1.4 判据 3：分母——我用 AST 独立数，不共享你的正则

命令（我写的，不是 grep）：解析 `app/**/*.py` 的全部 `ast.Call` 节点，
`func` 为 Attribute 且 attr ∈ {`log`, `log_action`, `log_in_transaction`}，打印
`file:line + receiver + 源码行`，再人工剔除 `math.log`（2 处）、`logging` 的
`logger.log`（2 处）、`app/security/audit.py` 那套**死链**自调用（7 处，模块 docstring
自证零调用点）。结果：

- **写 `audit_events` 链的调用点，API 端点层 = 6 处，与你一致**：
  `auth.py:292`、`auth.py:746`（均 `log_in_transaction`）、`admin.py:64`、
  `knowledge_bulk.py:60/99`（均 `log_action`）、`findings.py:251`（直接
  `get_chain_logger().log`）。
- 其余命中全部是**汇流内部**，不构成新的写点：`audit_log.py:327`
  （`log_in_transaction`→`get_chain_logger().log`）、`audit_log.py:359`（`flush()`→`chain.log`）、
  `audit_log.py:240`（`log_action`→`self.log` 进缓冲）。
  ⇒ 你的"6 处"数字**确认**；精确说法是：API 层 6 个调用点，经 3 条汇流（log_in_transaction /
  log_action+flush / 直接 ChainAuditLogger.log）全部到达 `chain_audit.ChainAuditLogger.log`。
- 分母：我自己数 `@router\.(get|post|put|patch|delete)\(` 在 `app/api/*.py` 的出现次数
  = **340**，与你逐字相同（top：bid_review.py 39、release.py 28、data_collection.py 27）。
- **但分母口径有一个真问题**：你这轮跑旅程恰好**一个链写点都没碰**（6 处里除登录外
  全不在旅程内）。"链上只有成功登录"（`d1_lab_run1.txt`）对这次旅程成立，
  读成"产品只有登录进链"则与报告自己的代码侧清单矛盾。我补跑了一个旅程内缺失的写点
  （`POST /admin/api-keys`）：**它进链了**（见 1.5）——覆盖率结论的真实形状是
  "6/N 个写点存在，但其中 3 个（log_action 系）默认不落库、要等下一次触发"。

### 1.5 判据 4：缓冲路径——Q1 不受污染，但你担心的现象是真的，而且我在一次运行里抓到了它

**静态（调用链证据，AST+逐文件读）**：`log_action()` 在 `app/` 的调用者只有
`admin.py:64`、`knowledge_bulk.py:60/99` 三处。我在旅程里做的非登录操作
`POST /projects/`、`POST /analysis/analyze`、`GET /projects/`、`POST /auth/logout`、
`POST /auth/register`、失败登录——对应 handler（`auth.py` logout=401-449 只进 jti 黑名单，
register=150-182 无任何审计调用；projects/analysis 端点内**没有任何**审计调用，AST 全文扫过）
**根本不经过缓冲，也不经过任何审计入口**。所以"链上没有 ≠ 没来得及 flush"，
Q1 对这批操作成立。登录自己走的是 `log_in_transaction`（不进缓冲，`audit_log.py:299`
明文约定），`main.py:174-209` FIX-F 只在关停时冲缓冲——旅程读库在 with 内，与登录行无关。
**动态佐证**：全程 `dashboard_v2` 的 `audit_log.buffer_size` 在我的非登录操作段恒为 **0**：

```
[H1] 8 个非登录 HTTP 操作后：链行数=2  stats={"total_logged": 2, "buffer_size": 0}
```

**但同一个探针里我把缓冲延迟拍下来了**：

```
[H2] POST /admin/api-keys #1 -> 200；立刻 stats: total_logged=3 buffer_size=1；链行数仍 = 2   ← 留痕在缓冲里！
[H3] 等 7s 后再一次 api-keys #2 → 上一条被顺带 flush：stats buffer_size=0，链行数=4
     组成=[('login',...),('login',...),('create','/api/v1/admin/api-keys'),('create',...)]
```

⇒ 结论：你的 Q1 判定**幸存**，但幸存的原因是"所选操作恰好不在缓冲路径上"这一偶然。
若旅程里含任何一个 `log_action` 端点（admin/knowledge_bulk），"链上没有"就会是
"没来得及 flush"的假阴性——而报告没有排除这条。这一条我记为"方法学侥幸"，不推翻你的数字。

### 1.6 判据 5：一钥三用的生产形态

- 开发态复测：`resolve_secret() == settings.secret_key` **恒真**——不是巧合，
  `resolve_secret` 的实现就是 `get_settings().secret_key if secret is None`
  （`chain_audit.py:220`），这是**定义级同一**，报告把它印成"实测"是包装（见 §2 第 7 条）。
  我另量到 `data/.secret_key` 现值 len=43、sha256 前 12 位 = **`0aba914fe6c3`**，
  与你报告的摘要逐字相同；`.env` 的 `SECRET_KEY=` 为空。ACL 我也用 `icacls` 亲量：
  `BUILTIN\Users:(I)(RX)`、`NT AUTHORITY\Authenticated Users:(I)(M)`、
  `BUILTIN\Administrators/SYSTEM:(F)` —— 与报告第 34-36 行口径**一致**。
- JWT/Fernet 同值：代码路径核对——`auth.py:104/109`（access/refresh 签发传
  `settings.secret_key`）、`deps.py:107`（decode 同值）、`security.py:23-26`
  （Fernet 密钥 = `urlsafe_b64(sha256(secret_key))`）。"同一值三用"成立。
- **生产态实测**（子进程，`ENV=production DEBUG=false`，只打摘要）：

| 情形 | 结果（我跑到的） |
|---|---|
| A: 显式强 `SECRET_KEY` 环境变量 | `is_production=true`，settings=resolve=env 值摘要 `2b86274c22e0`，`data/.secret_key` 未被改动（`X0 未变?=True`） |
| **B: 不给 SECRET_KEY** | **rc=0 正常解析**，值=文件摘要 `0aba914fe6c3`（len 43） |
| C: 给一个弱值（模板 dev key） | 忽略 env，**仍回落到文件** `0aba914fe6c3` |

⇒ **生产不是"必须显式给一个强值"**：`_ensure_secret_key` 步骤 2（文件）排在步骤 3
（生产 raise）之前——只要 `data/.secret_key` 存在且强，**生产直接拿它启动**。
所以"如果生产其实是必须显式给强值，我的 ACL 论证还剩多少"的答案是：**几乎全剩**。
报告第 31-33 行"缺失时自动生成并落盘"这句本身倒是要改：生产+非 debug 且 env/文件皆无强值时
走的是 `config.py:174-177` 直接 `raise`，**不会**生成落盘（生成只在步骤 4，被步骤 3 挡住）。
即：自动生成/落盘是**开发态事实**；生产态事实是"文件兜底或拒绝启动"。
ACL 论证在生产里成立的方式恰恰是：这台机器的生产进程**用的就是那个 Users 可读写的文件**。

### 1.7 422 定因（你留的未定项，我读到了 detail）

我在副本上直调三次 register，服务端 detail 原文（非凭据，可贴）：

```
field=body.email, "value is not a valid email address: The part after the @-sign is a
special-use or reserved name..."   ← .invalid 保留 TLD，EmailStr 拒绝；带不带 role 都一样
```

⇒ **未定因已定因**：实验室 payload 用 `example.invalid` 触发 pydantic EmailStr 的保留域规则，
产品行为正确（且 register 成功与否都与链无关——它没有审计调用，见 1.5）。
你报告说"具体是哪个我没读 ⇒ 未定因"，如实但可关闭了。

## 2. 我不同意（逐字引用均经 grep -F 验证）

1. > 五条判词（全部由这次运行产生，不是推理）

   （D1_report.md 第 12 行标题）——**过度声称**。Q3/Q5 的绿是 §1.2 论证过的逻辑必然
   （纯函数 + 同一函数签名）；运行只是**示例**，不是**发现**。这与您自己的仪器诚实度
   （"我不相信我自己的 grep"）同源：一条不依赖世界状态、只依赖代码文本的结论，
   其认知价值在代码审查，不在探针。判词该分成"实测派生"（Q1/Q2/Q4）与"结构必然 + 实测确认编码规范"（Q3/Q5）。

2. > 抓得住。但抓住它的是**号**（链头必须=1），不是签名

   （Q4 行）——只对**删首行**成立。我测的形状：**只删链的末行、不重签、不重排、不需要任何密钥**
   → `D1 ok=True total=4 broken_at=None reason=None`。末行的 hash 不被任何存活行的
   prev_hash 引用，删掉它链只是变短。"抓得住"是 Q4 特定形状的话，不是删除类的通则。
   （G 阶段独立复核：删中间不重排→ `seq_gap`；删中间+重排+重签→ `ok=True`，即你的 Q5
   对删中间同样成立。）

3. > 删一次留痕可以做到不留痕迹** —— 只要动的人持有密钥

   （Q5 行；d1_lab_run1.txt 同句作"**「删一次留痕」在这条链上是可以做到不留痕迹的**——只要动的人持有密钥"）
   ——后半句**收窄了对手模型，反而低估了**。删**末行**无痕**不需要密钥**（§2.2 的 D1）；
   删中间/首行才需要密钥重签重排。这条是该报告最该改口的句子。

4. > 「不可悄悄改」实际还原成「不可被读不到这个文件的人悄悄改」

   （第 38-39 行）——**仍不够强**。按我的 D1：连"读不到文件的写库者"也能悄悄删掉
   最近一条留痕（除非删后应用又写过行、或有人外部比对 total）。
   正确还原是"不防任何能写库的人对链尾的删除，也不防持密钥者的一切改写"。

5. > 且缺失时 `_ensure_secret_key()` / 自动生成并落盘（`config.py:159/183`）

   （第 32-33 行，跨行相邻）——半错。生产+非 debug 缺强值时走的是 `raise ValueError`
   （`config.py:174-177`），**不落盘**；自动生成只在非生产可达。开发态此句真。

6. （实现 docstring 被报告转述采信）`chain_audit.py:577-580`："改一行只会让那一行不符……
   只有'签名密钥与写入时不是同一个'才这样"——**我实测否证**：全链用**正确密钥**、
   天真 `str(ts)` 编码体重签 → `C6 reason=suspected_key_change`。
   "整链重签但编码走样"与"换密钥"同形状。报告"复核行的伪造"节没碰它，但报告把
   `suspected_key_change` 分类当既有事实引用（Q1 认密钥段），该分类有已知假阳性路径。

7. > 三条真值 0 命中……下面每一条判词都能在那份输出里逐字找到

   （第 10 行）——"逐字找到"对现象成立；但"一钥三用"里的 `resolve_secret()==settings.secret_key`
   是 `chain_audit.py:220` 的定义恒等，"进程内直接比摘要"量的是重言式。
   有信息量的是"==文件内容摘要"和"==JWT/Fernet 派生输入"这两跳，它们靠代码路径，不靠运行。

8. > 控制组红，说明判据真的在看内容

   （Q2 行）——方向对、强度言过：红是**定义必然**（§1.3）。它证明的是"这 11 列在哈希体内"
   的字段覆盖清单，不是"判据有识别篡改的活性"——后者要靠 C1-C4 的**多形状**才成立，
   你的单次 username 形状只是 1/11 个字段。

## 3. 我没能力验的（缺什么，直说）

- **PG 侧**：本机没有可连的 PostgreSQL 17.11（缺环境）。`audit_seq_counter` 水位、
  `pg_advisory_xact_lock` 下 Q5/D1 形状的复刻未测。SQLite 侧我量到一个新线索：
  删+重排+重签后 `counter.value=3` 而 `MAX(seq)=2`（G3）——`verify_chain` 不查这张表，
  但运维比对可得一条免费告警面；PG 上同理未验证。
- **MFA 中间态**：副本库里没有 `mfa_enabled` 用户（users 表实测只有 admin/auditor，
  开启 MFA 需真 TOTP 码走 /mfa/enable 三段流程），未动态跑通"待 MFA 成功登录不落链"。
  静态代码我核对过：`auth.py:257-271` 的 return 在 292 留痕之前，UNVERIFIED→倾向真。
- **复核行伪造**：我沿你声明的边界没做（需要先产 finding 再走 /review），维持"外推，非实测"。
  `_row_hash` 字段表对 action/username 之外的列一视同仁，外推方向大概率安全，但这仍是外推。
- **备份包范围**：`backups/` 现况我只 ls 过（未含 .secret_key），OPERATIONS.md 文档口径
  未逐条核对——维持你的未验证。
- **真实生产部署形态**：我测的是"本机 + ENV=production"解析路径；docker/k8s 里
  `data/.secret_key` 是否持久化卷、env 注入次序，没碰过那套运行时（缺集群）。
- **HMAC 密码学强度**：默认信任 SHA-256/HMAC 无碰撞，非我能力面。

## 4. 新事实清单（你没测过的）

1. **末行截断无需密钥、无需重签**（D1/G 复跑均 ok=True）——比 Q5 更便宜、对手更弱。
2. `suspected_key_change` 有第二条产生路径（正确密钥+走样编码，C6）——分类器假阳性。
3. **缓冲延迟实拍**：`POST /admin/api-keys` 200 后 `buffer_size=1`、链 0 行；下一条同类
   调用把它俩一起 flush（H2/H3）。链的"覆盖率"在 log_action 系端点上是**时间依赖量**。
4. register 422 定因：`body.email` 的保留 TLD（`.invalid`）被 EmailStr 拒——仪器问题，已关账。
5. 生产可仅凭 `data/.secret_key` 启动（X-B/C rc=0，摘要=文件值），报告的文件兜底论在
   生产**加强**而非削弱；同时"自动生成落盘"在生产不可达（§2.5）。
6. 环境观察（与 D1 无关但跑动时撞见，须如实报）：本机 `data/.generated_admin_password`
   是 22 字节旧形状值，任何**连真库的** development 启动都会按 config.py:229 警告改写
   admin 哈希并破 md5 钉。我全程未触发（所有服务只连副本，md5 八次未变），
   下一个动这仓库的人要注意。

## 5. 总评

你的 D1 主体结论（覆盖面窄、持密钥可重签/删中间、密钥与库同目录且 ACL 全开、
一钥三用）**全部经我独立复测成立**，数字（2 行/401×3/6 处/340/0aba914fe6c3/
e3bc3f69e50025fdcd4ce927bd4cdc18）逐个复现。需要改口的是三句：Q4 的"抓得住"
（删末行抓不住）、Q5 的"只要持有密钥"（删末行不需要密钥）、以及
"五条判词全部由这次运行产生，不是推理"（Q3/Q5 是结构必然）。
处置建议里 C（外部锚定）的必要性因此**上调**：它是唯一同时覆盖
"持密钥改写"（Q3/Q5）与"无密钥删尾"（D1）两类的东西。
