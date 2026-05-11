# 审计系统功能补全与升级设计方案

**日期**: 2026-05-10
**状态**: 已确认
**目标**: 模块化增量增强，自底向上完成所有 TODO 功能补全，完整且可扩展

---

## 1. 总体架构

基于现有项目结构，将 20+ 个 TODO 按依赖关系组织为三个 Layer：

```
┌─────────────────────────────────────────────────────────────┐
│  Layer 3: 业务编排层 (Business Orchestration)                │
│  ┌─────────────────┐  ┌──────────────────────────────┐      │
│  │ 报告生成流水线    │  │ 审查通知编排器                 │      │
│  │ (Pipeline模式)   │  │ (工作流 + 多渠道通知)          │      │
│  └────────┬────────┘  └──────────────┬───────────────┘      │
│           │                          │                       │
├───────────┼──────────────────────────┼───────────────────────┤
│  Layer 2: 中间能力层 (Capability Providers)                  │
│  ┌────────┴────────┐  ┌──────────────┴───────────────┐      │
│  │ 文档导出链       │  │ 通知通道体系                   │      │
│  │ PDF/Excel/Word  │  │ Email/SMS/Webhook/InApp      │      │
│  │ (策略+模板引擎)  │  │ (Provider模式+插件化)         │      │
│  └────────┬────────┘  └──────────────┬───────────────┘      │
│           │           ┌──────────────┴───────────────┐      │
│           │           │ 告警规则引擎                   │      │
│           │           │ (可配置规则+条件评估)          │      │
│           │           └──────────────────────────────┘      │
├───────────┼──────────────────────────────────────────────────┤
│  Layer 1: 基础能力层 (Foundation)                            │
│  ┌────────┴────────┐  ┌──────────────┐  ┌──────────────┐   │
│  │ 文档解析引擎     │  │ Embedding服务 │  │ 实体提取器    │   │
│  │ PDF/Word/Excel  │  │ 多后端可切换  │  │ LLM+规则混合  │   │
│  │ /Image 多格式   │  │ 本地/云端    │  │ 可配置Pipeline│   │
│  └─────────────────┘  └──────────────┘  └──────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

### 核心设计原则

| 原则 | 说明 |
|------|------|
| **Provider/Strategy 模式** | 每个模块定义抽象接口，具体实现可替换 |
| **配置化驱动** | 所有 Provider 选择通过配置决定，无需改代码 |
| **自底向上验收** | Layer 1 → 验证 → Layer 2 → 验证 → Layer 3 |
| **向下兼容** | 新模块通过适配器连接现有服务，不破坏已有 API |

### TODO 覆盖清单

| 层级 | 模块 | 涉及文件 | TODO 数 |
|------|------|----------|---------|
| Layer 1 | 文档解析引擎 | `document_tasks.py` | 5 |
| Layer 1 | Embedding 服务 | `evidence_service.py` | 3 |
| Layer 1 | 实体提取器 | `extractor.py`, `extended_audit_rules_manager.py` | 2 |
| Layer 2 | 文档导出链 | `report_tasks.py` | 4 |
| Layer 2 | 通知通道体系 | `exception_service.py`, `review_service.py` | 6 |
| Layer 2 | 告警规则引擎 | `exception_service.py` | 1 |
| Layer 3 | 报告生成流水线 | `report_service.py` | 1 |
| Layer 3 | 审查通知编排器 | `review_service.py` | 3 |
| 辅助 | 知识库集成 | `training_data_generator.py` | 2 |
| 辅助 | 格式扩展 | `contract_risk_api.py` | 1 |

---

## 2. Layer 1 — 基础能力层

### 2.1 文档解析引擎 (`app/services/document/`)

统一的多格式文档解析入口，支持 PDF/Word/Excel/Image，可扩展新格式。

**目录结构**：

```
app/services/document/
├── __init__.py
├── base.py              # DocumentParser 抽象基类 + ParserRegistry
├── registry.py           # 格式-解析器注册表，支持自动发现
├── providers/
│   ├── __init__.py
│   ├── pdf_parser.py     # PDF 解析 (PyMuPDF/pdfplumber)
│   ├── word_parser.py    # Word 解析 (python-docx)
│   ├── excel_parser.py   # Excel 解析 (openpyxl)
│   ├── image_parser.py   # 图片 OCR 解析 (集成 ocr_service)
│   └── text_parser.py    # 纯文本解析（兜底）
├── manager.py            # DocumentManager 统一调度
└── config.py             # 解析器配置项
```

**核心接口**：

```python
class DocumentParser(ABC):
    """文档解析器抽象基类"""
    @abstractmethod
    def supported_formats(self) -> List[str]: ...
    @abstractmethod
    async def parse(self, file_path: str, options: ParseOptions) -> ParseResult: ...
    @abstractmethod
    async def extract_text(self, file_path: str) -> str: ...
    @abstractmethod
    async def extract_metadata(self, file_path: str) -> Dict: ...

