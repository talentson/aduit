# 人工使用模拟器（Human-Use Simulation）设计

> 子项目代号 **HUSH**。目的：用"真实操作一个跑起来的产品"的方式把 `D:\工作\audit` 审计平台的
> 功能面过一遍，把发现的缺陷**修好并落成会红的常驻回归**。
> 本文件是 superpowers:brainstorming 的产物（规格），实施计划由 superpowers:writing-plans 另出。

**Goal:** 让"这个系统人能不能用、用出来的结果可不可信、门禁有没有说谎"三件事第一次有可复现证据。

**Architecture:** 一个自拉服务、只走 HTTP 的旅程执行器（判据脚本形状，与 `prove_*` 同族）+ 一组
按缺陷登记的常驻回归用例 + 一条真浏览器抽样旅程。执行器不 import 应用内部，因此它测的是
"人看得见的行为"，不是"内部函数还在不在"。

**Tech Stack:** Python 3.12（`.venv/Scripts/python.exe`）、FastAPI/uvicorn、httpx、pytest 8、
Playwright（`@playwright/test`，本机 chromium 已存在）、React + AntD 前端（vite 5173）。

**Spec 论证来源（无独立上游 spec，本文件即 spec）：** 2026-10-21 会话的实测 + `docs/KNOWN_GAPS.md`
（现至 N98）的 N16/N54/N62/N64/N85/N91/N96 各行。

---

## 1. 已实测的前提（全部为 2026-10-21 本机实测，不是推断）

| 事实 | 证据 |
|---|---|
| 应用**能在这台机器启起来**，但只在 `WORKERS=1` 时 | 控制器探针：`create_app OK；routes=353`，其中 `/api/` 路由 348、去重后 307 |
| `.env` 今天写的是 `WORKERS=2` + `DATABASE_URL=sqlite+aiosqlite:///./data/audit.db`，而代码在 SQLite 上**拒绝** workers>1 | 实跑 `resolve_worker_count()` → `RuntimeError`（`app/main.py:300`），文案本身正确（要求设 1 或切 PG）；`run()` 无条件调它，故 `audit-system` 控制台命令与 `python -m app.main` 今天必然启不来 |
| **真人今天登不进去**：`.env` 里没有 `DEFAULT_ADMIN_PASSWORD` 键，非生产下每次构造 `Settings` 都重新随机生成并覆写 `data/.generated_admin_password` | 探针前后 `md5sum -c` 报 `1 computed checksum did NOT match`（只凭一次 `get_settings()` 就变），即 KNOWN_GAPS **N62** 的行为被现场复现 |
| LLM/向量/嵌入在本机都不可用：`LLM_PROVIDER=ollama` 而 11434 未监听；`DEEPSEEK_API_KEY` 该键存在但长度为 0；`chromadb` 未装；`sentence-transformers` 未装；`create_embedder()` 在 `auto` 下直接 raise | 端口探测（11434/6379/5432/5433/8000/5173 今天全部 closed）+ `app/knowledge/embedder.py:479-509`、`app/core/config.py:304`（默认 `"auto"`）、N64/N14 |
| Redis 不在也不阻塞开发启动：容器注册的 `cache` 实为进程内 LRU | `app/infrastructure/cache.py:1,41`、`app/core/container.py:306-313` |
| 功能面：**35 个路由模块、341 条 `@router.*` 装饰器 + 5 个顶层端点**，单一 registry，无第二条挂载路径 | `app/api/v1/router.py:21-80`（前缀表）、`:82-98`（`_mount_routes()`）、根前缀 `app/main.py:383`；人读对照 `docs/API_DOMAINS.md` |
| 前端**人点得到 19 个业务页** + 登录/注册 | `frontend/src/router/index.tsx:26-47,83-123`、`frontend/src/lib/routes.ts:8-29`（ROUTES）与 `:31+`（SIDEBAR_MENU）、`frontend/src/components/common/Sidebar.tsx:147` |
| **四个后端域前端零调用**：`/findings`、`/audit-events`、`/skills`、`/ledger-penetration` | `grep -rl` 于 `frontend/src` = 0 文件。后果：Phase 1 交付的人工复核门禁**没有 UI 入口**，只能走 API |
| 现有"e2e"资产都很浅且没进 CI | `frontend/e2e/tests/app.spec.ts` 5 条断言（标题/重定向/元素可见，**没有一条登录**）；`tests/test_e2e_audit.py` 真 HTTP 但 autouse `_require_service` 在服务不在时 **skip**（`:65-70`）且 `:81` 硬编码一个旧口令；`scripts/e2e_smoke_test.py:44` 硬编码**另一个**旧口令；CI 只跑 pytest live e2e（`main-ci.yml:317-348` + `scripts/ci_local.py:842,854,1030`），**没有 playwright 步骤** |
| 前端工具链就绪 | `node v22.19.0`；`frontend/node_modules`、`frontend/dist` 都在；vite `port: 5173` 且配了 proxy（`frontend/vite.config.ts:112,114`）；`%LOCALAPPDATA%\ms-playwright\chromium-1243` 已存在（**不需要安装任何东西**） |
| 门禁基线 | `pytest tests/ -m "not slow"` = **1381 passed / 9 skipped / 8 deselected / 0 failed**；`ruff check app/ tests/ alembic/ scripts/` 全绿；`mypy app/` 272 files exit 0；`data/audit.db` md5 `e3bc3f69e50025fdcd4ce927bd4cdc18` 由 N71 哨兵与四处文档钉住 |
| `ci_local` 与 YAML 的 job 键集合必须相等（新 job 必须两边成对改） | `tests/test_ci_local_contract.py:87-102`（裁定 R1/R18 的落地判据） |

