# 已知差距 (Known Gaps)

> 最后更新：2026-10-19（Phase 1 终审批 1：更正本文件里**已被实测推翻或已过期的数字与说法**
> —— P1-1 的 CLI 四态与回归条数、P1-7 的"36 条路由模块"（实测 35）、N12/N16 的表数与用例数、
> N47(a) 关于"不带 WHERE 的 DELETE 会清零 `sqlite_sequence`"的错误前提、新增 P1-9「内存态存储」
> 一行，以及 `docs/DEPLOYMENT.md` 的 `WORKERS=8`。下文"实测基线"小节按日期分段保留历史测量值，
> 不做覆盖。）
>
> 上一版 2026-10-17（新增"实测校正"、"2026-10-17 新发现"与"实测基线"三节；
> 上一版 2026-10-16 的结论多为静态阅读所得，本轮在有可用环境后重测，
> 差异与原因见下文。原文中"✅已修复"若未提交，则对 CI 与检出均不生效 ——
> 本轮已全部落为提交，见 `git log`。）
>
> 本文档诚实记录**设计意图与代码实际状态之间的差距**。
> 目的不是自我批评，而是避免 README/CLAUDE.md 的能力声明被误当作已兑现的事实。
> 每条都标注了证据位置与当前处置状态。

处置状态图例：
- 🔧 **修复中** — 本轮已动工
- ⏳ **待处理** — 已定位，未动工
- 🚧 **已显式降级** — 主动把门禁/配置改为非阻断，并记录了理由与偿还路径

---

## P0 — 构建与 CI（🔧 已修复）

| # | 问题 | 证据 | 状态 |
|---|------|------|------|
| 1 | `pyproject.toml` 缺 `[project]` / `[build-system]`，`pip install -e .` 必失败；连带 CI 的 `pip install -e ".[dev]"` 失败、`config.py` 版本永远 fallback | `pyproject.toml`（修复前只有 `[tool.*]`） | ✅ 已补齐并验证：wheel 构建成功，24 个子包 / 262 个模块全部入包 |
| 2 | `Dockerfile` 非法语法 `COPY ... 2>/dev/null \|\| true`，`docker build` 必失败 | 原 `Dockerfile:73` | ✅ 已改为合法 COPY |
| 3 | `Dockerfile` 手写依赖列表缺 `python-docx`(19 处 import) / `pandas`(10) / `PyMuPDF`(5) / `numpy`(4) 等，文档解析一调用即 ImportError；且未 COPY `requirements.txt`、`alembic.ini`、`knowledge_base/` | 原 `Dockerfile:30-41,70-73` | ✅ 改为以 `requirements.txt` 为单一来源，补齐全部运行期文件 |
| 4 | CI `pytest tests/integration/` 指向不存在目录 → exit 4；该 job 又是 `deploy-production` 的 `needs`，生产部署链条永久断开 | `main-ci.yml:239,382`（修复前） | ✅ 改为按 marker 选择，并补齐真实 e2e 覆盖 |
| 5 | 全部安全扫描 `\|\| true`，形同虚设 | `main-ci.yml:262,266,270` + `:61,66,67` | ✅ pip-audit / safety / bandit 改为阻断（bandit 用 `-ll`） |
| 6 | mypy 对 `app.*` 设 `disallow_untyped_defs=true`，而 354/2856 (12.4%) def 无返回注解 → 门禁必然红灯 | `pyproject.toml` `[[tool.mypy.overrides]]` | 🚧 显式降级为非阻断，并用 `scripts/check_type_debt.py` 把债务变成可度量指标 |

---

## P1 — 安全（部分修复）

### ✅ 已修复

| 问题 | 证据 | 修复 |
|------|------|------|
| MFA provisioning URI（含 TOTP 明文共享密钥）被拼进境外第三方二维码服务 URL 返回 | `app/api/auth.py` 原 `:590` | 移除第三方 URL，仅返回 `otpauth://` URI，由前端 antd `<QRCode>` 本地渲染 |
| 生产 CORS 默认 `*` + `allow_credentials=True` | `docker-compose.yml:33` | 改为 `${CORS_ORIGINS:?必须显���设置}`，无通配回退 |
| 生产环境 `cors_allow_origin_regex` 宽松匹配（注释说要收紧但无代码执行） | `app/core/config.py` 原 `:189-192` | `is_production` 时强制：拒绝 `*`、拒绝空列表、拒绝非空 regex，否则拒绝启动 |
| `.env.production` 占位密钥可通过弱密钥校验（37 字符、无匹配弱模式）→ 任何人可伪造 admin token | `.env.production:26` + `config.py:22-61` | `_PLACEHOLDERS` 补入 5 个实际占位符；`_WEAK_PATTERNS` 补入 11 类"待生成/待替换"模式（现共 41 条）。已用 9 组用例验证无误报 |
| token 黑名单查询失败 → 已登出 token 恢复有效（fail-open） | `app/api/deps.py` 原 `:106-108` | 改为 fail-closed：查询异常返回 503 并记录 ERROR |
| 测试中认证失败用 `pytest.skip` → 认证整体故障时 CI 反而变绿 | `tests/conftest.py` 原 `:134` | 改为 `pytest.fail` |
| 生产 Postgres 弱默认口令 `audit` 静默生效 | `docker-compose.prod.yml:56` | 改为 `${DB_PASSWORD:?必须设置}` |
| 单 worker / 多 worker 三处配置互相矛盾（SQLite + 2 workers） | `main.py:481` vs `Dockerfile:91` vs `docker-compose.yml:21` | 统一为 1 worker，`WORKERS` 改为显式环境变量；`--forwarded-allow-ips *` 改为可控且默认仅本机 |

### ⏳ 待处理（高优先级）

| # | 问题 | 证据 | 影响 |
|---|------|------|------|
| 1 | **审计日志哈希链在生产路径上不存在**：真正带 SHA-256 + `prev_hash` + HMAC 的实现在 `app/security/audit.py`，但全仓仅 2 处引用（≈死代码）；实际生效的是 `app/core/audit_log.py`（内存 buffer + JSONL，**无任何防篡改**） | `auth.py:125` 导入的是 `core.audit_log` | ✅ 2026-10-18 已修（Phase 1 Task 4）：新增 `audit_events` 表 + `app/services/chain_audit.py`（链的是**已落库的行**，不是内存列表），`app/core/audit_log.py::flush()` 与 `/auth/login`、`/auth/mfa/verify` 的留痕都改走这条链，JSONL 退化为可选镜像（`AUDIT_LOG_JSONL_MIRROR`，默认关）；离线校验入口 `scripts/verify_audit_chain.py`，**四个状态四个退出码，按 shipped 口径列全**：`0` = 链完整且有留痕；`1` = 断链（点名 `seq`，`reason` ∈ `seq_gap` / `prev_hash_mismatch` / `hash_mismatch` / `suspected_key_change` / `chain_head_not_first`）；`2` = 没法校验（表不存在 / 密钥不可用 / 连不上库，绝不当成"篡改"）；`3` = 空表没有留痕可验（无留痕 ≠ 链完整，刻意的新装库要显式 `--allow-empty` 才退 0），查询与重算端点 `GET|POST /api/v1/audit-events[/verify]`（SYSTEM/READ、SYSTEM/EXECUTE）。回归见 `tests/test_audit_chain.py`（实测 `grep -c "def test_"` = **42 条**：改内容 / 改 payload / 删中间行 / 换密钥 / 整表删空后重写，全部报 `broken_at`；旧版本这一格写"20 条"是 Phase 1 之前的数字）。残余局限见 N47。**这条修的是 ADR-003 的决定**（`docs/adr/0003-sqlite-wal-jsonl-audit.md`：审计日志"写入 JSONL 文件，与业务数据库解耦"）：明文文件不满足"日志不可篡改"，所以现在链在库里、JSONL 退为可选镜像（`AUDIT_LOG_JSONL_MIRROR`）。ADR-003 待补一份 superseded 说明或新 ADR（本任务不改 ADR 文件） |
| 2 | `get_current_user` 不查库，role 直接取自 JWT payload；`get_active_user`（会校验 `is_active`）全仓 0 处使用 | `app/api/deps.py:110-115` | 管理员降权/禁用账号后，对方手中 token 在 30 分钟内仍保留 admin 权限 |
| 3 | 权限粒度过粗：`require_admin` 仅用于 36/337 个端点。知识库**全量删除** `knowledge.py:660 /items/bulk-delete` 对任意已认证用户开放 | 统计自 `app/api/*.py` | 普通登录用户可清空全局知识库 |
| 4 | 无提示注入防护：审计文档直接进 LLM 上下文，全仓 0 处防护逻辑 | grep `prompt.?injection` = 0 命中 | 文档内藏一句指令即可操纵审计结论 |
| 5 | 敏感文档默认发往境外云端 LLM（`deepseek_base_url` 默认境外地址），缺出网白名单 / 数据分级 / 用户明示同意 | `app/core/config.py:236` | 数据出境合规风险 |
| 6 | TOTP 无重放缓存，`window=1` 时同一验证码在 90 秒内可复用 | `app/core/security.py:170-178` | MFA 码可重放 |
| 7 | 两处 fail-open 未修：中间件注册失败 `_safe_add_middleware`、路由模块导入失败 `router.py:88` | `app/core/middleware_setup.py:54-68`、`app/api/v1/router.py:88-93` | 限流/安全头中间件静默缺失 → 服务照常启动无防护；业务域模块坏了端点静默消失。**路由那一半已修**（2026-10-18，Phase 1 Task 4）：`_mount_routes()` 现在让 import 失败 / 缺 `router` 直接抛，启动即失败；改前先由 `tests/test_audit_chain.py::test_every_route_module_imports_and_exposes_router` 证明 **35 条**全部可导入且都有 `router`（本格原先写"36 条"：`len(app.api.v1.router._route_modules)` 实测 35，Task 4 之后清单没有再增删，是当时的计数错误），所以没有需要"暂时豁免"的存量失败项；`test_route_registration_failure_is_fatal` 钉住新行为，端点挂载另有 200（而非 404）的实测。**中间件那一半仍是 ⏳**：`_safe_add_middleware` 仍然吞异常继续启动 |
| 8 | `deps.py` 的 `get_active_user` 未使用 + 大量端点只做认证不做授权 | 同上 | 同 #2/#3 |
| 9 | **内存态存储只搬走了一半：`app/api/bid_review.py` 仍有 5 个模块级 dict 是权威存储，进程重启即失效**（Phase 1 验收项 #7 要求本条带证据入账；改前 `grep 内存态 docs/KNOWN_GAPS.md` = **0 命中**，也就是说这条根本不在账上，而 ledger 曾声称它已标 ✅） | 见"影响"列的行号与计数（本轮实测） | **已迁走的部分（可证）**：Task 3 删掉了 `_detection_results` / `_collusion_records` / `_compliance_records` 三个 dict，`grep -rn` 在 `app/`、`scripts/` 里 **0 引用**，并有守卫用例 `tests/test_finding_persistence.py::test_bid_review_in_memory_stores_are_gone`（断言"不许留一个写了不读的缓存"）钉住；结论类数据现在读 `audit_findings`。**仍然以 RAM 为权威的五个**（`app/api/bid_review.py`，行号为本轮实测；合计 **23 处代码引用**，不含同名函数定义 `:677/:790/:962/:1075` 与两处 docstring 提及）：`_compliance_results`（声明 :121、写 :650、唯一读路径 :684 `items = list(_compliance_results.values())`）、`_full_review_records`（:122、写 :810、读 :796/:820/:902/:933、删 :830/:952）、`_reports`（:958、写 :1015、读 :968/:1025/:1034、删 :1060）、`_batch_results`（:1066、写 :1118、读 :1161/:1175）、`_bid_documents`（:1067、写 :1108）。**后果（如实说）**：合规检查结果、全量复核记录、审查报告、批量任务与已上传投标文件这五类记录**重启即失效** —— 进程一重启，列表端点返回空集合，按 id 取回的是代码里写好的 `{"status": "unknown"}` 兜底值（:820、:933、:1025、:1034），下载/删除 404；调用方与 UI **分不清"数据没了"和"从来没有过"**，而 N47(a) 那条链对此一无所知（它链的是 `audit_events`，见 N55/N52 的同类错配）。这是 Phase 1 范围之外的存量设计（计划只承诺"结论类落库"），**不是本轮的回归**，但它必须作为待还的账存在 ⏳ **Phase 2**：按 `audit_findings` 的形状给这五类分别建持久化（报告类要与 `reports`/N52 的"文书不引用结论表"一并解，批量任务还要考虑与 N57(c) 的 `data/sync_tasks.json` 同源问题），并补"重启后仍可读、且列表不返回兜底值"的回归用例。本轮**只入账，未动这五个 dict 的任何代码** |

