"""用户满意度调查 API - NPS 评分收集与统计。

设计要点:
  - POST /api/v1/survey/nps 提交 NPS 评分
  - GET /api/v1/survey/nps/stats 获取 NPS 统计
  - NPS 计算逻辑:
    - Promoters (9-10分): 推荐者
    - Passives (7-8分): 被动者
    - Detractors (0-6分): 贬损者
    - NPS = (推荐者% - 贬损者%)
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_db_transaction
from app.api.response import api_success
from app.core.logging import get_logger
from app.models.survey import NPSSurvey

logger = get_logger("audit.survey_api")
router = APIRouter(dependencies=[Depends(get_current_user)])


# ─── Pydantic Schemas ───
class NPSSurveyCreate(BaseModel):
    """NPS 评分创建请求体。"""

    user_id: str = Field(..., min_length=1, max_length=36, description="用户ID")
    score: int = Field(..., ge=0, le=10, description="NPS 评分 (0-10)")
    reason: str | None = Field(None, max_length=2000, description="评分原因")
    feature_satisfaction: dict | None = Field(
        default=None, description="各功能模块评分,如 {'module1': 8, 'module2': 9}"
    )
    suggestions: str | None = Field(None, max_length=5000, description="改进建议")

    @field_validator("score")
    @classmethod
    def _validate_score(cls, v: int) -> int:
        if v < 0 or v > 10:
            raise ValueError("NPS 评分必须在 0-10 之间")
        return v

    @field_validator("reason")
    @classmethod
    def _validate_reason(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.strip()
            if not v:
                return None
        return v

    @field_validator("suggestions")
    @classmethod
    def _validate_suggestions(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.strip()
            if not v:
                return None
        return v


class NPSSurveyResponse(BaseModel):
    """NPS 评分响应体。"""

    id: str
    user_id: str
    score: int
    reason: str | None = None
    feature_satisfaction: dict | None = None
    suggestions: str | None = None
    created_at: str | None = None

    model_config = {"from_attributes": True}


class NPSStatsResponse(BaseModel):
    """NPS 统计响应体。"""

    total: int
    nps_score: float
    promoters: int
    passives: int
    detractors: int
    avg_score: float
    feature_avg_satisfaction: dict[str, float] = Field(default_factory=dict)


# ─── 辅助函数 ───
def _survey_to_response(survey: NPSSurvey) -> NPSSurveyResponse:
    """将 NPSSurvey ORM 对象转换为 NPSSurveyResponse。"""
    feature_satisfaction = None
    if survey.feature_satisfaction:
        try:
            feature_satisfaction = json.loads(survey.feature_satisfaction)
        except (json.JSONDecodeError, TypeError):
            feature_satisfaction = None

    return NPSSurveyResponse(
        id=survey.id,
        user_id=survey.user_id,
        score=survey.score,
        reason=survey.reason,
        feature_satisfaction=feature_satisfaction,
        suggestions=survey.suggestions,
        created_at=survey.created_at.isoformat() if survey.created_at else None,
    )


def _calculate_nps_category(score: int) -> str:
    """根据分数计算 NPS 类别。"""
    if score >= 9:
        return "promoter"
    elif score >= 7:
        return "passive"
    else:
        return "detractor"


# ─── API 端点 ───
@router.post("/nps", response_model=dict)
async def create_nps_survey(
    body: NPSSurveyCreate = Body(...),
    session: AsyncSession = Depends(get_db_transaction),
):
    """提交 NPS 评分。

    接收用户 NPS 评分并存储到数据库。
    支持可选的原因、功能满意度评分和改进建议。
    """
    # 将 feature_satisfaction dict 转换为 JSON 字符串
    feature_satisfaction_json = None
    if body.feature_satisfaction:
        try:
            feature_satisfaction_json = json.dumps(body.feature_satisfaction, ensure_ascii=False)
        except (TypeError, ValueError) as e:
            logger.warning("序列化 feature_satisfaction 失败: %s", e)
            feature_satisfaction_json = None

    # 创建调查记录
    survey = NPSSurvey(
        user_id=body.user_id,
        score=body.score,
        reason=body.reason,
        feature_satisfaction=feature_satisfaction_json,
        suggestions=body.suggestions,
    )

    session.add(survey)
    await session.flush()

    category = _calculate_nps_category(body.score)
    logger.info(
        "NPS 评分已提交: id=%s user_id=%s score=%s category=%s",
        survey.id, survey.user_id, survey.score, category
    )

    return api_success(data=_survey_to_response(survey).model_dump())


@router.get("/nps/stats", response_model=dict)
async def get_nps_stats(
    session: AsyncSession = Depends(get_db),
):
    """获取 NPS 统计信息。

    返回:
      - total: 总提交数
      - nps_score: NPS 分数 (推荐者% - 贬损者%)
      - promoters: 推荐者数量 (9-10分)
      - passives: 被动者数量 (7-8分)
      - detractors: 贬损者数量 (0-6分)
      - avg_score: 平均评分
      - feature_avg_satisfaction: 各功能模块平均满意度
    """
    # 总数统计
    total_result = await session.execute(select(func.count(NPSSurvey.id)))
    total = total_result.scalar() or 0

    if total == 0:
        return api_success(data={
            "total": 0,
            "nps_score": 0.0,
            "promoters": 0,
            "passives": 0,
            "detractors": 0,
            "avg_score": 0.0,
            "feature_avg_satisfaction": {},
        })

    # 按类别统计
    # Promoters: 9-10分
    promoters_result = await session.execute(
        select(func.count(NPSSurvey.id)).where(NPSSurvey.score >= 9)
    )
    promoters = promoters_result.scalar() or 0

    # Passives: 7-8分
    passives_result = await session.execute(
        select(func.count(NPSSurvey.id)).where(
            (NPSSurvey.score >= 7) & (NPSSurvey.score < 9)
        )
    )
    passives = passives_result.scalar() or 0

    # Detractors: 0-6分
    detractors_result = await session.execute(
        select(func.count(NPSSurvey.id)).where(NPSSurvey.score < 7)
    )
    detractors = detractors_result.scalar() or 0

    # 计算 NPS 分数: (推荐者% - 贬损者%)
    promoters_pct = (promoters / total) * 100
    detractors_pct = (detractors / total) * 100
    nps_score = round(promoters_pct - detractors_pct, 2)

    # 平均评分
    avg_result = await session.execute(select(func.avg(NPSSurvey.score)))
    avg_score = avg_result.scalar()
    if avg_score is not None:
        avg_score = round(float(avg_score), 2)
    else:
        avg_score = 0.0

    # 各功能模块平均满意度
    # 需要遍历所有记录的 feature_satisfaction 字段
    feature_result = await session.execute(
        select(NPSSurvey.feature_satisfaction).where(
            NPSSurvey.feature_satisfaction.isnot(None)
        )
    )
    feature_rows = feature_result.all()

    feature_totals: dict[str, float] = {}
    feature_counts: dict[str, int] = {}

    for row in feature_rows:
        if row[0]:
            try:
                feature_dict = json.loads(row[0])
                if isinstance(feature_dict, dict):
                    for feature_name, score in feature_dict.items():
                        if isinstance(score, (int, float)):
                            feature_totals[feature_name] = feature_totals.get(feature_name, 0.0) + score
                            feature_counts[feature_name] = feature_counts.get(feature_name, 0) + 1
            except (json.JSONDecodeError, TypeError):
                continue

    # 计算各功能模块平均满意度
    feature_avg_satisfaction = {}
    for feature_name in feature_totals:
        if feature_counts[feature_name] > 0:
            feature_avg_satisfaction[feature_name] = round(
                feature_totals[feature_name] / feature_counts[feature_name], 2
            )

    return api_success(data={
        "total": total,
        "nps_score": nps_score,
        "promoters": promoters,
        "passives": passives,
        "detractors": detractors,
        "avg_score": avg_score,
        "feature_avg_satisfaction": feature_avg_satisfaction,
    })


@router.get("/nps", response_model=dict)
async def list_nps_surveys(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    min_score: int | None = Query(None, ge=0, le=10, description="最低评分筛选"),
    max_score: int | None = Query(None, ge=0, le=10, description="最高评分筛选"),
    session: AsyncSession = Depends(get_db),
):
    """获取 NPS 评分列表(分页)。

    支持按评分范围筛选,返回分页结果。
    """
    # 构建查询
    query = select(NPSSurvey)
    count_query = select(func.count(NPSSurvey.id))

    if min_score is not None:
        query = query.where(NPSSurvey.score >= min_score)
        count_query = count_query.where(NPSSurvey.score >= min_score)

    if max_score is not None:
        query = query.where(NPSSurvey.score <= max_score)
        count_query = count_query.where(NPSSurvey.score <= max_score)

    # 总数
    total_result = await session.execute(count_query)
    total = total_result.scalar() or 0

    # 分页查询
    offset = (page - 1) * page_size
    query = query.order_by(NPSSurvey.created_at.desc()).offset(offset).limit(page_size)

    result = await session.execute(query)
    surveys = result.scalars().all()

    items = [_survey_to_response(s).model_dump() for s in surveys]

    return api_success(
        data=items,
        meta={"total": total, "page": page, "page_size": page_size}
    )
