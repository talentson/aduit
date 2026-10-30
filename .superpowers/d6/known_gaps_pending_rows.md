# 待并入 docs/KNOWN_GAPS.md 的行（任务 #28；格式硬约束：每行**恰好 4 个单元格**、表内不许有空行）

状态记录（为什么现在不直接写进去）：2026-10-25 08:5x 复查发现并发会话原先未提交的五个文件里，
`docs/KNOWN_GAPS.md`、`pyproject.toml`、`docs/superpowers/plans/2026-10-20-phase3-landing-readiness.md`
**已被还原**（`git log` 里在他们那批改动之后没有新提交 ⇒ 是 revert/checkout，不是提交），
而 `scripts/ci_local.py`、`tests/test_audit_chain.py` 仍是 ` M`。也就是说会话还活着、
冻结只解除了一部分；在他们可能再写同一个文件的窗口里插行，代价是双方都难归因的冲突。
所以下面按"可直接粘贴"的形态备好，插入时机是 `git status` 里 `docs/KNOWN_GAPS.md` 干净
**且**能确认对方已停手（或用户点头）。

插入位置：**紧跟 `N98` 那一行之后**（今天是 `docs/KNOWN_GAPS.md:247`，下一行 `248` 为空、
`249` 起是 `### 角色分级（2026-10-17，P1-3 的第一步）` ⇒ 属于同一张表的末尾）。
⚠️ 别按标题猜表：文件里 `### 仓库与工具链` 在 `:169`，而 N95–N98 在 `:244-247` —— 中间还隔过别的
小节，所以"接在最大号那一行的表尾"要用 `grep -n '^| N98'` 现场定位，不要照抄本文档写的行号。
（编号从 N99 起；若对方已占号就顺延，并在提交信息里写清实际用了几号。）
**2026-10-26 14:38 重测**：`git show HEAD:docs/KNOWN_GAPS.md` 与工作树两份的**最大号都是 N98**，
表格行数两边都是 **98**（相等 ⇒ 对方这次的 ` M` 没动表尾）⇒ 下一号仍是 **N99**。
入册前这条必须再测一遍，别照抄这里写的数。

| # | 问题 | 证据 | 状态 |
|---|---|---|---|
| N99 | 干净检出当前 **9 条跳过 = 9 条未验证**（全部 `tests/test_chain_concurrency.py`，缺 `TEST_PG_DATABASE_URL`）；从 16 收缩到 9 不是消音：另外 7 条由 #29/#30 换成`alembic upgrade head` 从零造形状之后**真的执行了**，两种树里都跑 | `.superpowers/evidence/d6_fresh_checkout_run8_green.txt`（判据控制台全文 + 9 条 SKIPPED 逐点身份）；`scripts/fresh_checkout_known_reds.json` 现读 `max_skipped=9`、`skip_locations` 9 点 | 🟡 剩这 9 条要有 PG：SQLite 上那两条性质本来就不存在（SERIAL 不回收号、多连接读不到未提交前驱）；本机无 PG ⇒ 它们在本地永远只能标"未验证"，不许为它们放宽判据 |
| N100 | `GET /api/v1/state/current` **每读一次就写一次快照**（`app/api/state.py:32-36` → `scripts/sync_state.py:192-193`），GET 带写副作用；测试往工作树写文件这一半已由 #30 治掉，产品语义没动 | `app/api/state.py:36` 传 `snapshot_file`；`scripts/sync_state.py:180` 形参；实测跑前后 mtime 不变：`.superpowers/evidence/d6_runtime_paths_redirected.txt` | 🟡 待裁：改成只在显式 sync 时写快照，需要同时定缓存语义 |
| N101 | 造库陷阱只在"开局没有 `data/audit.db`"的树上武装 ⇒ **本机全绿只算线索不算证据**；判据的 `expected_selected` 是**每个提交一个数**，不是常数 | `tests/conftest.py` 的 `if not _dev_db_path().exists()`；两次实测红：漏提交 3 条用例（1856 vs 1857）与在 HEAD 上测未提交改动 | 🟢 已按此设计：`scripts/prove_fresh_checkout_tests.py` 每次从 HEAD 建 worktree，并在开头打印工作树未提交的 app/tests/scripts 文件 |
| N102 | D6 独立复审对作者主张的三条证伪：teardown 里 raise 会 cascade（一次造库 ⇒ 13 条假红）、"删掉的永远是本趟造的残渣"为假（删掉了会话外造的库）、"这趟连打开都没打开开发库"为假（四处每天在读那 22 MB） | `.superpowers/d6/verify/D6_review_R1.md`（§2 反例、§5 第 1/2/7 条） | 🟢 三条处置都已落地（不抛只记账 / 不再删任何库 / import 期武装、会话末点名）；复审补的"只判 `exists()`"那一刀由 `tests/test_hush_server.py` 的 `assert_shape_has_the_columns_migrations_promise` 做掉（塞非数据库文件当场 `DatabaseError`），旧引用 `_require_real_dev_db` 已不存在，选源改为 `pick_shape_source()`；**只剩"矩阵 403 不留痕"**，且因并发会话正在改同一条调用链而按住（状态块见 `.superpowers/d5/brief_26_1_matrix403.md`） |
| N103 | 同命令下 `warnings` 计数为 7 / 12 / 14 / 14 / 12，且按文件重归因每次**整批换人**（`test_bid_artifact_persistence` 1→4→0、`test_finding_persistence` 2→3→8）⇒ 这个指标不能用来判断"是谁改坏的" | 五份读数：`.superpowers/evidence/d5_suite_round1.txt`、`d6_pinned_full_main*.txt`、`d5_gatetrail_full_main.txt` | 🟡 待查：同一族 aiosqlite 连接活过事件循环；不许为此放宽任何判据 |
| N104 | 本仓**没有 remote，CI 一次都没跑过**；"CI 会绿"是从 workflow 文本 + 本地两棵树**推**出来的。判据口径是 `-m "not slow"`，8 条 `slow` 在两棵树里都没看过一眼；**2026-10-26 首次拆开数**：1 条已本机首跑（`test_report_survives_a_real_process_restart` → 1 passed / 2.76s，内含"两次读写必须是不同 PID"的断言，且 `data/` 无残留），6 条要 `:8000` 上有服务（现量 netstat 计数 0 ⇒ 今天也是整文件 skip，已立任务 #31），1 条在并发会话手上的 `tests/test_audit_chain.py` 里 | `.github/workflows/main-ci.yml` + `scripts/ci_local.py::STEPS`；`git remote -v` 为空（实测） | 🔴 未解：需要 push 目的地与 runner（用户决定），或本机加一趟 nightly 的 `-m slow` |

补一句给读表的人：N99 与 N104 是同一条的两个方向 —— 前者说"没跑的不算证明"，
后者说"没跑过的环境不算被测过"。这两条都不该被任何一次 rc=0 覆盖掉。
