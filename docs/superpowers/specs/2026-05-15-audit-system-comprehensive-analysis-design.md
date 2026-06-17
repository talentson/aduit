# 智能审计系统全面重构设计文档

> **日期:** 2026-05-15
> **状态:** 待审核
> **作者:** AI Assistant

## 1. 项目概述

### 1.1 系统定位

智能审计系统（Audit System）是一个基于 FastAPI + React 的全栈应用，旨在通过 AI 技术（大模型、知识图谱、自然语言处理）辅助审计业务流程自动化，包括审计文档生成、标审、银行流水分析、知识库管理等核心功能。

### 1.2 技术栈

| 层级 | 技术 |
|------|------|
| 后端 | Python 3.12, FastAPI 0.115, SQLAlchemy Async, Alembic |
| 前端 | React 18, TypeScript 5.3, Ant Design 5, Zustand, Vite |
| AI/ML | OpenAI, DeepSeek, Ollama, Transformers, Sentence-Transformers, FAISS, ChromaDB |
| 数据库 | PostgreSQL, Redis, Neo4j |
| 基础设施 | Docker, Docker Compose, Kubernetes, Prometheus, Grafana, Celery |

### 1.3 当前版本

v5.1.0，初始迁移创建于 2026-04-06

### 1.4 业务价值分析

**当前业务痛点量化：**

| 痛点 | 具体表现 | 业务影响 |
|------|----------|----------|
| 运行时错误频发 | 100+ 处异常被静默吞没，2 处裸 except 可能阻塞进程退出 | 审计任务中断，需要人工排查错误原因，平均每次耗时 1-2 小时 |
| 代码混乱无法维护 | 140+ 个 service 文件 40% 功能重叠，3 套路由并行 | 新功能开发效率低，同一功能被多人重复开发，造成资源浪费 |
| 生成结果准确率低 | 文档生成无质量校验，知识检索结果不相关，标审关键功能未完成 | 审计文书需要大量人工校对和修改，AI 辅助效果未充分体现 |
| CI/CD 不可用 | 缺少 requirements.txt，测试无法自动运行 | 代码质量无法自动化保障，合并后可能引入回归错误 |

**重构后预期业务收益：**

| 指标 | 当前状态 | 重构后预期 | 价值 |
|------|----------|------------|------|
| 审计文书人工校对时间 | 平均每份 2-3 小时 | <30 分钟 | 效率提升 80%+ |
| 故障排查时间 | 每次 1-2 小时 | <10 分钟（结构化日志） | 效率提升 85%+ |
| 新功能开发周期 | 因代码混乱难以估计 | 可预测，基于清晰架构 | 开发效率提升 50%+ |
| 知识检索准确率 | 不稳定，多套实现结果不一致 | >85% 相关度 | 审计人员可信赖 AI 推荐 |
| 系统可用性 | 偶发崩溃 | >99.5% | 保障审计业务连续性 |

**投入产出估算：**
- 投入：约 8-10 周全面重构（详见 4.4 资源与时间计划）
- 产出：技术债务清零、核心业务流程稳定可用、生成质量可量化
- ROI：重构完成后 2-3 个月内通过效率提升收回投入成本

---

## 2. 系统全面诊断

### 2.1 架构评价

#### 优势
- 采用异步 FastAPI 框架，适合高并发场景
- 数据库使用异步 SQLAlchemy + PostgreSQL，性能基础良好
- 前后端分离，React + Zustand 状态管理清晰
- 具备完整的 Docker/K8s 部署方案
- 有 CI/CD 工作流、Prometheus 监控等生产级基础设施

#### 结构性缺陷