class ParserRegistry:
    def register(self, parser: DocumentParser) -> None: ...
    def get_parser(self, format: str) -> DocumentParser: ...
    def list_formats(self) -> List[str]: ...
```

**交付物**：`base.py`, `registry.py`, 5 个 parser 实现, `manager.py`, `config.py` (~820 行)

---

### 2.2 Embedding 服务 (`app/services/embedding/`)

统一嵌入服务，支持 Sentence-Transformers / Ollama / OpenAI 后端。

**目录结构**：

```
app/services/embedding/
├── __init__.py
├── base.py              # EmbeddingProvider 抽象基类
├── registry.py           # Provider 注册表
├── providers/
│   ├── __init__.py
│   ├── sentence_transformer.py  # 本地模型（默认）
│   ├── ollama_provider.py       # Ollama API
│   ├── openai_provider.py       # OpenAI 兼容格式
│   └── mock_provider.py         # Mock（测试用）
├── service.py            # EmbeddingService 统一入口
└── config.py             # 模型配置 + 缓存策略
```

**核心接口**：

```python
class EmbeddingProvider(ABC):
    @abstractmethod
    async def embed(self, texts: List[str]) -> List[List[float]]: ...
    @abstractmethod
    async def embed_query(self, query: str) -> List[float]: ...
    @property
    @abstractmethod
    def dimension(self) -> int: ...

class EmbeddingService:
    def __init__(self, provider: EmbeddingProvider, cache: EmbeddingCache): ...
    async def embed_documents(self, texts: List[str]) -> np.ndarray: ...
    async def embed_query(self, query: str) -> np.ndarray: ...
    async def similarity(self, a: np.ndarray, b: np.ndarray) -> float: ...
```

**配置项**：
- `EMBEDDING_PROVIDER=sentence_transformer|ollama|openai`
- `EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5|qwen3:8b|text-embedding-ada-002`
- 内置 LRU 缓存

**交付物**：`base.py`, `registry.py`, 4 个 provider, `service.py`, `config.py` (~570 行)

---

### 2.3 实体提取器 (`app/services/extraction/`)

混合策略审计实体提取，LLM + 规则双重保障。

**目录结构**：

```
app/services/extraction/
├── __init__.py
├── base.py              # EntityExtractor 抽象基类
├── pipeline.py           # 可编排提取 Pipeline
├── extractors/
│   ├── __init__.py
│   ├── llm_extractor.py      # LLM 驱动的实体提取
│   ├── regex_extractor.py    # 正则规则提取
│   ├── ner_extractor.py      # NER 模型提取（集成 audit_ner）
│   └── keyword_extractor.py  # 关键词密度提取
├── merger.py             # 多源实体合并 + 去重 + 置信度评分
└── config.py             # 提取规则配置
```

**核心接口**：

```python
class EntityExtractor(ABC):
    @abstractmethod
    async def extract(self, text: str, context: ExtractionContext) -> List[Entity]: ...

class ExtractionPipeline:
    def __init__(self, stages: List[EntityExtractor], merger: EntityMerger): ...
    async def extract(self, text: str, context: ExtractionContext) -> ExtractionResult: ...