---

## P2 — 架构与性能

| # | 问题 | 证据 | 状态 |
|---|------|------|------|
| 1 | **事件循环被同步阻塞**：`document_service.py` 的 `extract_text`/`analyze_document` 声明 async，内部 pdfplumber/fitz/python-docx/openpyxl/OCR 全同步执行，无 `asyncio.to_thread`。单 worker 下一次大文档解析会冻结 `/health_ping`、`/readyz` | `app/services/document_service.py:79,486,527` | ⏳ 待处理（README 性能声明已加注说明） |
| 2 | `data_collector.py` 1914 行 God Class：~90 方法混杂 10 种文件导入器 + 手写 SQL DDL/INSERT 解析器 + NL→SQL + 异常检测 + 自建 sqlite 连接管理 | `app/services/data_collector.py` | ⏳ 待处理（建议拆 importer / nl2sql / schema / anomaly） |
| 3 | `bid_collusion.py` 1882 行单文件 | 同上 | ⏳ 待评估 |
| 4 | 160 处 `except ...: pass`，违反项目自身 `CLAUDE.md` 的「禁止静默」约定；其中含 `auth.py` 4 处审计日志写入被吞 | `app/**/*.py` | ⏳ 待处理 |
| 5 | pytest 三个 marker（`integration`/`smoke`/`slow`）声明后零使用，`-m smoke` 选中 0 例 | `pyproject.toml:96-101` | ✅ 已为 3 个 e2e 文件补标记 |
| 6 | 测试用 `-n auto` 与全局单例架构（`get_settings` lru_cache / 模块级 `_container` / limiter 全局 storage / brute_force 全局 guard）冲突 | `main-ci.yml:179` | ✅ 改为 `-n 0` 串行 |
| 7 | `pytest -x` 首个失败即中止，永远看不到完整失败面 | `main-ci.yml:177` | ✅ 已移除 |
| 8 | `ruff format --check` 全量基线未建立 | 新增步骤 | 🚧 `continue-on-error: true` + 显式 warning |
| 9 | 版本号 4 个值并存：README v7.1.0（已统一）/ CLAUDE.md v7.1.0 / `frontend/package.json` 6.0.0 / `.env.production` v4.0.0 / egg-info 6.0.0 | 各文件 | 🚧 pyproject 已是权威源；frontend 与旧 egg-info 未同步 |

---

## P3 — 仓库卫生

| 问题 | 量化 |
|------|------|
| `.worktrees/` 目录 | **1.45 GB / 67,119 文件** |
| `backups/` | 175.5 MB |
| `logs/` | 53.3 MB（14 个日志文件） |
| `data/` | 258.1 MB / 116 文件 |
| AI 工具目录并存：`.trae`(166) `.codeartsdoer`(838) `.workbuddy`(11) `.sisyphus`(8) `.lingma` `.mimocode` `.arts` `.claude` | 7 个 |
| 根目录 `nul`（Windows 残留 0 字节）、`审计方案2.docx`、`需求文档.docx` | — |
| 代码轮次痕迹：`app/` 内 518 处 `R<数字>` 标记，最高到 **R301** | — |

`.gitignore` 本身配置合理（`.env` 系列 / `*.key` / `*.db` / `data/.secret_key` 均已覆盖），
主要问题是运行时产物已经存在于工作区/版本库，且无清理脚本。

---

## 2026-10-17 复核：实测校正

上一版本文档的多处数字与结论来自静态阅读，本轮在有可用环境后实测，结果如下：

| 原记载 | 实测结果 | 处置 |
|---|---|---|
| P0-6「mypy 降为非阻断以保证 `mypy app/` 可用作门禁」 | 用 CI 同一条命令实测 **352 errors / 74 files，exit 1** —— 该门禁其实从未通过 | ✅ 改为把 74 个历史债务模块显式列入 pyproject 的 `ignore_errors` 清单，清单外全量阻断；改后实测 **exit 0 / 0 errors** |
| 类型注解债 354/2856 (12.4%) | **606/2856 (21.2%)**。`check_type_debt.py` 里 `^(?P<indent>\s*)` 配合 MULTILINE 会把匹配起点挪到 def 上方的空行，`_node_at()` 找不到节点即当作"已注解"，指标低报 43% | ✅ 修正则为 `[ \t]*`，并同步脚本头部说明 |
| P1-3 require_admin 用于 36/337 端点 | 路由装饰器实测 **334** 个，`require_admin` 36 个；加上 `admin.py` 自带 helper 的有效覆盖约 **44/334 (13%)** | ⏳ 数字校正，问题不变 |
| P3「app/ 内 518 处 R<数字> 标记」 | **765 处 / 114 个文件**，另有 93 处写作 "Round N"，合计 858；值域 R0–R220 外加 R301 | ⏳ 数字校正 |
| P2-8「ruff format 基线未建立」 | 量化：`app/` **254/262 个文件需重排**；`ruff check app/` 与 `tests/` 现为 0 错误（`scripts/` 595 个错误不在 CI 检查范围内） | 🚧 基线仍未建立，已把实测数写进 CI warning |
| README「150 轮回归」+ CLAUDE.md 的 9 条 `python scripts/test_r*.py` | 这些脚本**一个都不存在**（仅 tests/test_r13/14/15.py）。CI 中无任何 job 引用 | ⏳ 文档待改；本轮已先修掉 CI 里指向不存在目录的 `tests/unit`、`tests/integration` |
| （无全量测试数据） | 首次有可用环境后的实测基线：见文末「实测基线」小节 | ✅ 记录 |

---

## 2026-10-17 新发现（本文档此前未记录）

### 安全

| # | 问题 | 证据 | 影响 / 状态 |
|---|---|---|---|
| N1 | `/data-collection/sql/execute` 的关键词黑名单校验的是规范化副本 `sql_clean`，实际执行的是**原始串**；`execute_sql()` 仅按"是否以 SELECT/PRAGMA/WITH/EXPLAIN 开头"分流，else 分支 `conn.execute(sql)` + `conn.commit()` | `app/api/data_collection.py:232-257`、`app/services/data_collector.py:1215-1243` | ✅ 已修：四重收口（首关键词白名单 + 去注释串危险词 + 拒绝赋值型 PRAGMA + 拒绝多语句），端点升为 `require_admin`。影响面比原记载小：目标是 `output/data_collection/databases/*.db` 沙箱库而非主库 |
| N2 | `X-Load-Test: 1` 请求头即跳过全部 IP 限流，无环境开关 | `app/middleware/__init__.py:206-210`（修复前） | ✅ 已修：抽出 `load_test_bypass_enabled()`，只认 `LOAD_TEST_BYPASS=1` 且生产环境恒为 False；该请求头不再被读取（全仓含 performance-benchmark.yml 均无其他引用） |
| N3 | `/backup/restore`、`DELETE /backup/{id}`、`/dbconn/*`、`/database/connect`、`/export/{table}`、`/knowledge/items/bulk-delete` 只需 `get_current_user` | `app/api/backup.py:118,175`、`app/api/dbconn.py:39-93`、`app/api/data_collection.py:321,382`、`app/api/knowledge.py:660` | ✅ 已修：上述全部升为 `require_admin`；`/backup/create|list|status` 仍对已认证用户开放（运维可见性需要） |
| N4 | `/metrics` 与 `/system/metrics` 无鉴权；`docs_url/redoc_url/openapi_url` 未按 `is_production` 关闭 | `app/main.py:244-246,381-387`、`app/api/system.py:19,146-157` | ✅ 已修：新增 `require_metrics_access`（设了 `METRICS_TOKEN` 就必须带 Bearer；未设则只允许 loopback；生产未设直接拒）；文档三件套在生产置 `None`。⚠️ 跨机 Prometheus 需同步设置 `METRICS_TOKEN` 与 scrape 侧 `bearer_secret` |
| N29 | 把 `get_current_user` 改为查库后，`get_current_user_optional` 仍直接调用 `get_current_user(request)`，`session` 形参落到 `Depends` 对象上 → 匿名访问聚合端点由放行变成 500 | `app/api/deps.py`（修复前） | ✅ 已修（透传 session）+ 回归测试 |
| N30 | 审计日志里的用户名恒为 `None`：`admin.py:67`、`knowledge_bulk.py:63,102` 都写 `username=user.get("username")`，而旧版 `get_current_user` 返回的 dict 只有 `id`/`role` | 同三处 | ✅ 随查库化修好。说明 P1-1 的「留痕不可信」不只是缺哈希链，字段本身就是空的 |
| N31 | `/api/v1/aggregate/dashboard` **对任何人恒返回 500**：路由声明 `response_model=DashboardData`（返回注解也是 `-> DashboardData`），但函数体返回统一信封 `{code,message,data}`，FastAPI 用 response_model 校验实际返回值 → `ResponseValidationError` | `app/api/aggregate.py:61-64`（修复前） | ✅ 已修：去掉 response_model 与返回注解，保持信封（与前端 `client.ts` 解包一致）。全仓 `app/api/*.py` 共 6 处 `response_model` 声明，逐一核对仅此一处与信封冲突。**根因是该端点此前没有任何测试**，本轮补上才暴露 |
| N27 | **`.env.example` 带着真实样式的 SECRET_KEY 与 REDIS_PASSWORD**（43 位 urlsafe 串，不是占位符）。旧 HEAD 里该行是空的，值来自另一台机器上未提交的工作区编辑，由恢复性提交 `c2da1ae0a` 首次带入版本库 | `.env.example:20,29`（修复前） | ✅ 已改为 `CHANGE_ME` 占位；2026-10-18 再用 `git filter-repo --replace-text` 把这两个值从全部历史中替换掉，`git log --all -S<value>` 现为空。**注意**：清史前的备份（`all-refs.bundle` / `pre-scrub-full.bundle` / `working-tree.patch`）仍含这两串，但它们对应的密钥已轮换失效，可按需保留或销毁 |
| N28 | `UniversalDataCollector` 是模块级单例，`db_dir` 只在 `__init__` 建过一次且 `mkdir` 未加 `parents=True`；运行期目录被清理后 `sqlite3.connect()` 抛 `OperationalError: unable to open database file` 并持续到重启 | `app/services/data_collector.py:184-190,219-231` | ✅ 已修：connect 前确保目录存在、init 三处改 `parents=True`。这条是被本轮新增的授权测试在**套件内**暴露的（单独跑不复现），再次说明"单例 + 全局状态"让测试结果依赖执行顺序 |