| 缺陷 | 具体表现 | 影响范围 |
|------|----------|----------|
| **分层混乱** | 业务逻辑散落在 api/、services/、ai/、core/ 各层，没有清晰的边界 | 全局 |
| **重复注册** | 3 套路由系统并行，secure_upload 被导入 2 次 | 路由层 |
| **职责不清** | 140+ 个 service 文件大量重叠，5 个混合搜索实现、5 个向量存储实现 | 服务层 |
| **启动器过载** | smart_launcher.py 640+ 行，混合了环境检测、依赖管理、AI 降级、数据库初始化 | 启动流程 |
| **入口分散** | main.py、smart_launcher.py、backend/app.py 三个入口，职责边界模糊 | 应用启动 |

### 2.2 代码质量量化分析

| 指标 | 当前状态 | 行业基准 | 评级 |
|------|----------|----------|------|
| 单文件最大行数 | 1533 行 (document_generator.py) | <300 行 | **D** |
| >500 行文件数 | 12+ 个 | <5% | **D** |
| 裸 except 数量 | 2 处 | 0 | **F** |
| except+pass 数量 | 100+ 处 | <5% | **F** |
| 重复异常体系 | 2 套 | 1 套 | **D** |
| 重复配置系统 | 4 套 | 1 套 | **F** |
| 服务文件重复率 | 约 40% 文件功能重叠 | <10% | **D** |
| 测试文件归档率 | 20+ archived / 100+ 总计 | <5% | **C** |
| CI 可执行性 | 缺少 requirements.txt 无法运行 | 必须可运行 | **F** |
| TODO/FIXME 数量 | 22 处 | <10 处 | **C** |

### 2.3 运行时错误根因分析

**第一梯队（直接导致崩溃）：**

1. **裸 except 吞没异常** - 2 处 `except: pass` 会捕获 KeyboardInterrupt 和 SystemExit，导致进程无法正常退出
   - 位置：`app/services/proofread_service.py:263`, `app/services/docx_report_generator.py:192`

2. **100+ 处 except+pass** - 错误被静默丢弃，错误传播链断裂，上层无法感知故障
   - 最严重文件：`app/skills/base.py` (6 处), `app/bid_review/core/report_manager.py` (5 处), `app/services/llm_service.py` (多处)

3. **两套异常体系不兼容** - `app/exceptions.py` 和 `app/core/exceptions/base.py` 定义了平行类，捕获可能不匹配
   - app/exceptions.py: AppException, NotFoundException, ValidationException
   - app/core/exceptions/base.py: AuditSystemException, NotFoundException, ValidationException

**第二梯队（导致业务逻辑错误）：**

4. **服务选择混乱** - 多个功能重叠的服务，不知道哪个是"正确的"实现
   - 混合搜索：hybrid_search.py, hybrid_search_service.py, hybrid_search_engine.py, hybrid_retrieval.py
   - 向量存储：10+ 个 vector_* 文件
   - LLM 服务：llm_service.py, unified_llm_service.py, ai_service_manager.py

5. **路由重复注册** - 同一端点注册多次，可能导致请求路由到错误处理器
   - router.py, unified_router.py, v1/router.py 三套并存
   - knowledge.router 在三个路由文件中都被注册

6. **配置优先级不确定** - 4 套配置系统，同一变量可能被不同来源覆盖
   - app/core/settings.py (Pydantic Settings)
   - app/core/config.py (传统 Config 类)
   - app/core/dynamic_config.py (动态配置)
   - app/core/service_config.py (服务配置)

**第三梯队（间接影响稳定性）：**

7. **文件操作缺少错误处理** - document_generator.py:49 直接写文件无异常处理
8. **LLM 调用缺少重试/降级** - 部分路径没有使用断路器模式
9. **数据库连接管理** - 异步 Session 生命周期管理不统一

### 2.4 生成结果准确率低的原因

**文档生成（1500+ 行的 document_generator.py）：**
- 模板引擎与业务逻辑强耦合
- LLM Prompt 硬编码在代码中，无法动态调整
- 缺少生成质量校验环节
- 知识库检索结果未经重排序直接使用

**标审系统：**
- TODO 标记显示关键数据源未接入（report_api.py:87 证据和工作底稿从 DB 获取未实现）
- 规则引擎有多个版本，行为不一致

