"""Pydantic schemas for API responses.

R2 知识库 schema 统一:
  - 消除散落 dict 返回,所有 API 出口走显式 Pydantic model
  - 复用 PaginatedResponse,不再每次手写
"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    code: int = 0
    message: str = "success"
    data: T | None = None


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T] = []
    total: int = 0
    page: int = 1
    page_size: int = 20
    total_pages: int = 0  # R150: 添加缺失字段，与前端 PaginatedResponse.totalPages 对应

    model_config = {"populate_by_name": True}

    @classmethod
    def of(cls, items: list[T], total: int, page: int, page_size: int) -> PaginatedResponse[T]:
        total_pages = (total + page_size - 1) // page_size if page_size > 0 else 0
        return cls(items=items, total=total, page=page, page_size=page_size, total_pages=total_pages)


# ──────────────────────────────────────────────────────────
# R2: 知识库 Pydantic schema 统一
# ──────────────────────────────────────────────────────────

class KnowledgeItemBase(BaseModel):
    """知识库条目基础字段。"""

    title: str = Field(..., min_length=1, max_length=500, description="标题")
    content: str = Field(..., min_length=1, description="内容")
    category: str = Field(default="general", max_length=100, description="分类")


class KnowledgeItemCreate(KnowledgeItemBase):
    """创建知识库条目请求体。"""

    pass


class KnowledgeItemUpdate(BaseModel):
    """更新知识库条目请求体 — 所有字段可选。"""

    title: str | None = Field(default=None, min_length=1, max_length=500)
    content: str | None = Field(default=None, min_length=1)
    category: str | None = Field(default=None, max_length=100)


class KnowledgeItemResponse(KnowledgeItemBase):
    """知识库条目响应。"""

    id: str
    version: int
    created_at: str | None = None
    updated_at: str | None = None

    model_config = {"from_attributes": True}


class KnowledgeSearchHit(BaseModel):
    """知识库单条搜索命中。"""

    id: str
    title: str
    content: str
    category: str
    score: float = 0.0
    snippet: str | None = None  # highlight 模式
    source: str = "db"  # "vector" | "db"


class KnowledgeSearchResponse(BaseModel):
    """知识库搜索结果。

    Phase 2 Task 4 新增两个**可选**字段（向后兼容：都有缺省值，旧调用方只给
    total/results 也照样通过校验；既有字段的语义一个字没改）：

      - `index_state`：向量索引此刻的真实状态，取值 `healthy|empty|degraded|unavailable`
        （与 `/stats` 的 `vector_status` 同一套标签）。它存在的唯一理由：
        `total == 0` 时调用方必须能看出是"索引活着但没匹配上"还是"索引死了"——
        后者以前在响应里长得和前者一模一样。
      - `vector_used`：本次检索**向量一路是否给出了候选**。混合检索会回退到
        BM25/DB，所以 `total > 0` 并不等于"语义检索参与了这次结果"。
        注意它与 `_last_vector_error` 同族，是服务实例上的诊断记录（容器单例，
        并发下不保证与本次请求严格一一对应），所以它适合用来解释"为什么结果为空"，
        不适合当成授权或计费依据。
        **复位在请求入口**（Phase 2 Task 4 修复轮 1 / F-2）：`KnowledgeService.search()`
        一进来就把它清零，所以连"空 query / 纯空白 query"这类早退请求也不会把
        上一位请求的命中数读成自己的。空 query 的响应因此是
        `vector_used=false` + `index_state` 照实报（"这次没用向量"与"索引是死的"
        仍然是两件事）。
    """

    total: int
    results: list[KnowledgeSearchHit]
    query: str = ""
    mode: str = "hybrid"
    took_ms: int = 0
    index_state: str = "unavailable"
    vector_used: bool = False


class IssueMatchRequest(BaseModel):
    """关键词匹配问题请求体。"""

    keywords: list[str] = Field(..., min_length=1, max_length=50)
    category: str | None = None
    severity: str | None = None
    top_k: int = Field(default=10, ge=1, le=100)


class KnowledgeCategoryStats(BaseModel):
    """知识库分类统计。"""

    total: int = 0
    by_category: dict[str, int] = Field(default_factory=dict)


class KnowledgeListCursorResponse(BaseModel):
    """知识库游标分页结果。"""

    items: list[KnowledgeItemResponse]
    next_cursor: str | None = None
    has_more: bool = False
    total: int = 0


class KnowledgeDeleteResponse(BaseModel):
    """删除条目响应。"""

    deleted: bool
    id: str


class KnowledgeExportItem(BaseModel):
    """知识库导出条目。"""

    id: str
    title: str
    content: str
    category: str
    version: int
    created_at: str | None = None
    updated_at: str | None = None


class KnowledgeExportResponse(BaseModel):
    """知识库导出结果。"""

    total: int
    items: list[KnowledgeExportItem]
    format: str = "json"
    category: str | None = None


class KnowledgeBulkCreateRequest(BaseModel):
    """R9: 批量创建知识库条目。"""

    items: list[KnowledgeItemCreate] = Field(..., min_length=1, max_length=500)
    skip_duplicates: bool = Field(default=True, description="按 title 跳过重复")


class KnowledgeBulkCreateItem(BaseModel):
    """R9: 批量创建单项结果。"""

    id: str | None = None
    title: str
    status: str  # "created" | "skipped" | "failed"
    error: str | None = None


class KnowledgeBulkCreateResponse(BaseModel):
    """R9: 批量创建结果汇总。"""

    total: int
    created: int
    skipped: int
    failed: int
    items: list[KnowledgeBulkCreateItem]


class KnowledgeBulkDeleteRequest(BaseModel):
    """R9: 批量删除知识库条目。"""

    ids: list[str] = Field(..., min_length=1, max_length=500)


class KnowledgeBulkDeleteResponse(BaseModel):
    """R9: 批量删除结果。"""

    requested: int
    deleted: int
    failed: int
    failed_ids: list[str] = Field(default_factory=list)


class KnowledgeIssueDetailResponse(BaseModel):
    """问题详情。"""

    issue: KnowledgeItemResponse
    regulations: list[KnowledgeSearchHit] = Field(default_factory=list)


class KnowledgeCaseDetailResponse(BaseModel):
    """案例详情。"""

    case: KnowledgeItemResponse


# ──────────────────────────────────────────────────────────
# R10 报告生成 schemas
# ──────────────────────────────────────────────────────────

class ReportGenerateRequest(BaseModel):
    """报告生成请求。"""

    issues: list[dict[str, Any]] = Field(default_factory=list, description="问题列表")
    project_name: str | None = None
    analysis_summary: str | None = None
    format: str = Field(default="markdown", pattern="^(markdown|json)$")


class ReportGenerateResponse(BaseModel):
    """报告生成响应。"""

    project_name: str | None = None
    format: str
    content: str
    byte_size: int
    issues_count: int
    generated_at: str


# ──────────────────────────────────────────────────────────
# R11 OCR schemas
# ──────────────────────────────────────────────────────────

class OcrRecognizeResponse(BaseModel):
    """OCR 识别响应。"""

    text: str
    backend: str  # paddle | easy | tesseract | none
    confidence: float = 0.0
    blocks: list[dict[str, Any]] = Field(default_factory=list)
    duration_ms: float = 0.0
    chars_count: int = 0
    backend_fallback_used: bool = False
    error: str | None = None


class OcrBackendInfoResponse(BaseModel):
    """OCR 后端信息响应。"""

    configured_backend: str
    fallback_enabled: bool
    forced_by_env: str | None = None
    available_backends: list[str] = Field(default_factory=list)
    active_backend: str | None = None


# ──────────────────────────────────────────────────────────
# R12 文档处理 schemas
# ──────────────────────────────────────────────────────────

class DocumentProcessRequest(BaseModel):
    """文档处理请求。"""

    file_id: str = Field(..., description="上传后返回的文件 ID")
    auto_ocr: bool = Field(default=True, description="PDF/图片自动 OCR")
    max_pages: int = Field(default=10, ge=1, le=100, description="PDF 最大页数")


class DocumentProcessResponse(BaseModel):
    """文档处理响应。"""

    file_id: str
    filename: str
    file_type: str
    text: str
    length: int
    used_ocr: bool = False
    ocr_backend: str | None = None
    duration_ms: float = 0.0
    error: str | None = None


# ──────────────────────────────────────────────────────────
# R14 AI 对话 schemas
# ──────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    """AI 对话请求。"""

    messages: list[dict[str, Any]] = Field(..., min_length=1, max_length=50)
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=8192)
    stream: bool = Field(default=False, description="R14: 是否流式输出")


class ChatResponse(BaseModel):
    """AI 对话响应。"""

    content: str
    model: str | None = None
    usage: dict[str, int] = Field(default_factory=dict)
    duration_ms: float = 0.0
    fallback_used: bool = False


# ──────────────────────────────────────────────────────────
# R18 案例库 schemas
# ──────────────────────────────────────────────────────────

class CaseItemResponse(BaseModel):
    """案例响应。"""

    case_id: str
    title: str
    domain: str
    severity: str
    summary: str
    description: str
    findings: list[str] = Field(default_factory=list)
    regulations: list[str] = Field(default_factory=list)
    amount: float = 0.0
    year: int = 0
    region: str = ""
    tags: list[str] = Field(default_factory=list)
    remediation: str = ""
    lessons: str = ""
    references: list[str] = Field(default_factory=list)
    created_at: float = 0.0
    updated_at: float = 0.0

    model_config = {"from_attributes": True}


class CaseSearchResponse(BaseModel):
    """案例搜索响应。"""

    total: int
    results: list[CaseItemResponse]
    query: str = ""
    domain: str | None = None
    severity: str | None = None
    took_ms: int = 0


class CaseStatsResponse(BaseModel):
    """案例库统计。"""

    total: int
    by_domain: dict[str, int] = Field(default_factory=dict)
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_tag: dict[str, int] = Field(default_factory=dict)
    total_amount: float = 0.0
    high_severity_count: int = 0


class CaseSimilarResponse(BaseModel):
    """相似案例响应。"""

    source_case_id: str
    similar: list[CaseItemResponse]
    count: int


class CaseRemediationRequest(BaseModel):
    """案例整改建议生成请求。"""

    context: str | None = Field(default=None, max_length=5000, description="额外上下文")
    style: str = Field(default="formal", pattern="^(formal|concise|detailed)$")


class CaseRemediationResponse(BaseModel):
    """案例整改建议响应。"""

    case_id: str
    title: str
    remediation: str
    lessons: str
    regulations: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    generated_at: str
    style: str
    duration_ms: float = 0.0


# ──────────────────────────────────────────────────────────
# R19 规则引擎 schemas
# ──────────────────────────────────────────────────────────

class RuleResponse(BaseModel):
    """单条规则响应。"""

    code: str
    name: str
    domain: str
    severity: str
    pattern: str
    regulation: str
    description: str = ""
    remediation: str = ""


class RuleListResponse(BaseModel):
    """规则列表响应。"""

    total: int
    rules: list[RuleResponse]
    domain: str | None = None
    severity: str | None = None


class RuleStatsResponse(BaseModel):
    """规则统计响应。"""

    total: int
    by_domain: dict[str, int] = Field(default_factory=dict)
    by_severity: dict[str, int] = Field(default_factory=dict)


class RuleMatchRequest(BaseModel):
    """规则匹配请求。"""

    text: str = Field(..., min_length=1, max_length=200000, description="待分析文本")
    context_chars: int = Field(default=40, ge=0, le=200, description="上下文截取长度")
    domain: str | None = Field(default=None, description="限定领域")
    severity: str | None = Field(default=None, description="限定严重度")


class RuleMatchInfo(BaseModel):
    """单条匹配信息。"""

    code: str
    name: str
    domain: str
    severity: str
    regulation: str
    remediation: str
    matched_text: str
    excerpt: str = ""
    position: list[int] = Field(default_factory=list)


class RuleMatchResponse(BaseModel):
    """规则匹配结果。"""

    total: int
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_domain: dict[str, int] = Field(default_factory=dict)
    matches: list[RuleMatchInfo]
    text_length: int
    took_ms: int = 0


# ──────────────────────────────────────────────────────────
# R20 业务辅助 schemas
# ──────────────────────────────────────────────────────────

class DashboardSummaryResponse(BaseModel):
    """仪表盘汇总。"""

    projects: dict[str, Any] = Field(default_factory=dict)
    evidences: dict[str, Any] = Field(default_factory=dict)
    knowledge: dict[str, Any] = Field(default_factory=dict)
    rules: dict[str, Any] = Field(default_factory=dict)
    cases: dict[str, Any] = Field(default_factory=dict)
    llm: dict[str, Any] = Field(default_factory=dict)
    cache: dict[str, Any] = Field(default_factory=dict)
    # N106：本次汇总里读失败、已显式降级的节名（空列表 = 七节都是真数）。
    # 降级节的数值为 None 且带 `degraded: true`，不能当 0 读。
    degraded_sections: list[str] = Field(default_factory=list)
    generated_at: str
    uptime_seconds: float = 0.0


class DashboardTrendPoint(BaseModel):
    """趋势点。"""

    bucket: str
    label: str
    value: int
    extra: dict[str, Any] = Field(default_factory=dict)


class DashboardTrendResponse(BaseModel):
    """趋势响应。"""

    metric: str
    granularity: str  # day | week | month
    points: list[DashboardTrendPoint]
    summary: dict[str, Any] = Field(default_factory=dict)


class AuditLogEntryResponse(BaseModel):
    """审计日志条目响应。"""

    entry_id: str
    actor: str
    action: str
    target: str = ""
    timestamp: str
    ip: str = ""
    user_agent: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    success: bool = True
    error: str = ""


class AuditLogListResponse(BaseModel):
    """易失活动日志列表响应（N107：与可验链的审计轨迹分开）。"""

    total: int
    items: list[AuditLogEntryResponse]
    # N107：把“这不是那本可验链的审计账”写进契约本身，而不是只写在注释/文档里。
    source: str = "in_memory_activity_log"
    authoritative: bool = False
    volatile: bool = True
    tamper_evident: bool = False
    note: str = ""


class AuditLogStatsResponse(BaseModel):
    """易失活动日志统计（N107：非权威、不写哈希链）。"""

    total: int
    success: int
    failure: int
    top_actions: list[list[Any]] = Field(default_factory=list)
    top_actors: list[list[Any]] = Field(default_factory=list)
    source: str = "in_memory_activity_log"
    authoritative: bool = False
    volatile: bool = True
    tamper_evident: bool = False
    note: str = ""



# ──────────────────────────────────────────────────────────
# MT-4 数据脱敏和 PII 检测 schemas
# ──────────────────────────────────────────────────────────

class MaskingRequest(BaseModel):
    """数据脱敏请求。"""

    data: Any = Field(..., description="待脱敏的数据(支持 dict/list/str)")
    deep: bool = Field(default=True, description="是否递归处理嵌套结构")


class MaskingResponse(BaseModel):
    """数据脱敏响应。"""

    masked_data: Any
    fields_masked: int = 0
    original_type: str = ""


class PIIDetectionRequest(BaseModel):
    """PII 检测请求。"""

    data: Any = Field(..., description="待检测的数据(支持 dict/list/str)")


class PIIMatchItem(BaseModel):
    """单条 PII 匹配。"""

    category: str
    value: str
    start: int
    end: int
    masked: str
    path: str = ""


class PIIDetectionResponse(BaseModel):
    """PII 检测响应。"""

    total_matches: int
    matches: list[PIIMatchItem]
    categories_found: list[str] = Field(default_factory=list)


class MaskingRuleInfo(BaseModel):
    """脱敏规则信息。"""

    category: str
    description: str
    example_input: str = ""
    example_output: str = ""


class MaskingRulesResponse(BaseModel):
    """脱敏规则列表响应。"""

    rules: list[MaskingRuleInfo]
    pii_categories: list[dict[str, str]]
    secret_keys: list[str] = Field(default_factory=list)


class MaskingTestRequest(BaseModel):
    """脱敏测试请求。"""

    sample_data: Any = Field(..., description="待测试的样本数据")
    categories: list[str] | None = Field(default=None, description="限定检测的 PII 类别")


class MaskingTestResponse(BaseModel):
    """脱敏测试响应。"""

    original: Any
    masked: Any
    pii_detected: list[PIIMatchItem] = Field(default_factory=list)
    summary: str = ""


# ──────────────────────────────────────────────────────────
# MT-2 审计抽样 schemas
# ──────────────────────────────────────────────────────────

class RandomSamplingRequest(BaseModel):
    """随机抽样请求。"""

    population: list[Any] = Field(..., min_length=1, description="总体数据列表")
    sample_size: int = Field(..., ge=1, description="样本量")
    confidence_level: float = Field(default=0.95, gt=0, le=1, description="置信水平")


class StratifiedSamplingRequest(BaseModel):
    """分层抽样请求。"""

    population: list[dict[str, Any]] = Field(..., min_length=1, description="总体数据(字典列表)")
    strata_field: str = Field(..., min_length=1, description="分层字段名")
    sample_size: int = Field(..., ge=1, description="样本量")
    confidence_level: float = Field(default=0.95, gt=0, le=1, description="置信水平")


class MonetarySamplingRequest(BaseModel):
    """货币单元抽样请求。"""

    items: list[Any] = Field(..., min_length=1, description="条目列表")
    values: list[float] = Field(..., min_length=1, description="金额列表(与 items 等长)")
    sample_size: int = Field(..., ge=1, description="样本量")
    confidence_level: float = Field(default=0.95, gt=0, le=1, description="置信水平")


class SystematicSamplingRequest(BaseModel):
    """系统抽样请求。"""

    population: list[Any] = Field(..., min_length=1, description="总体数据列表")
    interval: int = Field(..., ge=1, description="抽样间隔")
    confidence_level: float = Field(default=0.95, gt=0, le=1, description="置信水平")


class SamplingResponse(BaseModel):
    """抽样结果响应。"""

    method: str
    sample_size: int
    population_size: int
    confidence_level: float
    items: list[Any] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class SamplingMethodInfo(BaseModel):
    """抽样方法信息。"""

    id: str
    name: str
    description: str


class SamplingMethodsResponse(BaseModel):
    """抽样方法列表响应。"""

    methods: list[SamplingMethodInfo]
    total: int


# 类型别名:分页知识库条目响应
KnowledgeItemPageResponse = PaginatedResponse[KnowledgeItemResponse]


__all__ = [
    "APIResponse",
    "PaginatedResponse",
    "KnowledgeItemBase",
    "KnowledgeItemCreate",
    "KnowledgeItemUpdate",
    "KnowledgeItemResponse",
    "KnowledgeItemPageResponse",
    "KnowledgeSearchHit",
    "KnowledgeSearchResponse",
    "IssueMatchRequest",
    "KnowledgeCategoryStats",
    "KnowledgeListCursorResponse",
    "KnowledgeDeleteResponse",
    "KnowledgeExportItem",
    "KnowledgeExportResponse",
    "KnowledgeBulkCreateRequest",
    "KnowledgeBulkCreateItem",
    "KnowledgeBulkCreateResponse",
    "KnowledgeBulkDeleteRequest",
    "KnowledgeBulkDeleteResponse",
    "KnowledgeIssueDetailResponse",
    "KnowledgeCaseDetailResponse",
    "ReportGenerateRequest",
    "ReportGenerateResponse",
    "OcrRecognizeResponse",
    "OcrBackendInfoResponse",
    "DocumentProcessRequest",
    "DocumentProcessResponse",
    "ChatRequest",
    "ChatResponse",
    "CaseItemResponse",
    "CaseSearchResponse",
    "CaseStatsResponse",
    "CaseSimilarResponse",
    "CaseRemediationRequest",
    "CaseRemediationResponse",
    "RuleResponse",
    "RuleListResponse",
    "RuleStatsResponse",
    "RuleMatchRequest",
    "RuleMatchInfo",
    "RuleMatchResponse",
    "DashboardSummaryResponse",
    "DashboardTrendPoint",
    "DashboardTrendResponse",
    "AuditLogEntryResponse",
    "AuditLogListResponse",
    "AuditLogStatsResponse",
    "MaskingRequest",
    "MaskingResponse",
    "PIIDetectionRequest",
    "PIIMatchItem",
    "PIIDetectionResponse",
    "MaskingRuleInfo",
    "MaskingRulesResponse",
    "MaskingTestRequest",
    "MaskingTestResponse",
    "RandomSamplingRequest",
    "StratifiedSamplingRequest",
    "MonetarySamplingRequest",
    "SystematicSamplingRequest",
    "SamplingResponse",
    "SamplingMethodInfo",
    "SamplingMethodsResponse",
]
