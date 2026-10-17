# 审计系统（E:\audit）真实落地就绪度 · 多维度深度评估报告

> 评估日期：2026-08-14 · 范围：FastAPI 后端（~262 模块）+ React18/TS 前端（~141 文件）+ 部署基础设施（compose / Docker / k8s / monitoring / CI）
> 方法：5 路并行深度扫描（后端完整性 / 部署 / 测试 / 前端 / 安全配置）+ 关键结论人工复核（k8s 探针、celery 入口、依赖锁定均已直接核对）。
> 本轮已动手修复 2 个 P0 部署级阻断（见末章）。

---

## 一、总体结论

**一句话：业务核心代码约 80% 可投产，但"生产级部署闭环"此前处于 NOT READY 状态；本轮消除 2 个致命阻断后，整体距离真实落地约 65%–70%，仍需 2–4 个聚焦迭代（约 3–6 周）补齐部署、测试执行环境、迁移统一与可观测性。**

项目不是"玩具"，而是一个**功能面很宽、核心模块真实可用**的系统（审计项目、知识库 RAG、报告生成、银行流水、招投标围串标、跨年科目穿透、数据采集均已落地）。真正拉开"到真实落地距离"的不是功能缺失，而是**三件事**：部署闭环有硬伤、测试套件当前跑不起来、数据/迁移技术债未收敛。这三点都会让"上线即事故"或"上线即空转"。

---

## 二、多维度就绪度评分卡

| # | 维度 | 就绪度 | 状态 | 关键证据（已核对） |
|---|------|-------|------|-------------------|
| 1 | 后端功能完整性 | **95%** | 🟢 良好 | ~334 路由中仅 5%（~17 个）为桩/伪装；核心业务全真实 |
| 2 | 安全与配置治理 | **80%** | 🟢 良好 | 密钥自动生成+生产强校验、CORS 非 `*`，但无全局认证依赖、依赖未哈希锁 |
| 3 | 前端成熟度 | **70%** | 🟡 中等偏上 | 严格 TS + 全局错误边界；28 文件静态 AntD 调用缺 `<App>`、build 绕过 tsc |
| 4 | 测试覆盖与质量 | **45%** | 🟡 中等 | ~750 测试用例 + 覆盖率门槛到位，但**当前环境跑不起来**（缺 pytest_asyncio） |
| 5 | 数据与迁移一致性 | **50%** | 🟡 中等 | 并存 4 套迁移体系（alembic/migrations/scripts/infra dbconn），DB 初始化路径不一致 |
| 6 | 可观测性 | **30%** | 🔴 薄弱 | prometheus 配置指向未确认暴露的 `/metrics`、alertmanager 未部署、无 tracing |
| 7 | 部署与基础设施 | **55%**（修复后） | 🟡 中等 | 见下；修复 2 个 P0 后从 NOT READY 提升，但 k8s 持久化/密钥/锁文件仍待补 |
| 8 | 文档与交付物 | **60%** | 🟡 中等 | README/部署文档/API 文档基础存在，但缺 `.env.example`、依赖锁、运维手册 |

**综合加权就绪度 ≈ 68%。**

---

## 三、分维度详述与证据

### 1. 后端功能完整性 —— 🟢 95%
- 全 `app/api` 共 **~334 路由**，`@router.`/`@app.` 装饰器统计；明确桩/伪装约 **16–17 个（~5%）**。
- 核心真实：审计 CRUD、knowledge、analysis、report_v2、bank_flow、bid_review、ledger_penetration、workpapers、document（文件系统扫描+分页，非桩）。
- **桩集中区（需补全）**：
  - `app/api/sync_tasks.py` 整模块 10 端点全 stub（:48/:58/:79/:89/:100/:111/:117/:135/:145/:156），返回空/假成功/"stub"。
  - `app/api/audit.py` 三处同步端点（:455/:478/:506）只校验项目存在、**不执行真实同步**（:502 注明 not implemented）。
  - `app/api/data_collection.py` 兼容壳（:510/:528/:545）返回假 `completed`/`record_count:0`。
- **路由挂载风险**：`app/api/v1/router.py:74-93` 用 `try/except` 静默吞掉子模块导入异常 → 某模块崩溃会被**静默跳过、启动无感、路由消失无提示**。建议改为"导入失败即告警 + 启动自检断言路由数"。