| N5 | `cors_allow_origin_regex` 字段默认值是宽松 localhost 正则，而生产校验对"非空正则"直接 raise | `app/core/config.py:216-219,467-470`（修复前） | `ENV=production` 若未显式写 `CORS_ALLOW_ORIGIN_REGEX=`（三个 env 文件都没这个键）则**开机即崩**。✅ 已修：默认 None，非生产模式再补回；`tests/test_core.py::test_settings_production` 由必失败转为通过 |
| N6 | `docker-compose.prod.yml` 注入 `SECURITY_SECRET_KEY` / `SECURITY_CORS_ORIGINS` / `MONITORING_LOG_LEVEL`，但 `Settings` 无 `env_prefix` 且 `extra="ignore"` | `docker-compose.prod.yml:188-191,251-254,305-308`（修复前） | 三个变量被静默丢弃，同时 `${SECRET_KEY:-dev-secret-key-...}`、`${DB_PASSWORD:-audit}`、Grafana `admin/admin` 把"已修复"的弱默认重新带回。✅ 已修：改用真实键名 + `${VAR:?}` 必填 |
| N7 | `data/.secret_key`（`config.py:20` 的 SECRET_KEY 落盘文件）此前被 git 跟踪 | `.gitignore:211` 有规则，但入库早于规则、规则对已跟踪文件无效 | ✅ 2026-10-18 已彻底闭合：`git filter-repo --invert-paths` 把该路径从全部 91 个提交中移除，并删除本地文件让 config 重新生成密钥；实测新密钥 43 位、旧密钥签发的 token 现在解为 `JWTError`（即所有既有会话失效，需重新登录）。`git log --all -S` 与 `.git` pack 内均查不到残留 |
| N8 | `kubernetes/deployment.yaml`、`full-deployment.yaml` 提交了带占位口令的明文 Secret/ConfigMap | 两文件的 `stringData` | ✅ 已清空为空值，使 `kubectl apply` 后由 config.py 的 fail-close 拒绝启动，而非带着"看似已配置"的弱凭据静默上线 |

### 运行与可部署性

| # | 问题 | 证据 | 状态 |
|---|---|---|---|
| N9 | `nginx` conf 写 `${MAX_UPLOAD_SIZE:-50m}`，但文件直挂 `/etc/nginx/conf.d/default.conf`（nginx 只对 `templates/*.template` 做 envsubst）→ `nginx -t` 失败，而它正是 nginx 服务的 healthcheck，进而卡死 backend 的 `depends_on: service_healthy` | `deploy/nginx/audit-system.conf:92`、`docker-compose.prod.yml:12,20` | ✅ 已改为固定 `50m` 并注明可配置化的正确做法 |
| N10 | `Dockerfile` 在 `FROM python:${PYTHON_VERSION:-3.12}-slim` 之前没有 `ARG PYTHON_VERSION` | `Dockerfile:30,54` | ✅ 已补 `ARG` 声明（与 `.python-version` 对齐） |
| N11 | `.dockerignore` 未排除 `.worktrees/`(1.24GB)、`models/`(1.22GB)、`backups/`、`资源收集/`、`node_modules/` → 构建上下文 3GB+ | `.dockerignore`（修复前） | ✅ 已补全；保留 `frontend/` 与 `frontend/package-lock.json`，因 `Dockerfile.prod` 的 node 阶段要 COPY 它们 |
| N12 | **生产库建不出任何表**：production 禁用 `create_all` 只做 `SELECT 1`，而 4 个 alembic 迁移的 `create_table` 计数为 0（baseline `upgrade()` 是 `pass`）；`docker-entrypoint.sh:10` 的 `alembic upgrade head \|\| echo "Migration skipped"` 又把失败变成噪声 | `app/infrastructure/database.py:111-131`、`alembic/versions/0001_baseline_schema.py` | ✅ 2026-10-18 已修：0001 改为由 autogenerate 生成的真实 schema（13 张表 + 38 个索引），entrypoint 去掉 `\|\| echo`（迁移失败即启动失败），`alembic/env.py` 加 PostgreSQL advisory lock 解决多副本并发迁移。实测：全新 SQLite 库 `alembic upgrade head` → 13 张表、`ENV=production` 启动应用、`/api/v1/projects` 与 `/readyz` 均 200；`alembic check` exit 0。CI 新增阻断性 schema 门禁（干净 PG 库 + 断言表数 ≥13），这也是 baseline 首次在 PG 方言上被验证。**（2026-10-19 批 1 重测：head 已经不是 13 张了。** 同一命令在本机重跑 → **15 张域表**（新增的正是本任务的 `audit_findings`、`audit_events`）+ 53 个 `ix_*` 索引 + `alembic_version`；当时那句"13 张表"对 2026-10-18 的那个 commit 仍然成立，但它不再描述 head。CI 里 `test "$n" -ge 13` 是**下限**：`audit_findings` 或 `audit_events` 哪天被删掉，这条门禁照样绿 —— 收紧到 `-ge 15` 需要同时核一遍 PG 侧的表数，属 Phase 2 的 PG 验证作业（与 N46/N54 同批），本轮只把事实写清楚，不动 `.github/workflows/main-ci.yml`。**）** |
| N13 | 开发库 `alembic_version` 停在 `2026_06_23_knowledge_title_idx`（落后 head），但 `projects.audit_type` 已存在 —— 该列由 `_migrate_sqlite_columns()` 临时补，schema 与 alembic 记录脱钩 | `data/audit.db`、`app/infrastructure/database.py:122` | ✅ 已消解：后续索引/加列迁移本身幂等，且 0001 现在包含全表；已 stamp 的存量库不会重跑 baseline，只补跑尾部迁移，结果与 `_migrate_sqlite_columns` 的补丁一致 |
| N14 | `chromadb>=0.4,<0.5` 的传递依赖 `chroma-hnswlib==0.7.3` 无 cp312 / win_amd64 wheel（0.7.5 才有） | 本机 `uv pip install -e ".[dev]"` 失败实录 | ⏳ Windows 上按 README 的步骤装不起来，需 MSVC Build Tools 或调整版本；CI(Linux) 不受影响 |
| N15 | 向量检索实际为空：配置指向的 `./data/chroma` 有 **0 条向量**，1,384 条的旧索引躺在无人使用的 `vector_db/`；embedding 失败退化为零向量/哈希向量且 `store.py` 静默返回 `[]` | `app/core/config.py:300`、`app/knowledge/store.py:140-149`、`embedder.py:69-70,141-164` | ⏳ 待重建索引 + 失败改为显式报错 |
| N16 | Mock 来源被标成真实来源：`MockProvider` 把正则命中写成 `"source": "llm"`，且无 API key 时自动降级到 mock 且上层无感 | `app/infrastructure/llm/mock.py:43`、`manager.py:433-441`、`ai_service.py:606-620`（修复前） | ✅ 2026-10-18 已修（Phase 1 Task 1）：`mock.py` 逐条标 `source: "mock"`；`LLMManager` 新增 `last_provider`/`provenance()`，成功、认证降 mock、fallback 三条路径都如实记录；`ai_service` 只在真模型服务时才标 llm/hybrid，并输出 `provenance={llm_provider,used_mock,truncated}`；`llm_auto_fallback_to_mock` 默认改为按环境（生产 False）。回归见 `tests/test_llm_provenance.py`（实测 `grep -c "def test_"` = **7 条**，含 `test_production_rejects_openai_without_key`；旧数字"6 条"是 Task 1 当时的计数，之后补了生产启动门禁那条） |

### 仓库与工具链

