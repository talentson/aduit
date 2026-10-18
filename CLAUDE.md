# CLAUDE.md — 审计系统 (Audit System v7.1.0)

## 项目概述

面向中国政府/企业审计场景的 AI 驱动审计工作平台。核心能力：文档智能分析 → 审计问题识别 → 取证单管理 → 工作底稿生成 → 审计报告输出。

**技术栈**：FastAPI + SQLAlchemy 2.0 async + Pydantic 2.8 + ChromaDB + React 18 + TypeScript + Ant Design 5

## 常用命令

### 启动
```bash
# 开发模式 (SQLite, 无需外部依赖)
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Docker
docker-compose up -d

# 生产模式 (Postgres + Redis + Nginx)
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

### 测试
```bash
pytest tests/ -v                          # 全部测试
pytest tests/ -v -m "not slow"            # 跳过慢速测试
pytest tests/ -v -m "smoke"               # 仅冒烟测试
pytest tests/ --cov=app --cov-report=html # 含覆盖率

# 注意: tests/ 是扁平目录，没有 tests/unit/ 与 tests/integration/ 子目录，
# 只能按 marker 选择（tests/e2e_*.py 已打 pytestmark）。
```

> ⚠️ 本文档此前给出的 `python scripts/test_r26_35_e2e.py` 等 9 条"各轮次 E2E 测试"
> 命令，对应的脚本**一个都不存在**（README 的"150 轮回归"同样没有产物支撑）。
> 已删除该清单；如历史里见过这些名字，它们只存在于 2026-06 之前的提交中。

### 代码质量
```bash
ruff check app/                           # Linting (CI 阻断)
ruff format app/                          # 格式化 (基线未建立，暂不阻断)
mypy app/                                 # 类型检查 (CI 阻断)
bandit -r app/ -ll                        # 安全扫描 (CI 阻断)
python scripts/check_type_debt.py         # 类型注解债务统计
```

> ⚠️ 关于门禁：本仓库历史上存在大量 `|| true` / `continue-on-error` 把检查
> 静默掉的情况（已修复一批）。**新增检查请默认设为阻断**；若确需暂缓，
> 必须在步骤上加注释写明理由与恢复条件，不允许用 `|| true` 掩盖。

### 数据库
```bash
alembic upgrade head                      # 运行迁移
alembic revision --autogenerate -m "..."  # 生成迁移
alembic check                             # 漂移门禁（CI 阻断；非 0 即模型与库不一致）
alembic downgrade -1                      # 回滚一步
```

> **schema 的唯一来源是 alembic**（2026-10-18 起）。`0001_baseline_schema` 含全部
> 13 张表；production 下 `Database.init()` 明确禁用 `create_all`，只验连通性。
> 新增模型必须做两件事，否则迁移看不见它：
> 1. 在 `alembic/env.py` 里 import 该模型模块（`app/models/` 不会被自动发现，
>    它的 `__init__.py` 是空的）；
> 2. 写一个真实迁移，不要依赖 `create_all` 兜底。
> 只有在迁移里直接建、而模型里不声明的索引，要登记进 `env.py` 的
> `_MIGRATION_ONLY_INDEXES`，否则 `alembic check` 会一直建议 drop 它们。
> 多副本并发迁移由 env.py 的 PostgreSQL advisory lock 串行化；
> `docker-entrypoint.sh` 里迁移失败会直接终止启动。

### 健康检查 (启动后)
```bash
curl http://localhost:8000/api/_health_ping    # 轻量探活
curl http://localhost:8000/healthz             # K8s liveness
curl http://localhost:8000/readyz              # K8s readiness (含依赖)
curl http://localhost:8000/metrics             # Prometheus 指标
```

## 架构分层

```
HTTP Request
  → 中间件链: ErrorBoundary → CORS → RequestID → Performance → Security → Compression → RateLimiter
    → 路由层 (app/api/) — 薄路由，不含业务逻辑
      → 服务层 (app/services/) — 业务编排
        → 基础设施 (app/infrastructure/ + app/core/) — 数据访问 + 工具
          → 外部: SQLite/Postgres | ChromaDB | Redis | LLM
