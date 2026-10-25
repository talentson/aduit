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

> **这一段已经被独立复审证伪，原话不改写、只在下面留更正**（2026-10-25 07:0x，
> `.superpowers/d6/verify/D6_review_R1.md` §5 第 7 条 + §2 反例 C）：
> 『被删的永远是本趟自己造的残渣』作为**代码性质**是假的 —— 可达前提只说了
> 『会话开始时它不存在』，没说『之后出现的必然是本会话造的』。复审把 `data/audit.db`
> 在会话**之外**写出来，陷阱把它当成某条无辜用例的残渣删了，删除**成功**。
> 那是真数据损失，而它给出的名字还是错的。
> 同时『当场抛』也被证伪：teardown 里 raise 会打断 pytest 的 setupstate，下一条无辜用例
> 在 setup 红 —— 复审实测**一次造库动作产出 13 条名单外红**，把判据的
> `MAX_KNOWN_REDS = 4` 直接撑爆，于是所有人下一步就是关掉陷阱。
> 现在（同日晚）：钩子只记账、不抛、不删一个字节；名字由会话 fixture 在末尾抛一次。
> 代价如实写在 `test_only_the_first_creator_is_recorded` 里 —— 一趟只点得出**第一个**造库者，
> 找齐余下的要修完再跑一趟。上面那句『能连抓两个』的能力已经不存在，别按它读这段。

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

> 这句输出在复审之后不再可信为『真』：它当时只覆盖『每条用例前后都查过』，
> 覆盖不到『出现在最后一条用例的 teardown 之后』。现在 conftest 为那种情形单独打一行
> 「已武装，但收尾时该文件存在而没有任何点名」，判据看到这一行也算红（复审反例 E）。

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


## 独立复审落地（同日晚，`.superpowers/d6/verify/D6_review_R1.md`，47/50 次工具调用）

复审是另一个会话跑的，它不动判据本体、不碰那五件冻结文件，产出六节结构 + 自己的读数。
**证伪到的东西我逐条重跑过才写进这里**（除注明外，都按它给的命令复现成功）：

| 复审给的 | 我这一趟的处理 | 状态 |
|---|---|---|
| A：teardown 里 raise 会 cascade（一次造库 ⇒ 13 条名单外红，撑爆 `MAX_KNOWN_REDS`） | 钩子改成**只记账**；名字由会话 fixture 在末尾抛一次 | 已改，`tests/test_dev_db_sentinel.py` 16 条绿 |
| B：删除会毁掉**别人的**文件，且"删掉的永远是本趟造的残渣"作为代码性质为假 | 删除整个去掉（`_remove_created_db` 删了），并在上面那一节留了不改写的更正 | 已改 |
| C：会话 fixture 才武装 ⇒ 收集期造库会被当成基线 | 武装移到**模块 import 时**；另加 `pytest_runtest_setup` 一眼：文件先于第一条用例就在 ⇒ 记"不可指认"而不是冤枉第一个跑到的用例 | 已改 |
| D：判据对 `collected 18 / deselected 1822` 打绿 | 新增 `expected_selected` + `执行+排除==收集` 两条硬检查 | 已改，**待跑** |
| D′：`max_skipped` 只管基数不管身份 | 新增 `skip_locations`（文件:行 × 条数）双向比对；`max_skipped` 保留作基数上限 | 已改，**待跑** |
| E：跑完那棵树长出 `data/.secret_key`/`.startup_report`/`chroma/`，`git status` 看不见 | 跑完用 `--ignored` 复查 `data/`、`logs/`，名单外新增 ⇒ 红；粒度限制（git 会把整个被忽略目录折成一行）写在 docstring 里 | 已改，**待跑** |
| E′：那句"已武装，本趟未触发"覆盖不到"出现在最后一条用例之后" | conftest 新增一行「收尾时该文件存在而没有任何点名」，判据看到它也算红 | 已改 |
| F：不设 `AUDIT_DB_EXPECTED_MD5` 时"拿运行前读到的值当基线" ⇒ 从坏库起跑永远绿 | 默认改为读 `scripts/hush_server.py:65` 的钉值（**只对仓库那个开发库生效**，演示副本不套）；读不到常量 ⇒ BLOCKED 而不是退回松口径 | 已改 |
| G：让"真实形状"那 7 条在干净检出里也能跑（用 alembic 从零造形状，而不是拷 `data/audit.db`） | **登记未做**：这就是 N74 本体，半径远超本轮预算 | 待做 |
| H：判据口径是 `-m "not slow"`，CI 的 `unit-tests` 是全量 + PG；8 条 slow 两棵树都没看过 | 报告与 docstring 都写清；"CI 会绿"保持为**推论**（bc6c6ac 已经自己声明过 CI 一次没跑，这句保持） | 已写 |
| 复审补的一刀：`real_dev_db` 只判 `exists()` ⇒ 塞一个非数据库文件能把 3 条推成"3 failed + 4 errors"（红在错误的地方） | **登记未做**（本轮预算外）。要修就判形状：至少 `sqlite3.connect(...).execute("PRAGMA integrity_check")` 且能读到 `audit_findings` 表，否则 BLOCKED 而不是红在错误的地方 | 待做 |