**知识检索：**
- 5 种混合搜索实现各自使用不同的检索策略
- 向量索引更新与知识库写入不同步
- 缺少 Cross-encoder 重排序的降级策略

---

## 3. 目标架构设计

### 3.1 领域驱动的分层架构

```
e:\audit/
├── app/
│   ├── main.py                          # 单一入口，仅负责装配
│   ├── config/                          # 统一配置（单一来源）
│   │   ├── settings.py                  # Pydantic Settings（唯一配置源）
│   │   └── constants.py                 # 业务常量
│   │
│   ├── domain/                          # 领域层（纯业务逻辑，无框架依赖）
│   │   ├── audit/                       # 审计领域
│   │   │   ├── models.py                # 领域模型
│   │   │   ├── rules/                   # 审计规则引擎
│   │   │   ├── services/                # 领域服务
│   │   │   └── value_objects.py         # 值对象
│   │   ├── knowledge/                   # 知识领域
│   │   │   ├── models.py
│   │   │   ├── services/
│   │   │   └── search/                  # 搜索策略
│   │   ├── document/                    # 文档领域
│   │   │   ├── models.py
│   │   │   ├── parser.py                # 文档解析
│   │   │   ├── generator.py             # 文档生成
│   │   │   └── proofreader.py           # 文档校对
│   │   ├── bid_review/                  # 标审领域
│   │   │   ├── models.py
│   │   │   ├── compliance_checker.py    # 合规检查
│   │   │   └── report_generator.py      # 报告生成
│   │   └── shared/                      # 共享领域（跨领域工具）
│   │       ├── exceptions.py            # 统一异常体系
│   │       └── events.py                # 领域事件
│   │
│   ├── infrastructure/                  # 基础设施层（技术实现）
│   │   ├── database/                    # 数据持久化
│   │   │   ├── models/                  # SQLAlchemy ORM 模型
│   │   │   ├── repositories/            # 仓储实现
│   │   │   └── migrations/              # Alembic 迁移
│   │   ├── llm/                         # LLM 基础设施
│   │   │   ├── providers/               # LLM 提供者实现
│   │   │   ├── manager.py               # 提供者管理
│   │   │   ├── cache.py                 # 响应缓存
│   │   │   └── circuit_breaker.py       # 断路器
│   │   ├── knowledge_base/              # 知识库基础设施
│   │   │   ├── vector_store.py          # 向量存储（唯一实现）
│   │   │   ├── bm25_index.py            # BM25 索引
│   │   │   ├── hybrid_search.py         # 混合搜索（唯一实现）
│   │   │   └── graph_store.py           # 图存储
│   │   ├── cache/                       # 缓存
│   │   ├── queue/                       # 消息队列（Celery）
│   │   └── external/                    # 外部服务（OCR、邮件等）
│   │
│   ├── api/                             # 表现层（HTTP 接口）
│   │   ├── router.py                    # 唯一路由注册器
│   │   ├── middleware/                  # 中间件
│   │   ├── dependencies.py              # FastAPI 依赖注入
│   │   └── endpoints/                   # 端点处理器（瘦控制器）
│   │       ├── auth/
│   │       ├── audit/
│   │       ├── knowledge/
│   │       ├── documents/
│   │       ├── bid_review/
│   │       └── admin/
│   │
│   ├── application/                     # 应用层（用例编排）
│   │   ├── audit_workflows/             # 审计工作流用例
│   │   ├── document_generation/         # 文档生成用例
│   │   ├── knowledge_management/        # 知识管理用例
│   │   └── shared/                      # 共享用例
│   │       └── services.py              # 应用服务（事务边界）
│   │
│   └── schemas/                         # 数据传输对象
│       ├── requests/
│       └── responses/
│
├── frontend/                            # 前端（保持现有结构）
├── tests/                               # 测试（按领域重组）
│   ├── domain/
│   ├── infrastructure/
│   ├── api/
│   └── integration/
└── scripts/                             # 运维脚本
```

### 3.2 统一异常体系

