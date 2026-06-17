"""Database metrics + slow query logging (R5).

特性:
  - 慢查询监听(默认 200ms,可配)
  - 连接池指标采集(可被 /metrics 端点消费)
  - 累积统计:总查询数、总耗时、慢查询数
  - 线程/协程安全(单进程内存级,无锁;若多进程则由上层聚合)
"""
from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.core.logging import get_logger

logger = get_logger("audit.db.metrics")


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
                "🐢 慢查询 %.1fms: %s",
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
