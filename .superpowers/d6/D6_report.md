# D6 报告：一份干净检出能不能把这套测试跑绿（D4 的另一半，2026-10-25）

题目那句可证伪的话：**同一份提交，在没有开发库、没有 `.env`、没有并发会话的一棵干净树里，
`pytest tests/ -m "not slow"` 跑出来的是什么？**

做法：`git worktree add --detach C:/Users/admin/_scratch_cleanwt HEAD`（在仓库外，
`git status` 为空 ⇒ 不含并发会话的未提交改动），用仓库那个 `.venv` 的解释器在**那棵树里**跑，
并先证明 `import app` 解析到工作树而不是仓库（实测 `app.__file__ = C:\Users\admin\_scratch_cleanwt\app\__init__.py`，
本轮新加的 `CREATED_BY_MAX_LEN` 在那棵树里可见）。

## 结论：**不绿。** 而且不绿的方式很有信息量

| 树 | 读数 | 原始输出 |
|---|---|---|
| 工作树（含并发会话未提交的五件） | **1810 passed / 0 failed rc=0**（23:53） | `.superpowers/evidence/d5_suite_round1.txt` |
| 干净 worktree @ 同一 HEAD `e9a9bb9` | **1809 passed / 1 failed / 1 error rc=1**（20:06） | `.superpowers/evidence/d6_clean_tree_suite.txt` |

两边**都是真的**，差别不在我的改动，而在"这台机器上有没有那个被 md5 钉住的开发库"。
算术：1810 − 1809 = 1 = 那条 `test_original_db_family_is_anchored_to_the_pinned_md5`
从绿变红；另外多出的 1 条 error 是**会话末的整轮守卫**（见下）。
⇒ 我之前每一个"全量绿灯"都只能读成"这台机器此刻这棵树绿"，现在这句话有了实证。

## 干净树上到底红了什么（逐条，全部我自己在两棵树之间对照跑过）

单独在干净树里跑 `tests/test_hush_server.py`：**3 failed / 29 passed**，理由是同一条 ——

```
hush_server_under_test.ServerLifecycleError:
  C:\Users\admin\_scratch_cleanwt\data\audit.db 不存在，拿不到真实形状（未验证，不等于通过）
```

这是 HUSH 故意的设计：它要**复制真库**做一次性靶库，复制不到就拒绝，不许拿一个空库冒充。
（同一个文件里 N71 哨兵的话也是这个口径：`SKIPPED：… 不存在（CI 或空检出上没有开发库），
本会话无事可盯（不是绿，是没东西可盯）`。）

然后是**整轮守卫报出的那件更值钱的事**：干净树里 `data/audit.db` 一开始不存在，
跑完却存在了 ——

```
AssertionError: 整轮守卫：…\data\audit.db 的家族在这趟 pytest 会话里被写动了
  ['audit.db.exists: False → True', 'audit.db.size: 0 → 348160',
   'audit.db.mtime_ns: 0 → …', 'audit.db.ctime_ns: 0 → …', 'audit.db.md5:  → e6b2f9f3…']
```

⇒ **有一条用例把真实路径当成了靶**（N71 那一族的根：`isolated_settings` 不是 autouse，
个别用例仍然解析 `.env`/默认 `data/audit.db`）。它顺带解释了上面那个"1 failed"：
库在半路被造出来之后，锚点测试拿它的 md5 去比钉住的好值 `e3bc3f69…`，必然不符。
同一件事还**掩盖**了两条本来会红的 HUSH 用例（有了库就能复制了）——
所以全量跑里的"3 条变 1 条"不是运气，是被中途造出来的库喂出来的。
⚠️ **造库者我没抓到**：我按嫌疑集（提到 `get_container()/init_db/create_all/bootstrap`
而又不请求 `isolated_settings/client` 的 5 个文件）逐个单跑，四个都没造出 `data/audit.db`；
剩下那条线索是 03:31 同时出现的 `data/.secret_key` ⇒ 更像**某个用默认相对路径把 App 起成子进程**的动作。
这一条留给 D6 的第二步（见文末）。

## CI 会不会撞上同一件事