复审也**坐实**了几件我原本只能自己说的数：`+10/+1` 的算术（它独立读到 collected 1827→1837→1838）、
`max_skipped = 16`（它用自己写的"对 `SKIPPED [N]` 求再与汇总行交叉"的方法也数出 16）、
以及"1830 的分母两边闭合"。这些不是给我加分，是**这两个数从此有两个来源**。

三句它拒绝接受、我认账的话：

1. **"开发库 `data/audit.db` 从此不可能被测试会话碰到"** —— 说大了。能站住的版本是：
   本趟会话没让它漂移；在没有它的树里谁造谁红；而 (i) 有那个文件的树里陷阱结构上不会武装，
   (ii) 谁显式 `export DATABASE_URL=./data/audit.db` 谁仍然直冲开发库（且摘要行会写
   "原样尊重"把它读成正常），(iii) 用例可以不理 URL 直接写那个路径。三句都是真的。
2. **"这趟套件连打开都没打开开发库"** —— 假，而且可证伪：
   `tests/test_migration_idempotent_replay.py:88`、`scripts/hush_server.py:308`、
   `tests/test_hush_server.py:78`、`:197` 每天都在**读**那个 22 MB 文件
   （`copy2` / `read_bytes` / import 期取指纹）。成立的只有"没写"。
   我先前那句"mtime 仍是 10-23 10:29:46 ⇒ 没被打开过"也一并收回：读不改 mtime，
   而这台机器拿不到更强的正证（NTFS last-access 默认关，ProcMon/ETW 要管理员）——
   md5+size+`-wal` 这套指纹能证的上限就是"没有已提交的写"。
3. **"这条我动不了的常驻判据"** —— 常量我动不了，但**判据的输入是环境**：
   复审不动它一个字节就能让它对 18/1840 的运行点头。所以 D/D′/E 三条补完之后，
   "动不了"才第一次不只是修辞。它同时也提醒了一句对的话：判据的价值在
   **HEAD 变了要重跑**，所以本报告通篇把读数写成"截至 `<sha>` 实测"，不写"现在"
   （跑绿那棵是 `1fe4975`；HEAD 现在至少隔了 `bc6c6ac`、`df4f755` 两个提交，再加上本轮这批仪器改动 —— 所以『这一轮到底绿不绿』要等下一个读数，不写在现在时里）。

清理：`git worktree list` 里我今晚造的 `C:/Users/admin/_scratch_cleanwt` 已回收
（先确认过它 `git status --porcelain` 为空、里面没有别人未提交的东西，再 `worktree remove --force` + 删目录）。


## 补做规则：陌生功能先查同类开源项目（用户 2026-10-25 定的四条，我第一次落到工件上）