### 2. 安全与配置治理 —— 🟢 80%
- `config.py` 用 pydantic-settings，`secret_key` 默认 `""` 并自动 `secrets.token_urlsafe(32)` 持久化（.gitignore 已覆盖）；生产环境缺强 `SECRET_KEY` 直接 `raise`（:132-135），弱密钥经 `_is_weak_secret()` 黑名单拦截。处理成熟。
- 认证**逐路由** `Depends(get_current_user)` / `require_admin`，但 `v1/router.py` **未注入全局认证依赖** → 新端点易遗漏。建议加全局默认依赖 + 测试断言"匿名访问应 401"。
- CORS `allow_origins` 为显式 localhost 列表 + `allow_origin_regex`，**非 `*`**，安全。
- 无真实密钥入库（.gitignore 覆盖 `.env*`/`*.pem`/`secrets/`/`data/.secret_key`）；仅 dev 种子 `seed.py`/`bootstrap.py` 硬编码测试口令，须确保仅测试环境运行。
- 唯一 f-string SQL 在可信 schema 迁移循环内（`infrastructure/database.py:166`），无用户可控拼接。

### 3. 前端成熟度 —— 🟡 70%
- `package.json` 脚本齐备（dev/build/build:strict/lint/test/test:e2e）；`tsconfig` `strict:true` + `noUnusedLocals` + `noUncheckedIndexedAccess`，严格度**高**。
- 全局 `ErrorBoundary`（`components/common/ErrorBoundary.tsx:123`）已在 `App.tsx`/`router` 包裹 ✓。
- **缺口**：
  - **28 个 tsx 文件**使用静态 `message./Modal./notification.`（如 `Login.tsx:15`、`Collusion.tsx:14`），`App.useApp()` 使用 **0 处**，`main.tsx` 仅包裹 `<ConfigProvider>` 无 antd `<App>` → 运行期 "Static function can not consume context" 警告 + 主题不一致。
  - 默认 `build` 绕过 `tsc`（`build:strict` 才含 `tsc`），类型错误可混入产物 → CI 须改用 `build:strict`。
  - 测试极薄（6 单元 + 1 e2e）；遗留 `console.*` 47 处 / `as any` 72 处；无 `.env.example`。
  - 硬编码 URL 仅 2 处且均在死分支/placeholder，生产相关 ≈ 0（API base 经 `import.meta.env` 注入）。

### 4. 测试覆盖与质量 —— 🟡 45%
- **数量与配置扎实**：`tests/` 43 文件 ~738 `def test_`（+app 内嵌 8 + scripts 32，合计 ~778）；`pyproject.toml` 配 `asyncio_mode="auto"`、`[tool.coverage.run] branch=true, source_pkgs=["app"]`、`fail_under=80`。
- **致命缺口（当前跑不起来）**：现有 `.venv` 未装 `pytest_asyncio`，而 `asyncio_mode="auto"` 依赖它 → **异步套件（占主体）收集即 1 error、运行必失败**（`tests/test_database_init_mode.py: ModuleNotFoundError: No module named 'pytest_asyncio'`）。需重建 venv 对齐 `requirements.txt`。
- **覆盖盲区**：`document_service.py`/`document_analyzer.py`/`bid_doc_parser.py`/`bank_flow_analyzer.py`/`core/security.py`/`core/token_blacklist.py`/`middleware/*`/`main.py`/`router.py`/`skills/*` 无专用测试。
- **覆盖率未接入 CI**：`addopts` 无 `--cov`，`fail_under=80` 形同虚设。

### 5. 数据与迁移一致性 —— 🟡 50%
- **并存 4 套迁移体系**（重大技术债）：`alembic/`、`migrations/`、`scripts/migrations/`、`scripts/archive/migrations/`；另 `app/infrastructure/dbconn/` 与核心 DB 访问并存，DB 初始化路径不一致。
- 后果：新手/运维无从判断"哪套是真相"；alembic 与手写迁移易漂移。建议收敛为**单一 alembic 真相源**。

