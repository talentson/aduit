# 审计系统架构 (R137)

## 总体架构

```
┌──────────────────────────────────────────────────────┐
│                     HTTP 请求                          │
└──────────────────────────────────────────────────────┘
                         ↓
┌──────────────────────────────────────────────────────┐
│ 中间件层 (FastAPI)                                     │
│  ErrorBoundary → CORS → RequestID → Performance       │
│  → Security → SlowAPI → RateLimiter                  │
└──────────────────────────────────────────────────────┘
                         ↓
┌──────────────────────────────────────────────────────┐
│ 路由层 (app/api)                                       │
│  /auth  /projects  /knowledge  /report-v2  /analysis  │
│  /workpapers  /cases  /rules  /health  /system        │
└──────────────────────────────────────────────────────┘
                         ↓
┌──────────────────────────────────────────────────────┐
│ 服务层 (app/services)                                  │
│  AIService  KnowledgeService  ReportService           │
│  AuditService  WorkpaperService  EvidenceService      │
└──────────────────────────────────────────────────────┘
                         ↓
┌──────────────────────────────────────────────────────┐
│ 基础设施 (app/infrastructure + app/core)               │
│  DB Session  UnitOfWork  Repository                   │
│  Cache  VectorStore  Metrics  AuditLog                │
└──────────────────────────────────────────────────────┘
                         ↓
┌──────────────────────────────────────────────────────┐
│ 外部依赖                                                │
│  SQLite/Postgres  Chroma  Redis  LLM (OpenAI/Ollama)  │
└──────────────────────────────────────────────────────┘
```

## 模块职责

### `app/api` — 路由层
- 薄路由:参数注入 + 业务委托 + 序列化
- 不含业务逻辑

### `app/services` — 服务层
- 业务规则编排
- 跨多个 repository 的事务
- 调用 LLM/向量库

### `app/infrastructure` — 基础设施
- `models.py`:SQLAlchemy ORM 模型
- `database.py`:DB session 管理
- `repositories/`:数据访问抽象(Repository Pattern)

### `app/core` — 核心工具
- `config.py`:Settings 集中管理
- `container.py`:DI 容器
- `resilience.py`:重试/熔断/幂等
- `security.py`:JWT、bcrypt
- `middleware`:中间件
- `metrics.py`:Prometheus 指标

### `app/security` — 安全工具
- `audit.py`:审计日志 + 哈希链
- `pii.py`:PII 检测
- `masking.py`:脱敏引擎
- `secrets.py`:密钥管理

## 关键设计模式

### 1. Repository Pattern

```python
# 接口
class KnowledgeRepository(Protocol):
    async def get(self, id: str) -> Knowledge | None: ...
    async def list(self, *, limit: int) -> list[Knowledge]: ...

# 实现
class SQLKnowledgeRepository:
    def __init__(self, session: AsyncSession): ...
```

### 2. Unit of Work

```python
async with unit_of_work() as uow:
    project = await uow.projects.get(pid)
    project.update(...)
    await uow.commit()  # 一次性提交
```

### 3. Dependency Injection

```python
@router.get("/items")
async def list_items(
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
): ...
```

### 4. 错误处理层次

```
Exception → AppError (业务) → ErrorBoundary 中间件
                                 ↓
                            JSON 统一格式
```

### 5. 配置集中

```python
# 任何模块都可以
from app.core.config import get_settings
settings = get_settings()
db_url = settings.database_url
```

## 数据流:报告生成

```
1. POST /api/v1/report-v2/from-project/{pid}
   ↓
2. generate_from_project(project_id)
   ↓
3. ReportGenerationService.generate_from_project()
   ├─ 加载项目数据
   ├─ 模板渲染(Jinja2)
   ├─ 调用 LLM 生成章节
   ├─ 持久化到 DB
   └─ 返回 ReportResponse
   ↓
4. 序列化 + 响应
```

## 数据流:知识库搜索

```
1. GET /api/v1/knowledge/regulations?keyword=工程
   ↓
2. KnowledgeService.search_regulations(keyword, top_k)
   ├─ 关键词匹配(SQLite FTS)
   ├─ 向量召回(Chroma cosine)
   ├─ 排序合并
   └─ 高亮
   ↓
3. SearchResult.to_response()
```

## 部署拓扑

### 单机(开发/小规模)

```
[Nginx] ─→ [Uvicorn 1 worker] ─→ [SQLite] [Chroma] [可选 LLM]
```

### 分布式(生产)

```
[SLB] ─→ [Nginx×2] ─→ [Uvicorn×4 replicas] ─→ [Postgres HA] [Redis Cluster] [Chroma]
                                                            ↑
                                                       [LLM 服务]
```

## 演进历史

- **R0-R10**: 启动修复 + 登录打通
- **R11-R50**: 业务功能(项目/底稿/报告/知识库)
- **R51-R100**: 可观测性 + 安全 + 高可用
- **R101-R130**: 弹性 + 限流细化 + 性能
- **R131-R150**: 部署 + 智能 + 总结

详细见 `.trae/documents/audit-system-150r-refactor-plan.md`。
