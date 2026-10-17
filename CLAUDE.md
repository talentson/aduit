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

# 各轮次 E2E 测试 (scripts/)
python scripts/test_r26_35_e2e.py         # 业务 E2E
python scripts/test_r91_100_security_hardening.py  # 安全
python scripts/test_r121_130_perf_bottleneck.py    # 性能
```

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
alembic downgrade -1                      # 回滚一步
```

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

> ⚠️ **门禁现状**：本仓库存在约 354/2856 (12.4%) 未加返回注解的历史函数，
> 因此 `pyproject.toml` 中 `app.*` 的 `disallow_untyped_defs` 现为 `false`，
> 以保证 `mypy app/` 能作为**可用**的门禁（此前设为 `true` 会导致 CI 长期红灯，
> 等于没有门禁）。新增/修改的函数仍应补齐注解。
> 用 `python scripts/check_type_debt.py` 查看债务分布并逐步偿还；
> 债务清零后重新开启该选项。详见 `docs/KNOWN_GAPS.md`。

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
- 生产环境 SECRET_KEY 必须 >= 32 字符且非弱模式
- 密码哈希: bcrypt cost=12
- JWT: HS256, 含 jti + 过期, 支持黑名单注销
- PII 脱敏: 姓名/手机/身份证/银行卡 自动检测 + 掩码
- 日志脱敏: Bearer Token / password / secret 自动擦除
- 限流: 三层 (slowapi + 中间件 + 用户级别)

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