## 2. 目标与非目标

**目标**：① 一条审计员主旅程从登录走到出报告并被机器断言；② 35 个域每个都被"真人式"点过一次并留下
可读结论；③ 发现的缺陷按 §8 的门槛修掉并落成常驻回归；④ 把现在"绿着但不验证任何东西"的
e2e 资产要么修真、要么如实降级登记。

**非目标**：不评价 AI 输出质量（本轮只走 mock，见 §3）；不新建前端页面；不引入新依赖；不做
与人工使用无关的重构；不 push、不起 PG、不动 NAS。

## 3. 全局约束（每条不可协商）

- **AI 只走显式 mock 路径**：`LLM_PROVIDER=mock` 显式设定；断言"假不得"而不是"好不好"——
  mock 产出永不被标 `llm`、`provenance()` 如实、生产拒绝静默降级、截断/超时/不可用有可读 503 信封。
  真实模型若要跑必须由用户当场提供 key 且**只经环境变量**，绝不写入任何文件/日志/提交。
- **`data/audit.db` 原件永远不是靶**：每次运行在它的一次性字节副本上进行；副本用完即删；
  运行前后必须核对原件 md5 仍为 `e3bc3f69e50025fdcd4ce927bd4cdc18`。
- 口令/密钥只经环境变量注入（`DEFAULT_ADMIN_PASSWORD=<一次性值>`），不入库、不入日志、不入报告。
- 服务参数固定：`WORKERS=1`、`ENV=development`、`embedding_provider=hash`（绕开 `auto` 的 raise）、
  监听端口从空闲端口自动挑选并**把实际端口打进输出**。
- 每次提交的门禁照旧：不带 `--no-verify`（钩子今天 LIVE）；消息走 `git commit -F`（UTF-8/LF，不放反引号）；
  git 命令带 `-c safe.directory='D:/工作/audit'`；`git add` 按文件名。
- **工作树有未提交改动时禁止 `git checkout --` / `restore`**；变异验证一律"复制出来→改→跑→写回→md5 核对"。
- 不安装系统/语言依赖；不起 PostgreSQL；不碰 NAS；不 push。
- **不改用户本机的 `.env`**（它 gitignored、不入库，是你自己的开发环境）。HUSH 一律用**进程环境变量**
  覆盖（`WORKERS=1`、`DEFAULT_ADMIN_PASSWORD`、`LLM_PROVIDER=mock`、`embedding_provider=hash`、
  `DATABASE_URL=<副本>`），运行结束环境即销毁。`WORKERS=2` 这条 P 类缺陷的处置是：把正确做法写进
  `docs/OPERATIONS.md` 与 `.env.example` 的注释里；若要让本机的 `.env` 也改掉，**当场征求同意再动**。