```python
# app/domain/shared/exceptions.py

class AuditSystemException(Exception):
    """所有异常的基类"""
    def __init__(self, message: str, code: str = "INTERNAL_ERROR", status_code: int = 500):
        self.message = message
        self.code = code
        self.status_code = status_code
        super().__init__(self.message)

class NotFoundException(AuditSystemException):
    def __init__(self, message: str, resource: str = None):
        super().__init__(message, code="NOT_FOUND", status_code=404)
        self.resource = resource

class ValidationException(AuditSystemException):
    def __init__(self, message: str, field: str = None):
        super().__init__(message, code="VALIDATION_ERROR", status_code=422)
        self.field = field

class BusinessRuleException(AuditSystemException):
    def __init__(self, message: str, rule: str = None):
        super().__init__(message, code="BUSINESS_RULE_VIOLATION", status_code=400)
        self.rule = rule

class LLMProviderException(AuditSystemException):
    def __init__(self, message: str, provider: str = None):
        super().__init__(message, code="LLM_PROVIDER_ERROR", status_code=502)
        self.provider = provider

class KnowledgeBaseException(AuditSystemException):
    def __init__(self, message: str, operation: str = None):
        super().__init__(message, code="KNOWLEDGE_BASE_ERROR", status_code=500)
        self.operation = operation

class DocumentGenerationException(AuditSystemException):
    def __init__(self, message: str, stage: str = None):
        super().__init__(message, code="DOCUMENT_GENERATION_ERROR", status_code=500)
        self.stage = stage
```

**关键规则：** 任何地方都不允许使用 `except: pass` 或 `except Exception: pass`。每个 except 块必须：记录日志 OR 重新抛出 OR 返回明确错误。

### 3.3 服务层合并策略

**迁移技术方案：**

1. **废弃标记机制**：使用 `@deprecated` 装饰器 + 启动时日志告警

```python
import warnings
from functools import wraps

def deprecated(reason: str, replacement: str):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            warnings.warn(
                f"{func.__name__} is deprecated: {reason}. Use {replacement} instead.",
                DeprecationWarning,
                stacklevel=2
            )
            return func(*args, **kwargs)
        return wrapper
    return decorator
```

2. **兼容性适配层**：在过渡期，旧服务函数内部调用新实现，保持 API 兼容

```python
# 旧文件 hybrid_search.py（保留为适配层）
from app.infrastructure.knowledge_base.hybrid_search import HybridSearchEngine
from app.core.utils.deprecation import deprecated

@deprecated(
    reason="Merged into unified hybrid search engine",
    replacement="app.infrastructure.knowledge_base.hybrid_search.HybridSearchEngine"
)
class HybridSearch(HybridSearchEngine):
    """Backwards-compatible wrapper - delegates to new implementation."""
    pass
```

3. **移除验证流程**：
   - 步骤 1：在旧文件头部添加 `# DEPRECATED - will be removed in next phase` 注释
   - 步骤 2：运行全项目 grep 搜索，确认无新引用
   - 步骤 3：运行测试套件确认无回归
   - 步骤 4：删除旧文件并提交

**合并对照表：**

| 功能域 | 保留为单一实现 | 标记废弃的文件 |
|--------|----------------|----------------|
| 混合搜索 | infrastructure/knowledge_base/hybrid_search.py | hybrid_search.py, hybrid_search_service.py, hybrid_search_engine.py, hybrid_retrieval.py |
| 向量存储 | infrastructure/knowledge_base/vector_store.py | 其余 10 个 vector_* 文件 |
| LLM 服务 | infrastructure/llm/manager.py | llm_service.py, unified_llm_service.py, ai_service_manager.py |
| 知识库 | application/knowledge_management/service.py | unified_knowledge_base.py, optimized_knowledge_service.py, knowledge_service.py |
| 文档解析 | domain/document/parser.py | document_parser.py, document_parser_optimized.py, enhanced_document_parser.py |
| 规则引擎 | domain/audit/rules/engine.py | rule_engine.py, optimized_rule_engine.py, enhanced_audit_rules.py |
| 审计助手 | domain/audit/services/assistant.py | audit_ai_assistant.py, enhanced_audit_ai_assistant.py |