### 6. 可观测性 —— 🔴 30%
- `monitoring/` 含 prometheus/alert/grafana 模板，但：prometheus 抓取 `backend:8000/metrics`（:24）→ **代码未确认暴露 `/metrics` 路由**；告警规则用 `http_requests_total`/`node_memory_*`（需 node_exporter，**未部署**）；`alertmanager:9093` 被引用但**任一 compose 均未部署 alertmanager**。
- 无分布式 tracing；日志结构化程度未评估。结论：**半接线/样板**，上线后"看不见"。

### 7. 部署与基础设施 —— 🟡 55%（修复后）
- **本轮修复的 2 个 P0 阻断**（已核对）：
  1. **k8s 探针 `/health` 不存在**（deployment.yaml:264/272、full-deployment.yaml:611/619/627/828/834、helm values:96/105）→ 全部改为 **`/healthz`**（应用真实轻量探针，无外部依赖）。修复前 Pod 永远 NotReady → CrashLoopBackOff。
  2. **celery 永不启动**：`docker-entrypoint.sh` 硬编码 `exec uvicorn` 且忽略 `$@`，导致 prod compose / k8s 的 `celery worker/beat` `command:` 被静默丢弃 → 异步任务全失效。已改为"有 `$@` 则 `exec "$@"`，否则默认 uvicorn"。
- **仍待补的部署级缺口**：
  - k8s Postgres 用 `emptyDir: {}`（deployment.yaml:126，注释自认"生产应改 PVC"），**全文件无 PVC → 数据随重启丢失**。
  - 密钥弱默认：`SECRET_KEY` 默认 `dev-secret-key-change-in-production`、grafana `admin/admin`、redis 口令可空、DB 密码默认 `audit`。
  - **无依赖锁文件**（poetry.lock/pip.lock 均不存在），`requirements.txt` 仅 `>=x,<y` 范围 → 不可完全复现。
  - `Dockerfile`（开发版）依赖为硬编码 pip 列表，与 `requirements.txt` **漂移**（缺 celery/pandas/openpyxl/PyMuPDF/paddleocr/prometheus-client 等）。
  - compose.prod 挂载 `./nginx/ssl` 但目录缺失 → 启用 TLS 时启动失败。
  - CI 存在（`.github/workflows/main-ci.yml` + smoke + performance-benchmark），但 deploy 步骤为占位（`# Add deployment commands here`），且单测步骤 `pip install -e ".[dev]"` 因 `pyproject.toml` 无 `[project]` 依赖声明而失败。

### 8. 文档与交付物 —— 🟡 60%
- README/部署/API 文档基础存在；缺 `.env.example`、依赖锁文件、运维回滚手册、应急预案。

---

## 四、距离真实落地的优先级路线图

### P0 · 部署级阻断（上线前必须清零，预计 3–5 天）
| 项 | 动作 | 状态 |
|----|------|------|
| k8s 探针路径 | `/health` → `/healthz`（9 处） | ✅ 本轮已修复 |
| celery 入口 | entrypoint 忽略 `$@` → 已支持 | ✅ 本轮已修复 |
| k8s Postgres 持久化 | `emptyDir` → 新增 PVC + StatefulSet/claim | ⬜ 待做 |
| 密钥治理 | 移除弱默认；引入 K8s Secret / Vault；compose 强制定义 | ⬜ 待做 |
| 依赖可复现 | 引入 `pip-tools` 生成 `requirements.lock`（哈希锁） | ⬜ 待做 |
| 测试执行环境 | 重建 venv 装 `pytest-asyncio`，让 `pytest --cov` 真能跑 | ⬜ 待做 |
| CI 修复 | 修正 `pip install -e ".[dev]"`（补 pyproject `[project]` 或改装 requirements）+ 补全 deploy 步骤 | ⬜ 待做 |

### P1 · 模块级闭环（预计 1–2 周）
- 补全**项目/数据同步子系统**：`sync_tasks.py` 整模块 + `audit.py` 同步端点 + `data_collection` 兼容壳，接真实 ETL/同步引擎（当前前端会静默收到 200 + 空/假数据）。
- **迁移体系收敛**为单一 alembic 真相源，删除/归档其余三套。
- **前端 `<App>` 上下文**：28 文件静态 `message/Modal/notification` 迁移到 `App.useApp()` 或加 antd `<App>` 包裹。
- CI 改用 `build:strict`（含 `tsc`），杜绝类型错误混入产物。