规则原文：① 遇到陌生功能不允许立刻从零实现；② 先检索 GitHub 上维护活跃、许可证清晰的同类
开源项目；③ 比完**实现思路 / 依赖兼容性 / 已知坑点**再优先借鉴经过生产验证的成熟设计；
④ 禁止直接输出来源不明、协议不兼容的代码片段。

按这四条回看，我今晚有两个装置属于"陌生功能从零实现"。下表里的 version/license/summary
是我**刚才从 PyPI 的 JSON 接口现读**的（`curl -s https://pypi.org/pypi/<pkg>/json`，
2026-10-25 07:3x 这一趟），不是从博客、搜索结果或记忆里抄的：

| 我要解决的问题 | 同类开源项目（版本 / 许可证，现量） | 借鉴了什么 / 没借鉴什么 |
|---|---|---|
| 一份提交在干净检出里跑不绿 ⇒ 常驻判定 | tox 4.67.1 / MIT；nox 2026.10.20 / Apache-2.0 | 借**语义**：跑用户真正拿到的那份而不是开发树；环境不可信就不许算绿；pass/fail/blocked 三分而不是二值。没借**机制**（新建 venv + 装 sdist）：本机 `pip install -e ".[dev]"` 因 `chroma-hnswlib` 无 cp312 wheel 失败、无 docker、且装东西按约定要先问 ⇒ 只能借语义，这条要写明，因为"我只借了想法"很容易被读成"我嫌工具不好" |
| 测试不许碰开发库（N71 治本） | pytest-env 1.8.1 / MIT | 我的 conftest `setdefault` 与它本质同一件事：在任何 import 之前把环境变量钉好。没用它的原因写死在这里：它只能声明**静态字符串**，给不了"每个会话一个一次性目录"，而那个目录同时是清理责任（会话末 `rmtree`）。引入它要加依赖 ⇒ 按规则先问人 |
| 同上，PG 那一侧 | pytest-postgresql 9.1.1 / **LGPL-3.0-or-later**；testcontainers 4.15.0 / Apache-2.0 | 本仓是 MIT（`LICENSE` 首行、`pyproject.toml:21` 现读）。LGPL 作为**测试期**依赖通常可用（不随产品再分发），但"通常可用"是我该请人拍板、不该自己批的判断；testcontainers 需要 docker，这台机器没有 ⇒ 直接排除，不是"效果不好" |
| 检测会话期间那个库被造出来 | watchdog 6.0.0 / Apache-2.0 | **没借鉴**，理由要能被反驳：为一个只读观察需求加一条后台线程 + 平台差异，收益不如每条用例一次 `exists()`；而独立复审已经用实测证明"会动手的观察装置"是风险源（陷阱删过别人的文件）。保持只观察、不动文件系统 |

**"已知坑点"这一栏我现在没有资格填**：上面三个项目我只读了 license / version / summary，
没有读它们的文档与 issue 里那份"别人踩过什么坑"。所以这里如实标**待查**，
只列出**我自己这一轮真金白银踩到的**（这些才是有出处的）：

- `@pytest.fixture` 包装过的函数 pytest 禁止直接调用（"Fixture called directly"）；
- 在 `pytest_runtest_teardown` 里 raise 会打断 setupstate，**下一条无辜用例**在 setup 红
  （一次造库 ⇒ 13 条红，复审实测）；
- 观察装置去改文件系统会毁掉别人的数据（陷阱删过会话外造的库，删除**成功**）；
- `git commit` 的钩子会临时把工作树回退成 HEAD
  （`.venv/Lib/site-packages/pre_commit/commands/run.py:344` 与 `:419-421` 现读），
  所以有套件在跑时提交 = 改别人的读数；
- 行号锚点会被插入行推歪，判据要锚在**赋值/契约**那一行本身。

