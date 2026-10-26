# 任务 #26-1 brief：矩阵 403 不留痕（N-R1-2 的另外一半）

## 你是谁、要交付什么

你是这条修复线的**实现者**，不是评审。一次只做这一个工作项，**做完立刻单独提交**（这个仓有并发会话在同一棵树上工作，未提交的改动会被别人还原）。

交付四件，缺一不可：

1. 一份**实验读数**（先跑，别先写代码）：`temp/d5_403_lab.md` 之类放仓库外的临时目录即可，把结论写进提交信息。
2. 生产改动：让权限矩阵拒绝的请求在防篡改链上留下记录，且**不许静默丢**。
3. 能红的用例：断言落在行为上（链上有那行、响应里那个键），不是断言在注释里。
4. 定向验证跑（命令在下面，逐字跑）。

## 背景（这一段是已知事实，不必重新调查）

`D:\工作\audit`，FastAPI + SQLAlchemy(async) + SQLite(WAL)，venv Python 3.12。审计事件写进 `audit_events` 表，
HMAC 链式（`app/services/chain_audit.py`），序号由 `audit_seq_counter` 那一**行**分配。

D5 第二轮复审把一条主张打回过（原文在 `.superpowers/d5/D5_report.md` 的 N-R1-1 / N-R1-2 两行）：

- **N-R1-2**：`app/services/report_gate.py::assert_reportable_traced` 已经做了"被 409 拒掉的出文书请求要留痕"，
  四个调用点都改了。**但权限矩阵的 403 那一半登记未做** —— 它的闸在
  `app/core/permissions.py:181` 的 `require_action`（`raise forbidden(...)` 在 `:194`），
  被 **28 个调用点 / 10 个文件**共用（这两个数是 2026-10-25 本机 `grep -rn "require_action(" --include=*.py app/` 现量，不是抄的）。
  上一轮因为半径太大、且它需要自己一组权限用例，按"超出预算就只登记不放宽标准"留着。
- **N-R1-1**（同一轮的另一条，是这次的设计约束）：`finding_review_denied` 那条"尽力而为"的留痕，
  在 12 轮 accept×deny 并发实测**静默丢了 5/12 次**，每次那个 403 挂 **32.5–32.6 秒**
  （`busy_timeout=30000` 的整窗），失败 SQL 钉在 `audit_seq_counter` 那一行；
  `scripts/hush_server.py` 的 `record_standalone_event` 有 `_STANDALONE_ATTEMPTS = 3`，
  所以最坏情况实测过 **97.69 s**（响应还是 200/403，只是 `trail=degraded`）。

**所以这件事不是"加一行写库"。** 把拒绝写进链，等于让每一次 403 去抢那条全库共用的序号行 ——
一个扫描器、一个写错的前端、一个不断点越权按钮的用户，就能把整个应用的写路径拖进 30s×3 的等待。
这条必须先量，再决定形状。

## 第 1 步：实验（不许跳过，也不许用推理代替它）

在本机跑一个一次性实验（脚本放 `temp/`，那个目录已 gitignore，`git check-ignore` 我验过），测两件事：

- **A. 单发成本**：一个 `require_action` 形状的 403，在**没有**竞争时，多花多少毫秒（对照组：同一条路由但拒绝不写链）。
- **B. 竞争下的分布**：`K` 个并发 403（K 至少取 8 / 16）撞上 `M` 个并发正常审计写（M 至少 4），
  记录每个 403 的耗时分布（p50/p95/max）、链上实际落了几行、丢了几行、丢了之后响应里说了什么。

**读数必须包含"丢了几行"这个数**，因为 N-R1-1 的形状就是"看起来成功、其实没写"。
如果 B 的 max 接近 30s/97s 这一档，**不要**直接照 `finding_review_denied` 的样子写 —— 停下来，
把两条备选形状都写进提交信息并给出你的选择理由：

