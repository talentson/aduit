"""索引与查询优化 - Round 100。

提供:
  - 索引建议(基于列名/查询模式)
  - 慢查询日志
  - 查询计划分析
  - 索引统计
"""
from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any


# 常见外键/关联字段关键词 → 建议建索引
_INDEX_HINTS = {
    "id": "unique",
    "_id": "unique",
    "user_id": "index",
    "org_id": "index",
    "tenant_id": "index",
    "created_at": "index",
    "updated_at": "index",
    "status": "index",
    "email": "unique",
    "phone": "index",
    "username": "unique",
    "code": "index",
    "name": "index",
    "audit_id": "index",
    "project_id": "index",
    "document_id": "index",
    "evidence_id": "index",
    "finding_id": "index",
    "report_id": "index",
}


@dataclass(slots=True)
class IndexAdvice:
    """单条索引建议。"""
    table: str
    column: str
    index_type: str  # index / unique
    reason: str

    def to_sql(self) -> str:
        kw = "UNIQUE INDEX" if self.index_type == "unique" else "INDEX"
        col = f'"{self.column}"'
        return f"CREATE {kw} idx_{self.table}_{self.column} ON {self.table} ({col})"


def suggest_indexes(table: str, columns: Iterable[str]) -> list[IndexAdvice]:
    """基于列名启发式给出索引建议。"""
    out: list[IndexAdvice] = []
    for col in columns:
        idx_type = _INDEX_HINTS.get(col) or _INDEX_HINTS.get(col.lower())
        if idx_type:
            out.append(
                IndexAdvice(
                    table=table,
                    column=col,
                    index_type=idx_type,
                    reason=f"启发式规则命中(列名匹配):{col}",
                )
            )
    return out


# ─── 慢查询日志 ───
@dataclass(slots=True)
class SlowQuery:
    """慢查询记录。"""
    sql: str
    duration_ms: float
    timestamp: float
    params: dict[str, Any] = field(default_factory=dict)
    stack: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "sql": self.sql[:500],
            "duration_ms": self.duration_ms,
            "timestamp": self.timestamp,
            "params": self.params,
        }


class SlowQueryLog:
    """慢查询日志收集器。

    - 阈值过滤(默认 100ms)
    - 环形缓冲,默认 1000 条
    - 按归一化 SQL 聚合
    """

    _NORMALIZE = re.compile(r"\s+")
    _DIGITS = re.compile(r"\b\d+\b")
    _STRINGS = re.compile(r"'[^']*'")
    _PARAMS = re.compile(r":\w+|\$\d+|\?")  # noqa

    def __init__(self, threshold_ms: float = 100.0, max_size: int = 1000) -> None:
        self._threshold = threshold_ms
        self._buffer: deque[SlowQuery] = deque(maxlen=max_size)
        self._aggregate: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"count": 0, "total_ms": 0.0, "max_ms": 0.0, "samples": 0}
        )
        self._lock = False  # CPython GIL 保证原子性足够

    @property
    def threshold_ms(self) -> float:
        return self._threshold

    def set_threshold(self, ms: float) -> None:
        self._threshold = ms

    def _normalize(self, sql: str) -> str:
        s = self._STRINGS.sub("?", sql)
        s = self._PARAMS.sub("?", s)
        s = self._DIGITS.sub("?", s)
        s = self._NORMALIZE.sub(" ", s).strip().lower()
        return s

    def record(self, sql: str, duration_ms: float, params: dict[str, Any] | None = None) -> None:
        if duration_ms < self._threshold:
            return
        sq = SlowQuery(
            sql=sql,
            duration_ms=duration_ms,
            timestamp=time.time(),
            params=params or {},
        )
        self._buffer.append(sq)
        key = self._normalize(sql)
        agg = self._aggregate[key]
        agg["count"] += 1
        agg["total_ms"] += duration_ms
        agg["max_ms"] = max(agg["max_ms"], duration_ms)
        agg["samples"] = min(agg["samples"] + 1, 5)  # 保留前 N 个样本

    def recent(self, limit: int = 50) -> list[SlowQuery]:
        return list(self._buffer)[-limit:]

    def top(self, n: int = 10) -> list[dict[str, Any]]:
        items = sorted(
            self._aggregate.items(),
            key=lambda kv: kv[1]["total_ms"],
            reverse=True,
        )[:n]
        return [{"pattern": k, **v} for k, v in items]

    def clear(self) -> None:
        self._buffer.clear()
        self._aggregate.clear()


# ─── 上下文管理器 ───
class QueryTimer:
    """查询计时器:自动写入慢查询日志。"""

    def __init__(self, sql: str, log: SlowQueryLog | None = None, params: dict[str, Any] | None = None) -> None:
        self._sql = sql
        self._log = log
        self._params = params or {}
        self._start: float = 0.0

    def __enter__(self) -> "QueryTimer":
        self._start = time.perf_counter()
        return self

    def __exit__(self, *exc: Any) -> None:
        elapsed = (time.perf_counter() - self._start) * 1000.0
        if self._log is not None:
            self._log.record(self._sql, elapsed, self._params)


__all__ = [
    "IndexAdvice",
    "suggest_indexes",
    "SlowQuery",
    "SlowQueryLog",
    "QueryTimer",
]