- 新写的 `scripts/*.py` 从写下那一刻起必须 `ruff check scripts/` 干净，且**模块层不得有副作用**
  （`tests/test_scripts_importable.py` 的 AST 围栏；把执行器加进它的在役清单）。
- 禁止用 `pytest.skip` 把该红的东西变绿；跑不动就 BLOCKED + 写明缺什么。

## 4. 架构：四个单元

| 单元 | 路径 | 职责 | 依赖 |
|---|---|---|---|
| U1 旅程执行器 | `scripts/run_human_journey.py` | 拉起 uvicorn 子进程 → 按角色剧本走 HTTP → 断言响应**与库里/链上事实** → 拆场 → 打 `PASS/FAIL/BLOCKED` + `小计` + 台账自检 + 退出码 | 只有 HTTP 与 stdlib/httpx；**不 import `app/` 内部** |
| U2 缺陷回归 | `tests/test_human_journey_findings.py` | 每条已修缺陷一条常驻用例，改前必须红 | `TestClient`/ASGI，不起服务、不占端口、不写 `data/` |
| U3 浏览器抽样 | `frontend/e2e/tests/audit-journey.spec.ts` + `frontend/e2e/global-setup.ts` | 真浏览器把主旅程点一遍并截图存证 | **复用 U1 的服务生命周期**（同一份起/停代码，杜绝两套起法漂移） |
| U4 启动口径 | `docs/OPERATIONS.md` 新增一节 + `.env.example`/`start.bat` 更正 | 把"这台机器上怎么正确起系统、用什么口令登进去"写成能照抄的命令 | U1 的实测输出 |

依赖方向：`U3 → U1`（生命周期复用）、`U2` 独立、`U4` 只写文档与配置模板。
判定口径只有一份：`main-ci.yml` → `scripts/ci_local.py`（R1 单向同源）；因此 HUSH **不新增 job**，
playwright 作为 `frontend-checks` job 里的一条新 step 接入（`ci_local.py` 与 YAML 的 job 集合保持相等）。

## 5. 主旅程（U1 的剧本，端点全部实测存在）

| 步 | 动作 | 端点 | 断言（不满足即 FAIL） |
|---|---|---|---|
| J1 | 两个角色登录：审计员 + 复核人 | `POST /api/v1/auth/login`，`GET /api/v1/auth/me` | 两者都拿到 token；`me` 返回的角色/权限与服务端判定一致；**复核人必须是另一个人**（门禁刻意拒自评） |
| J2 | 建项目并读回 | `POST /api/v1/projects/`，`GET /api/v1/projects/` | 新项目出现在列表里（写了读不回 = 该步红） |
| J3 | 上传证据文档并关联 | `POST /api/v1/documents/upload`，`GET /api/v1/documents/project/{id}` | 文档挂到项目上；0 字节/超长名/非法类型都要有可读拒绝信封 |
| J4 | 文档分析（mock） | `POST /api/v1/documents/{id}/analyze` 或 `POST /api/v1/analysis/analyze` | 产物 `source` 必须是 `mock`；`provenance` 不得声称真实模型（N16 的修复不许回归） |
| J5 | 结论落库可查 | `GET /api/v1/findings?project_id=…` | 查得到刚产生的结论；`project_id`/`run_id` 语义不清处按 N42 如实记录不掩盖 |
| J6 | 人工复核门禁 | `POST /api/v1/findings/{id}/review` | 审计员自批**被拒**；复核人通过后 `reviewed_by`/`reviewed_at` 落库**且写进哈希链** |
| J7 | 报告门禁与产物 | `POST /api/v1/reports/from-project/{id}`，`GET /api/v1/reports/{id}/download` | 未复核时被拒（**如实记录拒绝形状**：409 还是"200 + success=false"，后者是已知病，不许顺手美化）；复核后成功，下载得到文件，文书含溯源/保证等级段 |
| J8 | 留痕与链自证 | `GET /api/v1/audit-events`，`POST /api/v1/audit-events/verify` | seq 从 1 起连续且含复核事件；随后**在副本库里篡改一行**再 verify → 必须红并点名 seq（这条保证 J8 不是永远绿的门禁） |
| J9 | 真人会犯的错 | 上述各端点 | 无 token / 过期 token / 他人 `project_id` / 非法分页参数 → 全部可读信封，不许 500、不许裸堆栈 |