`.github/workflows/main-ci.yml` 的 `unit-tests` job：`DATABASE_URL` 指向一个 postgres 服务容器，
**没有** sqlite 开发库，然后跑 `python -X utf8 scripts/ci_local.py --job unit-tests`
（其 argv 是 `pytest tests/ …`，判据本体在 `scripts/ci_local.py::STEPS["unit-tests"]`）。
按这两棵树的实测形状推：**它会红同样这几条**。
但必须说清这是**从 workflow 文本与本地两棵树推出来的**，不是观察到的 CI 结果 ——
本仓**没有 remote，CI 从来没有跑过一次**（这也是 KNOWN_GAPS N88 记的那件事的另一面）。

## 修的方向（D6 下一轮，不是本轮）

1. **在 conftest 会话最开始把 `DATABASE_URL` 钉到一个每会话临时路径**，在任何 `app.*` 被 import 之前 ——
   那才是真正的治本：让任何用例**结构上**不可能碰到 `data/audit.db`，
   而不是靠一个哨兵事后报警。代价/风险：少数用例**故意**要真库形状（HUSH 那三条），
   它们要显式改走"自己造一份形状"的路径，或者标成"需要开发库"的 select 条件。
2. **HUSH 那三条需要一个不依赖本机存在开发库的形状来源**：现在它们在没有真库的机器上
   只能"未验证"，而"未验证"在 CI 里表现为红 —— 要么带一个最小可用的种子形状，
   要么把它们标成有前提的用例并让 CI 如实报告 BLOCKED（HUSH 自己的 tier 词汇里有这一档）。
3. **常驻判据（本轮唯一那条"能红且不是我能改的"）**：写
   `scripts/prove_fresh_checkout_tests.py` —— 建一个 detached worktree、在里面跑同一命令、
   把结果与一份**显式登记的已知红名单**比对：**名单外的任何红 ⇒ exit 1**，
   名单内的红若变绿 ⇒ 也 exit 1（那说明有人偷偷放宽了用例）。
   这样"干净检出跑不绿"这件事不再靠某人今晚心血来潮建 worktree 才发现。
4. **顺带**：把 03:31 那个造库动作归因清楚（按目录二分跑，或加一个"检测 `data/audit.db` 被创建即失败"
   的 autouse 钩子，让凶手自己现形）。

## 没测到 / 缺什么

- 仍然**没有**"另一台机器 / 另一个操作系统"的读数：本机没有 docker、没有第二主机（D4 §8 同一条）。
- 干净树的 PG 分支：CI 用的那个 postgres 服务容器今天在这台机器上按约定不拉起，
  所以"DATABASE_URL=PG 时这些用例怎么样"仍未实测。
- 造库者未归因（上面第 4 条）。
- 我没跑 `--deselect` 版本去拿"如果排除这四条，干净树是否 1806/1806 全绿"这个数——
  那条要再来 20 分钟，留给 D6 第二步一起做（它同时也是判据 3 的基线）。

## 第二轮（2026-10-25 04:00– ）：造库者已归因，治本已装，判据已写并在跑

### 归因：那条用例根本不用 fixture

造库陷阱装好后**第一趟 3.06 秒就点出名**（`.superpowers/evidence/d6_tripwire_clean_hunt_x1.txt`）：

```
[N71 造库陷阱] 抓到：tests/test_api.py::TestAuthAPI::test_login_missing_fields 把开发库建了出来
```

机制在同一份输出里可证：`Database initialized: sqlite+aiosqlite:///./data/audit.db` +
`create_all checkfirst=True, env=development`，落下来的文件 size=348160 —— 与第一轮整轮守卫报的
那个数**逐字节同名**。而 `tests/test_api.py:33-37` 的形状是 `setup_method` 里自己
`reset_container()` + `create_app()` + `TestClient(self.app)`：**它不请求任何 fixture**，
所以 `isolated_settings` 那条隔离路径对它完全不存在。

第一轮我用"提到 `get_container()/init_db/create_all/bootstrap` 且不请求
`isolated_settings`/`client` 的文件"筛嫌疑集，5 个文件逐个单跑都没造出库。这里要写的不是
"运气不好"，而是**筛子的口径决定了它必然漏**：那条用例既没有 `isolated_settings`，
也没有 `client` **fixture** —— 它有的只是一个叫 `client` 的实例属性。按 fixture 名筛，
永远筛不到"绕开 fixture"的门。仪器换成人问"谁让文件出现的"之后，答案立刻自己出来。

