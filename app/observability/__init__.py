"""可观测性子包 - Round 71。

子包:
  - tracing:链路追踪(OpenTelemetry 风格的轻量实现)
  - alerting:告警规则引擎
  - profiling:函数级性能剖析
"""
from app.observability.tracing import (
    Span,
    SpanKind,
    SpanStatus,
    Tracer,
    get_tracer,
    trace_context,
    start_span,
)
from app.observability.alerting import (
    Alert,
    AlertLevel,
    AlertRule,
    AlertingEngine,
    get_alerting_engine,
)
from app.observability.profiling import (
    ProfileStats,
    Profiler,
    profile,
    get_profiler,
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
]
