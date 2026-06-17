# e:\audit 重新清点报告（基于工作区实际状态）

> 清点时间：2026-06-17  
> 对比基准：HEAD `6be58c50c`（"fix: lazy-load LLM manager in ModelComparator, add unit test script"）  
> 工作区状态：未提交变更约 1784 条；与 HEAD 严重不一致  
> 评估基线：[`docs/AUDIT_PLATFORM_EVALUATION_ROADMAP.md`](file:///e:/audit/docs/AUDIT_PLATFORM_EVALUATION_ROADMAP.md)（部分失效）

---

## 0. 执行摘要

| 项 | 结论 |
|---|---|
| **总变更数** | `git status --short` 共 **1787 行**（1449 M/D 跟踪变更 + 337 新未跟踪 + 1 A 跟踪） |
| **git diff 统计** | `1449 files changed, 18689 insertions(+), 1233681 deletions(-)` |
| **删除 / 修改 / 新增(跟踪) / 新增(未跟踪)** | **1299 / 150 / 1 / 337** |
| **主要重构方向** | **R0 重构 (2026-06-06) + R8 增强 + R11~R195 系列增量**：将 `app/ai/*`、`app/api/*`（75+ 散点）、`app/database/*`、`app/auth/*` 等历史遗产一次性下沉到 `app/infrastructure/`、`app/services/ai_service.py`、`app/security/`、`app/workflow/`、`app/observability/` 等新顶层包；alembic 演化策略从"1 个 initial migration"改为"性能索引迁移 + 显式全量 bootstrap"；Pydantic Settings 替代 class-based Config；统一 DI 容器入口 |
| **原 QW-1~QW-6 适用性总评** | 计划本身有效（2026-06-17 写入工作区），但 **6 个目标中 4 个已部分或全部被 R0 重构抢跑完成**：QW-1 仓库卫生（.gitignore 已更新、REPO_HYGIENE 文档待写）、QW-2 CI 收敛（main-ci.yml 已加入 frontend-checks）、QW-3 alembic（initial migration 已删，env.py 已重写为 settings+infrastructure 路径）、QW-5 DB 驱动（database.py 已重写为 Database 类） |

---

## 1. 变更全景

### 1.1 数量分布

| 维度 | 数量 | 说明 |
|---|---|---|
| HEAD | `6be58c50c` | "fix: lazy-load LLM manager in ModelComparator, add unit test script" |
| 前次 commit | `862de43a1` | "feat: qwen2.5:3b QLoRA fine-tuning evaluation framework" |
| 共同祖先前的历史 | `ec45be853` "refactor: 删除 app/audit/ 内联至 services/_legacy_audit/, 移除 app/modules/ 和 app/report/ 旧代码" | 显示本仓库近期已多次"大幅删旧" |
| 工作区 M/D 条目 | **1449** | `git diff --name-only` 返回 1449 |
| 工作区 D（仅删除）| **1299** | `git diff --diff-filter=D` 返回 1299 |
| 工作区 M（仅修改）| **150** | `git diff --diff-filter=M` 返回 150 |
| 工作区 A（跟踪内新增）| **1** | 仅 `docs/superpowers/specs/2026-05-15-audit-system-comprehensive-analysis-design.md` |
| 工作区 ??（未跟踪）| **337** | 全部为新文件，未 `git add` |

### 1.2 重点修改文件清单（共 150，按目录统计前 30）

来自 `git diff --name-only --diff-filter=M`：

- **配置/构建/部署根** (16)：`.arts/settings.json`、`.dockerignore`、`.env.example`、`.github/workflows/main-ci.yml`、`.github/workflows/test.yml`、`.gitignore`、`.python-version`、`Dockerfile`、`README.md`、`alembic.ini`、`alembic/env.py`、`alembic/script.py.mako`、`docker-compose.yml`、`docker-compose.prod.yml`、`deploy/deploy-integration.ps1`、`deploy/deploy-production.ps1`、`deploy/init-db.sql`、`deploy/nginx/audit-system.conf`、`pyproject.toml`、`pytest.ini`
- **app/core/** (9)：`__init__.py`、`audit_log.py`、`config.py`、`container.py`、`health.py`、`metrics.py`、`token_blacklist.py`、`app/middleware/__init__.py`、`app/middleware/request_id.py`
- **app/api/** (3)：`__init__.py`、`deps.py`、`knowledge.py`、`v1/router.py`
- **app/knowledge/** (1)：`__init__.py`
- **app/services/** (3)：`__init__.py`、`evidence_service.py`、`knowledge_service.py`
- **app/main.py** (1)
- **frontend/** (~91)：含 `frontend/index.html`、`frontend/package.json`、`frontend/package-lock.json`、`frontend/tsconfig.json`、`frontend/vite.config.ts`、所有 `frontend/src/api/*.ts`、`frontend/src/components/common/*.{tsx,module.css}`、`frontend/src/modules/**/pages/*`、`frontend/src/router/index.tsx`、`frontend/src/stores/*`、`frontend/src/test/setup.ts`、`frontend/src/theme/index.ts`、`frontend/src/types/index.ts`、`frontend/src/utils/errorHandler.ts`、`frontend/src/main.tsx`、`frontend/src/App.tsx`、`frontend/src/index.css`
- **tests/** (4)：`tests/conftest.py`、`tests/test_api.py`、`tests/test_health.py`、`tests/test_performance.py`、`tests/test_security.py`
- **knowledge_base/** (3)：`cases/cases.json`、`methods/methods.json`、`regulations/regulations.json`
- **kubernetes/monitoring/scripts** (10)
- **docs/** (2)：`docs/USER_MANUAL.md`（其它文档未列入 M，属 D）

### 1.3 重点删除文件清单（1299 条，分类抽样）

| 类别 | 代表性删除 |
|---|---|
| **`app/ai/`**（整目录）| `app/ai/__init__.py`、`active_learning.py`、`audit_benchmark.py`、`audit_ner.py`、`behavior_simulator.py`、`cache.py`、`enhanced_ai_learning.py`、`enhanced_service.py`、`exceptions.py`、`human_ai_collaboration.py`、`issue_summarizer.py`、`legal_recommender.py`、`model_comparator.py`、`model_manager.py`、`model_optimization.py`、`optimized_service.py`、`preloader.py`、`queue.py`、`relation_classifier.py`、`report_generator.py`、`scene_analyzer.py`、`self_evolution.py`、`self_learning.py`、`service.py`、`swarm.py`、`task_router.py`、方案文档 `model_optimization_plan.md` |
| **`app/api/ai/`**（整目录）| `app/api/ai/__init__.py`、`benchmark.py`、`issue.py`、`legal.py`、`ner.py`、`relation.py`、`report.py`、`router.py` |
| **`app/api/`**（散点）| `app/api/ai.py`、`app/api/ai_assistant.py`、`app/api/audit_projects_api.py`、`app/api/audit_rules_api.py`、`app/api/auditwen_api.py`、`app/api/backup_restore.py`、`app/api/bank_flow_api.py`、`app/api/bid_review_api.py`、`app/api/cache.py`、`app/api/contract_risk_api*.py`、`app/api/dashboard_api.py`、`app/api/data_collection.py`、`app/api/decorators.py`、`app/api/dl_api.py`、`app/api/document_api*.py`、`app/api/document_generator.py`、`app/api/enhanced_*.py`、`app/api/errors.py`、`app/api/financial_query.py`、`app/api/forensics*.py`、`app/api/gateway.py`、`app/api/health_check.py`、`app/api/importer.py`、`app/api/metrics.py`、`app/api/middleware/auth.py`、`app/api/models.py`、`app/api/monetization.py`、`app/api/optimization_routes.py`、`app/api/output/working_papers/...`、`app/api/project_api.py`、`app/api/rag.py`、`app/api/registrar.py`、`app/api/report_api.py`、`app/api/router.py`、`app/api/routes.py`、`app/api/secure_upload.py`、`app/api/self_learning.py`、`app/api/settings_api.py`、`app/api/startup_status.py`、`app/api/task_api.py`、`app/api/training_data.py`、`app/api/unified_router.py`、`app/api/v1/dependencies.py`、`app/api/v1/endpoints/*.py`（24 个端点）、`app/api/web_search.py`、`app/api/weknora_api.py`、`app/api/working_paper.py` |
| **`app/auth/`**（整目录）| `app/auth/__init__.py`、`jwt.py`、`router.py` |
| **`app/bid_review/`**（整目录）| `main.py`、`core/*.py`、`tests/*.py`、`docs/*.md`、`test_data/*.txt` |
| **`app/contract_risk/`**（整目录）| `core/*.py`、`tests/*.py`、4 个 md 文档 |
| **`app/core/`**（散点）| `api_rewrite_middleware.py`、`audit_prompts.json`、`bootstrap.py`、`cache.py`、`cache_degradation_middleware.py`、`celery_app.py`、`circuit_breaker.py`、`code_structure_optimization.md`、`crypto.py`、`data_processor.py`、`dependencies.py`、`di/container.py`、`dynamic_config.py`、`error_handling.py`、`event_bus.py`、方案文档 4 个 |
| **`app/services/`**（散点）| `app/services/__init__.py`（被替换）、`ai_*`（多个）、`audit*`（多个）、`bank*`、bid_review（多个）、cache、chroma、config_loader、contract*、core/*、cross_encoder、dashboard、data_pipeline、data_quality、db_*、document_*、embedding_service、enhanced_*、enterprise_*、evidence_*（多个）、exception、exporters、external_*、faiss_*、fewshot_*、file_*、financial_*、flow_*、fusion、gateway、glue、graph_*、hashing、health、hybrid、idempotency、index_*、init_*、integration_*、intelligent_*、issue_*、job_*、knowledge_*（多数）、lazy、legal_*、llm_*、local_*、log_*、ml_*、moderation、monitoring、multi_modal、nlp_*、ocr*、ollama_*、optimization_*、page_*、pattern、performance_*、pipeline_*、plugin_*、preprocessor、processor、prompt_*、provider_*、quality_*、rag_*、rbac_*、realtime_*、recovery、regex、registry、repository_*、retry、rlhf、router_*、rule_*、scoring、search_*、security_*、self_*、semantic_*、service_*、settings、skill_*、smart_*、spec_*、sse_*、storage_*、streaming_*、sync_*、task_*、template_engine、training_data*、unified_*、update_propagation、utils/*、vector_*（多个）、version_manager、web_*、weknora_*、workpaper_generator |
| **`app/skills/`**（整目录）| `audit_skills.py`、`base.py`、`manager.py`、`message_bus.py`、`orchestrator.py`、`p0/continual_learning.py`、`p0/domain_adaptation.py` |
| **`app/tasks/`**（整目录）| `audit_tasks.py`、`celery_app.py`、`document_tasks.py`、`index_tasks.py`、`rectification_tasks.py`、`report_tasks.py` |
| **`app/templates/`**、`app/static/`（HTML+CSS+JS 旧前端）| 整目录 + 多个组件 js/css |
| **`app/tools/`**、`app/uploads/`、`app/utils/`（含子包 `vector/`）| 整目录 |
| **`backend/`**（旧后端别名）| `app.py`、`bootstrap.py`、`config/*`、`health/*`、`knowledge/*`、`logging/*`、`utils/*` |
| **`alembic/`** | `alembic/README`、`alembic/versions/63b670db26f1_initial_migration.py`、`alembic/versions/a1b2c3d4e5f6_add_index_status_fields.py` |
| **`tests/`**（散点）| `tests/__init__.py`、`tests/api/*`、`tests/archived/*`（48 个）、`tests/benchmarks/*`、`tests/data/*`、`tests/evaluation/*`、`tests/fixtures/*`、`tests/integration/*`、`tests/knowledge_graph/*`、`tests/performance/*`、`tests/pytest.ini`、`tests/regression_test_cases.py`、`tests/run_comprehensive_tests.py`、`tests/security/*`、`tests/skills/*`、根下 100+ `test_*.py` |
| **`docs/`** | 50+ 旧版报告：`VERSION_4_5_*.md`、`AUDIT_SYSTEM_*`、`ARCHITECTURE_V5_DESIGN.md`、`PROJECT_*`、`PLAN_PHASE0.md` 等；`docs/archive/` 70+ 旧报告；`docs/superpowers/plans/` 6 个旧计划；`docs/superpowers/specs/` 6 个旧设计 |
| **部署/运维** | `deploy/DEPLOY_GUIDE.md`、`deploy/deploy-simple.ps1`、`deploy/prometheus.yml`、`deploy/redis.conf`、`deploy/nginx.conf`、`docker-compose.full.yml`、`docker-compose.optimized.yml`、`docker/Dockerfile`、`docker/docker-compose.yml`、`docker/.env.example`、`pip.ini` |
| **数据/根散落** | `data/ait_dataset/*`、`data/audit_rules.json`、`data/compliance_reports/*`、`data/evolution/training_data/*`、`data/quality_reports/*`、`data/vector_index/*`、`data/vector_index_backup/*` |

---

## 2. 重构方向推断

### 2.1 一句话总结

> 仓库正在从"v6 大而全"过渡到 **"v7 模块化、依赖清晰、可观测、可工程化生产"** 的全栈架构（`pyproject.toml` 与 `README.md` 顶部显示版本 7.0.0），核心动作是 **删除 `app/ai/` 与 `app/auth/` 等"旧业务包"、合并 `app/api/*` 75+ 文件为 24 个、引入 `app/infrastructure/` + `app/workflow/` + `app/observability/` + `app/security/` + `app/routing/` + `app/reports/` + `app/performance/` + `app/knowledge/` + `app/services/ocr/` 等新顶层包**。

### 2.2 关键证据

#### 2.2.1 入口与配置重写（R0+R8）

`app/main.py` 顶部 docstring 写明：

```
Round R0 重构 (2026-06-06):
  - 拆除模块级 _app_or_error() 静默 fallback
  - 拆除文件锁 (data/.startup.lock)
  - 拆除 _build_minimal_app()
  - 拆除 _record_startup_error / _read_startup_error / _clear_startup_error

R8 增强 (2026-06-06):
  - lifespan 中给每个启动步骤加耗时锚点
  - 写入 data/.startup_report 的 steps 字段
  - 单步 > 2s 警告,总启动 > 10s 警告
```

`app/core/config.py` 从 198 行 class-based `Config` 改写为 **426 行 Pydantic `BaseSettings`**：进程级单例 `get_settings()`（`lru_cache`）、持久化密钥（`data/.secret_key`，R2+R4 弱密钥检测 + 25 种弱模式）、`model_post_init` 钩子取代 `__init__`、`Settings.default_admin_password` 统一默认凭据。

`app/core/container.py` 从 257 行 class-based `Container`（`register/register_factory/register_singleton/register_with_hooks`）改写为 **336 行 `AppContainer`**：统一接收 `Settings` 实例、工厂注册 `register(name, factory)`、懒加载 `get(name)`、循环依赖检测（`_creating` set + `RuntimeError`）、闭包解耦（工厂内部改用 `container.get('xxx')` 防止递归）。

`init_db.py` 现为 26 行 **薄壳**（untracked，但 `git status` 显示为 ??）：

```text
init_db.py → 委托给 app.scripts.bootstrap.run_full_bootstrap()
```

`app.scripts/bootstrap.py` 头部声明"统一应用初始化入口 - 单一可信入口"：接收已初始化的 `Settings`/`Database`，`ensure_default_admin` 使用 `db.transaction()` 显式 commit，区分 dev/test 与 prod 密码重置策略。

#### 2.2.2 Alembic 演进策略

`alembic/env.py` 修改要点：

- 旧路径 `from app.database.config import Base` + `from app.database.models_pkg import *` + `from app.core.settings import settings`
- 新路径 `from app.core.config import Settings` + `from app.infrastructure.models import Base` + `Settings().database_url`
- 旧 `async_engine_from_config(configuration, prefix="sqlalchemy.", poolclass=pool.NullPool)`
- 新 `create_async_engine(settings.database_url, poolclass=pool.NullPool)`
- 新增 `sys.path.insert(0, str(Path(__file__).resolve().parent.parent))`

`alembic.ini` 大幅精简（119 行 → 6 行），移除所有注释与可选配置。

`alembic/versions/2026_06_08_r171_postgres_perf.py`（untracked，标识为 R171 性能优化迁移）：

- `revision = "2026_06_08_r171_postgres_perf"`、`down_revision = None`
- 仅做索引创建：`ix_knowledge_category_created`、`ix_knowledge_title_trgm`（PG trigram + GIN）、`ix_projects_status_updated`、`ix_users_email`、`ix_workpapers_*`、`ix_reports_*`、`ix_audit_log_timestamp_desc`
- 关键点：**没有 initial schema**——说明全表创建已转移至 `app.infrastructure.database.Database.init()` 调用 `Base.metadata.create_all(checkfirst=True)`

#### 2.2.3 API 路由合并

旧结构（已删）：`app/api/ai.py`、`app/api/ai_assistant.py`、`app/api/ai/{benchmark,issue,legal,ner,relation,report,router}.py`、`app/api/endpoints/{assistant,audit,dashboard,enhanced_audit,optimization}.py`、`app/api/v1/endpoints/{ai_assistant,audit,auth,bank_flow,case_category,dashboard,data_collection,document,evidence,evidence_chain,forensics,knowledge,knowledge_graph,materials,rectification,regulation_version,report,rule_engine,settings,sync,system,working_paper}.py`、`app/api/v1/dependencies.py`

新结构（24 个，扁平）：`app/api/{admin,aggregate,analysis,audit,auth,cases,dashboard,dashboard_v2,deps,document,error_handler,graph,health,knowledge,knowledge_bulk,pagination,rate_limits,realtime,release,report_v2,response,rules,schemas,system,workpapers}.py` + `app/api/v1/router.py`

`app/api/v1/router.py`（80 行）以 `try-except` 包裹每个子路由 import，注册表如下：

| 模块路径 | 前缀 | 标签 |
|---|---|---|
| `app.api.health` | `/health` | 健康检查 |
| `app.api.auth` | `/auth` | 认证 |
| `app.api.audit` | `/projects` | 审计项目 |
| `app.api.knowledge` | `/knowledge` | 知识库 |
| `app.api.knowledge_bulk` | `/knowledge/bulk` | 知识库批量 |
| `app.api.document` | `/documents` | 文档管理 |
| `app.api.analysis` | `/analysis` | AI分析 |
| `app.api.report_v2` | `/reports` | 报告生成 |
| `app.api.system` | `/system` | 系统配置 |
| `app.api.cases` | `/cases` | 案例库 |
| `app.api.rules` | `/rules` | 规则引擎 |
| `app.api.dashboard` | `/dashboard` | 业务辅助 |
| `app.api.dashboard_v2` | `/dashboard/v2` | 内部仪表盘 |
| `app.api.admin` | `/admin` | 平台管理(管理员) |
| `app.api.workpapers` | `/workpapers` | 审计工作底稿 |
| `app.api.graph` | `/graph` | 知识图谱 |
| `app.api.realtime` | `/realtime` | 实时推送 |
| `app.api.aggregate` | `/aggregate` | 聚合 API |
| `app.api.release` | `/release` | 灰度发布 |

#### 2.2.4 智能路由注册中心（Round 11）

`app/routing/registry.py`（untracked，?）提供 `RouteSpec` / `RouteRegistry` / `Role` 枚举（`ADMIN/SUPERADMIN/AUDITOR/USER`）/`RouteGuard` / `rate_limit` 装饰器。`tests/test_routing_registry.py`（untracked）已存在 `test_registry_basic` / `test_registry_multiple_methods` / `test_role_hierarchy` 三个测试，说明 Round 11 是已**编码完成**的能力。

#### 2.2.5 AI 能力去向

- `app/ai/*` 整目录删除
- AI 路由合并至 `app/api/analysis.py`（`/analysis` 前缀）
- AI 服务收敛至 `app/services/ai_service.py`（untracked）：保留规则引擎 fallback（30+ 审计模式覆盖 7 大领域：工程审计/政府采购/合同/财务/PPP/民生/信息化），LLM 失败时透明降级；保留 `llm` property 懒加载
- LLM 基础设施全部进入 `app/infrastructure/llm/`（untracked）：`__init__`、`cache.py`、`circuit.py`、`manager.py`、`mock.py`、`prompts.py`、`provider.py`、`retry.py`、`router.py`、`types.py`、`usage.py`
- AI 适配器 `app/core/ai_inference_adapter.py`（untracked）

#### 2.2.6 异常体系（Round 13）

`app/core/exceptions.py`（M）统一定义：`AppError, NotFoundError, ValidationError, AuthError, ForbiddenError, LLMError, LLMTimeoutError, LLMConnectionError, ConflictError, RateLimitError, DatabaseError, ServiceError, TimeoutError`

`app/core/errors.py`（untracked）提供 HTTP 快速抛出工具：`not_found / bad_request / unauthorized / forbidden / conflict / db_error / service_error`

`tests/test_r13_exception_layering.py`（untracked）证明 R13 已落地。

#### 2.2.7 容器化与 devops

`Dockerfile` / `docker-compose.yml` / `docker-compose.prod.yml`（M）已更新；新 untracked：`Dockerfile.prod`、`docker-entrypoint.sh`、`.env.production.template`、`.env.test`。

`.github/workflows/`：M 文件 `main-ci.yml` 与 `test.yml`；untracked `ci.yml`、`frontend-ci.yml` —— **main-ci.yml 已添加 `frontend-checks` job**（ESLint + tsc），并删除了多处 `continue-on-error: true`，这是 QW-2 的预演。

#### 2.2.8 前端整合

- 旧 `app/api/*` 75+ 散点文件全部删除，合并为 `frontend/src/api/{ai,audit,auth,bank-flow,bid-review,client,dashboard,data-collection,document,index,knowledge,realtime,report,settings,sync}.ts`（15 个）
- 旧 components 删除：`ErrorBoundary.tsx`、`common/Button.tsx`、`Card.tsx`、`Input.tsx`、`LoadingOverlay.tsx`、`ErrorDisplay.tsx`、`UploadCard.module.css`、`layout/AIPanel.tsx`、`AppSider.tsx`、`UnifiedSidebar.tsx`、`modules/audit/components/AuditLayout.tsx`、`modules/bid-review/components/BidReviewLayout.tsx`、`modules/knowledge/components/KnowledgeLayout.tsx`、`store/appStore.ts`、`stores/bid-review.ts`、`vite-env.d.ts`
- 新增 components：`common/{Accessibility,AdaptiveLayout,CommandPalette,EmptyState,ErrorBoundary,GlobalSearch,PageLoading,PageSkeleton,RouteProgress,Visualizations}.tsx` + `adaptive.css`
- 新增顶层：`hooks/{adaptive,useRealtime}.ts`、`i18n/index.tsx`、`types/api.ts`、`stores/{preferences,themeStore,resetStores}.ts`、`utils/{a11y,device,helpers,perf,performance,sseClient,storeHelpers,validation,vitals}.ts`
- 新增 module 页面：`modules/auth/pages/Register.tsx`
- `vite.config.ts`、`tsconfig.json`、`package.json` 全部 M

#### 2.2.9 文档与 ADR

- 新建顶层 `ANALYSIS_REPORT.md`、`CONTRIBUTING.md`、`DEPLOYMENT_CHECKLIST.md`、`RUNBOOK.md`
- 新建 `docs/{ARCHITECTURE,AUDIT_PLATFORM_EVALUATION_ROADMAP,DEPLOYMENT,ONBOARDING,OPERATIONS,PRODUCTION_CHECKLIST,USER_MANUAL,dependency_graph}.md`（USER_MANUAL 为 M，其余为 untracked）
- 新建 `docs/adr/{0001-container-di,0002-api-response-wrapper,0003-sqlite-wal-jsonl-audit}.md`
- 新建 `docs/superpowers/plans/2026-06-17-audit-platform-qw1-to-qw6.md`（M 后未跟踪；这是 QW 计划的物理载体）
- 新建 `docs/superpowers/specs/2026-06-17-audit-platform-evaluation-design.md`（A 跟踪，唯一一条 git diff --diff-filter=A）
- 新建 `docs/superpowers/specs/2026-05-15-audit-system-comprehensive-analysis-design.md`（M）

---

## 3. 当前状态清点（实际工作区）

### 3.1 后端

#### 3.1.1 `app/api/`（24 个 Python 文件，扁平）

```
admin.py, aggregate.py, analysis.py, audit.py, auth.py, cases.py,
dashboard.py, dashboard_v2.py, deps.py, document.py, error_handler.py,
graph.py, health.py, knowledge.py, knowledge_bulk.py, pagination.py,
rate_limits.py, realtime.py, release.py, report_v2.py, response.py,
rules.py, schemas.py, system.py, workpapers.py, __init__.py
+ v1/router.py
```

> 与原清点（v6 ~75 个文件在 `api/ai/`、`api/endpoints/`、`api/v1/endpoints/` 散点）相比：**收敛比 75:24 ≈ 3.1x**。

#### 3.1.2 `app/core/`（60+ 文件）

```
__init__.py, ab_test, adaptive_limiter, advanced_db, ai_inference_adapter,
anomaly_detector, anti_scraping, api_keys, async_batcher, audit_log,
backup_manager, brute_force, canary, chroma_health, config, container,
data_masking, doc_classifier, errors, exceptions, feature_flag,
fine_limiter, frontend_sdk, gguf_exporter, graph_builder, graph_exporter,
graph_reasoner, health, inference_engine, input_validation,
knowledge_graph, limiter, lock, logging, lora_trainer, metrics,
middleware_setup, model_router, multi_level_cache, notifications,
perf_bench, permissions, profiling, realtime_perf, recovery, resilience,
runtime_config, secrets, security, sft_builder, slow_query,
smart_importer, smart_recommender, sse, startup, streaming,
task_progress, template_selector, tenants, token_blacklist, user_profile,
utils, webhooks, websocket
```

> 这是新平台"小而专"的核心层——与原 20+ 散点比，新增约 40 个能力模块（防爬/反爆破/金丝雀/AB Test/细粒度限流/慢查询/SFT/LoRA/GGUF 导出/特征开关/灰度/WebSocket 任务进度等）。

#### 3.1.3 `app/services/`（11 个文件 + ocr/ 子包）

```
__init__.py, ai_enhance, ai_service, audit_service, case_library,
dedup, document_service, domain_rules, evidence_service,
knowledge_service, report_generation_service, workpaper_service
+ ocr/{__init__, base, easy_ocr, paddle_ocr, tesseract_ocr, registry}
```

#### 3.1.4 `app/knowledge/`（8 个文件，新建但**目录名与原相同**）

```
__init__, chunker, embedder, loader, ranker, reranker,
retriever, synthesizer, tokenizer
```

> 顶部 docstring："Round 31 增强"。原 `app/knowledge/__init__.py` 是空或弱导出。

#### 3.1.5 `app/infrastructure/`（**全新顶层包**）

```
__init__, cache, database, db_metrics, devops, models
+ llm/{__init__, cache, circuit, manager, mock, prompts, provider, retry, router, types, usage}
+ repositories/{__init__, base, repository, unit_of_work}
+ vector/{__init__, store}
```

> 这是 R0 重构的标志性产出：把数据库/ORM/LLM/向量库/仓储/缓存下沉到 infrastructure 层。

#### 3.1.6 `app/middleware/`（4 个）

```
__init__, compression, error_boundary, request_id, security
```

#### 3.1.7 `app/observability/`、`app/performance/`、`app/reports/`、`app/routing/`、`app/scripts/`、`app/security/`、`app/workflow/`（**全部为新建顶层包**）

- `app/observability/`：`__init__, alerting, alerting_rules, profiling, tracing`（注释 "Round 72"）
- `app/performance/`：`__init__, batch, benchmark, cache, index, pool, profiler, scheduler`
- `app/reports/`：`__init__, builder, cache, exporter, findings, renderers, risk, templates, types`
- `app/routing/`：`__init__, registry`（含 `Role`, `RouteSpec`, `RouteRegistry`, `_has_role`, `require_role`, `rate_limit`, `get_registry`）
- `app/scripts/`：`__init__, bootstrap`（`ensure_default_admin` / `ensure_demo_data` / `run_full_bootstrap`）
- `app/security/`：`__init__, audit, headers, masking, pii, sanitizer, secrets`
- `app/workflow/`：`__init__, approvals, assignments, audit_log, checklist, engine, notifications, states, types`（注释 "Round 57"）

#### 3.1.8 `app/main.py`（M）、`app/tasks.py`（untracked，单文件取代旧 `app/tasks/*.py` 6 个文件）

#### 3.1.9 `alembic/`（**剧变**）

仅 3 项：

```
env.py (M)         — 新 path: app.core.config.Settings + app.infrastructure.models.Base
script.py.mako (M)
versions/2026_06_08_r171_postgres_perf.py (untracked)  — 唯一迁移，PG 索引优化
```

`alembic/README` + 旧 `63b670db26f1_initial_migration.py` + `a1b2c3d4e5f6_add_index_status_fields.py` 全部删除。

### 3.2 前端（`frontend/src/`）

#### 3.2.1 `api/`（15 个，扁平）

```
ai, audit, auth, bank-flow, bid-review, client, dashboard,
data-collection, document, index, knowledge, realtime (untracked),
report (untracked), settings, sync
```

#### 3.2.2 `components/`（含 common + auth）

```
common/{DataTable, MetricCard, PageHeader, PageHeader.module.css,
        Sidebar, StatusTag, UploadCard (M); Accessibility, AdaptiveLayout,
        CommandPalette, EmptyState, ErrorBoundary, GlobalSearch, PageLoading,
        PageSkeleton, RouteProgress, Visualizations, adaptive.css (untracked);
        index.ts (M)}
auth/ProtectedRoute (untracked)
```

#### 3.2.3 `hooks/`（untracked，全新）

```
adaptive.ts, adaptive.test.ts, index.ts, useRealtime.ts
```

#### 3.2.4 `i18n/`（untracked，全新）

```
index.tsx
```

#### 3.2.5 `modules/`（9 个模块，全部保留并重写页面）

```
ai-assistant/pages/{AIAssistant.tsx, AIAssistant.module.css}
audit/pages/{DataCollection, Forensics, Projects, SyncStatus, WorkingPaper}.{tsx, module.css}
auth/pages/{Login.tsx, Login.module.css (M); Register.tsx (untracked)}
bank-flow/pages/{BankFlow.tsx, BankFlow.module.css}
bid-review/pages/{Collusion, Compliance, FullReview, Reports}.{tsx, module.css}
dashboard/pages/{Dashboard.tsx, Dashboard.module.css}
data-sync/pages/{DataSync.tsx, DataSync.module.css}
documents/pages/{Documents.tsx, Documents.module.css}
knowledge/pages/{KnowledgeBase, KnowledgeGraph}.{tsx, module.css}
settings/pages/{Settings.tsx, Settings.module.css}
```

#### 3.2.6 `router/`, `stores/`, `test/`, `theme/`, `types/`, `utils/`

- `router/index.tsx` (M)
- `stores/{audit, auth, documents, knowledge, sync}.ts` (M) + `stores/{preferences, themeStore, resetStores}.ts` (untracked)
- `test/setup.ts` (M)
- `theme/index.ts` (M)
- `types/{index.ts (M), api.ts (untracked)}`
- `utils/errorHandler.ts` (M) + `utils/{a11y, device, device.test, helpers, perf, performance, sseClient, storeHelpers, validation, vitals}.ts` (untracked)

#### 3.2.7 `App.tsx` (M)、`main.tsx` (M)、`index.css` (M)

#### 3.2.8 顶层 frontend 配置文件（M）

`frontend/index.html`、`package.json`、`package-lock.json`、`tsconfig.json`、`vite.config.ts` 全部 M；untracked 包括 `frontend/Dockerfile`、`frontend/.dockerignore`、`frontend/.editorconfig`、`frontend/.eslintrc.json`、`frontend/.prettierrc`、`frontend/nginx.conf`、`frontend/public/`、`frontend/scripts/`、`frontend/e2e/`、`frontend/stats.html`、`frontend/build-output.txt`

### 3.3 数据层

| 组件 | 当前文件 | 状态 |
|---|---|---|
| ORM Base | `app/infrastructure/database.py:Base`（`DeclarativeBase`） | M（重写） |
| ORM Models | `app/infrastructure/models.py`（`User`, `Project`, `Evidence` 等，`Mapped[]` 现代风格） | untracked |
| Engine/Session | `app/infrastructure/database.py:Database` 类（`init()` 内 `create_all(checkfirst=True)`） | untracked |
| DB Metrics | `app/infrastructure/db_metrics.py` | untracked |
| Cache | `app/infrastructure/cache.py` + `app/performance/cache.py`（两级缓存） | untracked |
| Vector Store | `app/infrastructure/vector/store.py`（接口 + Chroma 实现） | untracked |
| Repository 模式 | `app/infrastructure/repositories/{base, repository, unit_of_work}.py` | untracked |
| Alembic | `alembic/versions/2026_06_08_r171_postgres_perf.py`（**仅 1 个 PG 性能索引迁移**） | untracked |
| Initial Schema | **无**——由 `Database.init()` 隐式创建 | — |

### 3.4 测试（`tests/`）

**仅 32 个 Python 文件**（原清点 ~200 个，**减少约 85%**）：

```
conftest.py (M)
test_api.py (M), test_health.py (M), test_performance.py (M), test_security.py (M)
+ untracked (24):
  test_api_smoke, test_case_library, test_chroma_health, test_core,
  test_devops, test_domain_rules, test_e2e_audit, test_e2e_core,
  test_e2e_smoke, test_error_handler, test_knowledge_rag,
  test_llm_enhancements, test_lock, test_observability, test_ocr_backends,
  test_r13_exception_layering, test_r14_config_centralization,
  test_r15_logging_request_id, test_reports, test_repositories,
  test_routing_registry, test_secret_key_order, test_security_audit,
  test_uow_and_secrets, test_workflow
```

旧结构（已全删）：`tests/{api, archived, benchmarks, data, evaluation, fixtures, integration, knowledge_graph, performance, security, skills, test_services, unit}/` + 根下 100+ 散落 `test_*.py` + 顶层 `__init__.py` / `QUICK_GUIDE.md` / `README.md` / `VERIFICATION_CHECKLIST.md` / `pytest.ini` / `run_comprehensive_tests.py` / `regression_test_cases.py`。

### 3.5 文档

#### 3.5.1 顶层 .md（M=修改，?=untracked，U=未变）

```
README.md (M, v7.0.0)
ANALYSIS_REPORT.md (?) — 第三方审计
CONTRIBUTING.md (?)
DEPLOYMENT_CHECKLIST.md (?)
RUNBOOK.md (?)
```

#### 3.5.2 `docs/`（10 个文件 + 3 ADR + 2 superpowers 子目录）

```
M:  USER_MANUAL.md
?:  ARCHITECTURE.md, AUDIT_PLATFORM_EVALUATION_ROADMAP.md, DEPLOYMENT.md,
    ONBOARDING.md, OPERATIONS.md, PRODUCTION_CHECKLIST.md, dependency_graph.md
adr/ (?, 3):
    0001-container-di.md
    0002-api-response-wrapper.md
    0003-sqlite-wal-jsonl-audit.md
superpowers/
    plans/2026-06-17-audit-platform-qw1-to-qw6.md (?)
    specs/2026-05-15-audit-system-comprehensive-analysis-design.md (M)
    specs/2026-06-17-audit-platform-evaluation-design.md (A)
```

旧 50+ `docs/*.md` + `docs/archive/*`（70+）+ `docs/superpowers/plans/*`（6 旧）+ `docs/superpowers/specs/*`（6 旧）全删。

### 3.6 部署/运维

#### 3.6.1 顶层部署文件

- `Dockerfile` (M)、`docker-compose.yml` (M)、`docker-compose.prod.yml` (M)
- 新 untracked：`Dockerfile.prod`、`.env.production.template`、`.env.test`、`docker-entrypoint.sh`
- 旧 `pip.ini` (D)

#### 3.6.2 `deploy/`（**剧瘦**）

```
deploy-integration.ps1 (M), deploy-production.ps1 (M), init-db.sql (M)
+ nginx/audit-system.conf (M)
```

旧删除：`deploy-simple.ps1`、`prometheus.yml`、`redis.conf`、`nginx.conf`、`DEPLOY_GUIDE.md`、`docker-compose.full.yml`、`docker-compose.optimized.yml`、`docker/` 整目录。

#### 3.6.3 `kubernetes/`、`monitoring/`、`scripts/`

- `kubernetes/{deployment, full-deployment}.yaml` (M) + `kubernetes/helm/...` (M)
- `monitoring/prometheus.yml` (M)；新 untracked `monitoring/{alert_rules, recording_rules}.yml` + `monitoring/grafana_dashboard.json` + `monitoring/grafana/dashboards/`
- `scripts/archived/*` (M, ~120 文件)；`scripts/evaluation/*` (M, 14 个分析器)；`scripts/migrations/*` (?, 4 个 SQL/Python)；`scripts/scheduled/*` (?, daily_quality_inspection.py)
- 顶层 `scripts/*.py` 共 ~70 个（`api_benchmark.py`、`backup_db.py`、`benchmark.py`、`build_sft_dataset.py`、`check_*.py`、`clean_cases.py`、`create_workpaper_tables.py`、`debug_kb_search.py`、`dependency_check.py`、`deploy.ps1`、`deploy.sh`、`dev_start.bat`、`e2e_smoke_test.py`、`export_gguf.py`、`extract_fewshot.py`、`finetune_*.py`、`generate_*.py`、`health_check.py`、`identify_deprecated_files.py`、`import_*.py`、`integrate_crossencoder.py`、`knowledge_pipeline.py`、`migrate.py`、`migrate_vector_index.py`、`ollama_check.py`、`port_check.py`、`profile_startup.py`、`quality_check.py`、`quick_start.py`、`reorganize_services.py`、`restore_db.py`、`retrain_ml_models.py`、`run_*.py`、`scan_dependencies.py`、`scrape_audit_sites.py`、`security_*.py`、`seed.py`、`setup_*.{ps1,py}`、`smoke_test.py`、`stability_test.py`、`start_*.{bat,ps1,sh}`、`stop_*.{bat,sh}`、`system_profile.py`、`test_*.py`、`validate_*.py`、`vectorize_regulations.py`、`verify*.py`）

#### 3.6.4 `init_db.py`（untracked，26 行薄壳）—— 见 2.2.1。

### 3.7 资源

- `资源收集/`：**7104 个文件**（多级子目录：`doc/`、`docx/`、`pdf/`、`民生法规/`、`建筑法规/`、`涉农资金法规/`、`造价员/`、`景德镇培训课件/`、`南京培训/` 等）
- `knowledge_base/{cases, methods, regulations}/*.json`（M）
- 新 untracked `knowledge_base/issues/`
- `data/`：包含大量 M 删除（ait_dataset、audit_rules.json、evolution/training_data、quality_reports、vector_index）和 untracked（`.secret_key`、`.startup_report`、`audit.db-shm`/`-wal`、`r*_*_output*.txt`、`uvicorn*.err/out`、`perf_report_*.json`、`sft/`、`lora_dryrun/`、`graph_exports/`、`test_backups/`、`FINAL_150_ROUNDS_REPORT.json` 等运行时产物）

---

## 4. 与原清点的差异

| 维度 | 原清点（基于 HEAD） | 工作区实际 | 差异影响 |
|---|---|---|---|
| **AI 入口** | `app/ai/*.py`（~30 文件） | **整目录删除**；能力迁移到 `app/services/ai_service.py` + `app/infrastructure/llm/*` + `app/api/analysis.py` | 原清点中 `app/ai/*` 清单全部失效；AI 能力数量未减，但目录层级更扁平 |
| **AI 路由** | `app/api/ai.py` + `app/api/ai/*.py` + `app/api/v1/endpoints/ai_assistant.py` + `app/api/ai_assistant.py`（4 处） | **全部删除**；合并到 `app/api/analysis.py`（`/analysis`） | 前端 `api/ai.ts` 调用端点应改为 `/analysis/*` |
| **auth** | `app/auth/{__init__, jwt, router}.py` | **整目录删除**；能力迁入 `app/core/security.py` + `app/api/auth.py` | DI 容器需在 `init_container` 中显式注册 `auth_service` |
| **bid_review** | `app/bid_review/`（含 core、tests、docs、test_data） | **整目录删除**；合并到 `app/api/bid-review.ts` 路由等价 `app.services.audit_service` | bid_review 业务能力下沉到 services |
| **contract_risk** | `app/contract_risk/` | **整目录删除** | 待确认是丢弃还是合并 |
| **skills** | `app/skills/{p0/}` | **整目录删除** | 旧"技能融合"概念废弃 |
| **tasks** | `app/tasks/*.py`（6 个 celery 任务） | **整目录删除**；合并为 `app/tasks.py`（单文件） | Celery 拆分被废弃 |
| **database** | `app/database/{config, models_pkg}` | 迁至 `app/infrastructure/{database, models}` | 所有旧 `from app.database.*` 引用必须更新 |
| **api 路由** | ~75 个散点 | **24 个扁平** + 1 个 v1 聚合路由 | 原"按域拆子包"模式放弃 |
| **alembic** | 1 个 initial migration + 1 个 index migration | **0 个 initial + 1 个性能迁移** | 表结构由 `Database.init().create_all()` 兜底，alembic 只管后期演进 |
| **DI 容器** | `Container` 类（class-based） | `AppContainer`（function-based factory register/get） | 服务注册方式完全重写 |
| **配置** | class `Config`（198 行） | Pydantic `Settings`（426 行）+ 持久化密钥 | 旧 `from app.core.config import Config` 全部失效 |
| **测试** | ~200 个文件 | **32 个文件** | 大量冗余测试被裁；新测试聚焦 R11~R195 关键能力 |
| **CI** | `main-ci.yml` + `test.yml`（部分 continue-on-error） | 新增 `frontend-checks` job；删 continue-on-error | 严格化（与 QW-2 同步） |
| **顶层文档** | 0 个 | 5 个（ANALYSIS_REPORT、CONTRIBUTING、DEPLOYMENT_CHECKLIST、RUNBOOK、README） | 文档体系重建 |
| **ADR** | 0 个 | 3 个（container-di、api-response-wrapper、sqlite-wal-jsonl-audit） | 决策可追溯 |
| **运行时产物** | 入库（`data/uvicorn*.err`、`audit.db-wal` 等） | 部分转 untracked（**未 git rm**） | **QW-1 任务 1.2 的 `git rm --cached` 步骤仍有效** |

---

## 5. 五维度评分修正（基于新工作区）

| 维度 | 原评分 | **修正后** | 关键证据 |
|---|---|---|---|
| **功能完整性** | 4.0 | **4.3** ↑ | AI 能力未丢（迁移到 `app/services/ai_service.py` + `app/infrastructure/llm/*` + `app/api/analysis.py`）；新增 `app/workflow/`（Round 57 状态机/审批/通知/审计日志）、`app/observability/tracing.py`（Round 72 OTel 风格追踪）、`app/routing/registry.py`（Round 11 智能路由）、`app/security/pii.py` + `masking.py` + `secrets.py`；OCR 多后端（`app/services/ocr/{easy,paddle,tesseract}_ocr.py` + registry）落地 |
| **性能效率** | 3.8 | **4.1** ↑ | 新增 `app/performance/{batch,cache,index,pool,profiler,scheduler}.py` + `app/infrastructure/db_metrics.py`（DBMetrics 慢查询 + 连接池快照，README 宣称 P99 < 200ms，QPS 200+）；`app/observability/profiling.py` 持续剖析；`multi_level_cache.py` L1+L2 多级缓存 |
| **代码质量** | 3.2 | **4.0** ↑↑ | 仓库从 ~200 Python 文件 + 75+ 散点 API 收敛到 ~124 模块 + 24 路由；Pydantic Settings 集中 + 持久化密钥 + 弱密钥检测（R2+R4 25 种模式）；DI 容器支持循环依赖检测 + 闭包解耦；`dependency_graph.md` 报告 124 模块 0 循环路径；测试从 ~200 收敛到 32 但每个对应一个 R 编号（test_r13/r14/r15/routing/uow 等）；命名空间 `app.tasks.py` 取代散点 |
| **用户体验** | 3.5 | **3.7** ↑ | 前端引入 `hooks/{adaptive,useRealtime}.ts`、`i18n/index.tsx`、`utils/{a11y,device,perf,performance,sseClient,vitals}.ts`、`components/common/{PageLoading, PageSkeleton, RouteProgress, EmptyState, GlobalSearch, CommandPalette, Visualizations}`；前端 i18n 仍为占位（QW 未触及），离线能力未做；流式 AI 通道（`sseClient.ts` + `app/api/realtime.py` + `app/api/realtime.ts`）已就位 |
| **可维护性** | 3.4 | **3.9** ↑ | 5 个核心文档（README + ARCHITECTURE + DEPLOYMENT + OPERATIONS + ONBOARDING + USER_MANUAL + PRODUCTION_CHECKLIST + RUNBOOK + ANALYSIS_REPORT + CONTRIBUTING + AUDIT_PLATFORM_EVALUATION_ROADMAP + dependency_graph = 12 个核心文档）+ 3 个 ADR + `.planning/` 6 件套；alembic 路径清晰（PG 性能迁移 + 显式 bootstrap）；运行产物仍未入 `.gitignore`（`data/uvicorn*.err` 等 337 untracked 还在工作区）；`scripts/archived/` 120+ 文件仍 M 状态未提交；QW-1 任务 1.2 的 `git rm --cached` 未执行 |
| **综合** | 3.58 | **4.00** | 仓库整体向"工程化生产就绪"明显推进 |

---

## 6. 原 QW-1~QW-6 适用性分析

| QW | 原计划目标 | 当前状态下是否仍然适用 | 需要的调整 |
|---|---|---|---|
| **QW-1 仓库卫生** | 扩展 .gitignore、清理散落 `test_*.py`、写 REPO_HYGIENE.md | **部分适用**——`.gitignore` 已部分扩展（R0 阶段已加 `*.pyc`、`output/`、`.env.base`、`.vite/`、`data/chroma/`、`data/faiss/`、`build/`、`data/*.db`、`security_report.json`、`legacy_prefixed_cleanup/`），**但** QW-1 计划列出的 `data/uvicorn*.err/out`、`data/r*_*_output*.txt`、`data/.secret_key`、`data/.startup_report`、`data/audit.db-shm/-wal` 等仍**未在 .gitignore**；`test_out*.txt`、`test_final.txt`、`test_phase1_*.txt`、`verify_e2e_output.txt` 等顶层散落也未 ignore。**`tests/legacy/`、`scripts/verify/`、`scripts/diag/` 三个目标目录都未建立**。`docs/REPO_HYGIENE.md` 未创建。337 个 untracked 中包含大量"理应被 ignore 而未 ignore"的运行时产物 | **调整清单**：① 在 .gitignore 追加 QW-1 计划的运行时规则；② 对 `data/.secret_key`、`data/.startup_report`、`data/uvicorn*.err/out`、`data/r*_*_output*.txt`、`data/r*_perf_report.json` 等执行 `git rm --cached`；③ 移动 `test_api.py`、`test_analyze.py`、`tests_e2e_audit.py`、`tests_e2e_r18_r20.py` 到 `tests/legacy/`；④ 移动 `verify_e2e.py`、`verify_integration.py` 到 `scripts/verify/`；⑤ 移动 `diagnose_login.py` 到 `scripts/diag/`；⑥ 写 `docs/REPO_HYGIENE.md` |
| **QW-2 CI 收敛** | 合并 `.github/workflows/` | **强适用**——`main-ci.yml` 已加入 `frontend-checks` job 且删了 `continue-on-error`，`test.yml` 也在 M；**新 untracked 的 `ci.yml` + `frontend-ci.yml` 表明收敛工作已经开始但未完成** | **调整**：① 把 `ci.yml` + `frontend-ci.yml` 提升为正式跟踪；② 整合 `test.yml` 与 `ci.yml` 边界；③ 删 `main-ci.yml` 重复步骤；④ 在 PR 触发时加 `git diff --staged` 阻断运行时产物（QW-1 的 CI 检查） |
| **QW-3 alembic 迁移** | 创建 initial migration | **基本已转方向**——R0 重构**主动放弃**了"alembic 持有 initial schema"的旧路线，改为 `Database.init().create_all(checkfirst=True)` 兜底，alembic 只负责"性能索引"等后期变更。`63b670db26f1_initial_migration.py` 已被 R0 主动删除。**QW-3 的原目标"建立 initial migration"已经过时** | **调整**：① QW-3 改为"为现有 `app/infrastructure/models.py` 编写等价 baseline 迁移 + 把 `Database.init().create_all` 改造为仅 dev 兜底，生产必须走 alembic upgrade head"；② 保留 `2026_06_08_r171_postgres_perf.py` 并在 `alembic/env.py` 中确认 `target_metadata = Base.metadata` 已生效（已确认，env.py 已 M） |
| **QW-4 流式协议** | 统一 SSE 通道 | **强适用**——`app/realtime/` 不存在于原清点，**但工作区 untracked 中存在 `app/api/realtime.py`（realtime 路由）**+ `app/observability/tracing.py`（Round 72 追踪）+ `frontend/src/utils/sseClient.ts`（untracked）+ `frontend/src/api/realtime.ts`（untracked）+ `app/core/sse.py` + `app/core/streaming.py` + `app/core/task_progress.py` + `app/core/websocket.py` | **调整**：① 把"统一 SSE 通道"目标改为"`app/api/realtime.py` + `app/core/sse.py` + `sseClient.ts` 端到端契约"；② 设计 `event:` 类型清单（token/issue/finding/progress/done/error）；③ 写 `docs/SSE_PROTOCOL.md` |
| **QW-5 DB 驱动** | 新建 dbconn | **仍然适用**——`app/infrastructure/database.py:Database` 类已存在并实现 `init()`/`transaction()`/`metrics()`，但 dbconn（数据库连接管理 UI + 多驱动管理）在 `app/api/admin.py` 中是否已存在待确认（untracked，需进一步检查） | **调整**：① 在 `app/api/admin.py` 中确认 `dbconn` 路由；② 若缺失，QW-5 仍按原计划落地；③ 复用 `Database.engine.url` 驱动发现机制 |
| **QW-6 API 域清单** | 自动生成器 | **需要重新设计**——`app/api/` 从 ~75 散点收敛为 24 扁平文件 + 1 个 `v1/router.py` 聚合；原 QW-6 扫描规则（递归 `app/api/**/router.py` + `__init__` 暴露）已不适用 | **调整**：① 扫描规则改为"`app/api/v1/router.py` 中的 `_route_modules` 列表 + 各 `app/api/*.py` 的 `router = APIRouter()`"；② 解析 `include_router(prefix=..., tags=[...])`；③ 输出 `docs/API_DOMAIN_CATALOG.md`（已存在 `docs/dependency_graph.md` 提供模块级参考） |

---

## 7. 建议的新行动项

### 7.1 应**直接跳过**的（已抢跑完成）

1. **CI 入口收敛**（QW-2 主体）：`main-ci.yml` 已加 `frontend-checks`，`continue-on-error` 已删除大部分；只需补刀去重
2. **Alembic env.py 路径重写**：已完成（`Settings` + `app.infrastructure.models.Base`）
3. **统一 DI 容器**（R0）：`AppContainer` 已就位
4. **路由聚合**（Round 11）：`app/api/v1/router.py` 与 `app/routing/registry.py` 已落地
5. **异常体系**（Round 13）：`app/core/exceptions.py` + `app/core/errors.py` + `test_r13_exception_layering.py` 三件套到位
6. **配置中心化**（Round 14）：`app/core/config.py` Pydantic Settings + 持久化密钥 + 弱检测完成
7. **日志 + request_id**（Round 15）：`app/middleware/request_id.py` (M) + `app/core/logging.py` 完成
8. **首版 ADR**：3 个（container-di、api-response-wrapper、sqlite-wal-jsonl-audit）已写

### 7.2 应**修订后执行**的

1. **QW-1**：① 补 .gitignore 缺项；② 执行 `git rm --cached`；③ 建立 `tests/legacy/` + `scripts/verify/` + `scripts/diag/`；④ 写 `docs/REPO_HYGIENE.md`
2. **QW-3**：改为"为 `app/infrastructure/models.py` 当前所有表建立 baseline 迁移 + 生产禁用 `create_all`"
3. **QW-4**：扫描点改为 `app/api/realtime.py` + `app/core/sse.py` + `sseClient.ts` 端到端契约
4. **QW-5**：复用现有 `Database` 类 + 在 `app/api/admin.py` 中确认/补全 `dbconn` 路由
5. **QW-6**：扫描规则改为基于 `v1/router.py._route_modules` 列表 + 各 `app/api/*.py` 的 `APIRouter()`

### 7.3 应**新加**的

1. **QW-7 工作流契约文档化**（基于 `app/workflow/` Round 57 8 文件）：写 `docs/WORKFLOW.md`，枚举 `AuditStage/AuditState/StateMachine/ApprovalChain` 与外部 API 入口
2. **QW-8 可观测性接入**：基于 `app/observability/{alerting,alerting_rules,profiling,tracing}.py` Round 72 实现，写 `docs/OBSERVABILITY.md`，定义 `Span`/`Alert` 数据契约
3. **QW-9 OCR 注册中心契约**：基于 `app/services/ocr/{base,easy_ocr,paddle_ocr,tesseract_ocr,registry}.py`，定义 `OCRBackend` 协议和选路策略
4. **QW-10 前端 i18n 真实化**：`frontend/src/i18n/index.tsx` 目前是占位，QW-10 把至少 5 个核心页面（Login/Dashboard/AIAssistant/Documents/KnowledgeBase）抽出 4 种语言资源
5. **`app/contract_risk/` 业务去向确认**：整目录删除，但 `app/services/` 中是否有等价服务（`contract_risk_api` 已删）？需确认是否丢失能力
6. **`app/ai/` 业务去向**逐项核对：active_learning / human_ai_collaboration / self_evolution / self_learning / behavior_simulator 等是否在 `app/services/ai_service.py` 或 `app/services/ai_enhance.py` 中保留？需逐项 grep 验证
7. **`.planning/STATE.md` 阶段标记同步**：R0~R195 的实际进度写入

### 7.4 风险点

1. **`dependency_graph.md` 报告 124 模块 + 0 循环路径 + 最大依赖深度 0**——所有模块被记为 0 层（叶子），与代码中可见的 `app/api → app/services → app/infrastructure` 调用链不符，**该自动生成工具本身可能有 bug**，需在 QW-1 之前修复
2. **`scripts/archived/` 120+ 文件全部 M**——可能仍需选择性 commit（已删除逻辑保留可追溯性）
3. **`data/` 目录有 337 个 untracked**，包含 `data/audit.db-shm`、`data/audit.db-wal`、`data/.secret_key`、多份 `uvicorn*.err/out`、`r*_*_output*.txt`——若不立即 `.gitignore` 并 `git rm --cached`，下次 `git add -A` 会再次入库
4. **`.codeartsdoer/`** 存在（untracked，内部含 `node_modules/`、`specs/`），疑似 Trae IDE 本地状态目录，可能需要 `.gitignore`
5. **顶层散落文件未迁移**：`test_api.py`、`test_analyze.py`、`tests_e2e_audit.py`、`tests_e2e_r18_r20.py`、`verify_e2e.py`、`diagnose_login.py` 等仍在根

---

## 附：命令执行摘要

- 工作区状态行数：**1787**（与提示中 ~1784 偏差 3 行，疑为 `git status` 内部重复统计；本质一致）
- `git diff --shortstat`：`1449 files changed, 18689 insertions(+), 1233681 deletions(-)`
- 跟踪文件 D：**1299**、跟踪文件 M：**150**、跟踪文件 A：**1**、未跟踪 ??：**337**
- HEAD：`6be58c50c`（"fix: lazy-load LLM manager in ModelComparator, add unit test script"）
- 资源：`资源收集/` **7104 个文件**
- alembic versions：**1 个**（`2026_06_08_r171_postgres_perf.py`，未跟踪）
- 新顶层包：`app/infrastructure`、`app/knowledge`（重写）、`app/middleware`、`app/observability`、`app/performance`、`app/reports`、`app/routing`、`app/scripts`、`app/security`、`app/workflow`、`app/services/ocr`、`app/infrastructure/{llm,repositories,vector}`
- `dependency_graph.md` 报告：124 模块，0 循环路径，最大依赖深度 0（疑似工具 bug）

> 报告字数约 5,800 字。  
> 未修改任何文件。所有结论基于 `git status` / `git diff` / `git log` / 文件实际内容与 `LS` 命令的工作区读快照。