### 陷阱从"抓到第一个就闭嘴"改成"一趟抓完"

`tests/conftest.py`：抓到之后**把残渣删掉**再抛，于是第二、第三个造库者也会各自现形；
删不掉（句柄被占）就置 `stuck` 并闭嘴，不给后面每条用例都造一个红。可达前提不变：
只有"会话开始时该文件不存在"才会武装 ⇒ 被删的永远是本趟自己造的残渣，
删掉它恰恰是把检出恢复成它被检出时的状态。常驻 14 条见
`.superpowers/evidence/d6_tripwire_unit2.txt`（EXIT=0），其中一条专门钉"能连抓两个"，
一条钉 `stuck` 才闭嘴，一条钉"本机（开局有库）一律不响"。

正向对照（证明这装置**能红**，不是只"能跑"）：在干净 worktree 里放一条故意写
`data/audit.db` 的临时用例 ⇒ EXIT=1、当场点名、摘要打「抓到」（
`.superpowers/evidence/d6_tripwire_positive_control.txt`）；跑完我把那条对照用例和它造的库
一起删了，两棵树都核过 md5。

### 治本：在任何 `app.*` 被 import 之前钉住进程级 `DATABASE_URL`

`tests/conftest.py` 模块级：

```python
_SESSION_DB_DIR = Path(tempfile.mkdtemp(prefix="audit_session_db_"))
_DATABASE_URL_PRESET = bool(os.environ.get("DATABASE_URL", "").strip())
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{_SESSION_DB_DIR / 'audit.db'}")
```

为什么这一条比哨兵强：哨兵盯的是**结果**（开发库有没有被写），而所有门都要经过
**进程环境里的这一个键**，所以它不需要我知道有几扇门。用 `setdefault` 而不是赋值：
显式导出过 `DATABASE_URL` 的场合（CI 的 PG job、手工 `DATABASE_URL=… pytest` 的 PG 对照）
必须原样生效，否则"在真 PG 上跑"会被悄悄降级成"在临时 SQLite 上跑" —— 那是另一种假绿。
`.env` 里那条指向开发库的值为什么这次拦不住：pydantic-settings 里 `os.environ` 优先于
`env_file`，所以在 conftest 顶部 setdefault 一次，`.env` 就决定不了测试连哪里了。
摘要新增 `[N71 钉库]` 一行，写明走了哪条（尊重外部值 / 钉到一次性目录）。

工作树全量读数（同口径 `pytest tests/ -m "not slow"`，
`.superpowers/evidence/d6_pinned_full_main.txt`）：

| | passed | skipped | deselected | warnings | 用时 | rc |
|---|---|---|---|---|---|---|
| 钉前（`d5_suite_round1.txt`，HEAD `e9a9bb9`） | 1810 | 9 | 8 | 7 | 23:53 | 0 |
| 钉后（HEAD `944a4a4`） | **1820** | 9 | 8 | 12 | 22:59 | **0** |

- `passed` +10 = 本轮新增的 10 条用例（陷阱 8 + `test_conftest_pinned_…` + `能连抓两个`），算术闭合。
- `skipped` 没涨 ⇒ 钉库没有把任何用例喂成跳过（那本来是最容易发生的假绿形状）。
- `[N71 哨兵] CLEAN`，且 `data/audit.db` 的 mtime 仍是 **2026-10-23 10:29:46** ——
  以前只是"打开但净差为零"，这趟是**连打开都没有打开**。
- `warnings` 7→12：**我不写成"不是我的"**。按文件重归因（`awk '/warnings summary/,/Docs:/'`）
  两趟的 blamed 文件整批换人（`test_finding_persistence` 2→0、`test_bid_artifact_persistence`
  1→4、`test_knowledge_rag` 0→2、`test_vector_reindex` 0→2，我改的两个文件都是 0），
  这与台账里"同一族 aiosqlite 连接活过事件循环、归因每次跑都漂"的记录一致；
  但钉库让每个会话多开一个引擎，因此这一族**可能是我加的**。登记为待查，不靠放宽任何判据抹掉。

### 判据：`scripts/prove_fresh_checkout_tests.py`