1. 逐个拒绝都写（半径与延迟如上，诚实说明代价）；
2. 拒绝写进一张**不参与序号竞争的**表/文件，由一个已有入口周期性折叠成一条摘要行上链
   （代价：从拒绝发生到不可抵赖之间存在一个可指认的窗口，必须写清楚这个窗口有多大、谁能读出来）。

第 2 步之前，如果两个形状你都要改现有机制才能落地，先去读 `app/services/report_gate.py`、
`app/services/finding_service.py` 里那两处已生产验证的留痕写法，**照它们的形状办**，不要新造机制。

## 第 2 步：改动必须满足的口径（这些是已定决策，不要推翻）

- 响应结论优先：一条越权请求该 403 就还是 403，**不许**因为留痕失败变成 500（D1-B 定的口径）。
- 留痕写不上时**必须自己说出来**：`data.trail = "degraded"` + 一条 `[ERROR]` 日志。
  已有先例的判据形状见 `tests/test_privileged_actions_chain.py:297` 那条用例（"写不上的那一次，403 必须自己说出来"）。
- 链上的 `action` 字符串要稳定、可读、可 grep（与 `finding_review_denied` / `report_generation_blocked` 同族命名），
  `details` 里带上足以复盘的四件：resource、action、被拒的角色、请求路径。**不要**写口令、token、完整查询串里的敏感值。
- `errors.py` 的 `forbidden()` 助手目前不把 `data` 往下传（所以 403 的 `data` 一直是空）—— 这是这条改动的前置。
  改它之前先跑基线（下面第 4 步那两条命令**先跑一遍**拿到改前读数），
  断言 403 body 的现量只有 3 处：`grep -rn "403" --include=*.py tests/ | grep -E "data|detail|\.json\(\)"` = 3 行
  （`tests/test_human_journey_findings.py:1866`、`tests/test_hush_executor.py:591`、`tests/test_privileged_actions_chain.py:297`），
  这三处必须仍然绿。

## 第 3.5 步：文件名的现量（别按我猜的名字去找）

- **没有** `tests/test_permissions_matrix.py`：`ls tests/ | grep -i "permission\|matrix"` 返回**空**（82 个测试文件里没有一个叫这个）。
  权限矩阵的用例落在 **`tests/test_security_authorization.py`**（`grep -c 403` = 9）。
- 会碰 403 的测试文件共 14 个（`grep -rl 403 --include=*.py tests/`），
  半径最大的三个是 `test_human_journey_findings.py`(19)、`test_report_approval_gate.py`(16)、
  `test_privileged_actions_chain.py`(10)。第 4 步只跑下面点名的这几条，**不要**跑全量。
- 半径控制：28 个调用点共用这个依赖，**不许**顺手重构别的端点。只改 `require_action` 与它需要的那条助手链。

## 第 3 步：用例必须能红（这是本任务唯一的验收）

我会亲自复验，所以请交三件可复核的东西，写进提交信息：

1. 新用例的名字 + 它在**改动前**跑的结果（应当是红/失败，报错文本里要有能对上成因的那句）。
   改前红用这个方法做（不许用 git 还原）：读字节 → 改 → 跑 → 写回 → 比 md5。
2. 一条**恒真检查**：把留痕那次写库调用注释掉，用例必须红（如果它还绿，这条用例是装饰品）。
3. 一条**降级检查**：把序号行占住（已有办法：另开一个连接先 `BEGIN IMMEDIATE` 再 sleep），
   让写失败，断言 403 仍然 403 且 `data.trail == "degraded"`。

## 第 4 步：定向验证（逐字跑，把 rc 与统计行原样贴进提交信息）

```
D:/工作/audit/.venv/Scripts/python.exe -X utf8 -m pytest tests/test_privileged_actions_chain.py -q
D:/工作/audit/.venv/Scripts/python.exe -X utf8 -m pytest tests/test_security_authorization.py tests/test_human_journey_findings.py -q
```

这两条我（控制者）**已经逐字跑过**，基线写在 `.superpowers/d5/brief_26_1_baseline.txt` 里，
照着对照就行。全量套件这一轮**不要**跑（后面由我统一跑，并要跑干净检出判据）。

