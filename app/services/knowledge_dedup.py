"""知识库批量导入的去重查询（重构批 2 第六刀：把最后一条查询从路由层挪出来）。

只回答一个问题："这批 title 里，库里**已经有**哪些"。精确匹配、不区分大小写、不做 strip ——
这三条都是现状，不是建议：`app/api/knowledge.py` 的调用方还额外把"本批次内已见过的 title"
加回这个集合（`:664`），所以这个集合是**可变的**，服务层不能返回 frozenset 或元组。

为什么值得单独一层：这套去重语义在改之前**一条测试都没有**
（`git grep -ln "items/bulk\\|skip_duplicates" HEAD -- tests` 只命中
`tests/test_security_authorization.py`，而它矩阵里写的是 `bulk-delete`）。
现在由 `tests/test_knowledge_bulk_dedup.py` 从 HTTP 面钉住：默认开启去重、
批次内也去重、skipped 行不给 id、精确匹配（大小写与空格不同算两条）。

不在这里做的事：`skip_duplicates` 这个开关的语义（要不要问库）由调用方决定；
每条创建的落库走 `KnowledgeService.create_item`，那已经是服务层了。
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import KnowledgeItem


async def existing_titles(session: AsyncSession, titles: Iterable[str]) -> set[Any]:
    """返回 `titles` 中已在 `knowledge_items` 里出现过的那些（精确匹配）。

    调用方保证 `titles` 非空：今天唯一的调用点在 `body.skip_duplicates and body.items`
    分支里，而 `items` 有 `min_length=1`。这里不加空集守卫 —— 加了就会把"传了空集却没查库"
    和"查了库但没有重复"两种情况混成同一个返回值。
    """
    query = select(KnowledgeItem.title).where(KnowledgeItem.title.in_(list(titles)))
    rows = await session.execute(query)
    return {row[0] for row in rows.all()}


__all__ = ["existing_titles"]
