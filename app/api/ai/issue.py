"""
审计问题摘要API模块
基于AuditWen论文的审计问题摘要任务实现
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.ai.issue_summarizer import IssueSummarizer, AuditIssueSummary

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)

summarizer = IssueSummarizer(use_llm=False)


class IssueSummarizeRequest(BaseModel):
    case_description: str = Field(..., description="案例描述文本", min_length=10)
    context: Optional[Dict[str, Any]] = Field(default=None, description="额外上下文")


class IssueSummarizeBatchRequest(BaseModel):
    case_descriptions: List[str] = Field(..., description="批量案例描述", max_length=20)
    contexts: Optional[List[Dict[str, Any]]] = Field(default=None)


class IssueSummarizeResponse(BaseModel):
    success: bool = True
    data: Optional[Dict[str, Any]] = None
    error: Optional[Dict[str, str]] = None
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())


@router.post("/summarize", response_model=IssueSummarizeResponse)
async def summarize_issue(request: IssueSummarizeRequest) -> IssueSummarizeResponse:
    """问题摘要

    从案例描述中提取并生成结构化审计问题摘要
    包括:
    - 问题类型识别
    - 严重程度评估
    - 涉事主体提取
    - 适用法律依据
    - 涉及金额
    - 时间范围
    - 关键事实
    - 审计建议
    """
    try:
        if not request.case_description.strip():
            return IssueSummarizeResponse(
                success=False,
                data=None,
                error={"code": "ISSUE_001", "message": "案例描述为空"}
            )

        summary = summarizer.summarize(
            case_description=request.case_description,
            context=request.context
        )

        return IssueSummarizeResponse(
            success=True,
            data=summary.to_dict()
        )

    except Exception as e:
        return IssueSummarizeResponse(
            success=False,
            data=None,
            error={"code": "ISSUE_002", "message": f"问题摘要生成失败: {str(e)}"}
        )


@router.post("/summarize-batch", response_model=IssueSummarizeResponse)
async def summarize_issue_batch(request: IssueSummarizeBatchRequest) -> IssueSummarizeResponse:
    """批量问题摘要"""
    try:
        if not request.case_descriptions:
            return IssueSummarizeResponse(
                success=False,
                data=None,
                error={"code": "ISSUE_003", "message": "案例描述列表为空"}
            )

        if len(request.case_descriptions) > 20:
            return IssueSummarizeResponse(
                success=False,
                data=None,
                error={"code": "ISSUE_004", "message": "案例描述超过限制(最大20条)"}
            )

        contexts = request.contexts or [None] * len(request.case_descriptions)

        summaries = []
        stats = {"重大": 0, "重要": 0, "一般": 0}

        for desc, ctx in zip(request.case_descriptions, contexts):
            summary = summarizer.summarize(desc, ctx)
            summaries.append(summary.to_dict())
            if summary.severity in stats:
                stats[summary.severity] += 1

        return IssueSummarizeResponse(
            success=True,
            data={
                "summaries": summaries,
                "total": len(summaries),
                "severity_stats": stats
            }
        )

    except Exception as e:
        return IssueSummarizeResponse(
            success=False,
            data=None,
            error={"code": "ISSUE_005", "message": f"批量问题摘要生成失败: {str(e)}"}
        )


@router.get("/issue-types")
async def get_issue_types() -> Dict[str, Any]:
    """获取支持的问题类型"""
    return {
        "success": True,
        "data": {
            "issue_types": list(summarizer.ISSUE_TYPE_PATTERNS.keys()),
            "severity_levels": ["重大", "重要", "一般"]
        },
        "timestamp": datetime.now().isoformat()
    }