| # | 问题 | 状态 |
|---|---|---|
| N17 | git 元数据损坏：4 个 `.worktrees/*` gitlink + 8 条指向已删除 `E:/` 路径的 worktree 记录，使 `git status`/`git diff` 直接 fatal —— 这是"4 个月无提交"的机制性原因之一 | ✅ 已修（`worktree prune` + `update-index --force-remove` + `.gitignore` 补 `.worktrees/`） |
| N18 | `.git/hooks/pre-commit` 硬编码 `E:\audit\.venv\Scripts\python.exe`，且 pre-commit 不在 PATH → 脚本走 `exit 1`，**任何 commit 都被拦死**（另一个机制性原因） | 🚧 本机仍不可用：pre-commit 对含非 ASCII 的仓库路径会写出损坏的 `INSTALL_PYTHON`（已手工改为相对路径），且 hook 环境需访问 GitHub 才能安装（当前网络被重置）。本轮提交经用户批准后使用 `--no-verify` |
| N19 | `.pre-commit-config.yaml` 同时要求 black+isort+ruff、且末尾 `repo: https://github.com/advisories/GHSA` 不是有效 hook 仓库（`pre-commit install` 必失败） | ✅ 已重写；所有 `rev` 标签均经 HTTP 校验存在 |
| N20 | `.gitignore` 裸目录规则 `models/`(两处)、`lib/`、`archive/` 匹配任意层级，把 `app/models/{__init__,feedback,survey}.py` 与 `frontend/src/lib/routes.ts` **常年排除在版本控制外**——这正是"开发库有 `feedbacks`/`nps_surveys` 两张表而 alembic 里没有"的原因；缺 `routes.ts` 则干净克隆无法构建前端 | ✅ 已锚定为 `/models/`、`/checkpoints/`、`/archive/`、`build/lib/` 并找回 4 个源文件 |
| N21 | `.venv` 指向另一台机器（`C:\Users\talen\...`、建于 `E:\audit`），本机不可用 | ✅ 已重建为 `.venv`（CPython 3.12.15），旧目录改名 `.venv.stale-e-audit` 保留 |
| N22 | 无 remote；工作区比 HEAD 多 535 文件 / +93,913 / −48,387 | ✅ 已分 15 次提交固化；⏳ 远端与持续备份仍未建立 |
| N23 | 无 `.gitattributes` + `core.autocrlf=true`：实测索引内 blob 全为 LF，CRLF 只在工作区，但一旦 shell 脚本被 checkout 成 CRLF 即导致容器启动失败 | ✅ 已加 `.gitattributes`（`* text=auto eol=lf`，Windows 脚本保留 CRLF）；renormalize 实测 0 文件变更 |
| N24 | 运行时产物被跟踪：`data/uvicorn*.out`(最大 4.2MB)、`data/frontend_sdk/`(文档本标注为生成产物)、`frontend/stats.html`(2.1MB)、`data/test_backups/` 等；`audit_models/*.joblib` 仍在库 | ✅ 已从索引移除（`data/` 跟踪文件 47 → 14）；`.joblib` 待议 |
| N25 | 依赖声明双源：`requirements.txt`(49 条，含 paddle 与 pytest) 与 `pyproject [project].dependencies`(44 条) 手工同步，实测重叠部分约束完全一致；无 lockfile | ⏳ 版本区间而非精确锁定，`pip-audit` 的判定因此不稳定 |
| N26 | `资源收集/` 有 7,109 个真实审计报告语料（含企业与个人名称），占全部跟踪文件的 89% | `git ls-files` 计数 | ✅ 2026-10-18 移出版本库：`git rm -r --cached` + `.gitignore`（跟踪文件 **7,909 → 770**），磁盘目录原样保留（`app/api/audit.py:38`、`data_collection.py:544`、`sync_tasks.py:82,402` 把它当数据源读取，不能删）；第二副本 `C:\Users\admin\backups\audit-corpus-2026-10-18\资源收集`（7,109 文件 / 126.1MB，文件集与字节数校验一致，另一块物理盘），NAS 第三副本待接入；并用 `git filter-repo` 把语料 blob 从全部历史清除（历史对象中匹配数 = 0） |
| N32 | 迁移机制有**三套并存**：`alembic/`（唯一被 entrypoint/deploy.sh 使用，但 baseline 是空的）、`migrations/versions/*.py`（2 个孤儿文件，`script_location=alembic` 根本不会加载它）、`scripts/migrations/*.sql` + `scripts/run_migrations.py`（自造 runner，读 `scripts/migrations/*.sql`），外加第 4 条 ad-hoc 建表路径 `scripts/create_workpaper_tables.py` | 均为 0 处引用（`scripts/deploy.sh` 里的同名函数是 shell 里直接调 alembic） | ✅ 已归一到 alembic 一套：上述四项全部从版本库移除（内容仍在 git 历史，需要时可取回） |
| N33 | 被移除的 `scripts/migrations/001_initial_postgres_schema.sql` 描述的是 **26 张表**的 v6 设计（roles / permissions / audit_logs / bank_transactions / ocr_tasks / regulations / document_versions …），而当前 ORM 只有 **13 张**。二者只差 `users/projects/evidences` 等少数交集 —— 说明这批表从未被迁进现行 schema，任何依赖它们的代码都不可能工作 | 对比脚本：`CREATE TABLE` 提取 vs `__tablename__` | ⏳ 记录备查。若将来要恢复 roles/permissions 等能力，必须重新建模并写迁移，而不是"找回那个 SQL 文件" |
| N34 | `alembic check` 报 7 处"应删除索引"（`ix_users_email`、`ix_knowledge_title_trgm` 等）：它们由后两个迁移直接建在库上、模型里没声明，导致漂移门禁永远非零 | `alembic/env.py` | ✅ 已在 env.py 用 `include_object` + 显式清单登记为"由迁移管理"，`alembic check` 现 exit 0。清单是可维护性负债：新增此类索引要么进清单，要么在模型里声明 |
| N37 | 本机 `.env` 显式写了 `LLM_AUTO_FALLBACK_TO_MOCK=true`：新默认虽为"生产禁止静默降 mock"，但把这份 `.env` 原样带到生产就会重新打开静默降级 | `.env:11` | ⏳ 待处理：`PRODUCTION_CHECKLIST.md` 应加一条"生产不得复用开发 .env"，或让 config 在 `ENV=production` 且检测到该键为 true 时拒绝启动 |
| N38 | `tests/conftest.py` 的 `isolated_settings` 只覆盖 DATABASE_URL/CHROMA/UPLOAD_DIR/LOG_LEVEL/ENV，**不隔离 `.env`**：其余所有 Settings 字段仍从仓库根 `.env` 读取，因此测试隐式依赖开发机配置（本任务写新测试时就得用 `Settings(_env_file=None)` 才能验证默认规则） | `tests/conftest.py:63-80` | ⏳ 待处理：给 isolated_settings 统一注入 `_env_file=None` 或清空 dotenv 源 |
| N39 | Phase 1 Task 2 让 `analyze_document` 输出了 `truncated` 与 `provenance`，但三个对外端点把结果**重新投影时把这两个字段丢了**：`/forensics`（只取 issues/summary/chunks/duration）、`/workbench`（只取 source/risk_level/summary/counts，且会据此自动创建证据）、`/batch`（只取 counts/risk_level/source/summary/issues）。也就是说"结论可见性"在生产最常用的工作台路径上仍然是不可见的 | `app/api/analysis.py:184-190`、`:401-409`、`:459-470` | ⏳ 归入 Phase 1 Task 3 派发（该任务本就在改 `app/api/analysis.py`）：三处投影补 `truncated` + `provenance`，并补断言 |
| N40 | **技能通道（`document_analysis` / `skill_chat`）此前给自家输出贴错标签**：`json.loads` + `.get("issues")` 无契约校验、非 JSON 时把模型原始散文直接当 `llm_summary`、`llm_used=True` 只看"manager 存在"（于是 MockProvider 服务的结果被标成 `source:"llm"`）、两处硬编码 `[:8000]` 截断却不标记 | `app/skills/audit_skills.py`（`_max_llm_chars()`、`DocumentAnalysisSkill._execute/_try_llm_analysis`）、`app/services/ai_service.py`（`skill_chat` 兜底分支的 `source`/`provenance`） | ✅ 2026-10-19 已修（Phase 1 终审批 2 G3）：解析改走 `AIAnalysisPayload.model_validate_json`，不合契约的输出整次作废（散文不再进 summary，red-first 实测旧代码 `AssertionError: 原始散文不得借 summary 变成审计结论`）；`source` 以 `llm.last_provider` 为准 —— mock 服务时 `source="rule_engine"`、`skill_chat` 里为 `"mock"`（旧代码实测打印 `'llm' == 'mock'` 失败）；截断上限单点取自 `ai_service._MAX_LLM_CHARS`，`truncated`/`max_llm_chars`/`provenance` 一起进 `SkillResult.data`，供 G1 的文书依据块印出来。回归 `tests/test_llm_provenance.py`（12 条，新增 5 条，其中 4 条在改前是红的）。**仍然开着的两半**：(a) `truncated` 在 `audit_findings`/`evidences`/`reports` 上都没有列，结论一旦落库这个事实就丢了（本文件项 20，Phase 2 迁移）；(b) 技能通道的拒绝形状仍是 200 + `success=false`（Phase 2 的 409 统一工作，N51/N55） |
| N41 | `/stream` 端点为 SSE progress 帧自己算了一次 `[:8000]`，与 `ai_service._MAX_LLM_CHARS` 是两份字面量，今天"恰好一致" | `app/api/analysis.py:238` | ⏳ 小账：引用常量即可 |
| N42 | `audit_findings.project_id` 今天承载**两种含义**：bid_review 的检测/筛查/审查记录 payload 本身没有项目标识，落库时只能写 `body.get("project_id") or <运行/记录 ID>`；于是同一列既可能是真实项目 UUID，也可能是 `cd-…`/`sc-…`/`cr-…`/`cpr-…` 这样的运行编号。按项目过滤会混入"以运行编号归档"的结论，按编号回查则需要 `find_findings_by_ref()` 的两步查找（先 `project_id == ref` 精确命中，落空再用 `detail_json` LIKE 预筛 + 解析确认，LIKE 只能全表扫） | `app/infrastructure/audit_models.py`（列注释）、`app/services/finding_service.py`（`_project_ref` / `find_findings_by_ref`）、`app/api/bid_review.py:_project_ref` | ⏳ Phase 2：把该列拆成 `project_id` / `run_id` 两列（各自 NOT NULL 语义明确 + 独立索引），随后删除 `find_findings_by_ref()` 的退化查找分支 |
| N43 | 已落库的审计结论可以被**硬删除且不留痕迹**：`DELETE /bid-review/collusion/records/{id}`、`/compliance/records/{id}`、`/records/{id}` 直接 `delete from audit_findings`（为保持今天的 API 行为而照搬旧 dict 的 pop 语义）。审计结论是可追责证据，可被无痕删除等于证据链随时可断 | `app/api/bid_review.py`（三个 DELETE 端点）、`app/services/finding_service.py:delete_findings_by_ref` | ⏳ Phase 1 Task 5 的 `reviewed`/审批流程是正解（结论一经复核即不可删，只能作废并留痕）；本任务刻意**不**新增软删除列，避免与那套流程抢设计 |
| N44 | **行为变化（2026-10-18，Task 3 修复轮 2）**：bid_review 的三个 DELETE 端点此前只挂 router 级 `Depends(get_current_user)`，即**任何登录用户**（含 `user`/`auditor`/`reviewer`）都能删掉已落库的审计结论；而权限矩阵里 `(Resource.DATA, Action.DELETE)` 只给 admin/superadmin。修复轮 2 把三条路由升为 `require_action(Resource.DATA, Action.DELETE)`（姿势同 `app/api/data_collection.py:226`），非 admin 现在拿到 403 | `app/api/bid_review.py:delete_collusion_record`、`delete_compliance_record`、`delete_record` | ⏳ 需要前端适配（**已核实，不是可选项**）：`frontend/src/api/bid-review.ts:10` 确实调用了 `DELETE /bid-review/collusion/records/{id}`，并挂在真实 UI 动作上（`frontend/src/modules/bid-review/pages/Collusion.tsx:308` 的 Popconfirm → `handleDelete` → `:177`），前端路由/auth store 里没有角色守卫 —— 非 admin 点删除现在会得到 403（"删除失败"）。另外两个删除封装（`bid-review.ts:25`、`:110`）目前无调用方。所以删除按钮必须对非 admin 隐藏或提示无权限，不能当作"无需适配"跳过。其余 bid_review 路由仍只有登录校验，全面按矩阵分级是 Phase 3 的活；本条只记录"删除已收紧"这一处可见变化，免得被当成回归 |
| N45 | 树里**两套哈希链、两个同名 `AuditLogger`**（同 N32"三套迁移机制"那类病）：`app/security/audit.py:221` 的 `AuditLogger` 链的是**内存事件列表**（重启即无从校验），`AuditEvent.compute_hash:101` 的 `secret` 默认 `""`，`verify_hash_chain:366` 在 `app/` 与 `scripts/` 里 0 调用点；`app/core/audit_log.py:56` 是另一个同名 `AuditLogger`（真正在写的那条）。`docs/OPERATIONS.md:138` 还写着"自动哈希链校验(R116 已验证)"，指的正是前者 | `app/security/audit.py`、`app/core/audit_log.py`、`docs/OPERATIONS.md:138` | ⏳ Phase 3 归并或下线 `app/security/audit.py`（本任务**没有**删它：`AuditEventType` 词表与三个 sink 可能被别处引用，删属于另一笔账）。新链在 `app/services/chain_audit.py` 的 docstring 里写明了两者差别；接线处一律显式 `from app.core.audit_log import ...`，不 `from app.security.audit import *`（R11） |
| N46 | 防篡改链的成本与锁的边界：`verify_chain()` 每次**全表**重算（O(n)，`scripts/verify_audit_chain.py` 与 `POST /api/v1/audit-events/verify` 都是），`log()` 每次写要读 `seq-1` 那一行；`_write_lock()` 只在**单个事件循环内**串行。**PG 侧还有第二条更重的账（修复轮 FIX-C/FIX-E 补记）**：PG 上 READ COMMITTED 读不到尚未提交的 `seq-1`，本行就会把 `prev_hash` 写成空串 —— 这**不是"假告警"，是把这段链写坏了且不可恢复**（空串提交后，只有伪造才能"修好"；此后真篡改也没有可比对的基线）。另外 PG 的 `serial`/identity **不因事务回滚而回收号码**，所以"回滚掉的留痕写"会留下并非删除造成的 seq 空洞，而 `verify_chain` 现在见洞即报断（FIX-C 的规则），PG 上会误报 | `app/services/chain_audit.py`（`_prev_hash_for`、`verify_chain` 两处 docstring）、`app/main.py:494`（实测 `workers=1,  # 单 worker 避免 SQLite 锁`，所以 SQLite 今天够用） | ⏳ 三笔账：(i) 链变长后校验要上 checkpoint（分段锚点），否则合规检查一次扫全表；(ii) **PG 上线前必须**把"读 seq-1 + 写本行"这一对动作放进数据库级串行化 —— `pg_advisory_lock`（本仓库先例 `alembic/env.py:79`）或 `SELECT … FOR UPDATE` 锁住前驱行，这条同时解掉 prev_hash 空串与 seq 空洞两个后果；本轮**没有**按方言偷偷放宽任何检查，因为"放宽后就没证据了"与"误报"同样糟；(iii) 第一次接 PG 时必须用真实并发跑一遍 `verify_chain` 才算数（本机无 PG 实例，上述全部是推理，未实测）。SQLite 侧今天靠"单写锁 + prev_hash 按 seq-1 定位 + 回滚会退回 `sqlite_sequence`"避免分叉与空洞（实测见 task-4-report.md 的 FIX-C 一节） |
| N47 | 链落库后仍存在的三处**残余局限**（不是回归，但要如实说）：(a) **尾部截断检测不出** —— 删掉 seq 最大的那几行、且之后不再写，剩下的链自洽，`ok=True`。**注意这条在修复轮 FIX-C 后已被收窄**：原先"`seq` 是普通 rowid"时，删掉尾行后应用下一条事件会**复用那个号**，于是"删尾行 + 续写"是**悄悄替换最近一段轨迹**（评审篡改矩阵第 11 场景，实测 `total=3 ok=True`），比单纯截断更糟。现在 `seq` 是真 AUTOINCREMENT、`verify_chain` 见 seq 空洞即报断（`reason="seq_gap"`），替换这一半已经被堵；**(a-2) 本行原先的说法已被实测推翻（2026-10-19 批 1 F1.2 更正）**：原文写"**不带 WHERE 的 `DELETE FROM audit_events`**（SQLite 的 truncate 优化会连 `sqlite_sequence` 一起清零，之后重新长出一条从 1 开始的干净链）……必须靠外部锚点才能发现" —— 终审在本机这个 build 上实测：整表删空后计数器**仍然存活**（wipe 后 regrow 的首行是 seq=7），于是"删空 + 重写"长出来的那段链 seq 连续、prev_hash 一路接得上、每行 HMAC 都对，`verify_chain` 当时照旧报 `ok=True`。这条局限**不是**"只能靠外部锚点"，判据一直是手边的：**一条链必须从 seq=1 开始**。现已实现（`REASON_CHAIN_HEAD_NOT_FIRST`，`chain_audit.py` 的链头规则 + CLI 的对应文案 + `tests/test_audit_chain.py::test_wiped_and_regrown_chain_is_reported_broken`、`::test_cli_names_the_reset_chain_head_as_a_break`），删空重写现在报 `ok=False / reason="chain_head_not_first"`，空表仍由 `empty` 承载、不受影响。**收窄后真正剩下的**只有两种：(i) 删掉尾部且之后不再写入的**纯截断**（剩下的链自洽）；(ii) 连计数器都被重置/换库重来，使重写的链**从 1 开始** —— 这两种仍然必须靠外部锚点（签名 checkpoint 表、WORM/只增存储，或与外部条数对账）才能发现；(b) `flush()` 这条"自取 session"的路（`admin.py:64`、`knowledge_bulk.py:59,98` 没有 session 可给）在调用方事务已持有 SQLite WAL 写锁时会写失败：条目退回 buffer 重试、`stats()["flush_failures"]` 计数并 `logger.error`，缓冲溢出（500 条）时才丢弃并再次报错。**FIX-G 已把那条例外 `PRAGMA busy_timeout=1500` 从审计路径撤掉，这条路的等待时间回到引擎级的 30 秒**（`app/infrastructure/database.py:71`），也就是批量请求可能被按住到 30 秒才失败 —— 这是撤掉"泄漏到连接池"的调参换来的（撤掉的理由：那条设置跟着池里的连接活满整个进程，后来毫不相干的 session 仍读到 1500，等于审计路径替所有借用人重排了数据库行为；实测见 `tests/test_audit_chain.py::test_two_sequential_sessions_see_the_same_busy_timeout` 的红灯输出），根治方向同样是把 session 传进调用方；(c) 反向代价 —— 登录路径改成"审计与业务同事务"后，请求若回滚，那条留痕也一起消失（今天写文件反而可能留下）；FIX-A 的 SAVEPOINT 保住了"业务写不被失败的留痕带走"，也**没有**改掉这条（有回归用例同时钉两侧：`test_request_rollback_takes_the_audit_row_and_leaves_no_seq_gap`） | `app/core/audit_log.py::flush/_requeue`、`app/api/auth.py::login/mfa_verify`、`app/infrastructure/audit_models.py`（`sqlite_autoincrement`）、`tests/test_audit_chain.py::test_flush_waits_the_engine_busy_timeout_when_the_write_lock_is_held`（挂 `slow`，实测约 30 秒：持锁时确实按满引擎配置的等待上限、失败大声记录、调用方业务写照常提交）、`::test_two_sequential_sessions_see_the_same_busy_timeout`（FIX-G：两条先后 session 读到同一个值，审计路径不再重排连接池） | ⏳ (a) **部分闭合（2026-10-19 批 1）**：其中"整表删空后重写"那一半已由链头规则（首行必须是 seq=1）在 SQLite 上堵住并有回归用例；剩下的纯截断与"计数器被重置/换库重来"仍需外部锚点（签名 checkpoint 表或 WORM/只增存储，Phase 2/3）。注意这条更正**只对本机实测的 SQLite build 成立**，PG 侧的 `sqlite_sequence` 类比物（identity 序列）行为没有实测，见 N46；(b)(c) 的根治方向是给这些调用方也传 session（与业务同事务），属 Phase 2 的接线工作。当前把"写失败"变成可见计数而不是静默丢，是本任务能兑现的下限 |
| N48 | **行为变化（2026-10-18，Task 4）**：路由模块注册失败由"记一行 warning 后继续启动"改为**启动即抛**；同时 `/auth/login` 与 `/auth/mfa/verify` 的留痕失败会在响应上带 `X-Audit-Warning: degraded`（状态码仍是 200，登录不被阻断） | `app/api/v1/router.py::_mount_routes`、`app/api/auth.py::_mark_audit_degraded` | ⏳ 运维需知悉两条：一是某个路由模块坏掉现在会**拒绝启动**（原来只是静默少一组端点），部署前应确认 `import app.api.v1.router` 可过；二是前端/网关应把 `X-Audit-Warning` 当告警采集，否则"留痕没写进去"这件事只有服务端日志看得见。**采集面要说清**：`app/core/middleware_setup.py:88-95` 的 CORSMiddleware 没有配 `expose_headers`，同源部署下前端能读到该头，**跨源部署下浏览器 JS 读不到**（CORS 的 safelist 不含自定义头）；curl / 网关 / 服务端日志不受影响。要让 SPA 也看见它，需要给 CORS 加一条显式 `expose_headers` 配置 —— 属另一笔账，本任务没动中间件装配 |
| N49 | 密钥轮换与"整条链被伪造"在**结论上仍然只能靠形状猜**：`settings.secret_key` 在 `data/.secret_key` 缺失时会自动重新生成（`app/core/config.py:120-138, 435-444`），换钥匙后每一行的 HMAC 都不符、而 `prev_hash` 一路接得上 —— 这个形状与"有人逐行改写内容"不同，所以修复轮 FIX-D 给 `ChainReport` 加了 `reason`（`suspected_key_change`），CLI 与 `POST /audit-events/verify` 会照实说"先核对密钥来源与轮换记录"，不再一律读成"内部人改了历史"。但分类是**推断，不是证据**：表里没有任何一行记下"当时用的是哪把钥匙" | `app/services/chain_audit.py`（`REASON_SUSPECTED_KEY_CHANGE`、`verify_chain` 的 docstring）、`app/core/config.py`（密钥自动再生成） | ⏳ 根治要改 schema：每行（或每段）存一个密钥指纹 / `key_id`（例如 HMAC 密钥 SHA-256 的前 12 位，不是密钥本身、不泄露材料），轮换时追加一条锚点行，这样"这一行是用哪把钥匙签的"可查，历史里才能把轮换与伪造彻底分开。属 Phase 2 的表结构改动，本轮只做分类与文案，**不动表** |
| N50 | **审计缓冲的"最后几秒"只在优雅关停时被救回**（修复轮 FIX-F 之后的残余缺口）：`log_action()` 只把事件放进**进程内存**，`flush()` 仅由**下一条** `log()` 触发（≥`buffer_size`=50 条，或距上次 flush >`flush_interval`=5 秒，`app/core/audit_log.py:191-199`），仓库里**没有定时器**。FIX-F 在 lifespan 关停序列的最前面补了一次 flush（`app/main.py::_shutdown_audit_buffer`，按 INFO 说清落库多少条、按 ERROR 说清还差多少条），覆盖 `Ctrl+C`/SIGTERM/正常退出（uvicorn 关停会走完 lifespan）；但 **`kill -9`、OOM 被杀、断电、进程崩溃**时缓冲里最多 500 条"await 已成功返回"的留痕仍会一条不剩地消失，且没有任何日志可查。第二个残余：`flush()` 写失败后条目退回缓冲，却**没有重试驱动** —— 要么等下一个恰好触发 flush 的请求，要么等关停那一次 | `app/core/audit_log.py:191-199`（`log()` 的触发条件）、`app/main.py::_shutdown_audit_buffer`、`tests/test_audit_chain.py::test_lifespan_shutdown_flushes_the_audit_buffer`、`::test_shutdown_audit_flush_failure_is_logged_loudly` | ⏳ 本轮**刻意没有**加后台定时任务（裁定要求把理由写进报告，这里同时记下缺口）：(i) 定时器会在任意时刻抢 SQLite 的单写锁，与用户请求正面相撞 —— 那正是 N47(b) 里"批量请求被按住到 30 秒"的来源，而审计路径今天没有独立的低优先级连接可用；(ii) 它自身需要完整生命周期（启动接线、关停取消、单次异常不得杀死任务），塞进 lifespan 就是"第二套真相"，与 R11 的收敛方向相反；(iii) 真正的根治是让 `admin.py:64`、`knowledge_bulk.py:59,98` 把 session 传进审计写（与业务同事务，即 FIX-A 的形状），届时缓冲与定时器一起作废。要立刻收紧暴露面可以把 `AuditLogger(buffer_size=…, flush_interval=…)` 调小，代价是写放大；崩溃路径只能靠外部锚点（见 N47(a)）
| N51 | **正式报告门禁认的是"本项目的高危结论是否已被人工复核"这一件事**（Phase 1 Task 5 + 修复轮 1，裁定 R4 要求如实记录）。已实现：`app/services/report_gate.py::assert_reportable()` 只按 `project_id` + `severity IN finding_service.HIGH_SEVERITY_VALUES`（`{high, 高, 重大, 严重}`，那份唯一词表 `SEVERITY_ALIASES` 的反查）+ `reviewed` 判断，并且**只数结论行**（`kind NOT IN finding_service.ENVELOPE_KINDS`），接在 `app/api/report_v2.py` 的三条正式路径上（`POST /`、`POST /from-project/{project_id}`、`POST /{report_id}/finalize`），未复核即 409 + `details={high_total, high_reviewed, counted_kinds, excluded_kinds, counted_severity_values}`。**修复轮 1 补上了钥匙**（评审 Critical #1：交付时 `reviewed` 在 `app/` 里没有任何置真的写入路径，一条高危结论就永久拦住该项目的文书，只能靠 DBA 手写 UPDATE）：现在唯一能置真它的是 `POST /api/v1/findings/{finding_id}/review`（体 `{"reviewed": true}`），授权走矩阵新行 `(Resource.DATA, Action.APPROVE)` = {reviewer, admin, superadmin}，**不含 auditor**（给出结论的人不能批准它被印成对外文书）；批准同时写下可归因凭据 `reviewed_by`/`reviewed_at`（`audit_findings` 就地加这两列，表未发版），并把这一次批准写进 Task 4 的哈希链（`audit_events`，action `finding_reviewed`，与业务写同一事务）。评审 Critical #2（"任何登录用户都能铸出这把锁"）一并收口：`POST /bid-review/collusion/records` 与 `/compliance/records` 改为 `require_action(Resource.DATA, Action.CREATE)`，且 `severity` 不再是调用方的心愿 —— `finding_service.normalize_severity()` 在唯一构造路径 `_new_finding()` 上按词表归一，词表外的值落 medium 并 `logger.warning`。**三处它仍不拦**：(i) 项目**零结论**时直接放行（"证据是否齐全"不是本门禁的判据）；(ii) 底稿状态机 `draft → in_review → approved/rejected → archived`（`app/api/workpapers.py:412-479`）完全不参与判断；(iii) `detection_run` 信封行不再拦文书 —— 它是一次运行的元数据载体，`/api/v1/findings` 默认也不返回它（修复轮 FIX-4 在评审给的两条路里选的是"门禁排除信封"，不是"停止隐藏信封"，因为后者会改动 Task 3 定下并被用例钉住的对外契约）。**行为变化**需前端与运维知悉：`frontend/src/api/report.ts:105,120,161` 调的正是这三条端点，项目里有未复核高危结论时它们返回 409（此前恒 200）；报告的读取/下载/列表/归档/删除以及 `/api/v1/workpapers` 全部不受影响。**本轮没有做到的（不许读成已闭合）**：(a) 没有"复核不通过/改判/撤销"端点 —— 只有 `reviewed=true` 一条路，`reviewed=false` 一律 422，因为把一条已存在的批准擦掉等于改写审计历史；不同意一条 AI 结论的人今天只能让项目继续拦着，或者走 N43 的无痕删除；(b) 别人批过的行不能被覆盖（409），但**产出者批准自己产出的结论没有被禁止** —— `admin/superadmin` 在 `has_permission()` 里短路放行，`AuditFinding.created_by` 不参与鉴权，端点只在响应里把 `created_by` 与 `reviewed_by` 同屏给出；真正的分离要靠归属比对，或靠能授予 `reviewer` 的成员管理端点；(c) `reviewer` 角色今天仍然没有授予入口（`register` 硬编码 `role=user`），所以 `(DATA, APPROVE)` 实际生效的是 {admin, superadmin}。（评审另外建议的三件事已在**修复轮 2** 落地，不再属于本行的缺口：`POST /{report_id}/finalize` 改走 `(REPORT, APPROVE)`、`POST /` 先校验 `project_id` 真实存在再过门禁（N54 记的是它背后的 FK 装饰品问题），以及 `POST /bid-review/reports` 与 `ReportDraftSkill` 这两条文书产出方的接线与"仍在门外"的四条逐条披露 —— 见 N55） | `app/services/report_gate.py`（docstring 同一份口径）、`app/api/findings.py::review_finding`、`app/core/permissions.py`（`(DATA, APPROVE)` 那一行连同它的两条局限注释）、`app/services/finding_service.py`（`SEVERITY_ALIASES` / `normalize_severity` / `HIGH_SEVERITY_VALUES`）、`app/api/report_v2.py`（三条端点 + 模块 docstring）、`tests/test_report_approval_gate.py`（`::test_review_endpoint_opens_the_gate`、`::test_review_endpoint_denies_roles_without_approve`、`::test_review_endpoint_refuses_to_overwrite_another_reviewer`、`::test_review_endpoint_writes_the_approval_into_the_chain`、`::test_gate_blocks_a_legacy_row_that_stores_the_chinese_literal`、`::test_envelope_only_project_is_not_blocked`、`::test_gate_payload_states_what_it_counted`、`::test_gate_passes_when_project_has_no_findings`（局限 (i)）、`::test_gate_does_not_consult_workpaper_state`（局限 (ii)）、`::test_workpaper_drafts_are_not_blocked`（底稿不拦））、`tests/test_finding_persistence.py`（`…_fix2` / `…_fix3` 两组）、`frontend/src/api/report.ts:105,120,161` | 🟡 部分闭合（修复轮 1）：钥匙已就位（端点 + 归属 + 链上留痕 + 一份词表 + 排除信封）。⏳ 剩下的：(i) 要拦"空证据的报告"得有规格（什么模块至少几条结论），属业务口径；(ii) 接底稿状态需要 `reports.work_paper_id` 的写入方（今天可空且无人写）；(iii) "复核不通过/改判/撤销"与 `reviewed` 的状态化（`unreviewed/accepted/rejected/superseded`）；(iv) 产出者≠批准者的强制（归属比对或成员管理端点）；(v) 已复核结论不可无痕删除（N43）。(iii)(iv)(v) 是同一套"复核流"专题，建议连同前端 409 提示一起归 Phase 2 |
| N52 | **R6（来源标注是否算"可出报告"）今天无法从数据上判定，因此没有实现对应分支**：门禁只看 `reviewed`，没有对 `source='mock'` / `llm_provider='mock'` 的结论单独拦截或在文书里标注。原因是这类行**当前没有任何生产写入路径** —— `audit_findings` 的写入调用点只有 `app/api/bid_review.py:164,177,472,706` 四处（行号为修复轮 1 之后的实测），统一带 `_RULE_META`（`source='rule_engine'`, `llm_provider='none'`），而 `finding_service.ALLOWED_SOURCES` 里的 `mock`/`llm`/`hybrid` 只能由调用方显式传入才会出现（`app/services/finding_service.py:_clean_source`）；更关键的是**报告正文根本不读 `audit_findings`**：`ReportGenerationService.generate_from_project`（`app/services/report_generation_service.py:594-660`）汇总的是 `evidences` + `work_papers`，所以"canned 文本未经标注进入对外文书"这条路今天要发生还差一次接线。修复轮 1 把 `app/services/report_gate.py` 与 `app/api/report_v2.py` 的 docstring 改写成"门禁判的是结论表、文书印的是证据与底稿"，就是为了不让完成定义 #6 被读成"未复核的结论会被印出来" | `app/api/bid_review.py`（四处 `_RULE_META` 写入）、`app/services/finding_service.py`（`ALLOWED_SOURCES` 与 `_clean_source`；修复轮 1 在同一模块新增了严重度词表，`source` 那份白名单**未改动**，仍是同一个闭集）、`app/services/report_generation_service.py:594-660`（不读结论表）、`grep -rn "build_report" app/` = 0 调用点（故本轮未动 `app/reports/builder.py`，见 task-5-report.md R3 一节） | ⏳ 仍是缺口。等 LLM/AI 分析路径真的把结论写进 `audit_findings` 那天，同一次改动里必须补两件事：(1) `source='mock'` 或 `llm_provider='mock'` 的行不得被当成可出报告的依据（要么单独阻断、要么在文书里显式标注"模拟数据"）；(2) 报告正文改为引用 `audit_findings`，届时 N43/N51 的复核流才真正闭环。本轮刻意不写这个不可达分支 —— 未被调用的守卫比没有守卫更糟，因为它读起来像已覆盖。另一笔如实的账：`bid_review` 的两个 record 创建端点今天给人工敲进去的 body 仍盖 `source='rule_engine'`，而那份白名单里**没有**"人工登记"这一档（改成 `unknown` 会说谎、扩集合超出本轮"来源取值仍是 Task 3 白名单"的约束），留给下一轮与 (1) 一起处理 |
| N53 | **行为变化（2026-10-18，Phase 1 Task 5 / 完成定义 #5，R7）**：两条生产启动规则变了，运维必须知道。(1) `ENV=production`（且 `DEBUG` 非真）下 `LLM_PROVIDER` 只要不是 `mock`/`ollama` 就必须提供 `DEEPSEEK_API_KEY`，否则 **`Settings` 构造即失败**；`mock`/`ollama` 免 key 的理由写在代码注释里（ollama 只用 `OLLAMA_BASE_URL` 本地端点，`OllamaProvider` 没有 api_key 参数）。连带效果：`LLM_PROVIDER=auto` + 无 key + `LLM_AUTO_FALLBACK_TO_MOCK=true`（就是 N37 那条：把开发 `.env` 带进生产）从"静默降到 mock"变成"起不来"——N37 本身仍不算关闭，因为**带着有效 key 时 `llm_auth_error_fallback` / auto 降级依旧存在**。 (2) `app/main.py` 的模块级 `create_app()` 失败不再被咽成 `app = None` + 一行 `[FATAL]` stderr：旧行为下生产入口 `python -m uvicorn app.main:app`（`docker-entrypoint.sh:47`、`Dockerfile:116`）**照样监听端口、此后每个请求 500**（`TypeError: 'NoneType' object is not callable`，实测见 task-5-report.md），现在改为打印可读原因后重新抛出，加载阶段退出码 1。这与 N48（路由模块导入失败改为致命）是同一类 fail-open 的收口 | `app/core/config.py`（`model_post_init` 的 1c-bis 段）、`app/main.py`（模块级 `try/except` 与 `run()`）、`app/infrastructure/llm/manager.py:438-500`（provider 取值口径）、`tests/test_core.py::TestSettings::test_production_openai_without_key_refuses_to_start` 等 6 条 + `::TestProductionStartup::test_uvicorn_entry_import_fails_without_llm_key`（子进程真实导入）、`tests/test_llm_provenance.py::test_production_rejects_openai_without_key` | ✅ 已实现（本轮）。⏳ 三笔后续账：(i) `docs/PRODUCTION_CHECKLIST.md` / `docs/OPERATIONS.md` 应加一条"生产必须显式设置 DEEPSEEK_API_KEY，或把 LLM_PROVIDER 改为 mock/ollama"，否则升级到这个版本的部署会**在启动阶段**失败而不是在运行中失败（这是有意的，但得有文档）；(ii) 判据沿用 `is_production`，含 `not debug` —— `ENV=production DEBUG=true` 时这道守卫与既有的弱密钥/密码/CORS 三项一样不生效（一致性好，但"生产开 debug"本身就是另一条该拦的事，归 Phase 3）；(iii) 首次接 PostgreSQL 或加 CI 的 production 冒烟 job 时，需要给 job 显式注入一个假 key，否则 job 会按新规则正确地失败 |
| N54 | **SQLite 连接从来不设 `PRAGMA foreign_keys=ON`，因此本 schema 里全部 7 处 `ForeignKey(...)` 今天是装饰品**（系统级完整性缺口，不是报告模块的 bug；Task 5 修复轮 2 在修 `POST /api/v1/reports/` 的句柄校验时发现并实测）。SQLite 的外键**默认关闭**，`app/infrastructure/database.py:52-82` 的 `_set_sqlite_pragma()`（每次连接执行）里有 `journal_mode/synchronous/temp_store/mmap_size/busy_timeout/cache_size/wal_autocheckpoint` 七项，**没有** `foreign_keys`。实测（临时库，`Database.init()` 之后取一条真实连接）：`PRAGMA foreign_keys` → `0`，并且 `INSERT INTO reports (id, project_id, title) VALUES ('rep-orphan-1', 'PROJ-does-not-exist', 't')` **成功落库** —— 一行挂在不存在项目上的报告。7 处外键分布在 `app/infrastructure/models.py:64,131,156,157,175,176,221`（`evidences.project_id`、`work_papers.project_id`、两条 `ondelete="CASCADE"` 的关联、`reports.project_id`/`reports.work_paper_id`、以及第 221 行那一处），`app/infrastructure/audit_models.py` 没有外键。后果：(a) **孤儿行可以随便写**，凡是拿 `project_id` 当判据的逻辑都可能在空集上判定通过（Task 5 的评审 Important #5 就是这一类：凭空句柄绕开门禁，见 N51 与 `app/api/report_v2.py` 的修复）；(b) `ondelete="CASCADE"` **不生效**，删父行不会带走子行，子行变成再也查不回来的孤儿；(c) **同一份代码在 PostgreSQL 上行为不同** —— PG 会直接拒掉 (a) 的插入，所以"在 SQLite 上绿"的测试与"在 PG 上会红"的缺陷可以同时存在，本文件的 PG 未实测条目（N51/Task 5 报告未验证 #1）都因此更贵。本轮**只记录、不修**：打开 `foreign_keys=ON` 是全局行为变化，会立刻让今天依赖"能写孤儿行"的路径报错（至少 `reports.project_id`、`evidences.project_id` 两处，且开发库里大概率已有孤儿行——本轮没有查过 `data/`，不许凭猜下结论），需要一次单独的盘点 + 迁移清理，属 Phase 2。修复期间各端点要**自己校验句柄是否存在**（`app/api/report_v2.py` 的 `POST /` 与 `POST /from-project/{id}` 现在都这样做），不要把 FK 当成已经在把关的东西 | `app/infrastructure/database.py:52-82`（PRAGMA 清单）、`app/infrastructure/models.py:64,131,156,157,175,176,221`（7 处 `ForeignKey`）、`tests/test_report_approval_gate.py::test_manual_create_refuses_a_fabricated_project_handle`（句柄校验的正例，红灯时是 200）、本轮实测输出 `foreign_keys=0` / `orphan_report_rows=1` | ⏳ 待处理（Phase 2：先盘点孤儿行、再决定开关与回填，最后补一条用例证明 FK 真的在把关）。当前处置：报告路径改为显式项目存在性校验，其余外键仍未受保护 |
| N55 | **正式文书产出方的覆盖面：门禁现在管到 5 条路径，仍有 4 条产文书的路在它之外**（Phase 1 Task 5 修复轮 2 / FIX2-3，评审 Important #7）。评审 [proved] 的形状是"一条 `重大` 证据 + **零条结论**的项目从门禁看不见的路上出了正式文书"，因为**门禁读 `audit_findings`，文书正文读 `evidences`/`work_papers`**（N52），两边本来就不重叠。已接上门禁的：(1)(2)(3) `app/api/report_v2.py` 的 `POST /`（:177-205，FIX2-1 起先认项目再过门禁）、`POST /from-project/{project_id}`（:207-347）、`POST /{report_id}/finalize`（:530-…，FIX2-2 起还要求 `(REPORT, APPROVE)`）；(4) `POST /api/v1/bid-review/reports`（`app/api/bid_review.py:961-1005`，其下载端点 `GET /bid-review/reports/{id}/download` 在 :1018-1041 把文件当"审查报告.txt"发出去）—— 本轮新增：**请求体带 `project_id` 时**先查项目（不存在 404）、再 `assert_reportable`（未复核 409），被拒不写进 `_reports`，有用例 `test_bid_review_report_production_is_gated_for_a_known_project` 与 `…_refuses_a_handle_that_is_not_a_project` 钉住；(5) `ReportDraftSkill`（`app/skills/audit_skills.py:671-…`，注册在 `app/skills/manager.py:111`，可达路径 `POST /api/v1/skills/agent/execute`，成功时给出 `download_docx`/`export_pdf` 两个动作）—— 本轮新增：`doc_type` 为正式报告且 `SkillContext.project_id` + `container` 都在时过同一个门禁（`_gate_refusal`，:719-…），底稿/取证单（`evidence`/`workpaper`）按绑定约束**不拦**。**仍在这道门禁之外的四条**，逐条写明需要什么才能key住：(a) `POST /api/v1/bid-review/reports` 的请求体**不带** `project_id` 时（`app/api/bid_review.py:996-1001` 那条 `logger.warning` 就是这一支）—— 需要的是"文书必须归属一个项目"的产品规则，而不是猜一个键；(b) `ReportDraftSkill` 被 `SkillContext(query=…)` 这类内部路径调用时 `project_id`/`container` 均为 None（`app/skills/manager.py:285`、`app/skills/agent.py:44`），没有连接就没有可判的事实，这里不假装判过（`app/skills/audit_skills.py:736-753` 的两条 `return None`）；(c) `GovernmentInvestmentReportSkill`（`app/skills/audit_writing_skills.py:526`，`_execute` 在 :536，动作里给 `download_docx`：595）、(d) `EconomyResponsibilityReportSkill`（:626/:636/:711）与 `AuditNoticeAndReferralSkill`（:720/:730/:811）—— 这三个技能从 `context.metadata` 里的**调用方自报文本**（`issues`/`project_name`/`audited_unit`/`doc_number`）套模板出"审计报告/经济责任审计报告/审计通知书与移送处理书"，**整个技能体里一次都没有出现 `project_id`**（`grep -n "project_id" app/skills/audit_writing_skills.py` = 0 命中），所以既没有句柄可校验，也没有可归因的项目；本轮**没有**改这三个文件（不在允许改动清单里），也没有假装它们已被覆盖。真正的解是评审说的那一条：**按证据/底稿建门禁**（文书正文引用 `audit_findings`/已人工确认证据，N52 的第一笔账），以及把"哪类文书必须归属一个项目"写成产品规则；两者都属 Phase 2。另注：技能通道里拒绝的 HTTP 形状是 200 + `success=false` + `error=门禁消息`（`app/skills/base.py:250-256` 把技能异常收成 `SkillResult.fail`，而 `app/api/skills.py` 不在本轮允许改动清单里），所以"409 信封"这个契约只在上面 5 条路径里成立 | `app/api/report_v2.py`（三条正式路径 + 模块 docstring 的 (a)(b)(c) 三条局限）、`app/api/bid_review.py:961-1005,1018-1041` 与其模块 docstring 的"文书产出与门禁"段、`app/skills/audit_skills.py:671-…`（`_PROCESS_DOC_TYPES`、`_gate_refusal`）、`app/skills/audit_writing_skills.py:526,626,720`（三个未接门禁的技能）、`app/skills/base.py:233-256`（技能异常收成 fail）、`tests/test_report_approval_gate.py`（`::test_bid_review_report_production_is_gated_for_a_known_project`、`::test_bid_review_report_refuses_a_handle_that_is_not_a_project`、`::test_bid_review_report_without_project_context_still_works`、`::test_report_draft_skill_is_gated_when_it_names_a_project`、`::test_report_draft_skill_keeps_draft_and_workpaper_documents_open`、`::test_report_draft_skill_without_project_context_still_works`）、`frontend/src/modules/bid-review/pages/Reports.tsx:215`（表单里 `project_id` 是必填项） | ⏳ 部分闭合（修复轮 2）：5 条路径已接、4 条仍在门外且逐条写明原因。(i) 按证据/底稿的门禁、(ii) `audit_writing_skills` 那三个技能的项目归属、(iii) 技能通道的 HTTP 状态码形状统一，都是 Phase 2 |

