"""
审计报告API接口
完整的RESTful API端点
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.services.report_service import ReportService
from app.core.dependencies import get_report_service, get_current_user
from app.core.logger import logger


# ==================== 请求/响应模型 ====================


class ReportGenerateRequest(BaseModel):
    """报告生成请求"""
    project_id: str
    evidence_ids: List[str]
    workpaper_ids: List[str]


class ReportOptimizeRequest(BaseModel):
    """报告优化请求"""
    content: str
    regulations: List[str] = ["审计准则", "会计准则", "审计法"]


class ReportProofreadRequest(BaseModel):
    """报告校对请求"""
    content: str


class ReviewApproveRequest(BaseModel):
    """审查批准请求"""
    opinion: str = Field(..., min_length=10, description="审查意见")


class ReviewRejectRequest(BaseModel):
    """审查驳回请求"""
    opinion: str = Field(..., min_length=10, description="审查意见")
    suggestions: List[str] = Field(..., min_items=1, description="修改建议")


class ReportResponse(BaseModel):
    """报告响应"""
    report_id: str
    project_id: str
    status: str
    created_at: str


class ReviewResponse(BaseModel):
    """审查响应"""
    review_id: str
    report_id: str
    result: Optional[str]
    opinion: str
    reviewed_at: str


# ==================== API路由 ====================


router = APIRouter(prefix="/api/v1/reports", tags=["审计报告"])


@router.post("/generate", response_model=ReportResponse, status_code=201)
async def generate_report(
    request: ReportGenerateRequest,
    current_user = Depends(get_current_user),
    report_service: ReportService = Depends(get_report_service)
):
    """
    生成审计报告
    
    - **project_id**: 项目ID
    - **evidence_ids**: 证据ID列表
    - **workpaper_ids**: 工作底稿ID列表
    """
    try:
        logger.info(f"用户 {current_user.id} 生成审计报告")
        
        # TODO: 从数据库获取证据和工作底稿
        evidences = []
        workpapers = []
        
        result = await report_service.generate_report(
            project_id=request.project_id,
            evidences=evidences,
            workpapers=workpapers
        )
        
        return ReportResponse(
            report_id=result.get("report_id", ""),
            project_id=request.project_id,
            status="draft",
            created_at=result.get("generated_at", "")
        )
    
    except Exception as e:
        logger.error(f"生成报告失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{report_id}/optimize")
async def optimize_report(
    report_id: str,
    request: ReportOptimizeRequest,
    current_user = Depends(get_current_user),
    report_service: ReportService = Depends(get_report_service)
):
    """AI优化报告内容"""
    try:
        logger.info(f"用户 {current_user.id} 优化报告: {report_id}")
        
        result = await report_service.optimize_report(
            report_id=report_id,
            content=request.content,
            regulations=request.regulations
        )
        
        return result
    
    except Exception as e:
        logger.error(f"优化报告失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{report_id}/proofread")
async def proofread_report(
    report_id: str,
    request: ReportProofreadRequest,
    current_user = Depends(get_current_user),
    report_service: ReportService = Depends(get_report_service)
):
    """全文校对"""
    try:
        logger.info(f"用户 {current_user.id} 校对报告: {report_id}")
        
        result = await report_service.proofread_report(
            report_id=report_id,
            content=request.content
        )
        
        return result
    
    except Exception as e:
        logger.error(f"校对报告失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{report_id}/submit", response_model=ReviewResponse)
async def submit_for_review(
    report_id: str,
    current_user = Depends(get_current_user),
    report_service: ReportService = Depends(get_report_service)
):
    """提交审查"""
    try:
        logger.info(f"用户 {current_user.id} 提交审查: {report_id}")
        
        result = await report_service.submit_for_review(
            report_id=report_id,
            submitted_by=current_user.id
        )
        
        return ReviewResponse(
            review_id=result["review_id"],
            report_id=report_id,
            result=None,
            opinion="",
            reviewed_at=result["created_at"]
        )
    
    except Exception as e:
        logger.error(f"提交审查失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/reviews/{review_id}/approve", response_model=ReviewResponse)
async def approve_review(
    review_id: str,
    request: ReviewApproveRequest,
    current_user = Depends(get_current_user),
    report_service: ReportService = Depends(get_report_service)
):
    """批准审查"""
    try:
        logger.info(f"用户 {current_user.id} 批准审查: {review_id}")
        
        result = await report_service.approve_review(
            review_id=review_id,
            reviewer_id=current_user.id,
            opinion=request.opinion
        )
        
        return ReviewResponse(**result)
    
    except Exception as e:
        logger.error(f"批准审查失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/reviews/{review_id}/reject", response_model=ReviewResponse)
async def reject_review(
    review_id: str,
    request: ReviewRejectRequest,
    current_user = Depends(get_current_user),
    report_service: ReportService = Depends(get_report_service)
):
    """驳回审查"""
    try:
        logger.info(f"用户 {current_user.id} 驳回审查: {review_id}")
        
        result = await report_service.reject_review(
            review_id=review_id,
            reviewer_id=current_user.id,
            opinion=request.opinion,
            suggestions=request.suggestions
        )
        
        return ReviewResponse(**result)
    
    except Exception as e:
        logger.error(f"驳回审查失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/reviews/pending")
async def list_pending_reviews(
    limit: int = Query(100, ge=1, le=1000),
    current_user = Depends(get_current_user),
    report_service: ReportService = Depends(get_report_service)
):
    """列出待审查报告"""
    try:
        result = await report_service.list_pending_reviews(limit)
        return {"total": len(result), "items": result}
    
    except Exception as e:
        logger.error(f"列出待审查失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/reviews/{review_id}")
async def get_review_status(
    review_id: str,
    current_user = Depends(get_current_user),
    report_service: ReportService = Depends(get_report_service)
):
    """获取审查状态"""
    try:
        result = await report_service.get_review_status(review_id)
        
        if not result:
            raise HTTPException(status_code=404, detail="审查记录不存在")
        
        return result
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取审查状态失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{report_id}/generate-final")
async def generate_final_document(
    report_id: str,
    current_user = Depends(get_current_user),
    report_service: ReportService = Depends(get_report_service)
):
    """生成正式文档"""
    try:
        logger.info(f"用户 {current_user.id} 生成正式文档: {report_id}")
        
        # TODO: 获取报告内容
        content = ""
        
        result = await report_service.generate_final_document(
            report_id=report_id,
            content=content
        )
        
        return result
    
    except Exception as e:
        logger.error(f"生成正式文档失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))