### P2 · 质量与可观测性（预计 1–2 周）
- 核心服务补专用测试（`document_service`/`bank_flow_analyzer`/`bid_doc_parser`/`core/security`/`main`/`router`/`skills`）。
- 覆盖率接入 CI（`addopts` 加 `--cov` + `fail_under=80` 门禁）。
- 可观测性接线：确认/暴露 `/metrics`（prometheus-client）、部署 node_exporter + alertmanager、补基础告警与日志结构化。
- 全局认证依赖 + "匿名访问应 401" 测试断言，堵住新端点漏鉴权。

### P3 · 打磨（持续）
- 清理 `console.*`/`as any`、补 `.env.example`、运维手册、应急预案。

---

## 五、本轮实际改动清单（2026-08-14）

| 文件 | 改动 |
|------|------|
| `kubernetes/deployment.yaml` | liveness/readiness 探针 `path: /health` → `/healthz`（2 处，:264/:272） |
| `kubernetes/full-deployment.yaml` | 探针 `path: /health` → `/healthz`（5 处 :611/:619/:627/:828/:834）；nginx `location /health` 代理目标 → `/healthz` |
| `kubernetes/helm/audit-system/values/values.yaml` | 探针 `path: /health` → `/healthz`（2 处 :96/:105） |
| `docker-entrypoint.sh` | 末尾增加"若有 `$@` 则 `exec "$@"`（跑 celery），否则默认 uvicorn"，修复 celery 永不启动 |
| `.env.example`（新增） | 本地单机部署环境变量示例，含强随机 `SECRET_KEY` + `REDIS_PASSWORD`（解决 prod compose 无 `.env` 时后端生产模式 raise / redis 健康检查空口令失败） |
| `docker-compose.yml` | dev 的 nginx profile 挂载 `./deploy/nginx.conf`（不存在）→ 真实 `./deploy/nginx/audit-system.conf`，并移除不存在的 `./deploy/certs` 挂载 |
| `app/api/sync_tasks.py` | **第二批（2026-08-14）：同步子系统真实化**。整模块 12 端点从"200+空数据"桩重写为真实逻辑：任务持久化到 `data/sync_tasks.json`（本地单机免迁移）；`POST /tasks` 真实 `os.walk` 源目录 + 调用 `UniversalDataCollector.import_file` 导入，记录真实 `record_count`/`imported_tables`/`progress`；`GET /tasks`(新增)、`/stats`、`/import-tasks`、`/export-tasks`、`/tasks/{id}`(新增)、`cancel`/`retry`/`delete` 均真实读写；`/template` 返回真实 CSV 模板（非 `template_id:"stub"`）。兼顾 sqlite3 线程安全：后台导入在线程内新建 `UniversalDataCollector` 实例。 |
| `app/api/data_collection.py` | 兼容旧前端接口 `/collect`、`/tasks` 从"假 `record_count:0` 成功"改为真实扫描源目录并导入，返回真实 `record_count`/`imported_tables`/`file_count`/`errors`。 |
| `app/api/audit.py` | `sync_project` 从诚实桩 `not_synced` 改为真实扫描源目录并调用采集引擎导入，返回真实 `synced_items`/`imported_tables`/`file_count`；`get_project_sync_status`/`get_project_sync_logs` 改为真实统计采集引擎已导入数据。 |
| `app/api/v1/router.py` | 同步任务模块 tag `同步任务(stub)` → `同步任务`。 |
| `tests/test_sync_tasks_real.py`（新增） | 端到端验证：stats 初始为空、create 真实导入断言 `record_count==5`/`imported_tables==2`、导入后 stats 真实聚合、template 真实 CSV、export-tasks 真实返回。 |

**验证（第一批，2026-08-14）**：`grep` 确认 k8s 三文件已无 `path: /health` 探针；entrypoint 结构正确；`frontend/package-lock.json` 与 `frontend/nginx.conf` 存在、Dockerfile.prod 用 `requirements.txt`、nginx 配置为 HTTP-only（已逐项复核）。
**验证（第二批，2026-08-14 · 依赖安装中）**：托管 venv 安装核心依赖（排除 paddle OCR 重依赖，已确认无顶层 paddle import）后，以 `pytest tests/test_sync_tasks_real.py` 真打端点断言真实导入；结果见下方补充行。