```

**关键特性**：LLM 主路径 + 正则兜底，独立替换，置信度评分，审计专用实体类型

**交付物**：`base.py`, `pipeline.py`, 4 个 extractor, `merger.py`, `config.py` (~640 行)

---

## 3. Layer 2 — 中间能力层

### 3.1 文档导出链 (`app/services/export/`)

统一多格式导出服务，支持 PDF/Excel/Word/HTML，模板化 + 策略模式。

**目录结构**：

```
app/services/export/
├── __init__.py
├── base.py                  # Exporter 抽象基类 + ExportContext
├── registry.py               # 格式-导出器注册表
├── pipeline.py               # 链式导出流水线
├── providers/
│   ├── __init__.py
│   ├── pdf_exporter.py       # PDF (WeasyPrint/ReportLab)
│   ├── excel_exporter.py     # Excel (openpyxl, 多Sheet+样式)
│   ├── word_exporter.py      # Word (python-docx, 模板)
│   └── html_exporter.py      # HTML (Jinja2 模板)
├── templates/
│   ├── audit_report.jinja2
│   ├── analysis_result.jinja2
│   └── statistics.jinja2
├── styler.py                 # 统一样式管理器
└── config.py
```

**核心接口**：

```python
class BaseExporter(ABC):
    @abstractmethod
    async def export(self, data: ExportData, options: ExportOptions) -> ExportResult: ...

class ExportPipeline:
    """链式：模板渲染 → 格式转换 → 样式 → 输出"""
    async def execute(self, data: AuditData, context: ExportContext) -> bytes: ...

class ExportContext:
    template: str
    variables: Dict
    style_config: StyleConfig
    watermark: Optional[str]
    page_config: PageConfig
```

**交付物**：`base.py`, `registry.py`, `pipeline.py`, 4 个 exporter, 3 个模板, `styler.py`, `config.py` (~900 行)

---

### 3.2 通知通道体系 (`app/services/notification/`)

多渠道、插件化通知分发系统，Email/Webhook/站内消息，可配置优先级和回退。

**目录结构**：

```
app/services/notification/
├── __init__.py
├── base.py                  # Notifier 抽象基类 + Message
├── registry.py               # Channel 注册表
├── dispatcher.py             # 分发器（路由+优先级+回退）
├── channels/
│   ├── __init__.py
│   ├── email_channel.py      # SMTP + HTML 模板
│   ├── inapp_channel.py      # 站内消息（数据库+前端轮询）
│   ├── webhook_channel.py    # 企业微信/钉钉/飞书
│   └── log_channel.py        # 日志通道（开发用）
├── templates/
│   ├── review_assigned.jinja2
│   ├── review_completed.jinja2
│   ├── exception_alert.jinja2
│   └── report_ready.jinja2
├── models.py                # 通知记录数据模型
├── priority.py              # 优先级策略
└── config.py
```

**核心接口**：

```python
class Message:
    title: str; content: str; recipients: List[str]
    priority: Priority; channel_hints: List[str]; metadata: Dict

class BaseChannel(ABC):
    @abstractmethod
    async def send(self, message: Message) -> SendResult: ...
    @abstractmethod
    async def is_available(self) -> bool: ...
    @property
    @abstractmethod
    def channel_name(self) -> str: ...

class NotificationDispatcher:
    """智能分发：优先级选渠道 → 失败回退 → 记录历史"""
    async def dispatch(self, message: Message) -> DispatchResult: ...
    async def broadcast(self, message: Message) -> List[DispatchResult]: ...
```

**交付物**：`base.py`, `registry.py`, `dispatcher.py`, 4 个 channel, 4 个模板, `models.py`, `priority.py`, `config.py` (~1000 行)

---

### 3.3 告警规则引擎 (`app/services/alerting/`)

可配置的告警规则引擎，条件组合、阈值触发、冷却机制。

**目录结构**：

```
app/services/alerting/
├── __init__.py
├── engine.py                # 规则引擎核心
├── models.py                # Rule + Condition + Alert
├── conditions/
│   ├── __init__.py
│   ├── threshold.py         # 阈值条件
│   ├── pattern.py           # 模式匹配
│   ├── rate.py              # 频率条件
│   └── composite.py         # 组合条件 (AND/OR/NOT)
├── rules.py                  # 默认规则定义
├── evaluator.py              # 周期性评估器
└── config.py
```

**核心接口**：

```python
class Condition(ABC):
    @abstractmethod
    async def evaluate(self, context: AlertContext) -> bool: ...

class AlertRule:
    name: str; condition: Condition
    severity: AlertSeverity; cooldown_seconds: int

class AlertEngine:
    async def evaluate_rules(self, context: AlertContext) -> List[Alert]: ...
    async def fire_alert(self, rule: AlertRule, context: AlertContext): ...
