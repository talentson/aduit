"""
审计报告服务
整合报告生成、优化、校对和审查功能
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
from pydantic import BaseModel

from app.services.docx_report_generator import DocxReportGenerator as ReportGenerator
from app.services.ai_optimization_service import AIOptimizationService
from app.services.proofread_service import ProofreadService
from app.services.review_service import ReviewService, NotificationService
from app.core.logger import logger


# ==================== 数据传输对象 ====================


class ReportGenerateDTO(BaseModel):
    """报告生成DTO"""
    project_id: str
    evidence_ids: List[str]
    workpaper_ids: List[str]


class ReportDTO(BaseModel):
    """报告DTO"""
    report_id: str
    project_id: str
    content: str
    issue_list: List[Dict[str, Any]]
    status: str
    is_optimized: bool
    is_compliance_verified: bool
    version: int
    created_at: str


# ==================== 审计报告服务 ====================


class ReportService:
    """审计报告服务"""
    
    def __init__(
        self,
        report_generator: ReportGenerator,
        ai_optimization_service: AIOptimizationService,
        proofread_service: ProofreadService,
        review_service: ReviewService,
        notification_service: NotificationService
    ):
        """
        初始化审计报告服务
        
        Args:
            report_generator: 报告生成器
            ai_optimization_service: AI优化服务
            proofread_service: 校对服务
            review_service: 审查服务
            notification_service: 通知服务
        """
        self.report_generator = report_generator
        self.ai_optimization = ai_optimization_service
        self.proofread = proofread_service
        self.review = review_service
        self.notification = notification_service
    
    async def generate_report(
        self,
        project_id: str,
        evidences: List[Dict[str, Any]],
        workpapers: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        生成审计报告
        
        Args:
            project_id: 项目ID
            evidences: 证据列表
            workpapers: 工作底稿列表
            
        Returns:
            生成结果
        """
        logger.info(f"生成审计报告: 项目 {project_id}")
        
        # 调用报告生成器
        result = await self.report_generator.generate_report(
            project_id=project_id,
            evidences=evidences,
            workpapers=workpapers
        )
        
        return result
    
    async def optimize_report(
        self,
        report_id: str,
        content: str,
        regulations: List[str]
    ) -> Dict[str, Any]:
        """
        优化报告
        
        Args:
            report_id: 报告ID
            content: 报告内容
            regulations: 法规列表
            
        Returns:
            优化结果
        """
        logger.info(f"优化报告: {report_id}")
        
        # 优化并验证合规性
        result = await self.ai_optimization.optimize_and_verify(
            content=content,
            regulations=regulations,
            optimization_type="audit_report"
        )
        
        return result
    
    async def proofread_report(
        self,
        report_id: str,
        content: str
    ) -> Dict[str, Any]:
        """
        校对报告
        
        Args:
            report_id: 报告ID
            content: 报告内容
            
        Returns:
            校对结果
        """
        logger.info(f"校对报告: {report_id}")
        
        result = await self.proofread.proofread(content)
        
        return result.to_dict()
    
    async def submit_for_review(
        self,
        report_id: str,
        submitted_by: int
    ) -> Dict[str, Any]:
        """
        提交审查
        
        Args:
            report_id: 报告ID
            submitted_by: 提交者ID
            
        Returns:
            审查任务数据
        """
        logger.info(f"提交审查: {report_id}")
        
        # 创建审查任务
        review_data = await self.review.create_review(
            report_id=report_id,
            submitted_by=submitted_by
        )
        
        # 发送通知
        await self.notification.notify_review(review_data)
        
        return review_data
    
    async def approve_review(
        self,
        review_id: str,
        reviewer_id: int,
        opinion: str
    ) -> Dict[str, Any]:
        """
        批准审查
        
        Args:
            review_id: 审查ID
            reviewer_id: 审查人ID
            opinion: 审查意见
            
        Returns:
            审查结果
        """
        logger.info(f"批准审查: {review_id}")
        
        # 批准审查
        result = await self.review.approve_review(
            review_id=review_id,
            reviewer_id=reviewer_id,
            opinion=opinion
        )
        
        # 发送通知
        await self.notification.notify_approval(result)
        
        return result
    
    async def reject_review(
        self,
        review_id: str,
        reviewer_id: int,
        opinion: str,
        suggestions: List[str]
    ) -> Dict[str, Any]:
        """
        驳回审查
        
        Args:
            review_id: 审查ID
            reviewer_id: 审查人ID
            opinion: 审查意见
            suggestions: 修改建议
            
        Returns:
            审查结果
        """
        logger.info(f"驳回审查: {review_id}")
        
        # 驳回审查
        result = await self.review.reject_review(
            review_id=review_id,
            reviewer_id=reviewer_id,
            opinion=opinion,
            suggestions=suggestions
        )
        
        # 发送通知
        await self.notification.notify_rejection(result)
        
        return result
    
    async def get_review_status(
        self,
        review_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        获取审查状态
        
        Args:
            review_id: 审查ID
            
        Returns:
            审查状态
        """
        return await self.review.get_review(review_id)
    
    async def list_pending_reviews(
        self,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        列出待审查报告
        
        Args:
            limit: 限制数量
            
        Returns:
            审查列表
        """
        return await self.review.list_pending_reviews(limit)
    
    async def generate_final_document(
        self,
        report_id: str,
        content: str,
        output_dir: str = "output/reports/final"
    ) -> Dict[str, Any]:
        """
        生成正式文档
        
        Args:
            report_id: 报告ID
            content: 报告内容
            output_dir: 输出目录
            
        Returns:
            生成结果
        """
        logger.info(f"生成正式文档: {report_id}")
        
        try:
            from app.services.report.pipeline import ReportPipeline
            from app.services.report.stages import DataCollectionStage, ContentGenerationStage, FormatRenderStage
            pipeline = ReportPipeline([
                DataCollectionStage(),
                ContentGenerationStage(),
                FormatRenderStage(),
            ])
            result = await pipeline.generate(report_id)
            return {
                "success": result.status == "success",
                "report_id": report_id,
                "content": result.generated_content,
                "html": result.rendered_html,
            }
        except ImportError:
            return {
                "success": False,
                "report_id": report_id,
                "message": "Report pipeline not available"
            }