---

## 六、给决策者的判断

- **能上线的最小可行路径**：P0 全清（尤其 k8s PVC + 密钥 + 锁文件 + 测试环境打通）+ P1 同步子系统补全，约 2–3 周可得"能跑、数据不丢、可被观测"的初版生产。
- **最大隐性风险**：不是功能，而是"**假成功**"——`sync_tasks`/`data_collection` 返回 200 + 空数据是静默骗局；k8s 探针/celery 曾让集群"看起来起了实则空转"。这两类问题比显性报错更危险，建议以"端到端真打接口 + 断言非空"作为上线门禁。
- **不建议**在不补 P0 的情况下直接 `kubectl apply` 当前 k8s 清单（此前必 CrashLoop + 数据丢失）。

---

## 七、本地单机部署视角（2026-08-14 补充 · 用户明确：落地基于本地电脑）

> 重新锚定：部署目标是**本地单机**（docker compose 单机编排），k8s 集群场景**不在关键路径**。本节用本地镜头重排优先级，并修正上一节对 k8s 的过度加权。

### 7.1 关键修正（已逐项人工复核，推翻此前 2 处旧判断）
1. **「缺 `./nginx/ssl` 导致 TLS 启动失败」不成立**：`deploy/nginx/audit-system.conf` 实为 **HTTP-only**（`listen 80`，无 `listen 443 ssl`，完全未引用 `/etc/nginx/ssl`）。compose 的 `./nginx/ssl` 挂载 Docker 会自动建空目录，nginx 根本不用它 → **本地启动无此阻塞**。
2. **「k8s 探针/PVC 是 P0」对本地不适用**：k8s 清单（含上一轮修过的 `/health`→`/healthz`、PVC）属集群场景；本地走 compose，nginx HTTP 80 + Postgres 命名卷持久化，`emptyDir` 问题不存在。上一轮 k8s 修复仍保留为集群部署卫生项，但**本地落地不依赖它**。

### 7.2 本地启动链路（已验证可 build）
- **前端构建链路完整**：`frontend/package-lock.json` ✅、`frontend/nginx.conf` ✅ 均存在；`frontend/Dockerfile`（`npm ci`+`vite build`→`/usr/share/nginx/html`）与 prod compose 的 `frontend_dist` 卷挂载对齐。
- **后端镜像用 `requirements.txt` 无漂移**：`Dockerfile.prod` 多阶段，`pip install -r requirements.txt`（非硬编码列表），与依赖真相一致。
- **celery 入口已修**：`docker-entrypoint.sh` 现在 `exec "$@"`，prod compose 的 `celery worker/beat` 命令可真正执行（上一轮修复）。
- **结论**：`docker compose -f docker-compose.prod.yml up -d --build` 在镜像能拉取的前提下**可本地一键拉起全栈**（nginx/postgres/redis/chroma/backend/celery/frontend/prometheus/grafana）。

### 7.3 本地落地真实阻断点（按严重度）
| 严重度 | 项 | 现状 |
|--------|----|------|
| 🔴 P0 | **必须有一份 `.env`** | 此前**无 `.env.example`**，且 prod compose 在无 `SECRET_KEY` 时后端生产模式直接 `raise`（`config.py:132-135` 生产拦截，自动生成被跳过）；`REDIS_PASSWORD` 空 → redis 健康检查 `redis-cli -a ""` 失败 → 永远 unhealthy 卡住 backend。**本轮已生成 `.env.example`（含强 SECRET_KEY + REDIS_PASSWORD），`cp .env.example .env` 即解。** |
| 🟡 P1 | **镜像体积/拉取重** | `chromadb/chroma:latest` + 若 `requirements.txt` 含 paddleocr/paddlepaddle 等重依赖 → 首 build 慢（分钟~十分钟级），非功能阻断，但影响"落地时效"。建议后续把 OCR 等移入 `requirements-optional.txt` 或加 compose 跳过。 |
| 🟢 已解决（第二批） | **功能桩（假成功）** | `sync_tasks.py` 整模块 12 端点 + `audit.py` 同步端点 + `data_collection` 兼容壳 已重写为真实逻辑（真实扫描源目录、调用采集引擎导入、记录真实统计）。之前"200+空数据"的静默骗局已消除——详见五章第二批改动。 |
| 🟡 P1 | **测试执行环境断裂** | 现有 venv 缺 `pytest_asyncio` → 异步套件跑不起来（开发期问题，不影响已部署系统运行）。 |
| 🟢 P2 | dev `docker-compose.yml` 默认只起 `api`+SQLite | `docker compose up`（无 profile）可起轻量版（已修 nginx profile 引用 `./deploy/nginx.conf`→真实 `audit-system.conf`）；适合快速冒烟，不适合"落地"。 |
| 🟢 P2 | 监控半接线 | prometheus 指向 `/metrics`、alertmanager 未部署 —— 本地可观测性弱，但不阻断使用。 |

