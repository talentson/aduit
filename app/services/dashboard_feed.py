"""Dashboard 的数据面（重构批 2 第五刀：把 `app/api/dashboard.py` 的查询挪出路由层）。

**一条查询一个函数**，不合并、不批量 —— 这不是偷懒，是要保住"哪一节先红"的观测形状：
`/summary` 的七个板块各自包在自己的 `except Exception` 里（登记项 N106，本模块**不修**它），
把六条查询打包成一个"一把算完"的函数以后，读不动 `evidences` 会连带把 `projects` 一起拖成 0，
于是"只有一节归零"这个关键症状就消失了，`tests/test_dashboard_faces.py` 里那条
`test_summary_read_failure_currently_shows_up_as_zero_for_that_section` 也没法再表达。
顺序与次数也和改之前一致（原来就是"先数总数，再数在办的"）。

策略面一律留在 API：`int(x or 0)` 的兜底、`round(..., 2)`、近静态计数的 `get_core_counts` 缓存、
时间戳归一与分桶、板块失败怎么降级 —— 所以这里的函数返回**原始标量**（`Any`），
连 `or 0` 都不做：那一半是"给用户看什么"，不是"怎么问库"。

`created_at_column` 服务的是 `/trends`（`c6c203f` 改成真实分桶那一刀）。它返回整列原始值，
因此这个端点的代价仍是 O(行数)。优化位留在这一层（SQL 侧分桶 / 索引扫描），
但那是**行为无关的性能改动**，得单独一笔、单独带判据，不混在分层里。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import Evidence, KnowledgeItem, Project


async def project_total(session: AsyncSession) -> Any:
    """全库项目数（原始标量，兜底归调用方）。"""
    return (await session.execute(select(func.count(Project.id)))).scalar_one()


async def project_active(session: AsyncSession) -> Any:
    """`status == "in_progress"` 的项目数；`draft = total - active` 的减法在 API 里做。"""
    return (
        await session.execute(select(func.count(Project.id)).where(Project.status == "in_progress"))
    ).scalar_one()


async def evidence_total(session: AsyncSession) -> Any:
    return (await session.execute(select(func.count(Evidence.id)))).scalar_one()


async def evidence_pending(session: AsyncSession) -> Any:
    return (
        await session.execute(select(func.count(Evidence.id)).where(Evidence.status == "pending"))
    ).scalar_one()


async def evidence_amount_sum_raw(session: AsyncSession) -> Any:
    """金额合计的原始值。`round(..., 2)` 是口径，留在 API。"""
    return (await session.execute(select(func.coalesce(func.sum(Evidence.amount), 0.0)))).scalar_one()


async def knowledge_total(session: AsyncSession) -> Any:
    return (await session.execute(select(func.count(KnowledgeItem.id)))).scalar_one()


async def created_at_column(session: AsyncSession, model: type[Any]) -> list[Any]:
    """取某张表的 `created_at` 整列，供 `/trends` 在内存里分桶。

    调用方传模型进来是有意的：三条 metric（evidences/projects/knowledge）问的是同一列，
    在路由层写三份一模一样的 `select(...)` 只会让"读法"分叉。
    返回原始值（naive/aware 混着的都可能），归一与 `unplaced` 记账在 API 的 `_to_utc`。
    """
    return list((await session.execute(select(model.created_at))).scalars().all())


__all__ = [
    "created_at_column",
    "evidence_amount_sum_raw",
    "evidence_pending",
    "evidence_total",
    "knowledge_total",
    "project_active",
    "project_total",
]
