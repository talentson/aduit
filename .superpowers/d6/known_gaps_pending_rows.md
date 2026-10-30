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

**2026-10-30 03:30 追加**：本文件现在备好的行是 **N99–N111**（13 行）—— N99–N104 是前几轮攒下的，
N105–N110 是重构批 2 这四刀现量出来的（`/dashboard/trends` 编造曲线、`/summary` 的九处伪装、
两个"审计日志"、判据被 `%TEMP%` 清扫器打成假红、PUT 清 description、非 UUID 调用者留旧署名），
N111 是顺路读 LLM 降级链时发现的**未实测**一条（只算待测，别当证据用）。
全部入册之后下一号是 **N112**。
**2026-10-30 04:06 更新**：N105 已由 `c6c203f` 修掉（`/dashboard/trends` 改真实分桶），
那一行留作"曾经的坏形状 + 残留代价"的记载，入册时按 🟢 已修写；
N106/N107/N109/N110/N111 仍未修，是登记不是放宽。
**2026-10-30 22:50 再追加**：N112、N113 是本轮读前端代码量出来的两行**展示层编造数据**
（假"审计问题"行带随机置信度与按行号决定的严重级；"实时运行指标"四张卡里三张不是它说的那个东西，
其中「平均响应时间」是硬编码 0.15 秒）。这两行比数字算错更重，已立任务 #37。
N108 同批由 🟡 改成 🟢（`cca595a` 把 basetemp 钉到检出树旁边，残留写在行内）。
本文件现在备好 **N99–N113**（15 行），全部入册后下一号 **N114**。

| # | 问题 | 证据 | 状态 |
|---|---|---|---|
| N99 | 干净检出当前 **9 条跳过 = 9 条未验证**（全部 `tests/test_chain_concurrency.py`，缺 `TEST_PG_DATABASE_URL`）；从 16 收缩到 9 不是消音：另外 7 条由 #29/#30 换成`alembic upgrade head` 从零造形状之后**真的执行了**，两种树里都跑 | `.superpowers/evidence/d6_fresh_checkout_run8_green.txt`（判据控制台全文 + 9 条 SKIPPED 逐点身份）；`scripts/fresh_checkout_known_reds.json` 现读 `max_skipped=9`、`skip_locations` 9 点 | 🟡 剩这 9 条要有 PG：SQLite 上那两条性质本来就不存在（SERIAL 不回收号、多连接读不到未提交前驱）；本机无 PG ⇒ 它们在本地永远只能标"未验证"，不许为它们放宽判据 |
| N100 | `GET /api/v1/state/current` **每读一次就写一次快照**（`app/api/state.py:32-36` → `scripts/sync_state.py:192-193`），GET 带写副作用；测试往工作树写文件这一半已由 #30 治掉，产品语义没动 | `app/api/state.py:36` 传 `snapshot_file`；`scripts/sync_state.py:180` 形参；实测跑前后 mtime 不变：`.superpowers/evidence/d6_runtime_paths_redirected.txt` | 🟡 待裁：改成只在显式 sync 时写快照，需要同时定缓存语义 |
| N101 | 造库陷阱只在"开局没有 `data/audit.db`"的树上武装 ⇒ **本机全绿只算线索不算证据**；判据的 `expected_selected` 是**每个提交一个数**，不是常数 | `tests/conftest.py` 的 `if not _dev_db_path().exists()`；两次实测红：漏提交 3 条用例（1856 vs 1857）与在 HEAD 上测未提交改动 | 🟢 已按此设计：`scripts/prove_fresh_checkout_tests.py` 每次从 HEAD 建 worktree，并在开头打印工作树未提交的 app/tests/scripts 文件 |
| N102 | D6 独立复审对作者主张的三条证伪：teardown 里 raise 会 cascade（一次造库 ⇒ 13 条假红）、"删掉的永远是本趟造的残渣"为假（删掉了会话外造的库）、"这趟连打开都没打开开发库"为假（四处每天在读那 22 MB） | `.superpowers/d6/verify/D6_review_R1.md`（§2 反例、§5 第 1/2/7 条） | 🟢 三条处置都已落地（不抛只记账 / 不再删任何库 / import 期武装、会话末点名）；复审补的"只判 `exists()`"那一刀由 `tests/test_hush_server.py` 的 `assert_shape_has_the_columns_migrations_promise` 做掉（塞非数据库文件当场 `DatabaseError`），旧引用 `_require_real_dev_db` 已不存在，选源改为 `pick_shape_source()`；**只剩"矩阵 403 不留痕"**，且因并发会话正在改同一条调用链而按住（状态块见 `.superpowers/d5/brief_26_1_matrix403.md`） |
| N103 | 同命令下 `warnings` 计数为 7 / 12 / 14 / 14 / 12，且按文件重归因每次**整批换人**（`test_bid_artifact_persistence` 1→4→0、`test_finding_persistence` 2→3→8）⇒ 这个指标不能用来判断"是谁改坏的" | 五份读数：`.superpowers/evidence/d5_suite_round1.txt`、`d6_pinned_full_main*.txt`、`d5_gatetrail_full_main.txt` | 🟡 待查：同一族 aiosqlite 连接活过事件循环；不许为此放宽任何判据 |
| N104 | 本仓**没有 remote，CI 一次都没跑过**；"CI 会绿"是从 workflow 文本 + 本地两棵树**推**出来的。判据口径是 `-m "not slow"`，8 条 `slow` 在两棵树里都没看过一眼；**2026-10-26 首次拆开数**：1 条已本机首跑（`test_report_survives_a_real_process_restart` → 1 passed / 2.76s，内含"两次读写必须是不同 PID"的断言，且 `data/` 无残留），6 条要 `:8000` 上有服务（现量 netstat 计数 0 ⇒ 今天也是整文件 skip，已立任务 #31），1 条在并发会话手上的 `tests/test_audit_chain.py` 里 | `.github/workflows/main-ci.yml` + `scripts/ci_local.py::STEPS`；`git remote -v` 为空（实测） | 🔴 未解：需要 push 目的地与 runner（用户决定），或本机加一趟 nightly 的 `-m slow` |

