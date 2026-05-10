"""
审查服务
实现审计报告的审查批准流程
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import AuditReport
from app.database.models_workflow import ReportReview
from app.domain.project import ReviewResult, ReportStatus
from app.core.logger import logger


class ReviewService:
    """审查服务"""
    
    def __init__(self, session: AsyncSession):
        """
        初始化审查服务
        
        Args:
            session: 数据库会话
        """
        self.session = session
    
    async def create_review(
        self,
        report_id: str,
        submitted_by: int
    ) -> Dict[str, Any]:
        """
        创建审查任务
        
        Args:
            report_id: 报告ID
            submitted_by: 提交者ID
            
        Returns:
            审查任务数据
        """
        logger.info(f"创建审查任务: 报告 {report_id}")
        
        # 检查报告是否存在
        report = await self._get_report(report_id)
        
        if not report:
            raise ValueError(f"报告不存在: {report_id}")
        
        # 检查报告状态
        if report.status != ReportStatus.DRAFT:
            raise ValueError(f"报告状态不正确: {report.status}")
        
        # 创建审查记录
        review = ReportReview(
            review_id=self._generate_review_id(),
            report_id=report_id,
            reviewer_id=None,  # 待分配
            result=None,
            opinion="",
            suggestions=[]
        )
        
        self.session.add(review)
        
        # 更新报告状态
        report.status = ReportStatus.PENDING_REVIEW
        report.updated_at = datetime.utcnow()
        
        await self.session.commit()
        await self.session.refresh(review)
        
        logger.info(f"审查任务创建成功: {review.review_id}")
        
        return {
            "review_id": review.review_id,
            "report_id": report_id,
            "status": "pending",
            "created_at": review.reviewed_at.isoformat()
        }
    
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
        
        # 获取审查记录
        review = await self._get_review(review_id)
        
        if not review:
            raise ValueError(f"审查记录不存在: {review_id}")
        
        # 更新审查记录
        review.reviewer_id = reviewer_id
        review.result = ReviewResult.APPROVED
        review.opinion = opinion
        review.reviewed_at = datetime.utcnow()
        
        # 更新报告状态
        report = await self._get_report(review.report_id)
        report.status = ReportStatus.APPROVED
        report.published_at = datetime.utcnow()
        report.updated_at = datetime.utcnow()
        
        await self.session.commit()
        
        logger.info(f"审查批准成功: {review_id}")
        
        return {
            "review_id": review_id,
            "report_id": review.report_id,
            "result": "approved",
            "opinion": opinion,
            "reviewed_at": review.reviewed_at.isoformat()
        }
    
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
        
        # 获取审查记录
        review = await self._get_review(review_id)
        
        if not review:
            raise ValueError(f"审查记录不存在: {review_id}")
        
        # 更新审查记录
        review.reviewer_id = reviewer_id
        review.result = ReviewResult.REJECTED
        review.opinion = opinion
        review.suggestions = suggestions
        review.reviewed_at = datetime.utcnow()
        
        # 更新报告状态
        report = await self._get_report(review.report_id)
        report.status = ReportStatus.DRAFT
        report.updated_at = datetime.utcnow()
        
        await self.session.commit()
        
        logger.info(f"审查驳回成功: {review_id}")
        
        return {
            "review_id": review_id,
            "report_id": review.report_id,
            "result": "rejected",
            "opinion": opinion,
            "suggestions": suggestions,
            "reviewed_at": review.reviewed_at.isoformat()
        }
    
    async def get_review(self, review_id: str) -> Optional[Dict[str, Any]]:
        """
        获取审查详情
        
        Args:
            review_id: 审查ID
            
        Returns:
            审查详情
        """
        review = await self._get_review(review_id)
        
        if not review:
            return None
        
        return {
            "review_id": review.review_id,
            "report_id": review.report_id,
            "reviewer_id": review.reviewer_id,
            "result": review.result.value if review.result else None,
            "opinion": review.opinion,
            "suggestions": review.suggestions,
            "reviewed_at": review.reviewed_at.isoformat()
        }
    
    async def list_pending_reviews(
        self,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        列出待审查的报告
        
        Args:
            limit: 限制数量
            
        Returns:
            审查列表
        """
        result = await self.session.execute(
            select(ReportReview)
            .where(ReportReview.result.is_(None))
            .order_by(ReportReview.reviewed_at.desc())
            .limit(limit)
        )
        
        reviews = result.scalars().all()
        
        return [
            {
                "review_id": r.review_id,
                "report_id": r.report_id,
                "created_at": r.reviewed_at.isoformat()
            }
            for r in reviews
        ]
    
    async def _get_report(self, report_id: str) -> Optional[AuditReport]:
        """获取报告"""
        result = await self.session.execute(
            select(AuditReport).where(AuditReport.report_id == report_id)
        )
        return result.scalar_one_or_none()
    
    async def _get_review(self, review_id: str) -> Optional[ReportReview]:
        """获取审查记录"""
        result = await self.session.execute(
            select(ReportReview).where(ReportReview.review_id == review_id)
        )
        return result.scalar_one_or_none()
    
    def _generate_review_id(self) -> str:
        """生成审查ID"""
        import uuid
        return str(uuid.uuid4())


class NotificationService:
    """通知服务"""
    
    async def notify_review(self, review_data: Dict[str, Any]) -> None:
        """
        通知审查
        
        Args:
            review_data: 审查数据
        """
        logger.info(f"发送审查通知: {review_data.get('review_id')}")
        await self._dispatch_notification("审查通知", review_data)
    
    async def notify_approval(self, review_data: Dict[str, Any]) -> None:
        """
        通知批准
        
        Args:
            review_data: 审查数据
        """
        logger.info(f"发送批准通知: {review_data.get('review_id')}")
        await self._dispatch_notification("批准通知", review_data)
    
    async def notify_rejection(self, review_data: Dict[str, Any]) -> None:
        """
        通知驳回
        
        Args:
            review_data: 审查数据
        """
        logger.info(f"发送驳回通知: {review_data.get('review_id')}")
        await self._dispatch_notification("驳回通知", review_data)
    
    async def _dispatch_notification(self, event_type: str, review_data: Dict[str, Any]) -> None:
        try:
            from app.services.notification.base import Message, Priority
            from app.services.notification.dispatcher import notification_dispatcher
            review_id = review_data.get('review_id', 'unknown')
            msg = Message(
                title=f"{event_type} - {review_id}",
                content=str(review_data),
                priority=Priority.NORMAL,
                channel_hints=["email", "inapp"],
                metadata={"review_data": review_data, "event_type": event_type},
            )
            await notification_dispatcher.dispatch(msg)
        except ImportError:
            pass