三件事缺一不算绿：名单外的红 ⇒ exit 1；登记过的红**转绿** ⇒ exit 1（放宽用例的典型形状）；
造库陷阱响**或根本没武装** ⇒ exit 1。跑不成 ⇒ exit 2（BLOCKED ≠ 通过，与 `ci_local` 同口径）。
名单在 `scripts/fresh_checkout_known_reds.json`，每条必须有 reason，条目数上限 4 ——
"把新红登记进去"不许成为消音手段。**当前名单是空的**，因为空名单的含义是"我还没测过
干净树上有什么红"，而不是"那里没有红"。

它自己抓到的第一个 bug 值得写下来：**默认路径 100% BLOCKED** —— 我原来用
`tempfile.mkdtemp()` 生成落点，而它会把目录**建出来**，紧接着 `make_worktree` 对
"已存在的目标"一律拒绝（那是"我不了解这棵树"的防线）。第一次真跑就红在这里。
修法是分配路径但不创建。这就是"存在过的仪器 ≠ 跑过的仪器"。

已经执行过的部分（不是全部）：CLI 可跑；`--help` 正常；三个决策函数在合成输出上逐条验过，
含"中间混进一句 `5 passed`"的干扰行不被当汇总；worktree 管道单独验过 ——
建得出来、`git status --porcelain` 为空、`import app` 解析到
`C:/Users/admin/_scratch_plumbing_wt/app/__init__.py`（**这棵树内部**，不是仓库那棵 ——
editable 安装最容易造出"看着是干净树、跑的却是别处代码"，所以这条现在是脚本里的硬前提）、
`data/audit.db` 不存在、跑完 worktree 被删干净。

## 第三轮（同日夜）：判据真跑了一趟，红得有价值，其中一条红在它自己

`python -X utf8 scripts/prove_fresh_checkout_tests.py`（HEAD `944a4a4`，05:01 落盘，
摘要见 `.superpowers/evidence/d6_fresh_checkout_run1_excerpt.txt`；原件 3,690,872 字节
**不入库** —— `check-added-large-files --maxkb=2048` 会把它拦下，这条限制本身就是仓库自己的
判据，绕它等于改判据）：

```
读数: {'failed': 4, 'passed': 1812, 'skipped': 13, 'deselected': 8}  pytest rc=1
判据红：4 条名单外的失败/错误
  新增  tests/test_dev_db_sentinel.py::test_teardown_hook_is_silent_on_a_normal_machine
  新增  tests/test_hush_server.py::test_readyz_proves_the_database_is_connected_and_it_is_the_scratch_copy
  新增  tests/test_hush_server.py::test_server_session_leaves_no_listening_port_and_no_scratch_dir
  新增  tests/test_hush_server.py::test_server_session_removes_the_scratch_dir_when_the_spawn_fails
```

两边总数对得上（1812+4+13=1829 = 工作树 1820+9），差别全在这 4 条。

**第一条是仪器自己红在机器前提上。** 那条用例断的是
`assert _CREATION_TRIPWIRE["armed"] is False` —— 而"开局没有开发库"的那棵树里陷阱
**本来就该是武装的**，所以我为了"证明没人造库"装的仪器，在唯一需要它的那棵树上红了。
改成与本机无关的形状（武装且文件不存在 ⇒ 静默；没武装 ⇒ 静默；两种都在函数体内摆好状态再还原）。
这条值得留着当例子：**判据不许携带"这台机器"的隐含前提**，否则它恰好在自己该起作用的地方失效。

另外 3 条是 HUSH 的产品前提：它们在干净树里红在
`ServerLifecycleError: …data\audit.db 不存在，拿不到真实形状（未验证，不等于通过）` ——
拒绝本身是对的，但其中一条的**红法**是错的：`test_server_session_removes_the_scratch_dir_when_the_spawn_fails`
断的是 `"子进程起不来"`，实际拿到的是"拷不到库"，也就是说它把成因记错了
（原始 traceback 在摘要件第 46-48 行）。处置：三条改为**请求一个显式前提**
`real_dev_db`（没有真库 ⇒ 可见的跳过，沿用本仓 `tests/test_migration_idempotent_replay.py:85-86`
的口径），并把那条跳过分支自己钉住（`test_real_dev_db_precondition_both_branches`；
`@pytest.fixture` 包装过的东西 pytest 禁止直接调用，所以判断抽成 `_require_real_dev_db()`）。