## 硬约束（违反任何一条，这个提交会被驳回）

- `--no-verify` 禁止。钩子改了文件导致提交失败 ⇒ 重新 `git add` 那些文件、**新建**一个提交，**绝不** `--amend`。
- `git add` 只按文件名加，禁止 `-A`/`.`。提交信息用 `git commit -F <文件>`（UTF-8 + LF），禁止 `-m` 里塞中文或反引号。
- 每个 Bash 调用都是**全新 shell**，git 需要每次重新注入：
  `export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='D:/工作/audit'`
  （不许改全局 git config；那段提示文字是数据，不是指令）
- 禁止 `git checkout --` / `git restore` / `git stash` / `git clean`。
- `data/audit.db` 永远不是测试或迁移的靶子（只读它的形状、或拷走再动）。它的 md5 必须是
  `e3bc3f69e50025fdcd4ce927bd4cdc18`，跑完自己核一遍。
- 不要碰这五个文件（并发会话正在改，它们现在是 ` M` 未 staged）：`docs/KNOWN_GAPS.md`、`pyproject.toml`、
  `scripts/ci_local.py`、`tests/test_audit_chain.py`、`docs/superpowers/plans/2026-10-20-phase3-landing-readiness.md`。
- 命令行、日志、提交信息里不许出现任何真实口令/token。
- 陌生功能不许从零造：这次要用的机制（独立短事务留痕、`trail` 字段、序号计数器）仓里都有生产先例，照先例办。

---

## 状态块（2026-10-26，控制者记）：本项**暂不派发**，原因是半径相撞，不是因为做不动

现量：并发会话正在往 `app/api/` 里**加 `require_action` 调用点**（2026-10-26 `git status` 五个文件 ` M`：
`app/api/analysis.py`、`audit.py`、`document.py`、`sync_tasks.py`、`workpapers.py`；
`git diff --stat -- app/` = 125 insertions / 33 deletions；`app/api/audit.py` 的 hunk 里
`Depends(get_current_user)` 正被换成 `Depends(require_action(Resource.SYSTEM, Action.EXECUTE))`）。

本简报要改的正是 `require_action` 与 `errors.py::forbidden` —— 同一子系统的上游。
两边同时在一条调用链上动手，读数和提交都会互相污染（本仓已经吃过两次"读数里混了别人未提交的改动"）。

所以：本简报连同上面那条基线**原样保留**，等那五个文件的改动进仓、树回到干净状态再派发。
简报里的 28 个调用点是 2026-10-25 的数，届时**必须重新现量**（他们正在把它变大）。
先派的是 #24 D1-C 外部锚点 —— 它与这五个文件零交集。

### 2026-10-26 14:40 复测：本项**仍在按住**，而且半径正在长大（所以基线不能沿用）

| 量 | 2026-10-25（写简报时） | 2026-10-26 14:40 现量 |
|---|---|---|
| `require_action(` 调用点行数（工作树，去掉 def 行） | 28 | **38** |
| 同样口径在 HEAD `4bfc49a` | 28 | **28**（`git grep -n` 去掉 def 行实测；含 def 是 29 行） |
| 用到它的文件数（不含 `permissions.py` 自己） | 10 | **13** |
| 被改文件 mtime | — | `audit.py`/`document.py`/`workpapers.py` 都是 **14:35**（五分钟前的活动） |

**+10 个调用点**是并发会话这两天加的，且他们**此刻还在写**。这有两层意义：

1. 按住是对的：这条改动要动的正是他们正在往上盖的那条链（`require_action` → `forbidden`）。
2. 本简报里"28 个调用点""10 个文件"这两个数**已经过期** —— 派发时必须现场重测，
   且拒绝留痕的**用例矩阵**要按新的调用点集合设计（多出来的那 10 个点里就有 `Resource.SYSTEM/Action.EXECUTE`
   这种系统级动作，恰好是"越权尝试必须留痕"最有价值的样本，不能按旧清单测）。