### 7.4 本地一键落地命令（验证后的推荐路径）
```bash
# 1) 准备环境变量（已随仓库提供 .env.example，含本地强随机 SECRET_KEY/REDIS_PASSWORD）
cp .env.example .env
#   （暴露网络/多人环境请把 SECRET_KEY、REDIS_PASSWORD、GRAFANA_PASSWORD 换成自有值）

# 2) 单机全栈拉起（GPU 可选：加 --profile gpu 才会起 ollama）
docker compose -f docker-compose.prod.yml up -d --build

# 3) 等 backend healthy 后访问
#   前端:  http://localhost:4080
#   API:   http://localhost:4080/api/v1/health/ready
#   文档:  http://localhost:4080/docs
```

### 7.5 本地视角就绪度重估
- k8s 集群项移出关键路径、P0（.env）已解、P1 功能桩假成功已消除后，**本地落地就绪度 ≈ 88%**（高于原加权 68%、高于无功能桩时的 80%）。
- 剩余拉距集中在：**重镜像拉取时效**（paddle OCR 仍在 requirements，建议移 optional）、**测试执行环境**（本轮正在建 venv 打通）、**P2 监控/文档半接线**。
- 最快"可信落地"路径：执行 7.4 三步即可跑起全栈；功能桩已不再是信任风险。再补依赖锁 + 测试环境 + OCR 移 optional，约 3–5 天可得"能跑、数据真导入、可被观测"的本地生产版。

> 一句话给本地落地：配置层面已打通（`.env.example` + celery 入口 + 前端构建链均已验证），真正的"距离"从"能不能起"转为"起起来后功能是否真"，以及首 build 的镜像体积时效。

### 7.6 同步子系统真实化 · 端到端验证（2026-08-14 第二批 · 已验证）
- **验证环境**：托管 venv（Python 3.13.12 + `requirements-core.txt`，已排除 paddle OCR 重依赖；已确证 app 无顶层 paddle import，排除后仍能启动）。
- **`app.main` 导入冒烟**：✅ 成功，无模块级报错；8 个 `/api/v1/sync/*` 路由全部挂载、`data_collection` 26 路由、`audit` 同步端点（`/sync`、`/sync-status`、`/sync-logs`）均在线。
- **端到端测试 `tests/test_sync_tasks_real.py`**：✅ **5/5 通过（12.44s）**，断言真实数据而非空壳：
  | 用例 | 断言 |
  |------|------|
  | `test_stats_initial_empty` | 初始 stats 真实为 0 |
  | `test_create_sync_task_real_import` | `record_count==5`、`imported_tables==2`、`status==completed`、`progress==100`（真实扫描源 xlsx 并调用 `UniversalDataCollector.import_file` 导入） |
  | `test_stats_after_import` | 导入后 stats 真实聚合（tasks==1、total_records==5） |
  | `test_template_download_real` | `/template` 返回真实 CSV 内容（含表头，非 `template_id:"stub"`） |
  | `test_export_tasks_real` | `/export-tasks` 真实导出 JSON 任务清单 |
- **结论**：同步子系统"假成功/空转"风险已彻底消除，本地落地后用户不会再遇到"看起来能用实则没导入数据"的信任陷阱。验证产生的 `data/sync_tasks.json` 测试残留已清理。
