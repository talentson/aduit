"""链路追踪 - Round 72。

OpenTelemetry 风格的轻量级分布式追踪实现:
  - 父子 span 关系
  - contextvar 跨 async 传递
  - 属性/事件/异常记录
  - 采样控制
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger("audit.tracing")


class SpanKind(str, Enum):
    """Span 类型。"""

    INTERNAL = "internal"
    SERVER = "server"
    CLIENT = "client"
    PRODUCER = "producer"
    CONSUMER = "consumer"


class SpanStatus(str, Enum):
    """Span 状态。"""

    UNSET = "unset"
    OK = "ok"
    ERROR = "error"


@dataclass
class SpanEvent:
    """Span 内的事件。"""

    name: str
    timestamp: float
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "timestamp": self.timestamp,
            "attributes": self.attributes,
        }


@dataclass
class Span:
    """单个 Span。"""

    span_id: str
    trace_id: str
    parent_span_id: str | None
    name: str
    kind: SpanKind = SpanKind.INTERNAL
    start_time: float = field(default_factory=time.time)
    end_time: float = 0.0
    status: SpanStatus = SpanStatus.UNSET
    attributes: dict[str, Any] = field(default_factory=dict)
    events: list[SpanEvent] = field(default_factory=list)
    error: str = ""

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value

    def add_event(self, name: str, **attributes: Any) -> None:
        self.events.append(
            SpanEvent(name=name, timestamp=time.time(), attributes=attributes)
        )

    def record_exception(self, exc: BaseException) -> None:
        self.status = SpanStatus.ERROR
        self.error = f"{type(exc).__name__}: {exc}"
        self.add_event("exception", message=self.error, exception_type=type(exc).__name__)

    def finish(self, status: SpanStatus | None = None) -> None:
        if status is not None:
            self.status = status
        elif self.status == SpanStatus.UNSET:
            self.status = SpanStatus.OK
        self.end_time = time.time()

    @property
    def duration_ms(self) -> float:
        end = self.end_time if self.end_time else time.time()
        return (end - self.start_time) * 1000

    def to_dict(self) -> dict[str, Any]:
        return {
            "span_id": self.span_id,
            "trace_id": self.trace_id,
            "parent_span_id": self.parent_span_id,
            "name": self.name,
            "kind": self.kind.value,
            "status": self.status.value,
            "duration_ms": round(self.duration_ms, 3),
            "start_time": self.start_time,
            "end_time": self.end_time,
            "attributes": self.attributes,
            "events": [e.to_dict() for e in self.events],
            "error": self.error,
        }


# contextvar 跨 async 传递当前 span
_current_span_var: ContextVar[Span | None] = ContextVar("current_span", default=None)


@dataclass
class Tracer:
    """追踪器。"""

    service_name: str = "audit-system"
    sampler: float = 1.0  # 1.0 = 100% 采样
    _spans: list[Span] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    max_spans: int = 5000

    def start_span(
        self,
        name: str,
        kind: SpanKind = SpanKind.INTERNAL,
        attributes: dict[str, Any] | None = None,
    ) -> Span:
        """开启一个新 span。"""
        parent = _current_span_var.get()
        trace_id = parent.trace_id if parent else uuid.uuid4().hex
        parent_id = parent.span_id if parent else None

        span = Span(
            span_id=uuid.uuid4().hex[:16],
            trace_id=trace_id,
            parent_span_id=parent_id,
            name=name,
            kind=kind,
            attributes=attributes or {},
        )
        return span

    def finish_span(self, span: Span) -> None:
        """结束 span 并归档。"""
        if not span.end_time:
            span.finish()
        with self._lock:
            self._spans.append(span)
            if len(self._spans) > self.max_spans:
                # 淘汰最旧
                excess = len(self._spans) - self.max_spans
                self._spans = self._spans[excess:]

    def recent(self, limit: int = 50) -> list[Span]:
        with self._lock:
            return self._spans[-limit:][::-1]

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = len(self._spans)
            errors = sum(1 for s in self._spans if s.status == SpanStatus.ERROR)
            by_name: dict[str, dict[str, float]] = {}
            for s in self._spans:
                if s.name not in by_name:
                    by_name[s.name] = {"count": 0, "total_ms": 0, "max_ms": 0}
                by_name[s.name]["count"] += 1
                by_name[s.name]["total_ms"] += s.duration_ms
                by_name[s.name]["max_ms"] = max(by_name[s.name]["max_ms"], s.duration_ms)
            top = sorted(
                [
                    {
                        "name": k,
                        "count": int(v["count"]),
                        "avg_ms": round(v["total_ms"] / v["count"], 2),
                        "max_ms": round(v["max_ms"], 2),
                    }
                    for k, v in by_name.items()
                ],
                key=lambda x: -x["count"],
            )[:10]
        return {
            "total_spans": total,
            "error_count": errors,
            "error_rate": round(errors / total, 3) if total else 0,
            "top_spans": top,
        }


# 全局单例
_tracer: Tracer | None = None
_tracer_lock = threading.Lock()


def get_tracer() -> Tracer:
    global _tracer
    with _tracer_lock:
        if _tracer is None:
            _tracer = Tracer()
        return _tracer


# ─── 上下文管理器 ───
import contextlib


@contextlib.contextmanager
def start_span(
    name: str,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: dict[str, Any] | None = None,
):
    """以 with 语句开启 span。

    用法:
        with start_span("login") as span:
            span.set_attribute("user", "alice")
            ...
    """
    tracer = get_tracer()
    span = tracer.start_span(name, kind, attributes)
    token = _current_span_var.set(span)
    try:
        yield span
    except Exception as e:
        span.record_exception(e)
        raise
    finally:
        tracer.finish_span(span)
        _current_span_var.reset(token)


def trace_context() -> dict[str, str]:
    """获取当前 trace 上下文(用于跨服务传递)。"""
    span = _current_span_var.get()
    if not span:
        return {}
    return {
        "trace_id": span.trace_id,
        "span_id": span.span_id,
    }


__all__ = [
    "Span",
    "SpanEvent",
    "SpanKind",
    "SpanStatus",
    "Tracer",
    "get_tracer",
    "start_span",
    "trace_context",
]
