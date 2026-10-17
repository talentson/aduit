"""Database metrics + slow query logging (R5).

特性:
  - 慢查询监听(默认 200ms,可配)
  - 连接池指标采集(可被 /metrics 端点消费)
  - 累积统计:总查询数、总耗时、慢查询数
  - 线程/协程安全(单进程内存级,无锁;若多进程则由上层聚合)

R71-R80 增强:
  - 每请求查询计数(contextvar,供中间件日志输出)
  - 自动推送 Prometheus 直方图/仪表盘(record_db_query + 池 gauge)
"""
from __future__ import annotations

import time
from collections import defaultdict
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.core.logging import get_logger

logger = get_logger("audit.db.metrics")

# R71-R80: per-request query counter (contextvar).
# Middleware resets this at request start and reads it at request end to log
# the number of DB queries issued by a single request.
_request_query_count: ContextVar[int] = ContextVar("request_query_count", default=0)


def reset_request_query_count() -> None:
    """R71-R80: reset the per-request DB query counter (call at request start)."""
    _request_query_count.set(0)


def get_request_query_count() -> int:
    """R71-R80: read the per-request DB query counter (call at request end)."""
    return _request_query_count.get()


@dataclass
class _PoolSnapshot:
    """单次采集快照。"""

    pool_size: int = 0
    checkedout: int = 0
    overflow: int = 0
    checkedin: int = 0
    connections_invalid: int = 0
    captured_at: float = field(default_factory=time.time)


class DBMetrics:
    """数据库指标采集器。"""

    def __init__(self, slow_query_ms: float = 200.0):
        self.slow_query_ms = slow_query_ms
        self._total_queries: int = 0
        self._slow_queries: int = 0
        self._total_time_ms: float = 0.0
        self._max_query_ms: float = 0.0
        self._by_table: dict[str, int] = defaultdict(int)
        self._pool_snapshots: list[_PoolSnapshot] = []
        self._last_pool: _PoolSnapshot = _PoolSnapshot()
        self._lock = None  # 单线程无需锁;如需多 worker,后续可加 asyncio.Lock

    # ─── 监听器 ───

    def attach_to_engine(self, engine: Engine) -> None:
        """绑定 SQLAlchemy 事件监听。"""
        event.listen(engine, "before_cursor_execute", self._before_execute)
        event.listen(engine, "after_cursor_execute", self._after_execute)
        # 池事件
        if hasattr(engine, "pool"):
            try:
                event.listen(engine, "connect", self._on_connect)
                event.listen(engine, "close", self._on_close)
            except Exception:
                pass
        logger.info("DBMetrics 已附加到引擎: %s (慢查询阈值 %sms)", engine.url, self.slow_query_ms)

    def _before_execute(self, conn, cursor, statement, parameters, context, executemany):
        context._dbmetrics_start = time.perf_counter()

    def _after_execute(self, conn, cursor, statement, parameters, context, executemany):
        start = getattr(context, "_dbmetrics_start", None)
        if start is None:
            return
        duration_ms = (time.perf_counter() - start) * 1000
        self._total_queries += 1
        self._total_time_ms += duration_ms
        if duration_ms > self._max_query_ms:
            self._max_query_ms = duration_ms
        # R71-R80: increment per-request counter
        try:
            _request_query_count.set(_request_query_count.get(0) + 1)
        except Exception:  # noqa: BLE001
            pass
        # R71-R80: push to Prometheus histogram (best-effort, never fatal)
        try:
            from app.observability.prometheus_metrics import record_db_query
            record_db_query(query_type="execute", duration_seconds=duration_ms / 1000.0)
        except Exception:  # noqa: BLE001
            pass
        # 表名粗略提取
        try:
            stmt = statement.lstrip().split()
            tbl = stmt[stmt.index("FROM") + 1] if "FROM" in stmt else (
                stmt[stmt.index("INTO") + 1] if "INTO" in stmt else stmt[stmt.index("UPDATE") + 1] if "UPDATE" in stmt else "(unknown)"
            )
            tbl = tbl.strip('"').strip("`").strip("[]").split(".")[0]
            if tbl:
                self._by_table[tbl] += 1
        except Exception:
            pass
        # 慢查询日志
        if duration_ms >= self.slow_query_ms:
            self._slow_queries += 1
            preview = (statement[:200] + "…") if len(statement) > 200 else statement
            logger.warning(
                "[SLOW] 慢查询 %.1fms: %s",
                duration_ms,
                preview.replace("\n", " "),
            )

    def _on_connect(self, dbapi_conn, connection_record):
        pass

    def _on_close(self, dbapi_conn, connection_record):
        pass

    # ─── 连接池指标 ───

    def snapshot_pool(self, engine: Engine) -> _PoolSnapshot:
        """采集连接池当前状态。"""
        pool = getattr(engine, "pool", None)
        snap = _PoolSnapshot()
        if pool is None:
            return snap
        # 不同 SQLAlchemy 实现字段名略有差异,统一 try
        for attr, key in (
            ("size", "pool_size"),
            ("checkedout", "checkedout"),
            ("overflow", "overflow"),
            ("checkedin", "checkedin"),
        ):
            try:
                val = getattr(pool, attr, None)
                if callable(val):
                    val = val()
                setattr(snap, key, int(val or 0))
            except Exception:
                pass
        self._pool_snapshots.append(snap)
        # 仅保留最近 100 帧
        if len(self._pool_snapshots) > 100:
            self._pool_snapshots = self._pool_snapshots[-100:]
        self._last_pool = snap
        # R71-R80: push pool stats to Prometheus gauges (best-effort)
        try:
            from app.observability.prometheus_metrics import DB_POOL_CHECKED_OUT, DB_POOL_SIZE
            db_label = "default"
            DB_POOL_SIZE.labels(db=db_label).set(snap.pool_size)
            DB_POOL_CHECKED_OUT.labels(db=db_label).set(snap.checkedout)
        except Exception:  # noqa: BLE001
            pass
        return snap

    # ─── 指标读取 ───

    def stats(self) -> dict[str, Any]:
        avg = (self._total_time_ms / self._total_queries) if self._total_queries else 0.0
        return {
            "queries": {
                "total": self._total_queries,
                "slow": self._slow_queries,
                "slow_threshold_ms": self.slow_query_ms,
                "total_time_ms": round(self._total_time_ms, 2),
                "avg_time_ms": round(avg, 3),
                "max_time_ms": round(self._max_query_ms, 2),
                "by_table_top10": dict(
                    sorted(self._by_table.items(), key=lambda kv: kv[1], reverse=True)[:10]
                ),
            },
            "pool": {
                "current": {
                    "pool_size": self._last_pool.pool_size,
                    "checkedout": self._last_pool.checkedout,
                    "overflow": self._last_pool.overflow,
                    "checkedin": self._last_pool.checkedin,
                    "captured_at": self._last_pool.captured_at,
                },
                "history_size": len(self._pool_snapshots),
            },
        }


# 单例
_metrics: DBMetrics | None = None


def get_db_metrics() -> DBMetrics:
    """进程内单例(惰性)。"""
    global _metrics
    if _metrics is None:
        _metrics = DBMetrics()
    return _metrics


def reset_db_metrics() -> None:
    """测试/启动时重置。"""
    global _metrics
    _metrics = None