| N56 | **正式文书里的风险等级曾经是按 `status` 猜的**：`generate_from_project` 组装 issue 时写 `"severity": _severity_from_status(ev["status"])`，完全不看证据自己的 `severity` 字段（`evidences.severity` 是 `String(20)` 可空列，`app/infrastructure/models.py:69`）。后果不是"少一个字段"而是**低估风险**：Task 5 评审实测，一条 `severity="重大"` 的证据在生成的报告正文里被印成 `[LOW]`、`high_severity_count=0`，摘要也跟着算错 —— 一份对外文书把重大问题写成低风险，比没有门禁更危险，因为它读起来像已经权衡过 | `app/services/report_generation_service.py:611`（修复前）、`_severity_from_status` 定义在 `:721` | ✅ 已修（Phase 1 Task 5 修复轮 2b / FIX2-7）：severity 有值就走 Task 5 修复轮 1 那份唯一词表 `finding_service.normalize_severity()`（重大/严重/高/high → high），**没给值才**退回按 `status` 推断，旧形状不变；没有新增第四种方言。三条用例钉住：`重大` → high 且计入 `high_severity_count` 与摘要、缺席时仍按 status 推断、`status=draft` 但 `severity=high` 必须以 severity 为准（`tests/test_report_approval_gate.py::test_report_severity_*`）。残余：**文书正文仍不引用 `audit_findings`**，本报告修的是"证据行自己的严重度读对了"，门禁与文书读两套事实这件事仍是 N52/N55 的第一笔账 |
| N57 | **三处"测试/工具自己"的坑，都会把绿读成对**（Task 4 复审顺带挖出来，都不是业务缺陷）：(a) `app/main.py:542` 在**模块级**执行 `create_app()`，而其中的 `setup_logging()`（`app/core/logging.py:242-244`）会摘掉**所有** root handler —— 任何在测试体里才导入 `app.main` 的用例，其 `caplog` 断言会静默捕不到东西；本轮之所以没被坑到，是因为链测试全部是**正向断言**（捕不到就红），但这属于运气不属于设计；(b) `scripts/verify_audit_chain.py` 这类只读合规工具（以及任何在没有 `DEFAULT_ADMIN_PASSWORD` 的 shell 里实例化 `Settings()` 的路径）会**重写** gitignored 的开发产物 `data/.generated_admin_password` —— 一个"校验一下链"的命令顺手改了本机口令文件，`data/.secret_key` 不受影响所以链没被重签，但这不是只读；(c) `tests/test_sync_tasks_real.py` 自带 `client` fixture 直接 `TestClient(app)`，**不请求** `isolated_settings`，因此它跑在 `.env` 指向的开发库上（还顺手用 `dependency_overrides` 绕过鉴权）—— 同一目录里 `tests/conftest.py:108` 的 `client` 才是隔离的那个 | `app/main.py:542`、`app/core/logging.py:242-244`、`app/core/config.py:437-452`、`scripts/verify_audit_chain.py`、`tests/test_sync_tasks_real.py:11-27` | ⏳ (a) 待修：`setup_logging()` 不该在模块导入期摘掉别人的 handler（改成可重入/仅追加，或把 `create_app()` 从模块级挪进工厂函数），修完全仓 `caplog` 类断言才可信；(b) 待修：`Settings` 的"缺省即生成"副作用应有边界（工具类进程显式跳过），或至少在写文件前说明；(c) 本轮只把 `from app.main import app` 从模块级挪进 fixture（`tests/test_sync_tasks_real.py:18-27`，避免 `ENV=production` 机器上 collection 期被 Task 5 的 R7 守卫打挂整个会话），**隔离问题没动** —— 它需要该文件改用 `isolated_settings`，属 Phase 2 测试基建造价。`tests/test_database_init_mode.py` 的 `_env_file=None` 已在本轮补上（N38 的一小笔） |