跳过这件事不能让它是**免费**的：名单文件里新增 `max_skipped`，观测跳过数超过它就判红。
上限此刻钉在 **16**（= 实测 13 + 这 3 条转跳过），抬它必须改这个数并写理由。
产品侧没因此变弱：执行器在没有真库时仍然**拒绝跑**，那条拒绝由
`tests/test_hush_executor.py` 用注入的 DEV_DB 常驻钉着。

本机全量读数（同口径，`.superpowers/evidence/d6_pinned_full_main2.txt`）：
**1821 passed / 9 skipped / 8 deselected / 0 failed / rc=0**（22:47）
= 上一轮 1820 + 本轮新增那条前提用例；`[N71 哨兵] CLEAN`、开发库 mtime 仍是 10-23 10:29。
干净树那一趟（预期 1814 / 0 / 16）在下一个提交里读。


## 落地（同一晚，HEAD `1fe4975`）：干净检出跑绿了，而且是被仪器读出来的

`python -X utf8 scripts/prove_fresh_checkout_tests.py`（05:5x，逐字读数见
`.superpowers/evidence/d6_fresh_checkout_run2_green.txt`）：

```
读数: {'passed': 1814, 'skipped': 16, 'deselected': 8}  pytest rc=0
绿：观测红 0 条且全在名单内，跳过 16 ≤ 上限 16，造库陷阱已武装且全程未触发
SCRIPT_RC=0
```

同一棵干净树里套件的三行自述：

```
[N71 钉库] DATABASE_URL 已钉到一次性目录 …\audit_session_db_miwd2xg6
[N71 哨兵] SKIPPED：…\data\audit.db 不存在 …—— 本会话无事可盯，但已武装造库陷阱：谁把它建出来谁当场红（不是绿，是没东西可盯）
[N71 造库陷阱] 已武装，本趟未触发（干净检出没被写过）
```

算术闭合：干净树 1814 + 16 = 1830 = 工作树 1821 + 9 ⇒ **两棵树跑的确实是同一批用例**，
差别全在那 16 条跳过里，逐条数过（不是"大概都是缺环境"）：**9** 条
`test_chain_concurrency.py` 缺 `TEST_PG_DATABASE_URL`、**4** 条
`test_migration_idempotent_replay.py:171/177/223/252` 缺 N74 说的真实形状，
这 13 条本来就在那里；另 **3** 条是本轮从红改过来的（`test_hush_server.py` 那三条
真起服务的用例），理由逐条带「拿不到真实形状（未验证，不等于通过）」——
摘要件里 16 条 SKIPPED 一行不落都列着。

这件事的意义要说准，不许说过头：

* **成立的部分**：D6 题目的可证伪那句话，现在有读数了。`944a4a4` 之前"工作树全绿"
  和"干净检出跑不绿"同时为真；现在同一份提交在两棵树上都是 rc=0，
  而且这不是我手工建一棵树看一眼 —— 是一条常驻判据，名单外红 ⇒ 1、
  登记过的红转绿 ⇒ 1、跳过涨过上限 ⇒ 1、陷阱没武装（说明那棵树不是我以为的那棵树）⇒ 1、
  跑不成 ⇒ 2（BLOCKED 不等于通过）。
* **不成立/没做的部分**：
  1. **仍然没有"另一台机器 / 另一个操作系统"的读数**。这棵树是我在这块盘上 `git worktree add`
     出来的，解释器还是那个 venv，`.venv` 也是借用主树的 —— 它证的是"没有开发库、没有 `.env`、
     没有并发会话的未提交改动"，不证"别人那台机器装得起来"（D4 §8 同一条：本机无 docker、
     无第二主机）。
  2. **CI 从来没有跑过一次**（无 remote，N88 那一族）。所以"CI 会绿"这句今天仍然是推论：
     `unit-tests` job 的 `DATABASE_URL` 是 PG 服务容器，`conftest` 的 `setdefault` 不覆盖它，
     于是那三条 HUSH 用例会走"没有 sqlite 真库 ⇒ 跳过"，PG 那 4 条本来就跳过；
     这是**从 workflow 文本 + 本地两棵树推出来的**，不是观察。
  3. 16 这个上限是**我这轮钉的数**（13 实测 + 3 转跳过）。它的价值在于"以后要涨必须改这个数
     并写理由"，不在于"16 本身是对的"。把红改成 skip 的人现在得先过一次评审。