| N105 | `GET /api/v1/dashboard/trends` **曾经是"把总量摊成等差数列"**：`app/api/dashboard.py`（改前的 `:283-289`）把 `current_total` 除成 `per_bucket`，前 n−1 个桶各给这个数、最后一个桶给余数；桶的 label/bucket 却是真日期。而它真被画在首页：`frontend/src/modules/dashboard/pages/Dashboard.tsx:175-181` 把 `points` 的 label/value 直接喂给图表 | 现场演示口径：`metric=audit` 读的是本进程内存日志，刚记录 6 条（全在"刚刚"）再问 `bucket_count=3` ⇒ 旧实现答"过去三天各 2 条"（`5209ad4` 把那条例律钉过一遍）。现在钉真实落桶：`tests/test_dashboard_faces.py::test_trends_puts_each_event_in_the_window_it_really_happened_in` + `test_a_backdated_row_lands_in_its_own_period_not_the_newest_bar`（倒着种 `created_at` 才有牙：测试库数据全是"刚刚"，只有记账式断言时放错桶与丢行都抓不到） | 🟢 已修（`c6c203f`）：按 `created_at`（`audit` 用条目 `timestamp`）真实分桶，第一桶下端开放、最后一桶上端开放，恒等式"各桶之和 + `summary.unplaced` == 总量"由测试守住。残留：①代价从 O(1) COUNT 变成读一列时间戳（本仓知识库现 3524 行；大库该走 SQL 侧分桶 + 索引，留给把查询下沉的那一笔）；②`summary` 多了一个键 `unplaced`，**契约判据看不见**：这条路由 `@router.get("/trends", summary=...)` 没声明 `response_model`（响应是函数里手工 `model_dump()`），属于台账行 `refactor-routes-without-body-contract` 数的"无 body 契约"那一族（现量 281）；前端目前不读它 |
| N106 | `GET /api/v1/dashboard/summary` 有 **九处** `except Exception` 把"读不动"写成 0（`app/api/dashboard.py:112-212`），且**只归零那一节**，其余六节照报真数 ⇒ 响应看起来像"这块业务真的没数据"。与 `app/api/aggregate.py::fetch_recent_projects`、`app/api/system.py::get_public_config` 同族（后两处已分别由 `163e6cf`、`da1b3f1` 钉住） | 证伪注入：把 `app.api.dashboard.KnowledgeItem` 换成构造期就炸的对象后，`/summary` 仍 200 且 `knowledge.total == 0`，而同一趟 `/trends?metric=knowledge` 报的是真数（同库两个答案）；用例 `tests/test_dashboard_faces.py::test_summary_read_failure_currently_shows_up_as_zero_for_that_section` | 🟡 待裁：正解是 degrade 显式化（先例 `record_standalone_event` 的 `trail=degraded`、向量库的"显式 503 不伪装空"），不是把 `except` 删掉让它 500 |
| N107 | 产品里有**两个"审计日志"**，用户看不出差别：`/api/v1/dashboard/audit-log/*` 只活在进程内存（`app/api/dashboard.py:40` 的 `WorkflowAuditLog(max_keep=10_000)`，重启即丢、多进程各一份），**一行都不进** `audit_events` 哈希链；能验链的是 `/api/v1/audit-events`（`app/api/audit_events.py:86`） | 实测口径：`POST /dashboard/audit-log/record` 之后 `audit_events` 行数不变（用例 `tests/test_dashboard_faces.py::test_dashboard_audit_log_is_not_the_tamper_evident_chain`）；链侧模型 `app/infrastructure/audit_models.py:135`（`__tablename__ = "audit_events"` 在 `:158`） | 🟡 待裁：要么把看板事件写进链（要处理取号与事务），要么把端点改名并在响应里声明"易失、非权威" |
| N108 | fresh-checkout 判据**会被 `%TEMP%` 清扫器打成整片假红**：第 10 趟（HEAD `36072bd`）报 122 条名单外失败（52 failed / 70 error），两类根错误都是"跑途中临时目录被删"——`FileNotFoundError: …\Temp\pytest-of-admin\pytest-1435`（pytest basetemp 没了，`tmp_path` 全在 setup 期炸）与 `…\Temp\audit_fresh_checkout_36072bd7200a_22700\alembic\migration_only.py`（判据自建的 worktree 也在 `%TEMP%` 里被啃） | 原始输出 `D:/工作/scratch_audit/criterion_run10.txt`（4.0 MB，已从 `%TEMP%` 抢救出来）；同一时刻我自己的 `%TEMP%\mut\` 变异备份与全部读数也被清掉（03:13:13 还 `cp` 成功、03:14:18 已不存在），而仓库内 4 个 `shutil.rmtree` 调用点都不是凶手 | 🟢 已修（#34，本批第六笔）：`pytest_temproot_for(dest, sha)` 把 basetemp 钉到检出树**旁边**，`--worktree` 指到仓外时它跟着出去，开头打印落点、建不出来时明说"退回系统临时目录"，收尾自己回收。**残留**：清扫器还在——谁把 `--worktree` 指进 `%TEMP%`，basetemp 现在会跟着进去；所以"判据红先读那两类 `FileNotFoundError` 再归因"这条纪律仍然有效，也仍是本行存在的理由 |
| N109 | `PUT /api/v1/system/settings/{key}` 不带 `description` 会把已有说明**清掉**（`app/api/system.py::upsert_setting` → `app/services/system_settings_store.py::save` 无条件赋值），而同仓用户偏好那条路是 `_merge_dict`（只合并非 None 字段）⇒ 同一个 `system_settings` 表上并存"整体替换"和"部分更新"两个口径 | `tests/test_system_settings_api.py::test_put_without_description_clears_the_previous_one`（`da1b3f1`）；变异证明有牙：改成"非 None 才写"后该用例红（`'别丢' is not None`） | 🟡 待裁：选一个口径。分层那一刀不许顺手改，所以先钉住 |
| N110 | `updated_by` 只在调用者 id 能解析成 UUID 时才换（同函数里 `if updated_by:`）⇒ 非 UUID 身份那一次**值改了、署名还是上一个人的**。审计上这是"谁改的"最坏的失真：不是记错，是记成别人 | `tests/test_system_settings_api.py::test_a_non_uuid_caller_leaves_the_previous_signature`（`da1b3f1`，用 `dependency_overrides` 造了一个 `id="not-a-uuid"` 的 admin，走真实 PUT）；变异：改成无条件赋值后该用例红（`assert None == 'f809c1b2-…'`） | 🟡 待裁：正解是"署名写不上就拒绝这次写"或"写成 NULL 并标记来源不可归因"，二选一都必须让失败可见 |

| N111 | provider 是 **mock** 时，知识图谱抽取的计数仍写 `method="llm"` ⇒ `llm_extracted` 会把"canned 正则产物"记成"大模型抽取"。与 `bid_review.py:30` 自己立的口径（"绝不伪造成 llm/hybrid/mock"）相冲突 | **代码阅读**（尚未实测）：`app/services/graph_extractor.py:143` 的 `method: "llm" \| "rule" \| "hybrid"`、`:189` 在 LLM 路径成功时写 `method="llm"`、`app/api/graph.py:446` 按 `extraction.method == "llm"` 累加 `llm_extracted`。要定这条需要一趟实测：`LLM_PROVIDER=mock` 起服务打抽取端点，读回 `llm_extracted` 与 `rule_extracted` | 🟡 待测：正解是 `method` 里带上 provider 身份（`llm:mock` 或另立 `mock_extracted` 计数），与 N16/N37 那条"不许静默降到 mock"是同一条性质的另一半 |

| N112 | **首页"发现的问题"表里有编造的审计问题**：`frontend/src/modules/dashboard/pages/Dashboard.tsx:144-159` 只要 `summary.evidences.pending` 大于 0，就凭空造最多 10 行"待审证据 #N"塞进问题列表 —— `severity` 按**行号**决定（`i<2` 重大、`i<5` 重要、其余一般，`:151`），`confidence` 是 **`0.7 + Math.random()*0.25`**（`:155`），`detected_date` 一律写今天，`audit_target` 一律写"审计项目"。这些行还进了分页与表格，用户看到的是带严重等级与置信度的"发现" | 直接读码（本轮亲自核对：造数在 `:147-156`，`setIssuesTable` 在 `:158`）；同一条渲染路径把 `pendingIssues.length` 写进 `setPagination`（`:159`），所以表底的"共 N 条"也是造出来的 | 🔴 未修：编造**定性等级与置信度**比编造数字更重 —— 这个产品的硬约束就是"不编造法条/结论必须有出处"。正解是这张表只渲染真实 `AuditFinding`（`/api/v1/findings` 已有分页与 `created_by`），没有数据就显示空态；`Math.random()` 出现在展示层要一并清掉 |
| N113 | 首页"实时运行指标"四张卡**三张不是它说的那个东西**（`frontend/src/modules/dashboard/pages/Dashboard.tsx:161-171`，注释还写着"从真实数据计算"）：「平均响应时间」是**硬编码 0.15 秒**（`:169`，只要有任何缓存事件就显示 0.15，并据此变黄/变绿 `:419-423`）；「错误率」= LLM 主通道失败数 ÷ 100 再截到 5%（`:170`，与请求总数无关，`:427-431` 用 1% 作红色阈值）；「请求/分钟」= 缓存命中+未命中 ÷ 进程运行秒数 ×60（`:168`，把缓存事件当 HTTP 请求）；「活跃会话」= **在办审计项目数**（`:167`） | 读码核对（`:400-431` 是展示处，卡片的标题、后缀与颜色阈值都在那里）；后端其实有真数据：`/api/v1/system/metrics` 渲染 Prometheus 的 HTTP 计数与延迟（`app/api/system.py::prometheus_metrics`），`app/core/metrics.py` 就带请求数/延迟/错误/慢请求 | 🔴 未修：要么接真源（Prometheus 那套计数或 `/dashboard/v2` 的 overview/workload），要么把卡片删掉——留着就是给审计负责人看假仪表 |

补一句给读表的人：N99 与 N104 是同一条的两个方向 —— 前者说"没跑的不算证明"，
后者说"没跑过的环境不算被测过"。这两条都不该被任何一次 rc=0 覆盖掉。