### 角色分级（2026-10-17，P1-3 的第一步）


`app/core/permissions.py` 里本来就有完整的 `Resource × Action → 角色` 矩阵（含 `auditor`/`reviewer`/`guest`），但**全仓 0 处引用**，实际鉴权只有一句 `role in (admin, superadmin)`。本轮把矩阵接上，而不是再写第四套授权逻辑：

- `Resource` 增加 `DATA`，补 5 行分级：查询/导数允许 `auditor`，删数据集只给 admin。
- 接入点：`/sql/execute`→`DATA/EXECUTE`、`/export/{table}`→`DATA/EXPORT`、`/database/connect`→`SYSTEM/EXECUTE`；`dbconn` 四个端点→`SYSTEM/READ` 或 `SYSTEM/EXECUTE`；`backup` 的 restore/delete→`SYSTEM/UPDATE`；`knowledge` 的 bulk-delete→`KNOWLEDGE/DELETE`。
- 分级理由写进矩阵注释：审计员天天要用分析工作台，压到 admin 会挡掉正常业务；而注册外部数据库连接、删全局知识库属于服务器侧出站与数据生命周期，留给 admin。

⏳ **未完成**：系统里没有任何改角色的入口 —— `register` 硬编码 `role=user`，bootstrap 只建 admin，`auditor`/`reviewer` 今天只能由 DBA 手工置位。要么补一个 admin 用的成员管理端点，要么删掉这些用不上的角色（留着会造成分级已就绪的错觉）。此外 `is_owner_or_admin` / `assert_owner_or_admin` 仍未被任何端点使用，即**数据归属隔离（A 用户看不到 B 用户的项目）尚未真正实现**。