第 ④ 条的自我交代：本轮没有任何"来源不明的代码片段"进仓库——上面这些装置都是我自己写的，
因此每一条都该有"为什么不是抄成熟设计"的答案；这张表就是那份答案的第一版，
下次要在**动手之前**写，而不是在被规则打回来之后补。


## 第五轮（08:0x，HEAD `3f3dedc`）：收紧之后的判据立刻抓到两件事，都不是它原本要抓的那件

`python -X utf8 scripts/prove_fresh_checkout_tests.py`（`.superpowers/evidence/d6_fresh_checkout_run3_teeth.txt`）：

```
读数: {'passed': 1829, 'skipped': 16, 'deselected': 8}  collected=1853  pytest rc=0
跑完之后那棵树新增（逐文件快照，含 gitignore 的）: ['data/.secret_key', 'data/.startup_report',
  'data/backups/backup_sqlite_20261025_073945.gz', … 共 12 项]
判据红：收集数 1853 ≠ 登记的 1856 —— 用例集缩了或名单过期了
判据红：跑完那棵树长出了名单外的东西（逐文件快照，不看 git 的目录折叠）：…
SCRIPT_RC=1
```

套件本身 `rc=0`、零失败 —— 两条红全是**仪器**层面的，而且都是上一版判据看不见的：

### 一、我报的数里有一批用例没进过仓库

`collected` 两边差 3 条。先按习惯怀疑并发会话，量出来不是：五件冻结文件此刻
`diff` 与 HEAD **相差 0 行**（他们把改动提交了）。真正的差集是
`--collect-only` 逐条比出来的（`-q` 会被 `addopts = "-v"` 顶成树形输出，必须
`-o addopts=""` 才拿得到 nodeid —— 这条我错过一次，第一次解析出 0 条）：

```
--- only in MAIN ---
tests/test_trail_atomicity_and_lock.py::test_business_failure_rolls_back_its_own_trail
tests/test_trail_atomicity_and_lock.py::test_logout_still_returns_200_while_a_writer_holds_the_lock
tests/test_trail_atomicity_and_lock.py::test_n_denials_leave_exactly_n_trail_rows
```

**`git status` 显示 `?? tests/test_trail_atomicity_and_lock.py` —— 我写完、跑过、并在两个提交里
引用过它的读数，但一直没提交它。** 于是 `1826` 与 `1839` 这两次"全量绿"都包含 3 条
HEAD 上根本不存在的用例；而"D6 已绿"那趟（`1fe4975`）里没有这 3 条，所以那句
"两边总数对得上 ⇒ 同一批用例"在当时成立，从今天起不再成立。
这不是判据在挑格式：`expected_selected` 正是为了这件事才存在的 —— 上一版判据里
两边的 passed 各报各的，谁也不会发现**分母不同**。

处理：补交这个文件（连同这份说明），名单里的 `expected_selected` 保持 1856，
但注明它是**每个提交一个数**，不是常数。

### 二、测试会往工作树里写 `data/`，而 `.gitignore` 让这件事完全不可见

逐文件快照跑出来 12 项新增，写入方逐条查到（不是猜）：

| 新增 | 谁写的 |
|---|---|
| `data/backups/backup_sqlite_*.gz`(+`.meta.json`) | `app/core/backup_manager.py:42` 默认 `backup_dir="./data/backups"`，测试打 `app/api/backup.py:78` 的端点就落到工作树里 |
| `data/state_snapshot.json` | `app/api/state.py`（`tests/test_state_api.py` 走的就是它） |
| `data/sync_tasks.json` | `app/api/sync_tasks.py`（`tests/test_sync_tasks_real.py`） |
| `data/.secret_key`、`data/.startup_report`、`data/chroma/` | 配置与向量库的运行期落点（`.secret_key` 是 Settings 首构造时生成） |

