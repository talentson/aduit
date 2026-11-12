"""项目行查表（重构批 3 第九刀）：`project_id → Project` 这一条谓词，两处路由共用。

为什么单独一层而不是塞进 `report_queries`：`POST /api/v1/reports/from-project/{id}` 与
`POST /api/v1/bid-review/reports` 都要"先认项目、再过门禁"（FIX2-1 / FIX2-3 同一口径），
后者不是报告域。把这条查询挂在报告域下，会逼着 `bid_review` import 一个叫 report 的模块，
下一次有人照着改名就会顺手改掉两处的 404 文案。

**留在这里的只有"怎么问库"**：按主键取一行，取不到返回 `None`（不抛）。

**留在 API 层**：`not_found("项目", <原始句柄>)` 的发出与它报的那个串（报归一化后的值
会让调用方认不出是自己的输入）、门禁 `assert_reportable_traced` 的调用时机、
以及"没有 project_id 就不判门禁、只打 warning"那条口径（N55）。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import Project


async def by_id(session: AsyncSession, pid: object) -> Project | None:
    """按主键取项目，取不到返回 `None`（不抛）。

    两个调用点对 `None` 的处置各自不同：`report_v2` 报请求体/路径段里的原文，
    `bid_review` 报请求体里的原文 —— 相同的是"谁都不在这里抛"，因为抛什么、
    报哪个串、要不要连带释放幂等预留，都属于调用点的决定。
    """
    return (
        await session.execute(select(Project).where(Project.id == pid))
    ).scalar_one_or_none()


__all__ = ["by_id"]