### 本轮新增的回归测试

`tests/test_security_authorization.py`（38 条）覆盖：非 admin 对 N3 端点必须 403；反向确认 admin 未被误伤（不存在的备份返回 404）；`auditor` 可用分析工作台但碰不到备份恢复与外部连接配置；6 种写入型 SQL 即使 admin 也被拒而 `SELECT 1` 可执行；限流逃生口三态（未设 / 仅 env / 生产）；metrics 的 loopback 与 Bearer 两条路径；非生产环境文档可用；权限矩阵分级本身；P1-2 的三条核心回归（降权后旧 token 立刻 403、禁用账号 401、虚构 sub 不再被当合法用户）；以及 N31 那个恒 500 的聚合端点。
---

## 历史重写记录（commit hash 会变）

本仓库在 2026-10-18 做过 3 次 `git filter-repo` 全量重写，**重写前的提交号全部失效**：

1. 清除 `data/.secret_key` 路径 + 替换 `.env.example` 中的两个真值（N7/N27）。
2. 清除 `资源收集/` 语料（N26）。
3. 清除 `venv/` 与 `frontend/node_modules/`（N35）。

含义：任何引用过旧 hash 的地方（PR 链接、笔记、外部工单）都会失效；本地之外若已有克隆需重新获取。改写前的快照仍保留为 `C:\Users\admin\backups\audit-2026-10-17\pre-scrub-full.bundle` 与 `all-refs.bundle`（其中含已作废的旧密钥与语料，属离线归档，不要随仓库一起上传）。