**根因与 N71 同族，但分两种，第二种更难**：
- `app/core/backup_manager.py:42` 是 **cwd 相对**（`"./data/backups"`）—— 换个工作目录跑就落到别处；
- `app/api/state.py:28`（`_SNAPSHOT_FILE = _PROJECT_ROOT / "data" / "state_snapshot.json"`）与
  `app/api/sync_tasks.py:38` 是**仓库根锚定** —— 不管从哪里跑都写进这棵树，
  所以"把测试挪到别的目录"这种修法对它们无效，只能把落点变成可注入/可配置。

今晚我钉住的只有 `DATABASE_URL` 这一个键 —— 也就是说，我把 N71 的"一个默认路径"治好了，
同一族里剩下的几个仍然敞着，而它们以前完全不可见（既不在 `git status` 里，也不在任何指纹里）。

处理分两步，顺序很重要：
1. **现在**：把这六条按实测登记进 `known_side_effects`，理由与写入方写进名单的 `_note`，
   判据恢复可用 —— 一个常年红的门禁的下场就是被人关掉（这正是复审 A 条教的）。
2. **紧接着**：另立任务把这条治掉（测试改用可注入的临时目录，或这些路径改为显式配置），
   **做完之后这几条要从名单里删掉**，让"名单变短"成为修复的证据。
   登记 ≠ 认可：这句话要在名单里可读到，不能只写在这次提交信息里。


## 第六轮（08:2x，HEAD `1c71885`）：收紧之后的第一次绿，而且它是从两次"抓我自己"后面走过来的

`python -X utf8 scripts/prove_fresh_checkout_tests.py`（逐字读数与 16 条跳过清单见
`.superpowers/evidence/d6_fresh_checkout_run4_green.txt`）：

```
读数: {'passed': 1832, 'skipped': 16, 'deselected': 8}  collected=1856  pytest rc=0
绿：collected 1856 = 登记值，红 0 条全在名单内，跳过 16 条**逐点**与名单一致且 ≤ 上限 16，
    副作用 12 项全在名单内，造库陷阱已武装且全程未触发
SCRIPT_RC=0
```

这一趟与上一趟（`3f3dedc`，判据红）之间我只做了两件事：把漏提交的 3 条用例补进仓库，
把实测到的 12 项副作用**带着写入方出处**登记进名单。没有改任何判据的阈值。

四件事同时成立才算这一次绿（每一条都是上一版结构上做不到的）：

1. `collected 1856` **等于**登记值 —— 而 1856 是我在**跑之前**登记的预测值，两趟都没改过它：
   第三趟读 1853 ⇒ 判据红，查因发现是我漏提交了 3 条用例（不是阈值错了）；补交之后
   这一趟读到 1856 ⇒ 相等。红的时候改的是**仓库**，不是名单 —— 这条差别就是全部意义。
2. 16 条跳过的**身份**逐点对上（双向：多跳、少跳、换人跳都会红），不只是基数没超。
3. 12 项副作用全在名单内 —— 名单本身是临时状态，`_note` 里写着"修完 #30 要把它们删掉"，
   所以这次绿附带一个**待执行的收缩**，不是一个可以长期停留的位置。
4. 造库陷阱武装着、一趟没响：`data/audit.db` 在这棵什么都不带的树里始终没被造出来。

两棵树的口径终于能对上了，而且是靠减法对上：

| | collected | deselected | selected | passed | skipped |
|---|---|---|---|---|---|
| 工作树（跑于 `3f3dedc` + 3 条当时未提交的用例 ⇒ 补交后与 `1c71885` 同一批） | 1856 | 8 | 1848 | 1839 | 9 |
| 干净检出（本趟） | 1856 | 8 | **1848** | 1832 | 16 |

`selected` 相同 ⇒ 同一批用例；差的那 7 条正好是"环境决定"的那族
（4 条 `test_migration_idempotent_replay.py` 缺 N74 真形状 + 3 条 `test_hush_server.py` 缺可拷的真库），
`1839 − 1832 = 7 = 16 − 9` 闭合。这一次这句话有仪器背书，不是我手数。