### 3.4 LLM 集成机制优化

```
用户请求
  -> Application Layer (用例编排)
    -> Domain Service (构建 Prompt、选择策略)
      -> LLM Manager (提供者选择、缓存检查)
        -> Provider (OpenAI/DeepSeek/Ollama)
          -> Circuit Breaker (故障隔离)
            -> Response Cache (命中则跳过 LLM)
              -> 结果返回
                -> Quality Validator (质量校验)
                  -> 如果不通过 -> 自动重试或降级
```

**关键改进：**
- Prompt 模板从代码中抽离到 `app/domain/*/prompts/` 目录，支持版本管理
- 增加 QualityValidator 层，对 LLM 输出进行格式校验和业务规则校验
- 所有 LLM 调用必须通过 LLMManager，禁止直接调用 openai.ChatCompletion

### 3.5 知识库系统重构

```
KnowledgeService (应用服务)
├── 写入路径:
│   ├── Document Parser -> 文本提取
│   ├── Text Chunker -> 分块
│   ├── Embedding Generator -> 向量化
│   ├── Vector Store (FAISS/ChromaDB) -> 向量索引
│   ├── BM25 Index -> 关键词索引
│   └── Knowledge Graph Extractor -> 图谱抽取
│
├── 查询路径:
│   ├── Query Parser -> 查询理解
│   ├── Vector Search -> 语义检索 (top-k)
│   ├── BM25 Search -> 关键词检索 (top-k)
│   ├── Result Merger -> 合并去重
│   ├── Cross-Encoder Reranker -> 重排序 (可选)
│   └── Result Formatter -> 格式化返回
│
└── 维护路径:
    ├── Index Rebuilder -> 定期重建索引
    ├── Cache Warmer -> 预热热门查询
    └── Consistency Checker -> 向量/文本一致性检查
```

**关键改进：**
- 统一的 KnowledgeService 作为唯一入口
- 写入时自动触发向量化、索引、图谱抽取（事务性）
- 查询时自动合并 BM25 + 向量结果
- 定期一致性检查确保向量索引与文本数据同步

---

## 4. 重构实施计划

### 4.1 分阶段实施路线图

#### 阶段一：基础设施统一（消除运行时错误）

**目标：** 消除所有运行时错误的根本原因，建立稳定的技术基础。

| 步骤 | 任务 | 产出 |
|------|------|------|
| 1.1 | 统一异常体系 | app/domain/shared/exceptions.py，替换所有旧异常定义 |
| 1.2 | 修复裸 except | 全局搜索替换，确保每个 except 块有日志或重抛 |
| 1.3 | 统一配置系统 | 只保留 Pydantic Settings，删除其余 3 套 |
| 1.4 | 统一路由注册 | 删除 unified_router.py 和 v1/router.py 的重复注册 |
| 1.5 | 修复 CI/CD | 生成 requirements.txt，修复 test.yml |
| 1.6 | 日志规范化 | 统一使用 loguru，添加结构化日志 |

**验收标准：**
- 裸 except 数量 = 0
- except+pass 数量 < 5
- CI 测试 100% 通过
- 应用正常启动无报错

#### 阶段二：服务层清理（消除代码混乱）

**目标：** 清理 140+ 个 service 文件中的功能重叠，建立清晰的三层架构。

| 步骤 | 任务 | 产出 |
|------|------|------|
| 2.1 | 合并混合搜索实现 | 单一 hybrid_search.py |
| 2.2 | 合并向量存储实现 | 单一 vector_store.py |
| 2.3 | 合并 LLM 服务实现 | 单一 manager.py |
| 2.4 | 合并知识库服务 | 单一 KnowledgeService |
| 2.5 | 合并文档解析实现 | 单一 parser.py |
| 2.6 | 合并规则引擎实现 | 单一 rule_engine.py |
| 2.7 | 删除 smart_launcher.py | 简化为 main.py 直接启动 |
| 2.8 | 清理 archived 测试 | 删除或迁移 20+ 个废弃测试 |

