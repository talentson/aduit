"""可观测性子包 - Round 71。

子包:
  - tracing:链路追踪(OpenTelemetry 风格的轻量实现)
  - alerting:告警规则引擎
  - profiling:函数级性能剖析
  - prometheus_metrics:Prometheus 指标收集
"""
from app.observability.alerting import (
    Alert,
    AlertingEngine,
    AlertLevel,
    AlertRule,
    get_alerting_engine,
)
from app.observability.profiling import (
    Profiler,
    ProfileStats,
    get_profiler,
    profile,
)
from app.observability.prometheus_metrics import (
    AUDIT_PROJECTS_CREATED,
    CACHE_HIT_RATE,
    CACHE_HITS_TOTAL,
    CACHE_MISSES_TOTAL,
    DB_CONNECTION_ERRORS_TOTAL,
    DB_POOL_CHECKED_OUT,
    DB_POOL_SIZE,
    DB_QUERY_DURATION,
    HTTP_REQUEST_DURATION,
    HTTP_REQUESTS_TOTAL,
    KNOWLEDGE_ITEMS_SEARCHED,
    LLM_REQUEST_DURATION,
    LLM_REQUEST_TOTAL,
    PROCESS_START_TIME,
    REPORTS_GENERATED,
    generate_metrics,
    get_content_type,
    is_available,
    record_cache_hit,
    record_cache_miss,
    record_db_query,
    record_http_request,
    record_llm_request,
)
from app.observability.tracing import (
    Span,
    SpanKind,
    SpanStatus,
    Tracer,
    get_tracer,
    start_span,
    trace_context,
)

__all__ = [
    "Span",
    "SpanKind",
    "SpanStatus",
    "Tracer",
    "get_tracer",
    "trace_context",
    "start_span",
    "Alert",
    "AlertLevel",
    "AlertRule",
    "AlertingEngine",
    "get_alerting_engine",
    "ProfileStats",
    "Profiler",
    "profile",
    "get_profiler",
    # Prometheus metrics
    "HTTP_REQUESTS_TOTAL",
    "HTTP_REQUEST_DURATION",
    "DB_QUERY_DURATION",
    "DB_CONNECTION_ERRORS_TOTAL",
    "DB_POOL_SIZE",
    "DB_POOL_CHECKED_OUT",
    "CACHE_HITS_TOTAL",
    "CACHE_MISSES_TOTAL",
    "CACHE_HIT_RATE",
    "AUDIT_PROJECTS_CREATED",
    "KNOWLEDGE_ITEMS_SEARCHED",
    "REPORTS_GENERATED",
    "LLM_REQUEST_TOTAL",
    "LLM_REQUEST_DURATION",
    "PROCESS_START_TIME",
    "record_http_request",
    "record_db_query",
    "record_cache_hit",
    "record_cache_miss",
    "record_llm_request",
    "generate_metrics",
    "get_content_type",
    "is_available",
]
