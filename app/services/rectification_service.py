"""
整改跟踪管理功能 - 数据库版本
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from app.core.logger import logger
from app.database.models import (
    RectificationItem, RectificationMilestone, RectificationAlert,
    RectificationStatus, MilestoneStatus, AlertType,
    AuditRecord, AuditProject, User
)


class RectificationService:
    """
    整改跟踪管理服务 - 数据库版本
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_rectification_item(
        self,
        project_id: int,
        issue_id: int,
        issue_title: str,
        issue_description: str,
        severity: str,
        deadline: datetime,
        responsible_department: str,
        responsible_person: Optional[str] = None,
        contact_phone: Optional[str] = None,
        created_by: Optional[int] = None,
        milestones: Optional[List[Dict]] = None
    ) -> RectificationItem:
        """
        创建整改项
        
        Args:
            project_id: 项目ID
            issue_id: 问题ID
            issue_title: 问题标题
            issue_description: 问题描述
            severity: 严重程度
            deadline: 整改期限
            responsible_department: 责任部门
            responsible_person: 责任人
            contact_phone: 联系电话
            created_by: 创建者ID
            milestones: 里程碑列表 [{"name": "...", "description": "...", "target_date": "..."}]
        
        Returns:
            整改项对象
        """
        try:
            item = RectificationItem(
                project_id=project_id,
                issue_id=issue_id,
                issue_title=issue_title,
                issue_description=issue_description,
                severity=severity,
                deadline=deadline,
                responsible_department=responsible_department,
                responsible_person=responsible_person,
                contact_phone=contact_phone,
                status=RectificationStatus.PENDING,
                created_by=created_by
            )
            self.db.add(item)
            self.db.flush()

            if milestones:
                for ms in milestones:
                    milestone = RectificationMilestone(
                        rectification_item_id=item.id,
                        name=ms.get("name"),
                        description=ms.get("description"),
                        target_date=datetime.fromisoformat(ms["target_date"]) if isinstance(ms.get("target_date"), str) else ms.get("target_date"),
                        status=MilestoneStatus.PENDING
                    )
                    self.db.add(milestone)
            
            self.db.commit()
            self.db.refresh(item)
            logger.info(f"Created rectification item: {item.item_id}")
            return item
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Failed to create rectification item: {e}")
            raise
    
    def update_rectification_status(
        self,
        item_id: int,
        status: RectificationStatus,
        rectification_plan: Optional[str] = None,
        rectification_result: Optional[str] = None,
        verification_result: Optional[str] = None
    ) -> RectificationItem:
        """
        更新整改状态
        
        Args:
            item_id: 整改项ID
            status: 新状态
            rectification_plan: 整改方案
            rectification_result: 整改结果
            verification_result: 核查结果
        
        Returns:
            更新后的整改项
        """
        item = self.db.query(RectificationItem).filter(RectificationItem.id == item_id).first()
        if not item:
            raise ValueError(f"Rectification item {item_id} not found")
        
        item.status = status
        if rectification_plan:
            item.rectification_plan = rectification_plan
        if rectification_result:
            item.rectification_result = rectification_result
        if verification_result:
            item.verification_result = verification_result
        
        item.updated_at = datetime.now()
        self.db.commit()
        self.db.refresh(item)
        
        logger.info(f"Updated rectification item {item_id} status to {status}")
        return item
    
    def extend_deadline(
        self,
        item_id: int,
        new_deadline: datetime,
        reason: str
    ) -> RectificationItem:
        """
        延期整改
        
        Args:
            item_id: 整改项ID
            new_deadline: 新期限
            reason: 延期原因
        
        Returns:
            更新后的整改项
        """
        item = self.db.query(RectificationItem).filter(RectificationItem.id == item_id).first()
        if not item:
            raise ValueError(f"Rectification item {item_id} not found")
        
        item.extended_deadline = new_deadline
        item.extension_reason = reason
        item.status = RectificationStatus.EXTENDED
        item.updated_at = datetime.now()
        
        self.db.commit()
        self.db.refresh(item)
        
        logger.info(f"Extended deadline for item {item_id} to {new_deadline}")
        return item
    
    def get_rectification_item(self, item_id: int) -> Optional[RectificationItem]:
        """获取整改项"""
        return self.db.query(RectificationItem).filter(RectificationItem.id == item_id).first()
    
    def get_rectification_items(
        self,
        project_id: Optional[int] = None,
        status: Optional[RectificationStatus] = None,
        department: Optional[str] = None,
        overdue_only: bool = False
    ) -> List[RectificationItem]:
        """
        获取整改项列表
        
        Args:
            project_id: 项目ID过滤
            status: 状态过滤
            department: 部门过滤
            overdue_only: 仅逾期项
        
        Returns:
            整改项列表
        """
        query = self.db.query(RectificationItem)
        
        if project_id:
            query = query.filter(RectificationItem.project_id == project_id)
        if status:
            query = query.filter(RectificationItem.status == status)
        if department:
            query = query.filter(RectificationItem.responsible_department == department)
        if overdue_only:
            now = datetime.now()
            query = query.filter(
                and_(
                    RectificationItem.status.in_([RectificationStatus.PENDING, RectificationStatus.IN_PROGRESS]),
                    or_(
                        RectificationItem.deadline < now,
                        and_(
                            RectificationItem.extended_deadline.isnot(None),
                            RectificationItem.extended_deadline < now
                        )
                    )
                )
            )
        
        return query.order_by(RectificationItem.deadline).all()
    
    def get_overdue_items(self) -> List[RectificationItem]:
        """获取逾期整改项"""
        return self.get_rectification_items(overdue_only=True)
    
    def create_milestone(
        self,
        rectification_item_id: int,
        name: str,
        description: Optional[str] = None,
        target_date: Optional[datetime] = None
    ) -> RectificationMilestone:
        """创建里程碑"""
        milestone = RectificationMilestone(
            rectification_item_id=rectification_item_id,
            name=name,
            description=description,
            target_date=target_date,
            status=MilestoneStatus.PENDING
        )
        self.db.add(milestone)
        self.db.commit()
        self.db.refresh(milestone)
        return milestone
    
    def complete_milestone(
        self,
        milestone_id: int,
        notes: Optional[str] = None,
        evidence_files: Optional[List[str]] = None
    ) -> RectificationMilestone:
        """完成里程碑"""
        milestone = self.db.query(RectificationMilestone).filter(
            RectificationMilestone.id == milestone_id
        ).first()
        if not milestone:
            raise ValueError(f"Milestone {milestone_id} not found")
        
        milestone.status = MilestoneStatus.COMPLETED
        milestone.completed_date = datetime.now()
        if notes:
            milestone.notes = notes
        if evidence_files:
            milestone.evidence_files = evidence_files
        
        self.db.commit()
        self.db.refresh(milestone)
        return milestone
    
    def get_milestones(self, rectification_item_id: int) -> List[RectificationMilestone]:
        """获取整改项的里程碑列表"""
        return self.db.query(RectificationMilestone).filter(
            RectificationMilestone.rectification_item_id == rectification_item_id
        ).order_by(RectificationMilestone.target_date).all()
    
    def check_and_generate_alerts(self) -> List[RectificationAlert]:
        """
        检查并生成预警
        
        预警规则：
        - 7天内到期：deadline_warning
        - 3天内到期：deadline_critical
        - 已逾期：overdue
        - 里程碑逾期：milestone_overdue
        - 状态停滞：status_stuck
        """
        alerts = []
        now = datetime.now()
        
        items = self.get_rectification_items(
            status=RectificationStatus.PENDING
        ) + self.get_rectification_items(
            status=RectificationStatus.IN_PROGRESS
        )
        
        for item in items:
            effective_deadline = item.extended_deadline or item.deadline
            if not effective_deadline:
                continue
            
            days_until = (effective_deadline - now).days
            
            if days_until < 0:
                alert = self._create_alert(
                    item.id,
                    AlertType.OVERDUE,
                    "critical",
                    f"整改项已逾期 {abs(days_until)} 天",
                    {"days_overdue": abs(days_until)}
                )
                if alert:
                    alerts.append(alert)
            elif days_until <= 3:
                alert = self._create_alert(
                    item.id,
                    AlertType.DEADLINE_CRITICAL,
                    "high",
                    f"整改项将于 {days_until} 天后到期",
                    {"days_until": days_until}
                )
                if alert:
                    alerts.append(alert)
            elif days_until <= 7:
                alert = self._create_alert(
                    item.id,
                    AlertType.DEADLINE_WARNING,
                    "medium",
                    f"整改项将于 {days_until} 天后到期",
                    {"days_until": days_until}
                )
                if alert:
                    alerts.append(alert)
            
            milestones = self.get_milestones(item.id)
            for ms in milestones:
                if ms.status in [MilestoneStatus.PENDING, MilestoneStatus.IN_PROGRESS]:
                    if ms.target_date and ms.target_date < now:
                        alert = self._create_alert(
                            item.id,
                            AlertType.MILESTONE_OVERDUE,
                            "high",
                            f"里程碑 '{ms.name}' 已逾期",
                            {"milestone_id": ms.id, "milestone_name": ms.name}
                        )
                        if alert:
                            alerts.append(alert)
        
        logger.info(f"Generated {len(alerts)} alerts")
        return alerts
    
    def _create_alert(
        self,
        rectification_item_id: int,
        alert_type: AlertType,
        level: str,
        message: str,
        metadata: Optional[Dict] = None
    ) -> Optional[RectificationAlert]:
        existing = self.db.query(RectificationAlert).filter(
            and_(
                RectificationAlert.rectification_item_id == rectification_item_id,
                RectificationAlert.alert_type == alert_type,
                RectificationAlert.is_resolved == False
            )
        ).first()
        
        if existing:
            return None
        
        alert = RectificationAlert(
            rectification_item_id=rectification_item_id,
            alert_type=alert_type,
            level=level,
            message=message,
            metadata=metadata or {}
        )
        self.db.add(alert)
        self.db.commit()
        self.db.refresh(alert)
        return alert
    
    def get_alerts(
        self,
        project_id: Optional[int] = None,
        unresolved_only: bool = True
    ) -> List[RectificationAlert]:
        """获取预警列表"""
        query = self.db.query(RectificationAlert)
        
        if project_id:
            query = query.join(RectificationItem).filter(
                RectificationItem.project_id == project_id
            )
        if unresolved_only:
            query = query.filter(RectificationAlert.is_resolved == False)
        
        return query.order_by(RectificationAlert.created_at.desc()).all()
    
    def resolve_alert(self, alert_id: int, resolved_by: Optional[int] = None) -> RectificationAlert:
        """处理预警"""
        alert = self.db.query(RectificationAlert).filter(
            RectificationAlert.id == alert_id
        ).first()
        if not alert:
            raise ValueError(f"Alert {alert_id} not found")
        
        alert.is_resolved = True
        alert.resolved_at = datetime.now()
        alert.resolved_by = resolved_by
        
        self.db.commit()
        self.db.refresh(alert)
        return alert
    
    def generate_rectification_report(
        self,
        project_id: Optional[int] = None,
        department: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        生成整改报告
        """
        items = self.get_rectification_items(project_id=project_id, department=department)
        alerts = self.get_alerts(project_id=project_id, unresolved_only=True)
        
        total_items = len(items)
        completed_items = sum(1 for item in items if item.status == RectificationStatus.COMPLETED)
        in_progress_items = sum(1 for item in items if item.status == RectificationStatus.IN_PROGRESS)
        pending_items = sum(1 for item in items if item.status == RectificationStatus.PENDING)
        overdue_items = len(self.get_rectification_items(project_id=project_id, overdue_only=True))
        
        severity_stats = {}
        for item in items:
            severity = item.severity.value if hasattr(item.severity, 'value') else str(item.severity)
            if severity not in severity_stats:
                severity_stats[severity] = {"total": 0, "completed": 0}
            severity_stats[severity]["total"] += 1
            if item.status == RectificationStatus.COMPLETED:
                severity_stats[severity]["completed"] += 1
        
        report = {
            "report_date": datetime.now().isoformat(),
            "project_id": project_id,
            "department": department,
            "statistics": {
                "total_items": total_items,
                "completed_items": completed_items,
                "in_progress_items": in_progress_items,
                "pending_items": pending_items,
                "overdue_items": overdue_items,
                "completion_rate": completed_items / total_items if total_items > 0 else 0,
                "active_alerts": len(alerts)
            },
            "severity_stats": severity_stats,
            "items": [
                {
                    "item_id": item.item_id,
                    "issue_title": item.issue_title,
                    "severity": item.severity.value if hasattr(item.severity, 'value') else str(item.severity),
                    "status": item.status.value if hasattr(item.status, 'value') else str(item.status),
                    "responsible_department": item.responsible_department,
                    "responsible_person": item.responsible_person,
                    "deadline": item.deadline.isoformat() if item.deadline else None,
                    "extended_deadline": item.extended_deadline.isoformat() if item.extended_deadline else None
                }
                for item in items
            ],
            "alerts": [
                {
                    "alert_id": alert.id,
                    "alert_type": alert.alert_type.value if hasattr(alert.alert_type, 'value') else str(alert.alert_type),
                    "level": alert.level,
                    "message": alert.message,
                    "created_at": alert.created_at.isoformat() if alert.created_at else None
                }
                for alert in alerts
            ]
        }
        
        return report


def get_rectification_service(db: Session) -> RectificationService:
    """获取整改跟踪服务实例"""
    return RectificationService(db)