## 6. 全域巡检（用判据覆盖，不用枚举覆盖）

35 个模块 × **三查**（≈105 条，逐条有名有姓输出，禁止"其余通过"）：

1. **读**：该域至少一个列表 GET，带合法 token → 2xx，且**响应必须可判读**，判据写死成三条：
   能解析出列表字段与总数（或明确的分页信封）；**空结果与"依赖不可用"必须可区分**（向量类要落到
   503 `unavailable` 信封或 `index_state`，不许静默 `[]` 冒充正常 —— N15/N64 那族病）；
   响应体里不许出现裸堆栈或 HTML 错误页。
2. **鉴权**：该域至少一个写端点，**不带**鉴权 → 必须 401/403；返回 2xx 即 FAIL。
3. **前端数据源**：该域若有页面（19 页），其页面数据源端点在真实数据下不 500；四个零调用域记为
   "无 UI 入口"（S 类，见 §8），不因此判产品失败，但必须出现在输出里。

## 7. 判定语义与执行器自身的失败处理

- 退出码：`0` 全 PASS；`1` 有 FAIL；`3` 无 FAIL 但有 BLOCKED；`2` argparse 用法错误。
- **服务起不来 = BLOCKED（退出码 3），不是 FAIL，更不是绿灯**：贴端口探测与实际日志尾部。
- 每个 HTTP 调用带显式 timeout（默认 30s，文档上传/解析类单独给 120s），并有三条 wall-clock 上限：
  **主旅程 J1–J9 ≤ 6 分钟、全域三查 ≤ 20 分钟、执行器整体 ≤ 30 分钟**；超时 = FAIL 且点名端点与已耗时。
  上限本身是判据的一部分——一个要跑 40 分钟的"人工使用模拟"没人会重复运行，它就会变成新的假门禁。
- 拆场可证明：记录子进程 PID，退出前逐个确认终止、scratch 目录已删；做不到 = FAIL。
- 台账自检沿用 `prove_*` 形状：**期望项从输入派生**（静态项 + 域 × 三查 + 旅程步），
  少产出一行必须 FAIL（R37/WI2 的既有教训，含一条"声明后删名字"的常驻负例）。
- 外部依赖不可用（chromadb / 真模型 / Redis / PG）一律 BLOCKED 并写明缺什么与降级形状，
  **不许把 BLOCKED 写成 PASS**（N85 的 `PASS(无对象)` 是同族病，本工具要显式拒绝这种读数）。

## 8. 缺陷分类与修复门槛

| 类 | 定义 | 本轮处置 |
|---|---|---|
| **P 挡住人的路** | 起不来、登不进、页面白屏、点就 500 | **必修** |
| **Q 结果不可信** | mock 被标成 llm、结论没落库、链断了却报 OK、报告绕过门禁、错误信封是裸堆栈 | **必修** |
| **R 门禁在说谎** | 从不登录的"e2e"、服务不在就 skip 的常驻用例、写死旧口令的 smoke 脚本、硬编码上一台机器路径的脚本（N96 同族） | **必修**：要么真红，要么如实降级并登记，不许留着冒充绿灯 |
| **S 结构性缺口** | 四个域无 UI 入口、`data_collector.py`/`bid_collusion.py` 大文件、`pip-audit` 149 条与 `bandit` 2×HIGH、N42/N43/N51c/N58/N91 | **只登记编号 + 复现命令**，不在本轮新建功能或动版本 pin |

每条发现固定六段：**现象（可复制的命令/操作序列）→ 真实响应或堆栈 → 根因（`file:line`）→ 修复 →
能红的常驻回归 → KNOWN_GAPS 编号**（新缺陷新增编号；落在既有 N 上就更新那一行）。

规矩：**没有"改前红"证据的修复不算修好**。本项目已三次验证同一教训——lint 绿不等于能跑
（N95/N96）、断言绿不等于测到东西（终审 C-1）、清单在位不等于备份可验证（N97）。

