"""Prometheus 指标收集 - 基于 prometheus-client 库。

设计要点:
  - 使用 prometheus_client 官方库,支持标准 Histogram/Counter/Gauge
  - 指标命名与 alert_rules.yml 保持一致
  - HTTP 指标由 PerformanceMiddleware 自动写入
  - 业务指标由各 service 层按需调用
  - prometheus_client 不可用时 graceful fallback(空操作)

指标清单:
  HTTP:
    - http_requests_total (Counter) — method, endpoint, status
    - http_request_duration_seconds (Histogram) — method, endpoint
  数据库:
    - db_query_duration_seconds (Histogram) — query_type
    - db_connection_errors_total (Counter)
    - db_pool_size / db_pool_checked_out (Gauge) — db
  缓存:
    - cache_hits_total / cache_misses_total (Counter)
    - cache_hit_rate (Gauge)
  业务:
    - audit_projects_created_total (Counter)
    - knowledge_items_searched_total (Counter)
    - reports_generated_total (Counter)
  LLM:
    - llm_request_total (Counter) — provider, status
    - llm_request_duration_seconds (Histogram) — provider
  系统:
    - process_uptime_seconds (Gauge)
"""
from __future__ import annotations

from typing import Any

from app.core.logging import get_logger

logger = get_logger("audit.prometheus_metrics")

# ─── 可选依赖:prometheus_client 不可用时全部降级为空操作 ───
try:
    from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

    _PROMETHEUS_AVAILABLE = True
except ImportError:
    _PROMETHEUS_AVAILABLE = False
    logger.info("prometheus_client 未安装,Prometheus 指标收集已禁用")


# ─── 空操作 fallback(当 prometheus_client 不可用) ───
class _NoopMetric:
    """空操作指标,所有方法均为 no-op。"""

    def labels(self, *args: Any, **kwargs: Any) -> _NoopMetric:
        return self

    def inc(self, amount: float = 1) -> None:
        pass

    def observe(self, amount: float) -> None:
        pass

    def set(self, value: float) -> None:
        pass

    def set_to_current_time(self) -> None:
        pass


# ═══════════════════════════════════════════════════════════════
# HTTP 请求指标
# ═══════════════════════════════════════════════════════════════

if _PROMETHEUS_AVAILABLE:
    HTTP_REQUESTS_TOTAL = Counter(
        "http_requests_total",
        "Total HTTP requests",
        ["method", "endpoint", "status"],
    )

    HTTP_REQUEST_DURATION = Histogram(
        "http_request_duration_seconds",
        "HTTP request duration in seconds",
        ["method", "endpoint"],
        buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
    )
else:
    HTTP_REQUESTS_TOTAL = _NoopMetric()  # type: ignore[assignment]
    HTTP_REQUEST_DURATION = _NoopMetric()  # type: ignore[assignment]


# ═══════════════════════════════════════════════════════════════
# 数据库查询指标
# ═══════════════════════════════════════════════════════════════

if _PROMETHEUS_AVAILABLE:
    DB_QUERY_DURATION = Histogram(
        "db_query_duration_seconds",
        "Database query duration in seconds",
        ["query_type"],
        buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    )

    DB_CONNECTION_ERRORS_TOTAL = Counter(
        "db_connection_errors_total",
        "Total database connection errors",
    )

    DB_POOL_SIZE = Gauge(
        "db_pool_size",
        "Database connection pool size",
        ["db"],
    )

    DB_POOL_CHECKED_OUT = Gauge(
        "db_pool_checked_out",
        "Database connection pool checked out count",
        ["db"],
    )
else:
    DB_QUERY_DURATION = _NoopMetric()  # type: ignore[assignment]
    DB_CONNECTION_ERRORS_TOTAL = _NoopMetric()  # type: ignore[assignment]
    DB_POOL_SIZE = _NoopMetric()  # type: ignore[assignment]
    DB_POOL_CHECKED_OUT = _NoopMetric()  # type: ignore[assignment]


# ═══════════════════════════════════════════════════════════════
# 缓存指标
# ═══════════════════════════════════════════════════════════════

if _PROMETHEUS_AVAILABLE:
    CACHE_HITS_TOTAL = Counter("cache_hits_total", "Total cache hits")
    CACHE_MISSES_TOTAL = Counter("cache_misses_total", "Total cache misses")
    CACHE_HIT_RATE = Gauge("cache_hit_rate", "Cache hit rate (hits / (hits + misses))")
else:
    CACHE_HITS_TOTAL = _NoopMetric()  # type: ignore[assignment]
    CACHE_MISSES_TOTAL = _NoopMetric()  # type: ignore[assignment]
    CACHE_HIT_RATE = _NoopMetric()  # type: ignore[assignment]


# ═══════════════════════════════════════════════════════════════
# 业务指标
# ═══════════════════════════════════════════════════════════════

if _PROMETHEUS_AVAILABLE:
    AUDIT_PROJECTS_CREATED = Counter(
        "audit_projects_created_total",
        "Total audit projects created",
    )
    KNOWLEDGE_ITEMS_SEARCHED = Counter(
        "knowledge_items_searched_total",
        "Total knowledge items searched",
    )
    REPORTS_GENERATED = Counter(
        "reports_generated_total",
        "Total reports generated",
    )
else:
    AUDIT_PROJECTS_CREATED = _NoopMetric()  # type: ignore[assignment]
    KNOWLEDGE_ITEMS_SEARCHED = _NoopMetric()  # type: ignore[assignment]
    REPORTS_GENERATED = _NoopMetric()  # type: ignore[assignment]