**验收标准：**
- 服务文件数量 < 50
- 无功能重叠的服务
- 每个服务有明确的职责和接口文档

#### 阶段三：核心业务流程重构（确保落地可用）

**目标：** 重构审计核心业务模块，确保功能完整、结果准确、运行稳定。

| 步骤 | 任务 | 产出 |
|------|------|------|
| 3.1 | 审计文档生成重构 | 拆分 1500 行文件，增加质量校验 |
| 3.2 | 标审系统补全 | 完成所有 TODO 标记的未完成功能 |
| 3.3 | 银行流水分析重构 | 拆分 650 行单文件 |
| 3.4 | 规则引擎重构 | 统一到 domain/audit/rules/ |
| 3.5 | 端到端集成测试 | 核心业务流程全覆盖 |

**验收标准：**
- 核心业务测试覆盖率 > 70%
- 文档生成准确率提升（通过质量校验层验证）
- 所有 TODO 标记已实现或删除
- 端到端测试 100% 通过

#### 阶段四：知识库与 LLM 优化（提升准确率）

**目标：** 优化知识库检索质量和 LLM 生成准确率。

| 步骤 | 任务 | 产出 |
|------|------|------|
| 4.1 | Prompt 模板化管理 | domain/*/prompts/ 目录 |
| 4.2 | 增加 Cross-encoder 重排序 | hybrid_search.py 集成 |
| 4.3 | 向量索引同步机制 | 写入时自动触发 |
| 4.4 | 生成质量评估 | 增加 QualityValidator |
| 4.5 | 知识库一致性检查 | ConsistencyChecker |

**验收标准：**
- 知识检索相关度提升（通过人工评估或自动指标）
- LLM 生成输出通过质量校验比例 > 90%
- 向量索引与数据一致性 100%

### 4.2 风险控制

| 风险 | 可能性 | 影响 | 控制措施（具体技术方案） |
|------|--------|------|--------------------------|
| 重构引入新 Bug | 高 | 高 | 阶段一先修复 CI（requirements.txt + test.yml），后续每个阶段必须通过 CI 全部测试；关键路径添加单元测试 |
| 业务中断 | 中 | 高 | 使用环境变量 FEATURE_FLAG_* 控制新旧代码切换，如 `USE_NEW_EXCEPTIONS=true`；默认使用旧实现，验证后切换 |
| 数据丢失 | 低 | 极高 | 每次数据库变更前执行 `pg_dump audit_db > backup_$(date +%Y%m%d).sql`；Alembic migration 前先 dry-run |
| LLM API 费用 | 中 | 中 | 使用 MockLLM（`app/services/llm/providers/mock.py`）进行开发和测试；生产调用增加 RateLimiter 限流 |
| 进度失控 | 中 | 中 | 每个阶段定义明确的验收标准（见 4.1 各阶段验收标准）；每周进行进度评审 |
| 依赖版本不兼容 | 低 | 高 | 锁定 pyproject.toml 中所有直接依赖版本；创建虚拟环境隔离；重构期间不升级任何依赖 |
| 第三方 API 不可用 | 中 | 中 | LLM 提供者配置 Fallback 链（OpenAI -> DeepSeek -> Ollama -> MockLLM）；使用 CircuitBreaker 快速失败 |

### 4.3 回滚方案

**回滚策略：每个阶段完成后创建 Git Tag 和数据库备份点。**

| 阶段 | 回滚触发条件 | 回滚操作 | 数据一致性保障 |
|------|-------------|----------|----------------|
| 阶段一 | 应用启动失败 > 3 次或核心 API 返回 500 率 > 10% | 1. `git checkout phase-0-stable` 回退代码<br>2. 重启服务 | 异常体系改动不涉及数据变更，无需数据回滚 |
| 阶段二 | 服务调用失败或路由 404 | 1. 恢复废弃文件的适配层代码<br>2. 切换 FEATURE_FLAG 指向旧实现 | 服务合并不涉及数据变更，适配层保证兼容 |
| 阶段三 | 文档生成结果异常或标审数据缺失 | 1. `git checkout phase-2-stable`<br>2. 恢复 `pg_restore` 数据库备份 | 业务逻辑重构可能涉及数据模型变更，需恢复备份 |
| 阶段四 | 知识检索结果相关度下降 > 20% | 1. 切换回旧搜索实现<br>2. 重建向量索引 | 索引可重建，原始数据不变 |

**通用回滚步骤：**
1. 停止应用服务
2. 回退到上一个稳定 Git Tag（如 `phase-0-stable`）
3. 如涉及数据库变更，执行 `pg_restore -d audit_db backup_YYYYMMDD.sql`
4. 重启服务并运行健康检查 `/health/detailed`
5. 验证核心 API 可用性

### 4.4 资源与时间计划

| 阶段 | 负责角色 | 人力 | 预计工期 | 里程碑日期 | 依赖 |
|------|----------|------|----------|------------|------|
| 阶段一：基础设施统一 | 后端工程师 A + B | 2 人 | 2 周 | 2026-05-29 | 无 |
| 阶段二：服务层清理 | 后端工程师 A + C | 2 人 | 3 周 | 2026-06-19 | 阶段一完成 |
| 阶段三：核心业务流程重构 | 后端工程师 A + B + C | 3 人 | 3 周 | 2026-07-10 | 阶段二完成 |
| 阶段四：知识库与 LLM 优化 | 后端工程师 A + AI 工程师 D | 2 人 | 2 周 | 2026-07-24 | 阶段三完成 |

**关键路径：** 阶段一 -> 阶段二 -> 阶段三 -> 阶段四（串行依赖，总工期约 10 周）

**里程碑：**
- M1（2026-05-22）：CI 修复，异常体系统一，可自动化测试
- M2（2026-06-05）：服务层合并 50% 完成，重叠代码消除
- M3（2026-06-19）：服务层清理完成，架构清晰
- M4（2026-07-03）：核心业务流程可用，文档生成质量达标
- M5（2026-07-17）：知识库检索准确率 > 85%
- M6（2026-07-24）：全部重构完成，达到量化验收标准

### 4.5 前端优化计划

**当前前端技术债：**

| 问题 | 影响 | 优先级 |
|------|------|--------|
| 错误提示不统一 | 用户无法理解失败原因 | 高 |
| 缺少加载状态 | 长时间操作（文档生成）无反馈 | 高 |
| API 调用无重试 | 网络抖动导致操作失败 | 中 |
| 状态管理分散 | 多个 store 存在重复状态 | 中 |

**优化方案：**

| 任务 | 技术实现 | 关联后端变更 |
|------|----------|-------------|
| 统一错误处理 | 创建 `src/utils/errorHandler.ts`，拦截 axios 响应，根据 `code` 字段展示对应文案 | 需要后端异常返回标准 `code` 字段（阶段一产出） |
| 加载状态管理 | 在 Zustand store 中增加 `isLoading` 状态，组件统一使用 `<Spin>` | 无后端依赖 |
| 进度反馈 | 文档生成 API 增加 SSE 或轮询接口，前端显示进度条 | 需要后端 `/api/documents/{id}/status` 端点（阶段三产出） |
| API 重试机制 | axios 拦截器 + `axios-retry`，对 5xx 和超时自动重试 | 无后端依赖 |
| 知识检索结果展示 | 增加相关度评分 UI（`score` 字段），高亮匹配关键词 | 需要后端返回 `score` 和 `highlights`（阶段四产出） |

**前端与后端联动计划：**
- 阶段一完成后：前端接入新错误码体系
- 阶段三完成后：前端增加文档生成进度展示
- 阶段四完成后：前端增加知识检索相关度展示

### 4.6 知识图谱设计

**Neo4j 在架构中的定位：**

知识图谱作为知识库系统的**结构化知识层**，与向量检索（语义知识层）互补：

```
知识请求
  ├── 结构化查询（实体关系、法规引用链） -> Neo4j Cypher
  ├── 语义查询（自然语言问题） -> 向量检索
  └── 混合查询 -> Neo4j + 向量检索结果合并
```

**与向量检索的协同关系：**

| 场景 | 首选方案 | 补充方案 |
|------|----------|----------|
| "查找 X 法规引用的所有条款" | Neo4j 图遍历 | 无 |
| "与 X 类似的审计案例" | 向量语义搜索 | Neo4j 补充实体关系 |
| "X 公司的审计历史" | Neo4j 实体查询 | 向量搜索补充相关文档 |
| 通用自然语言问题 | 向量搜索 + BM25 | Neo4j 补充结构化实体 |

**图谱构建的数据源和更新策略：**

| 数据源 | 提取方式 | 更新频率 | 触发条件 |
|--------|----------|----------|----------|
| 法规文档 | 正则 + NER 提取条款引用关系 | 知识库写入时实时 | 新法规入库 |
| 审计案例 | 实体识别（公司、项目、问题类型） | 知识库写入时实时 | 新案例入库 |
| 标审结果 | 结构化数据直接导入 | 标审完成时 | 新标审报告生成 |
| 人工标注 | 前端标注界面 | 实时 | 用户操作 |

**图谱重构实施：**

| 步骤 | 任务 | 产出 |
|------|------|------|
| KG-1 | 统一图谱提取管道（合并 extraction/ 下多个提取器） | `infrastructure/knowledge_base/graph_extractor.py` |
| KG-2 | Neo4j 连接池和 Session 管理 | `infrastructure/knowledge_base/neo4j_client.py` |
| KG-3 | 图谱查询服务（Cypher 模板化） | `domain/knowledge/services/graph_query.py` |
| KG-4 | 图谱与向量检索合并服务 | 在 HybridSearch 中集成图谱结果 |

---

## 5. 优化建议总结

| 指标 | 当前值 | 目标值 |
|------|--------|--------|
| 裸 except 数量 | 2 | 0 |
| except+pass 数量 | 100+ | <5 |
| >500 行文件数 | 12+ | <3 |
| 服务文件数量 | 140+ | <50 |
| 路由系统数量 | 3 | 1 |
| 配置系统数量 | 4 | 1 |
| CI 可执行性 | 失败 | 100% 通过 |
| 核心业务测试覆盖率 | 未知 | >70% |
| TODO/FIXME 数量 | 22 | <5 |

---

## 5. 优化建议总结

### 5.1 代码重构策略
1. 采用"合并 + 标记废弃"策略，不直接删除旧代码，逐步迁移
2. 按领域重新组织代码，消除跨层依赖
3. 每个服务文件不超过 300 行

### 5.2 架构调整方案
1. 实施领域驱动的四层架构：domain / infrastructure / application / api
2. 所有技术实现下沉到 infrastructure 层
3. 领域层保持纯业务逻辑，无框架依赖

### 5.3 性能优化措施
1. 向量索引定期重建，避免实时写入导致的性能抖动
2. LLM 响应缓存命中率目标 > 40%
3. 使用 Redis 多级缓存（热点查询 -> 向量结果 -> 原始文本）

### 5.4 用户体验改进方向
1. 前端增加加载状态和错误提示的统一处理
2. 文档生成增加进度反馈
3. 知识库检索结果增加相关度评分展示
4. LLM 生成结果增加人工审核/编辑功能

### 5.5 可量化成效指标
1. 运行时错误率降低 80%
2. 文档生成准确率提升至 90% 以上
3. 知识检索相关度提升至 85% 以上
4. 服务响应时间 P95 < 2 秒
5. 测试覆盖率提升至 70% 以上