| N35 | 历史中 `venv/` 占 43,622 个对象（68%）、`frontend/node_modules/` 占 16,511 个，来自 3-4 月把虚拟环境提交进仓库的时代；4 月那次 `remove 40706 garbage files` 只把它们从跟踪中删除，blob 一直可达 | `git rev-list --all --objects` | ✅ 已 filter-repo 清除，`.git` 608MB → 193MB |
| N36 | 历史剩余死重量约 270MB：`data/vector_index*/faiss.index`(160MB)、`python-3.12.0-amd64.exe`(25MB)、`data/ait_dataset/*`(88MB)、`data/uvicorn_r101.out`(4.2MB) | 同上 | ⏳ 可选清理。抽样确认 `ait_dataset` 是公开法条文本、日志与备份无真实主体名/密钥，因此属于体积问题而非泄露 |

## 实测基线（2026-10-17 起，重建 .venv 后逐项实测）

| 命令 | 结果 |
|---|---|
| `ruff check app/ tests/` | All checks passed（0） |
| `ruff check scripts/` | 595 errors（不在 CI 检查范围） |
| `ruff format --check app/` | 254/262 文件需重排（未阻断） |
| `mypy app/`（CI 同款参数） | 修复前 352 errors / 74 files → 修复后 **exit 0** |
| `pytest tests/ --collect-only` | 758 项，2.8s |
| `pytest tests/ -m "not slow"` | **790 passed / 0 failed / 6 deselected，358.83s**（含本轮新增的 18 条授权回归）〔**已被取代**：Phase 1 结束时的测量见下文「Phase 1 重测」〕 |
| `python scripts/check_type_debt.py` | 606/2856 (21.2%) |
| `alembic upgrade head`（全新空库） | 13 张表 + 44 个 `ix_*` 索引，stamp 落在 head；`ENV=production` 下应用启动、`/readyz` `/api/v1/projects` `/api/v1/knowledge/items` 均 200〔**表数已过期**：那是 2026-10-17 的 head，Phase 1 加了 `audit_findings`/`audit_events` 之后见下文「Phase 1 重测」〕 |
| `alembic downgrade base`（同一库） | exit 0，库内只剩 `alembic_version`；再次 `upgrade head` 恢复 13 张表。注：autogenerate 生成的 downgrade 是"逐条 drop_index + drop_table"，实测会抛 `no such index: ix_reports_status`（索引已随表删除），已改为按建表反序 drop_table |
| `alembic check`（同上库） | exit 0，No new upgrade operations detected |
| `tsc --noEmit`（frontend） | 通过；`vitest run` 16 failed / 55 passed / 1 skipped |

### Phase 1 重测（2026-10-18/10-19，`92b06b6` 与批 1 之后）

上一小节是 2026-10-17 的快照，**保留不改**（它是那一轮测量的原始记录）；本节是 Phase 1
把结论落库、把链落库之后同一批命令的重测值，给 CI 与评审当基线用。

| 命令 | 结果 | 来源 |
|---|---|---|
| `pytest tests/ -m "not slow"` | `92b06b6`（Phase 1 终审入口）实测 **1035 passed / 0 failed / 7 deselected**，两次独立运行 543.6s / 543.5s 一致 | 验收复核 #1 与 `progress.md` 基线，两份独立测量 |
| 同上（批 1 之后） | 见本表末尾的批 1 实测行 | 批 1 收尾时实测 |
| `ruff check app/ tests/ alembic/` | All checks passed（exit 0）。范围与 CI 一致（`.github/workflows/main-ci.yml:59` 就是这三项），上一小节那行只记了 `app/ tests/` | 验收复核 #2 + 批 1 实测 |
| `mypy app/ --ignore-missing-imports` | exit 0（269 个源文件，仍有 `annotation-unchecked` 提示） | 验收复核 #2 |
| `alembic upgrade head`（全新空库，指向本机 scratch 目录下的一个临时 sqlite 文件；重跑方法：`DATABASE_URL="sqlite+aiosqlite:///<临时路径>/probe.db" .venv/Scripts/python.exe -X utf8 -m alembic upgrade head`，再用 `sqlite3` 读 `sqlite_master`。**该库不在仓库里**，所以这里给的是命令而不是路径） | **15 张域表**（含新增的 `audit_findings`、`audit_events`）+ `alembic_version` + SQLite 自管的 `sqlite_sequence`，53 个 `ix_*` 索引；head = `2026_10_18_audit_events_chain` | 批 1 本机实测（`sqlite3` 直读 `sqlite_master`） |
| `python scripts/verify_audit_chain.py` 四态 | `0` 有留痕且完整 / `1` 断链（点名 seq）/ `2` 没法校验（缺表等）/ `3` 空表（`--allow-empty` → `0`）；批 1 起 `1` 还包含"整表删空后重写"（`reason=chain_head_not_first`） | `tests/test_audit_chain.py` 的 CLI 用例 + 批 1 实测 |

---

## 修复顺序建议

1. ~~推送前置~~ ✅ 已完成：密钥（历史清除 + 签名密钥轮换，旧 token 全失效）、`资源收集/` 语料（移出 git + 历史清除 + 双设备副本）。另已把 `venv/`(43,622 对象) 与 `frontend/node_modules/`(16,511) 从历史清除：`.git` **608MB → 193MB**，历史对象 **64,386 → 4,149**，101 个提交完整。推送前的暴露面复扫结论：历史里**没有** `.db`；剩余 17 个可疑 blob（uvicorn/server 日志、`data/test_backups/*.gz`、`app/uploads/*_test.txt`、`logs/*.log`）扫描真实主体名与密钥模式**全部 0 命中**（那两个 .gz 只是 1.2KB 的空测试库）。剩下的 193MB 主要是死重量：`data/vector_index*/faiss.index` 约 160MB、`python-3.12.0-amd64.exe` 25MB、`data/ait_dataset/*` 88MB（抽样内容为公开法条文本，非隐私）；如需再瘦身，可再做一次 filter-repo（代价：又改写全部 hash）。
2. ~~安全 N1–N4~~ ✅ 2026-10-17 已完成（含 38 条回归测试）。下一步做 **P1 剩余**：审计哈希链真正接入写入路径并落库、`get_current_user` 改查库校验 `is_active`/role（否则降权后 token 在窗口内仍保权）、把 `require_admin` 覆盖率从约 13% 按风险分级提升。
3. **N12/N13 生产 schema**：生成真实 alembic baseline（现 4 个迁移 `create_table` 数为 0，而 production 禁 `create_all` → 新库无表），entrypoint 去掉 `|| echo` 并加迁移锁。
4. **N15/N16 业务可信度**：重建向量索引、embedding/检索失败改为显式报错、禁止生产降级 mock、输出标注真实 provenance。
5. **P2-1 事件循环**：`document_service` 走 `asyncio.to_thread` 或独立 worker，`workers` 依 `settings.is_sqlite` 决定。
6. **文档校正**：`.planning/STATE.md` 的"工程化生产就绪"与 41 条 `file:///e:/audit` 死链、README 性能表旧数据、版本号三处漂移。
7. **P3 仓库瘦身**：`.worktrees/`(1.24GB)、`models/`(1.22GB)、`backups/`、`logs/` 等本地清理；死代码 57 模块 / 11,090 行；`audit_models/*.joblib` 是否留库待议。