```

### 目录职责

| 目录 | 职责 | 不能做的事 |
|------|------|-----------|
| `app/api/` | 参数注入 + 委托 + 序列化 | 写业务逻辑 |
| `app/services/` | 业务规则编排 + 跨 Repository 事务 | 直接操作 HTTP 请求 |
| `app/infrastructure/` | ORM 模型 + DB session + Repository | 引用 api 层 |
| `app/core/` | 配置 + DI 容器 + 安全工具 + 异常 | 引用 services 层 |
| `app/security/` | 审计日志 + PII + 脱敏 + 密钥 | — |
| `app/middleware/` | ASGI 中间件 | — |
| `app/observability/` | Prometheus + 告警 + Tracing | — |
| `app/performance/` | 缓存 + 批处理 + 连接池 | — |
| `app/knowledge/` | RAG: Chunk → Embed → Retrieve → Rank | — |

## 关键设计模式

### 1. 配置单例
```python
from app.core.config import get_settings
settings = get_settings()  # 全局唯一，禁止创建新 Settings() 实例
```

### 2. 依赖注入
```python
from app.core.container import get_container
container = get_container()
db = container.database()
svc = container.knowledge_service()
```

### 3. 异常处理
```python
from app.core.exceptions import AppError, not_found, bad_request

# 业务层抛 AppError
raise not_found("Project", project_id)

# ErrorBoundary 中间件自动捕获 → 统一 JSON 响应
# {"code": "NOT_FOUND", "message": "Project xxx not found", "data": {}, "request_id": "..."}
```

### 4. Repository + Unit of Work
```python
async with unit_of_work() as uow:
    project = await uow.projects.get(pid)
    project.update(...)
    await uow.commit()
```

### 5. LLM Fallback 链
```
OpenAI (DeepSeek API) → Ollama (本地) → Mock
配置 LLM_PROVIDER + LLM_FALLBACK_PROVIDER
```

## 代码约定

### 命名
- 文件名: `snake_case.py`
- 类名: `PascalCase`
- 函数/变量: `snake_case`
- 路由前缀: kebab-case (`/api/v1/knowledge-bulk`, `/api/v1/bank-flow`)

### 类型注解
- 所有新模块必须使用 `from __future__ import annotations`
- 新函数必须有完整类型注解
- 使用 `X | None` 而非 `Optional[X]`

> ⚠️ **门禁现状（2026-10-17 实测更新）**：`app/` 实测 **606/2856 (21.2%)** 个 def
> 缺返回注解。本文档旧稿写的 354/2856 (12.4%) 是 `scripts/check_type_debt.py` 的
> 正则 bug 造成的低报（`\s*` 吞掉 def 上方空行），已修。
>
> `pyproject.toml` 里 `app.*` 的 `disallow_untyped_defs` 仍为 `false`；但
> "mypy 可用作阻断"这句话此前并不成立 —— 实测 `mypy app/` 有 352 errors / 74 files。
> 现在的做法是把这 74 个模块显式列进 `[[tool.mypy.overrides]] ignore_errors` 清单，
> **清单外模块全量受门禁约束**，`mypy app/` 实测 exit 0，可以真阻断；修完一个模块
> 就从清单里删掉一个，清单清空即恢复全量。
>
> 工具版本已固定（`ruff==0.17.1` / `mypy==2.4.0` / `bandit==1.9.4` /
> `pip-audit==2.10.1`，见 pyproject `[dev]`），本地 / CI / pre-commit 同源；
> 此前 CI 用 `pip install ruff mypy` 取当日最新版，同一份代码在三处得到不同结论。
>
> 本机环境另需注意：`.venv` 必须是用 `uv venv --python 3.12` 重建的那份；
> 仓库路径含非 ASCII 字符会让 pre-commit 生成的 hook 失效，详见
> `docs/KNOWN_GAPS.md` N18。

### 日志
```python
from app.core.logging import get_logger
logger = get_logger("audit.模块名")
```

### 错误处理
- 业务层: 抛 `AppError` 子类
- API 层: 无需 try-catch，由 ErrorBoundary 统一处理
- 非关键路径: `except Exception: ... logger.warning(...)` (禁止静默)

### 数据库
- 所有查询使用 SQLAlchemy ORM (禁止裸 SQL)
- 少数例外需标注 `# nosec B608` 并说明原因
- 新模型需同步创建 Alembic 迁移

