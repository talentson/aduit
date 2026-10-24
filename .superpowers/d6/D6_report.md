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