```

**交付物**：`engine.py`, `models.py`, 4 个 condition, `rules.py`, `evaluator.py`, `config.py` (~600 行)

---

## 4. Layer 3 — 业务编排层

### 4.1 报告生成流水线 (`app/services/report/pipeline.py`)

6 阶段流水线：数据收集 → 内容生成 → 法规匹配 → 证据附件 → 格式渲染 → 最终导出。

**目录结构**：

```
app/services/report/
├── pipeline.py
├── stages/
│   ├── __init__.py
│   ├── data_collection.py       # 阶段1
│   ├── content_generation.py    # 阶段2 (LLM)
│   ├── regulation_matching.py   # 阶段3
│   ├── evidence_attachment.py   # 阶段4
│   ├── format_render.py         # 阶段5
│   └── final_export.py          # 阶段6 (调用 ExportPipeline)
├── context.py                   # PipelineContext
├── checkpoint.py                # 检查点机制
└── config.py
```

**核心接口**：

```python
class PipelineContext:
    audit_id: str; findings: List; regulations: List
    generated_content: Optional[str]
    rendered_document: Optional[bytes]
    stage_results: Dict[str, Any]

class PipelineStage(ABC):
    @abstractmethod
    async def execute(self, ctx: PipelineContext) -> PipelineContext: ...
    def rollback(self, ctx: PipelineContext) -> None: ...

class ReportPipeline:
    async def generate(self, audit_id: str) -> ReportResult: ...
    async def resume(self, checkpoint_id: str) -> ReportResult: ...
```

**交付物**：`pipeline.py`, 6 个 stage, `context.py`, `checkpoint.py`, `config.py` (~800 行)

---

### 4.2 审查通知编排器 (`app/services/review/notification_orchestrator.py`)

审查流程通知按工作流自动触发，多角色、多阶段通知自动化。

**目录结构**：

```
app/services/review/
├── notification_orchestrator.py
├── workflows/
│   ├── __init__.py
│   ├── audit_review.py
│   ├── bid_review.py
│   └── quality_review.py
├── triggers.py
└── templates/
    ├── audit_review/
    ├── bid_review/
    └── quality_review/
```

**核心接口**：

```python
class ReviewEvent:
    event_type: ReviewEventType; review_id: str
    assignee: str; reviewer: str; context: Dict

class WorkflowNotifier(ABC):
    async def on_assigned(self, event: ReviewEvent) -> None: ...
    async def on_completed(self, event: ReviewEvent) -> None: ...
    async def on_rejected(self, event: ReviewEvent) -> None: ...
    async def on_escalated(self, event: ReviewEvent) -> None: ...

class NotificationOrchestrator:
    async def handle_event(self, event: ReviewEvent) -> None: ...
    def register_workflow(self, workflow: WorkflowNotifier) -> None: ...
```

**交付物**：`notification_orchestrator.py`, 3 个 workflow, `triggers.py`, 模板 (~500 行)

---

### 4.3 辅助模块

**知识库集成** (`app/services/training_data/`)：
- `integration.py` — 知识库适配器
- `regulation_fetcher.py` — 法规获取
- `case_fetcher.py` — 案例获取
- `syncer.py` — 同步策略

**格式扩展**：`contract_risk_api.py` 集成 ParserRegistry 扩展支持格式列表

---

## 5. 交付物汇总

| 层级 | 新增文件数 | 代码行数 | TODO 消除 |
|------|-----------|---------|----------|
| Layer 1 | ~16 | ~2130 | 10 |
| Layer 2 | ~25 | ~2500 | 10 |
| Layer 3 | ~20 | ~1530 | 6 |
| 适配旧接口 | ~5 | ~300 | - |
| **合计** | **~66** | **~6460** | **26** |

---

## 6. 实施策略

1. **Phase 1 - Layer 1**：文档解析引擎 → Embedding 服务 → 实体提取器
2. **Phase 2 - Layer 2**：文档导出链 → 通知通道体系 → 告警规则引擎
3. **Phase 3 - Layer 3**：报告生成流水线 → 审查通知编排器 → 辅助模块
4. **Phase 4 - 集成**：适配旧接口、验证全链路、清理旧 TODO 注释

每个 Phase 完成后独立验证，确保向下兼容。