**这次绿不覆盖的东西**（写在这里，免得被当成边界之外）：
- 仍然没有第二台机器 / 第二个操作系统：这棵树是同一块盘、同一个 venv 解释器；
- CI 一次都没跑过（无 remote），"CI 会绿"依旧是推论；
- 16 条跳过就是 16 条**未验证**，其中 7 条正是任务 #29 要消灭的对象；
- 12 项副作用属于"已登记、待收缩"，不是"已证明合理"（#30）。

最后一层意思留在这儿：这一轮真正值钱的不是那个 rc=0，而是它前面两次红
—— 一次红在我那句"删掉的永远是本趟造的残渣"，一次红在我引用过两遍的读数里
有 3 条用例从来没进过仓库。判据能改的是输入，改不了的是**它先于我发现了这两件事**。


## 第七轮（09:2x，HEAD `49de367`）：#30 之后的验证跑，副作用从 12 项降到 2 项

```
⚠️ 工作树有 2 个 app/tests/scripts 下的文件未提交 —— 本趟测的是 49de367b34e7，它们不在范围内…
读数: {'passed': 1833, 'skipped': 16, 'deselected': 8}  collected=1857  pytest rc=0
跑完之后那棵树新增（逐文件快照，含 gitignore 的）: ['data/.secret_key', 'data/.startup_report']
绿：collected 1857 = 登记值，红 0 条全在名单内，跳过 16 条逐点与名单一致且 ≤ 上限 16，
    副作用 2 项全在名单内，造库陷阱已武装且全程未触发
SCRIPT_RC=0
```

`.superpowers/evidence/d6_fresh_checkout_run6_green.txt`（含 16 条跳过的逐点清单）。

三件事这一次是**同时**成立的，而每一件都有前一趟的红做代价：

1. `collected 1857` 命中登记值 —— 这个数是**跑之前**登记的预测（1856 + `grep -c "def test"` 从 16 变 17），
   而上一趟（HEAD `45c6738`）刚因为"我以为改好了、其实没提交"读过 1856 ⇒ 红。
   预测被验证不等于预测一直会对，所以脚本现在每次开头自己打印未提交的 `app/tests/scripts` 文件。
2. 通过的那条算术：干净树 `1833 + 16 = 1849 = 1857 − 8`；工作树是 `1839 + 9 = 1848 = 1856 − 8`；
   两者之差 = 新增 1 条用例、多跳 7 条 ⇒ `1839 + 1 − 7 = 1833` 闭合。
3. 副作用面从 **12 项 → 2 项**，且这 2 项各自有出处：`data/.secret_key`(43B，Settings 首构造生成)、
   `data/.startup_report`(App 每次启动自己刷新)。**名单只变短没变宽** —— 这是 #30 唯一算数的验收方式。

顺手再收一次：`data/chroma/` 从名单里删了。它是我从"服务器起过一次"的旧观察带进来的，
改成逐文件快照之后**三趟干净检出都没再观测到它**（本机装不上 chromadb ⇒ 向量库不会落盘）。
代价写在名单里：换了装了 chromadb 的环境（比如 CI）它就会变成"名单外新增"⇒ 判据红；
那时该做的是带着出处再登记一次，不是把上限调宽。收紧只会造成红，不会造成假绿，所以这一步不必重跑验证。

## 第八轮（10:0x，HEAD `467b2c3`）：#29 的红改在仓库里，判据重新跑绿 —— 四个数都是跑之前登记的

```
名单: 0 条已知红，跳过上限 9，应收集 1862 条，登记跳过点 9 处
读数: {'passed': 1845, 'skipped': 9, 'deselected': 8}  collected=1862  pytest rc=0
跑完之后那棵树新增: ['data/.secret_key', 'data/.startup_report']
绿：collected 1862 = 登记值，红 0 条，跳过 9 条逐点与名单一致且 ≤ 上限 9，副作用 2 项全在名单内，陷阱已武装且未触发
SCRIPT_RC=0        === 1845 passed, 9 skipped, 8 deselected in 1365.85s (0:22:45) ===
```