## 安全注意事项

- SECRET_KEY 配置优先级: 环境变量 > 持久化文件 > 自动生成
  （`data/.secret_key` 只允许本地存在，绝不入库）
- 生产环境 SECRET_KEY 必须 >= 32 字符且非弱模式
- 密码哈希: bcrypt cost=12
- JWT: HS256, 含 jti + 过期, 支持黑名单注销；黑名单查询失败按 fail-closed 处理
- **鉴权以数据库为准**: `get_current_user` 会查 `users` 表，`role` 与 `is_active`
  都取自库，JWT 里的 role 只是 `token_role` 对照值。改权限/禁用账号立即生效，
  不依赖 token 过期。因此任何"绕过 get_current_user 直接解 JWT"的代码都是缺陷。
- **授权用矩阵，不要再写 if role==...**: `app/core/permissions.py` 的
  `require_action(Resource.X, Action.Y)` 是唯一入口；新端点必须显式声明
  (resource, action)，破坏性/出站连接类操作归 `SYSTEM`（仅 admin）。
- 指标端点: `METRICS_TOKEN` 设置后必须带 Bearer；未设置时只允许 loopback；
  生产未设置直接拒绝。Swagger/ReDoc/OpenAPI 在 `ENV=production` 下关闭。
- 限流: 三层 (slowapi + 中间件 + 用户级别)。压测逃生口只认 `LOAD_TEST_BYPASS=1`
  环境变量，**不认任何请求头**，且生产恒无效（见 `load_test_bypass_enabled`）。
- PII 脱敏: 姓名/手机/身份证/银行卡 自动检测 + 掩码
- 日志脱敏: Bearer Token / password / secret 自动擦除
- 已知未闭合的安全缺口全部登记在 `docs/KNOWN_GAPS.md`（N1–N30），改动前先看它。

## 配置文件

| 文件 | 用途 |
|------|------|
| `.env` | 开发环境变量 (需从 `.env.example` 复制) |
| `pyproject.toml` | ruff + mypy + pytest + coverage 配置 |
| `requirements.txt` | 固定版本依赖 |
| `alembic.ini` + `alembic/` | 数据库迁移 |
| `Dockerfile` | 多阶段容器构建 |
| `docker-compose.yml` | 本地容器编排 |

## 文档索引

| 文档 | 内容 |
|------|------|
| `docs/ARCHITECTURE.md` | 架构总览 + 数据流 |
| `docs/DEPLOYMENT.md` | 部署指南 |
| `docs/OPERATIONS.md` | 运维手册 (备份/恢复/监控) |
| `docs/PRODUCTION_CHECKLIST.md` | 上线检查清单 |
| `docs/API_DOMAINS.md` | 25 个域 185+ 端点清单 |
| `docs/SSE_PROTOCOL.md` | SSE 实时推送协议 |
| `docs/WORKFLOW.md` | 工作流状态机 |
| `docs/OBSERVABILITY.md` | 可观测性 (指标/追踪/告警) |
| `docs/OCR_BACKENDS.md` | OCR 后端说明 |
| `docs/REPO_HYGIENE.md` | 仓库卫生检查清单 |
| `RUNBOOK.md` | 日常运维操作手册 |
| `.planning/STATE.md` | 项目当前状态 |
| `.planning/REQUIREMENTS.md` | 需求定义 |
| `.planning/ROADMAP.md` | 路线图 |