# ═══════════════════════════════════════════════════════════════
# LLM 指标
# ═══════════════════════════════════════════════════════════════

if _PROMETHEUS_AVAILABLE:
    LLM_REQUEST_TOTAL = Counter(
        "llm_request_total",
        "Total LLM requests",
        ["provider", "status"],
    )
    LLM_REQUEST_DURATION = Histogram(
        "llm_request_duration_seconds",
        "LLM request duration in seconds",
        ["provider"],
        buckets=(0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0),
    )
else:
    LLM_REQUEST_TOTAL = _NoopMetric()  # type: ignore[assignment]
    LLM_REQUEST_DURATION = _NoopMetric()  # type: ignore[assignment]


# ═══════════════════════════════════════════════════════════════
# 系统指标
# ═══════════════════════════════════════════════════════════════

if _PROMETHEUS_AVAILABLE:
    PROCESS_START_TIME = Gauge(
        "process_start_time_seconds",
        "Start time of the process since unix epoch in seconds",
    )
    # 启动时设置一次
    PROCESS_START_TIME.set_to_current_time()
else:
    PROCESS_START_TIME = _NoopMetric()  # type: ignore[assignment]


# ═══════════════════════════════════════════════════════════════
# 辅助函数
# ═══════════════════════════════════════════════════════════════

def record_http_request(method: str, endpoint: str, status: int, duration_seconds: float) -> None:
    """记录一次 HTTP 请求到 Prometheus 指标。

    供 PerformanceMiddleware 调用。
    """
    try:
        HTTP_REQUESTS_TOTAL.labels(method=method, endpoint=endpoint, status=str(status)).inc()
        HTTP_REQUEST_DURATION.labels(method=method, endpoint=endpoint).observe(duration_seconds)
    except Exception as e:  # noqa: BLE001
        logger.debug("record_http_request 失败 (非致命): %s", e)


def record_db_query(query_type: str, duration_seconds: float) -> None:
    """记录一次数据库查询耗时。"""
    try:
        DB_QUERY_DURATION.labels(query_type=query_type).observe(duration_seconds)
    except Exception as e:  # noqa: BLE001
        logger.debug("record_db_query 失败 (非致命): %s", e)


def record_cache_hit() -> None:
    """记录一次缓存命中。"""
    try:
        CACHE_HITS_TOTAL.inc()
        _update_cache_hit_rate()
    except Exception as e:  # noqa: BLE001
        logger.debug("record_cache_hit 失败 (非致命): %s", e)


def record_cache_miss() -> None:
    """记录一次缓存未命中。"""
    try:
        CACHE_MISSES_TOTAL.inc()
        _update_cache_hit_rate()
    except Exception as e:  # noqa: BLE001
        logger.debug("record_cache_miss 失败 (非致命): %s", e)


def _update_cache_hit_rate() -> None:
    """更新缓存命中率 Gauge。"""
    try:
        # prometheus_client Counter 的内部值无法直接读取,
        # 这里用简单方式:从 _value 属性获取(如果可用)
        hits = getattr(CACHE_HITS_TOTAL, "_value", None)
        misses = getattr(CACHE_MISSES_TOTAL, "_value", None)
        if hits is not None and misses is not None:
            # Counter 内部是 float
            h = float(hits) if not hasattr(hits, "get") else 0.0
            m = float(misses) if not hasattr(misses, "get") else 0.0
            total = h + m
            if total > 0:
                CACHE_HIT_RATE.set(h / total)
    except Exception:  # noqa: BLE001
        pass


def record_llm_request(provider: str, status: str, duration_seconds: float) -> None:
    """记录一次 LLM 请求。"""
    try:
        LLM_REQUEST_TOTAL.labels(provider=provider, status=status).inc()
        LLM_REQUEST_DURATION.labels(provider=provider).observe(duration_seconds)
    except Exception as e:  # noqa: BLE001
        logger.debug("record_llm_request 失败 (非致命): %s", e)


def generate_metrics() -> bytes:
    """生成 Prometheus 文本格式的指标数据。

    Returns:
        Prometheus text exposition format 的 bytes。
        如果 prometheus_client 不可用,返回空 bytes。
    """
    if not _PROMETHEUS_AVAILABLE:
        return b""
    return generate_latest()


def get_content_type() -> str:
    """获取 Prometheus 指标的 Content-Type。"""
    if _PROMETHEUS_AVAILABLE:
        return CONTENT_TYPE_LATEST
    return "text/plain; charset=utf-8"


def is_available() -> bool:
    """检查 prometheus_client 是否可用。"""
    return _PROMETHEUS_AVAILABLE


__all__ = [
    # HTTP
    "HTTP_REQUESTS_TOTAL",
    "HTTP_REQUEST_DURATION",
    # DB
    "DB_QUERY_DURATION",
    "DB_CONNECTION_ERRORS_TOTAL",
    "DB_POOL_SIZE",
    "DB_POOL_CHECKED_OUT",
    # Cache
    "CACHE_HITS_TOTAL",
    "CACHE_MISSES_TOTAL",
    "CACHE_HIT_RATE",
    # Business
    "AUDIT_PROJECTS_CREATED",
    "KNOWLEDGE_ITEMS_SEARCHED",
    "REPORTS_GENERATED",
    # LLM
    "LLM_REQUEST_TOTAL",
    "LLM_REQUEST_DURATION",
    # System
    "PROCESS_START_TIME",
    # Helpers
    "record_http_request",
    "record_db_query",
    "record_cache_hit",
    "record_cache_miss",
    "record_llm_request",
    "generate_metrics",
    "get_content_type",
    "is_available",
]
