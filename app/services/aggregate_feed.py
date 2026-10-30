"""聚合看板的数据面（重构批 2 第二刀：把查询从路由层挪出来）。

切法与 `user_settings_store` 一致：这一层只管"按 created_at 倒序取前 N 条，并在 session 还活着的时候
把行**物化成 dict**"。物化不是风格问题：`app/services/anchor_checkpoint.py` 里踩过同一件事 ——
`async with` 退出后再碰 ORM 属性会触发 `MissingGreenlet`，所以"返回模型对象"的写法
在这条调用链上必然要么崩要么偷偷依赖 session 泄漏。

**不改的东西**：异常怎么处置仍然由调用方决定。`app/api/aggregate.py` 今天把任何读失败
降级成空列表（`117-121`），那是一个已被单独钉住的坏行为
（`tests/test_aggregate_dashboard.py::test_read_failure_currently_shows_up_as_no_data`）；
分层这一刀不许顺手改掉它 —— 降级与分层是两件事，混在一次提交里会让"哪一步让行为变了"没法归因。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

RECENT_LIMIT = 5


async def recent_projects(session: AsyncSession, limit: int = RECENT_LIMIT) -> list[dict[str, Any]]:
    """按 created_at 倒序取前 N 条项目，并物化成 dict。

    模型是**函数内 import**（与 `app/api/aggregate.py` 原来那一版逐字同形）：
    原来的写法让"模型取不到"也落进调用方的 `except Exception` 里，那是这条降级路径的一部分。
    挪到模块顶部会悄悄收窄它 —— 而 `tests/test_aggregate_dashboard.py` 里钉坏行为的那条用例
    正是靠这个形状生效的。
    """
    from app.infrastructure.models import Project

    rows = (
        await session.execute(select(Project).order_by(desc(Project.created_at)).limit(limit))
    ).scalars().all()
    return [
        {
            "id": str(p.id),
            "name": p.name,
            "status": p.status,
            "description": p.description,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in rows
    ]


async def recent_knowledge(session: AsyncSession, limit: int = RECENT_LIMIT) -> list[dict[str, Any]]:
    """同 `recent_projects`：形状、物化时机、import 位置都保持一致。"""
    from app.infrastructure.models import KnowledgeItem

    rows = (
        await session.execute(select(KnowledgeItem).order_by(desc(KnowledgeItem.created_at)).limit(limit))
    ).scalars().all()
    return [
        {
            "id": str(item.id),
            "title": item.title,
            "category": item.category,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        }
        for item in rows
    ]


__all__ = ["RECENT_LIMIT", "recent_knowledge", "recent_projects"]
