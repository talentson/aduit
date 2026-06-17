"""R211-R220: 数据库性能分析 + 慢查询检测。

设计:
  - 监听所有 SQL,记录 > 100ms 的慢查询
  - 维护 Top N 慢查询表
  - 解释 EXPLAIN QUERY PLAN(仅 SQLite)
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SlowQueryRecord:
    """R211: 慢查询记录。"""
    query: str
    duration_ms: float
    timestamp: float = field(default_factory=time.time)
    stack: str = ""
    params: Any = None

    def to_dict(self) -> dict:
        return {
            "query": self.query[:500],
            "duration_ms": round(self.duration_ms, 2),
            "timestamp": self.timestamp,
            "params": str(self.params)[:200] if self.params else None,
        }


class SlowQueryTracker:
    """R212: 慢查询跟踪器。"""

    def __init__(self, threshold_ms: float = 100.0, max_records: int = 500):
        self.threshold_ms = threshold_ms
        self.max_records = max_records
        self._records: deque[SlowQueryRecord] = deque(maxlen=max_records)
        # 聚合统计
        self._query_stats: dict[str, list[float]] = defaultdict(lambda: deque(maxlen=100))
        self._total_queries = 0
        self._total_slow = 0

    def record(self, query: str, duration_ms: float, params: Any = None) -> None:
        self._total_queries += 1
        # 归一化(去掉参数值,便于聚合)
        normalized = self._normalize(query)
        self._query_stats[normalized].append(duration_ms)
        if duration_ms >= self.threshold_ms:
            import traceback
            self._total_slow += 1
            self._records.append(SlowQueryRecord(
                query=query,
                duration_ms=duration_ms,
                stack="".join(traceback.format_stack(limit=4)),
                params=params,
            ))

    def get_top_slow(self, limit: int = 10) -> list[dict]:
        """R213: Top 慢查询(按平均耗时排序)。"""
        rows = []
        for q, durations in self._query_stats.items():
            if not durations:
                continue
            rows.append({
                "query": q[:200],
                "count": len(durations),
                "avg_ms": round(sum(durations) / len(durations), 2),
                "max_ms": round(max(durations), 2),
                "min_ms": round(min(durations), 2),
                "p95_ms": round(self._percentile(list(durations), 0.95), 2),
            })
        rows.sort(key=lambda r: r["avg_ms"], reverse=True)
        return rows[:limit]

    def get_recent_slow(self, limit: int = 20) -> list[dict]:
        """R214: 最近慢查询。"""
        return [r.to_dict() for r in list(self._records)[-limit:][::-1]]

    @staticmethod
    def _normalize(query: str) -> str:
        """R215: 归一化 SQL 用于聚合(去引号、参数化)。"""
        import re
        q = re.sub(r"'[^']*'", "?", query)
        q = re.sub(r'"[^"]*"', "?", q)
        q = re.sub(r"\b\d+\b", "?", q)
        return " ".join(q.split())[:300]

    @staticmethod
    def _percentile(data: list[float], p: float) -> float:
        if not data:
            return 0.0
        s = sorted(data)
        k = int(len(s) * p)
        return s[min(k, len(s) - 1)]

    def stats(self) -> dict:
        return {
            "total_queries": self._total_queries,
            "slow_queries": self._total_slow,
            "slow_rate": round(self._total_slow / max(self._total_queries, 1), 4),
            "threshold_ms": self.threshold_ms,
            "tracked_queries": len(self._query_stats),
        }


_tracker: SlowQueryTracker | None = None


def get_slow_query_tracker() -> SlowQueryTracker:
    global _tracker
    if _tracker is None:
        _tracker = SlowQueryTracker()
    return _tracker


# ─── SQLAlchemy 事件监听(自动追踪) ───
def install_sqlalchemy_listeners(engine) -> None:
    """R216: 安装 SQLAlchemy 事件监听,自动记录慢查询。"""
    from sqlalchemy import event
    tracker = get_slow_query_tracker()

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        context._audit_start_time = time.perf_counter()

    @event.listens_for(engine.sync_engine, "after_cursor_execute")
    def after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        start = getattr(context, "_audit_start_time", None)
        if start is not None:
            duration_ms = (time.perf_counter() - start) * 1000
            tracker.record(statement, duration_ms, parameters)


@contextmanager
def measure_query(label: str = "query"):
    """R217: 手动测量代码块。"""
    start = time.perf_counter()
    try:
        yield
    finally:
        duration_ms = (time.perf_counter() - start) * 1000
        get_slow_query_tracker().record(label, duration_ms)


__all__ = [
    "SlowQueryRecord",
    "SlowQueryTracker",
    "get_slow_query_tracker",
    "install_sqlalchemy_listeners",
    "measure_query",
]
