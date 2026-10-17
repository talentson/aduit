"""看板/聚合共享的核心计数（并行查询 + 进程内 TTL 缓存）。

背景
----
dashboard(R20) 与 aggregate(仪表盘) 两个端点各自对 Project / KnowledgeItem /
Evidence / Report 做近静态计数，每加载一次看板就要重复打库 7+ 次 COUNT，
且两端点统计口径完全重复。本模块把"核心实体计数"收敛为单一共享函数：
  - 缓存未命中时并行查询 4 张表(asyncio.gather + 各自独立 session，安全)
  - 结果带进程内 TTL 缓存(默认 60s)，命中后零数据库开销
  - 两端点共用，第二次及以后调用直接命中缓存

TTL 取舍：计数变化缓慢，60s 内短暂不一致对看板/统计可接受。单进程内有效；
多 worker 各自缓存(对计数场景影响可忽略)。纯标准库 + SQLAlchemy，无新依赖。
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

from sqlalchemy import func, select

_TTL_SECONDS = 60.0
_store: dict[str, tuple[float, dict[str, int]]] = {}
_lock = asyncio.Lock()


async def get_core_counts(db: Any, ttl: float = _TTL_SECONDS) -> dict[str, int]:
    """返回核心实体计数。

    {
        "projects_total": int,
        "knowledge_total": int,
        "evidences_total": int,
        "reports_total": int,
    }

    Args:
        db: container.database() 返回对象，需提供 async context manager `session()`。
        ttl: 缓存有效期(秒)，默认 60。传 0 可强制刷新。

    结果带进程内 TTL 缓存；缓存未命中时并行查询 4 张表。
    """
    async with _lock:
        hit = _store.get("core_counts")
        if hit and (time.monotonic() - hit[0]) < ttl:
            return hit[1]

    from app.infrastructure.models import Evidence, KnowledgeItem, Project, Report

    async def _count(model: Any) -> int:
        async with db.session() as session:
            return (await session.execute(select(func.count(model.id)))).scalar() or 0

    projects_total, knowledge_total, evidences_total, reports_total = await asyncio.gather(
        _count(Project),
        _count(KnowledgeItem),
        _count(Evidence),
        _count(Report),
    )
    data = {
        "projects_total": int(projects_total),
        "knowledge_total": int(knowledge_total),
        "evidences_total": int(evidences_total),
        "reports_total": int(reports_total),
    }
    async with _lock:
        _store["core_counts"] = (time.monotonic(), data)
    return data


__all__ = ["get_core_counts"]
