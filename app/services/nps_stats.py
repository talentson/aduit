"""NPS 统计的数据面（重构批 2 第三刀：把四条计数查询从路由层挪出来）。

只放"怎么问数据库"，不放"数字怎么算"：分桶边界、NPS 的百分比差、保留两位、功能模块平均的算法
都留在调用方 —— 那些是**口径**，改动它们必须是看得见的行为变化，不能混在一次"下沉"里。

调用顺序也保持原样：`app/api/survey.py` 原来是"先数总数，为 0 就早退，后面的查询根本不发"。
把五条查询打包成一个"一把算完"的函数会多打三次库，也会让空库那条路径的观测形状改变 —— 那不属于分层。

边界常量与 API 的注释同源（`>=9` 推荐、`7<=x<9` 被动、`<7` 贬损）；
它们被 `tests/test_survey_nps_stats.py` 从 HTTP 面钉住，不是靠这里的名字自证。
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.survey import NPSSurvey

_PROMOTER_MIN = 9
_PASSIVE_MIN = 7


async def total_count(session: AsyncSession) -> int:
    result = await session.execute(select(func.count(NPSSurvey.id)))
    return int(result.scalar() or 0)


async def promoter_count(session: AsyncSession) -> int:
    result = await session.execute(
        select(func.count(NPSSurvey.id)).where(NPSSurvey.score >= _PROMOTER_MIN)
    )
    return int(result.scalar() or 0)


async def passive_count(session: AsyncSession) -> int:
    result = await session.execute(
        select(func.count(NPSSurvey.id)).where(
            (NPSSurvey.score >= _PASSIVE_MIN) & (NPSSurvey.score < _PROMOTER_MIN)
        )
    )
    return int(result.scalar() or 0)


async def detractor_count(session: AsyncSession) -> int:
    result = await session.execute(
        select(func.count(NPSSurvey.id)).where(NPSSurvey.score < _PASSIVE_MIN)
    )
    return int(result.scalar() or 0)


async def average_score_raw(session: AsyncSession) -> float | None:
    """返回未取整的平均分，或 None（无数据）—— 取整是口径，留在调用方。"""
    result = await session.execute(select(func.avg(NPSSurvey.score)))
    value = result.scalar()
    return None if value is None else float(value)


async def feature_satisfaction_json_values(session: AsyncSession) -> list[str]:
    """所有非空 `feature_satisfaction` 的原始 JSON 文本。

    这里不解析：解析失败要跳过（`except (json.JSONDecodeError, TypeError): continue`）
    是调用方的既有处置，改它得单独走，不能藏在"下沉查询"里。
    """
    result = await session.execute(
        select(NPSSurvey.feature_satisfaction).where(NPSSurvey.feature_satisfaction.isnot(None))
    )
    return [row[0] for row in result.all()]


async def list_surveys(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    min_score: int | None,
    max_score: int | None,
) -> tuple[list[NPSSurvey], int]:
    """分页 + 评分区间筛选。返回 (当页行, 筛后的总数)。

    `total` 必须是**筛后**的数：两条查询（取行与计数）都要带同一组 where。
    少加一边就是"列表只剩 3 条、total 还报 5"，前端会据此算出空白页 ——
    这条形状由 `tests/test_survey_nps_stats.py::test_score_filters_apply_to_the_total_not_only_the_rows`
    从 HTTP 面钉住，不靠这里的注释自证。
    """
    query = select(NPSSurvey)
    count_query = select(func.count(NPSSurvey.id))
    if min_score is not None:
        query = query.where(NPSSurvey.score >= min_score)
        count_query = count_query.where(NPSSurvey.score >= min_score)
    if max_score is not None:
        query = query.where(NPSSurvey.score <= max_score)
        count_query = count_query.where(NPSSurvey.score <= max_score)

    total = int((await session.execute(count_query)).scalar() or 0)
    offset = (page - 1) * page_size
    rows = (
        (await session.execute(query.order_by(NPSSurvey.created_at.desc()).offset(offset).limit(page_size)))
        .scalars()
        .all()
    )
    return list(rows), total


__all__ = [
    "average_score_raw",
    "detractor_count",
    "feature_satisfaction_json_values",
    "list_surveys",
    "passive_count",
    "promoter_count",
    "total_count",
]