**修复预算（防止一份计划被无限撑大）**：每个实施任务最多带 **5 条**缺陷修复（本机子代理 150 轮上限的
既有教训），本轮 P/Q/R 总预算 **≤25 条**。超预算的发现**一律先编号登记 + 留复现命令**推到下一轮；
**绝不为了"把清单清完"而放宽判据或省略回归**。预算能否用完不是验收项，每条被登记的缺陷都有可复现
证据才是。

## 9. 完成定义（全部可测）

1. `python -X utf8 scripts/run_human_journey.py` 单命令跑完，输出含逐项状态 + `小计` + 台账自检行，
   退出码 ∈ {0,1,3} 且与内容一致。
2. 主旅程 J1–J9 全部有真实读数：PASS 的贴响应摘要，BLOCKED 的写明缺哪个外部依赖。
3. 全域三查 ≥105 条逐条输出，不存在"其余通过"这种汇总糊弄。
4. 每条 P/Q/R 类发现都有 §8 的六段格式 + 一条改前能红的常驻回归 + 编号；S 类只登记。
5. U1 自身有三条说谎防护用例并全绿：服务起不来→BLOCKED 且退出码 3（不许 FAIL/0）、
   台账少产出一行→FAIL、篡改副本库→链校验步红。
6. Playwright 真浏览器旅程在本机跑通并截图存证；`ci_local` 的 `frontend-checks` 里有它这条 step，
   且 job 键集合仍等于 YAML（`tests/test_ci_local_contract.py:87-102` 不红）。
7. 全量门禁 **≥1381 passed / 0 failed**（只增不减）、ruff（含 `scripts/`）与 mypy 干净、
   N71 哨兵 CLEAN、`data/audit.db` 原件 md5 与运行前一致、跑完无遗留子进程与 scratch 目录。
8. `docs/OPERATIONS.md` 新增的启动一节里的每条命令都在这台机器上被原样跑过（贴输出），
   `.env.example` 与代码策略不再互相打脸（`WORKERS` 那类）。

## 10. 明确不做

新建前端页面（注：**四个零 UI 域补页面已被授权，但排在 HUSH 之后作为独立子项目**，见 §12.1）；引入依赖或调整版本 pin；真模型质量评价；push / 远端 CI；NAS 第三副本；
起 PostgreSQL；与人工使用无关的重构；把 `data/audit.db` 当靶。

## 11. 风险与已知边界

- **子代理 150 轮上限**（本机已 10 次撞死）：实施计划每个任务 ≤5 个工作项、逐项提交、报告增量追加。
- 真服务器会写运行期产物（uploads/logs/`data/sync_tasks.json` 等）；HUSH 必须在拆场时核对
  除 scratch 外**没有新增/改动仓库文件**（`git status --porcelain` 为空），否则它自己就是新的 N24 类病。
- Playwright 在 CI 上依赖 chromium 与后端服务容器；**没 remote/CI 之前，"CI 里也跑"这句话不许写**，
  登记为 BLOCKED 的一半。
- mock-only 意味着"AI 产物的语义正确性"本轮无结论；规格必须让读者看见这条边界而不是误以为已过。
- 401/403 巡检会撞限流中间件（`RateLimiterMiddleware`），执行器需按域节流，否则会把限流误读成鉴权缺陷。

## 12. 用户拍板结果（2026-10-21 复审时决定）

1. **已定**：`/findings`、`/audit-events`、`/skills`、`/ledger-penetration` 四个域**要补 UI**，但
   **作为排在 HUSH 之后的独立子项目**（自己的 spec → plan → 实现），不进本轮计划、也不算 HUSH 的
   验收项。HUSH 对这四个域的责任止于"如实登记为 S 类并留可复现证据"—— 不先跑一遍 HUSH，
   新 UI 该覆盖哪些行为没有依据。
2. **已定**：修复预算按计划走（§8：每任务 ≤5 条、本轮 ≤25 条 P/Q/R，超出的只登记不放宽判据）。
3. **仍未决（不阻塞 HUSH）**：备份节奏由谁负责、多久一次（N98 开着：判据已就位，产出无节奏）。
4. **仍未决（不阻塞 HUSH）**：`pip-audit` 149 条与 `bandit` 2×HIGH 是否授权动版本 pin
   （要改依赖，需明确同意）。