`.superpowers/evidence/d6_fresh_checkout_run8_green.txt`（判据控制台全文 + 从原始输出现取的
9 条跳过逐点身份 + 干净树里真跑过的那 8 条 PASSED 行）。

上一趟（HEAD `7cc07ef`）读数是 `3 failed, 1838 passed, 9 skipped, collected=1858`。三条红全是
#29 自己引入的机制，不是环境：

1. `server_session` 调 `make_scratch_db(scratch_dir)` 不传源，而 `def make_scratch_db(..., source: Path = DEV_DB)`
   的默认参数在定义期就绑死了 ⇒ 运行期 `monkeypatch` 换 `hush.DEV_DB` **换不动拷贝源**，
   干净检出里拷的是那棵树里不存在的 `data/audit.db`。
2. `real_dev_db` 是**会话级** fixture 且打了那个补丁 ⇒ 漏进不请求它的 `test_original_db_family_is_anchored_to_the_pinned_md5`，
   那条在自己的机器上拿迁移库 md5（`9df39599…`）去比钉住的好值（`e3bc3f69…`）。

修法是两条都改成**显式传参 + 只回路径**（`server_session(..., source=…)` 在调用时读全局；
选源抽成 `pick_shape_source()`，于是合成分支在有真库的机器上也测得到）。新增 4 条用例，
并且**先证明它们能红**：把 `server_session` 退回旧写法，spy 那两条当场 2 failed，
报错文本正是"定义期绑死的默认参数又回来了"。

### 顺手抓到第三条更安静的缺陷（不是判据抓的，是我读自己改动抓的）

`readyz` 那条比"服务没写到原件上"，两侧读的都是 `hush.DEV_DB`。在干净检出里这个路径**不存在**，
两次 `db_family_fingerprint` 都报"不存在"，`fingerprint_drift` 恒等于 `[]` ⇒
**这条断言会绿得没有任何内容**。但要说准它是哪一轮的风险：**不是上一趟的红**。上一趟会话级补丁还挂在
`hush.DEV_DB` 上，它被指成迁移库，于是两侧比较的是两个真实存在的文件 —— 那条在 run 7 里是**有意义地**过的。
这个空洞是我"把漏的补丁摘掉"这一步的**次生**风险：只摘补丁不换比较对象，断言就静默变成恒真。
改完当场读出来、一起换成 `real_dev_db`，所以它没进过任何一趟红。
现在比的是它真正拷的那个 `real_dev_db`，并且只比 md5（会话级共享的形状库可能被别人的只读打开
留下 `-shm`，那不是"服务写到了源上"，算进断言会红在无关的地方）。

口径记下来：**"这条断言在两棵树上都比较了同一个非空对象"要当成验收项，而不是"它跑绿了"**。
D6 判据盯的是收集数、跳过身份、名单外红、副作用与陷阱；它不盯"某条断言是不是恒真"，
所以恒真的断言是这一轮里唯一只能靠读代码发现的东西。

### 预测与代价，照实说

- `expected_selected` 1862 是**跑之前**写进名单的（1858 + 净增 4 条，`grep -c 'def test_' tests/test_hush_server.py` = 38）；
  `passed=1845` 是我在跑之前写在会话里的算术预测（1838 + 3 条转绿 + 4 条新增），两个都命中。
- 名单这轮**只变了一个预测数字**：`max_skipped`/`skip_locations`/`known_side_effects`/`known_reds` 没动。
- 时长：第 5/6/7/8 趟是 19:56 / 19:46 / 21:28 / 22:45。第 8 趟与一个只读的调研子 agent 重叠了约 13 分钟，
  所以这 +8% **不能**归因给"干净树多真跑了 3 条生命周期用例"这一个原因；我没有对照组，写不清。
  能说的是：本轮所有时间敏感断言（真起停 `<120s`、`busy_timeout` 窗口）都在同一趟里过了。
