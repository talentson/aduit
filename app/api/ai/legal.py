"""
审计法律推荐API模块
基于AuditWen论文的法律推荐任务实现
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.ai.legal_recommender import LegalRecommender, AuditIssue

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)

recommender = LegalRecommender()


class AuditIssueInput(BaseModel):
    description: str = Field(..., description="审计问题描述")
    issue_type: str = Field(..., description="问题类型")
    severity: str = Field(default="一般", description="严重程度: 重大/重要/一般")
    involved_parties: List[str] = Field(default_factory=list, description="涉事方")
    monetary_amount: Optional[float] = Field(default=None, description="涉及金额")
    industry: str = Field(default="general", description="行业领域")


class LegalRecommendRequest(BaseModel):
    audit_issue: AuditIssueInput
    top_k: int = Field(default=5, ge=1, le=20, description="推荐数量")
    include_penalty: bool = Field(default=True, description="是否包含处罚建议")


class LegalRecommendBatchRequest(BaseModel):
    audit_issues: List[AuditIssueInput]
    top_k: int = Field(default=5, ge=1, le=20)


class LegalRecommendResponse(BaseModel):
    success: bool = True
    data: Optional[Dict[str, Any]] = None
    error: Optional[Dict[str, str]] = None
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())


def _issue_input_to_audit_issue(issue_input: AuditIssueInput) -> AuditIssue:
    return AuditIssue(
        description=issue_input.description,
        issue_type=issue_input.issue_type,
        severity=issue_input.severity,
        involved_parties=issue_input.involved_parties,
        monetary_amount=issue_input.monetary_amount,
        industry=issue_input.industry
    )


@router.post("/recommend", response_model=LegalRecommendResponse)
async def recommend_legal(request: LegalRecommendRequest) -> LegalRecommendResponse:
    """法律推荐

    根据审计问题类型和严重程度推荐适用的法律法规
    支持的问题类型:
    - 财务问题、合规问题、管理问题、质量问题
    - 效率问题、廉政问题、环境问题、安全问题
    - 采购问题、税务问题、土地问题、其他问题
    """
    try:
        audit_issue = _issue_input_to_audit_issue(request.audit_issue)

        result = recommender.recommend(
            audit_issue=audit_issue,
            top_k=request.top_k,
            include_penalty=request.include_penalty
        )

        return LegalRecommendResponse(
            success=True,
            data=result
        )

    except Exception as e:
        return LegalRecommendResponse(
            success=False,
            data=None,
            error={"code": "LEGAL_001", "message": f"法律推荐失败: {str(e)}"}
        )


@router.post("/recommend-batch", response_model=LegalRecommendResponse)
async def recommend_legal_batch(request: LegalRecommendBatchRequest) -> LegalRecommendResponse:
    """批量法律推荐"""
    try:
        if len(request.audit_issues) > 50:
            return LegalRecommendResponse(
                success=False,
                data=None,
                error={"code": "LEGAL_002", "message": "问题数量超过限制(最大50条)"}
            )

        results = []
        for issue_input in request.audit_issues:
            audit_issue = _issue_input_to_audit_issue(issue_input)
            result = recommender.recommend(audit_issue, top_k=request.top_k)
            results.append(result)

        return LegalRecommendResponse(
            success=True,
            data={
                "results": results,
                "total_issues": len(results)
            }
        )

    except Exception as e:
        return LegalRecommendResponse(
            success=False,
            data=None,
            error={"code": "LEGAL_003", "message": f"批量法律推荐失败: {str(e)}"}
        )


@router.get("/issue-types")
async def get_issue_types() -> Dict[str, Any]:
    """获取支持的问题类型列表"""
    return {
        "success": True,
        "data": {
            "issue_types": list(recommender.CATEGORY_LAW_MAPPING.keys()),
            "severity_levels": ["重大", "重要", "一般"]
        },
        "timestamp": datetime.now().isoformat()
    }