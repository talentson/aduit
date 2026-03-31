"""整改跟踪API端点"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel

from app.database import get_db
from app.services.rectification_service import RectificationService
from app.database.models import RectificationStatus, MilestoneStatus
from app.auth.jwt import get_current_user
from app.database import User

router = APIRouter(prefix="/rectification", tags=["整改跟踪"])


class RectificationItemCreate(BaseModel):
    project_id: int
    issue_id: int
    issue_title: str
    issue_description: str
    severity: str
    deadline: datetime
    responsible_department: str
    responsible_person: Optional[str] = None
    contact_phone: Optional[str] = None
    milestones: Optional[List[dict]] = None


class RectificationItemUpdate(BaseModel):
    status: Optional[str] = None
    rectification_plan: Optional[str] = None
    rectification_result: Optional[str] = None
    verification_result: Optional[str] = None


class DeadlineExtend(BaseModel):
    new_deadline: datetime
    reason: str


class MilestoneCreate(BaseModel):
    name: str
    description: Optional[str] = None
    target_date: Optional[datetime] = None


class MilestoneComplete(BaseModel):
    notes: Optional[str] = None
    evidence_files: Optional[List[str]] = None


@router.post("/items", summary="创建整改项")
def create_item(
    data: RectificationItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    service = RectificationService(db)
    item = service.create_rectification_item(
        project_id=data.project_id,
        issue_id=data.issue_id,
        issue_title=data.issue_title,
        issue_description=data.issue_description,
        severity=data.severity,
        deadline=data.deadline,
        responsible_department=data.responsible_department,
        responsible_person=data.responsible_person,
        contact_phone=data.contact_phone,
        milestones=data.milestones
    )
    return {"item_id": item.item_id, "status": "created"}


@router.get("/items", summary="获取整改项列表")
def list_items(
    project_id: Optional[int] = None,
    status: Optional[str] = None,
    department: Optional[str] = None,
    overdue_only: bool = False,
    db: Session = Depends(get_db)
):
    service = RectificationService(db)
    status_enum = RectificationStatus(status) if status else None
    items = service.get_rectification_items(
        project_id=project_id,
        status=status_enum,
        department=department,
        overdue_only=overdue_only
    )
    return {
        "items": [
            {
                "id": item.id,
                "item_id": item.item_id,
                "issue_title": item.issue_title,
                "severity": item.severity.value if item.severity else None,
                "status": item.status.value if item.status else None,
                "responsible_department": item.responsible_department,
                "responsible_person": item.responsible_person,
                "deadline": item.deadline.isoformat() if item.deadline else None,
                "extended_deadline": item.extended_deadline.isoformat() if item.extended_deadline else None,
                "created_at": item.created_at.isoformat() if item.created_at else None
            }
            for item in items
        ],
        "total": len(items)
    }


@router.get("/items/{item_id}", summary="获取整改项详情")
def get_item(item_id: int, db: Session = Depends(get_db)):
    service = RectificationService(db)
    item = service.get_rectification_item(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="整改项不存在")
    return {
        "id": item.id,
        "item_id": item.item_id,
        "project_id": item.project_id,
        "issue_id": item.issue_id,
        "issue_title": item.issue_title,
        "issue_description": item.issue_description,
        "severity": item.severity.value if item.severity else None,
        "status": item.status.value if item.status else None,
        "responsible_department": item.responsible_department,
        "responsible_person": item.responsible_person,
        "contact_phone": item.contact_phone,
        "deadline": item.deadline.isoformat() if item.deadline else None,
        "extended_deadline": item.extended_deadline.isoformat() if item.extended_deadline else None,
        "extension_reason": item.extension_reason,
        "rectification_plan": item.rectification_plan,
        "rectification_result": item.rectification_result,
        "verification_result": item.verification_result,
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None
    }


@router.put("/items/{item_id}", summary="更新整改项")
def update_item(
    item_id: int,
    data: RectificationItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    service = RectificationService(db)
    status_enum = RectificationStatus(data.status) if data.status else None
    item = service.update_rectification_status(
        item_id=item_id,
        status=status_enum,
        rectification_plan=data.rectification_plan,
        rectification_result=data.rectification_result,
        verification_result=data.verification_result
    )
    return {"item_id": item.item_id, "status": item.status.value}


@router.post("/items/{item_id}/extend", summary="延期整改")
def extend_deadline(
    item_id: int,
    data: DeadlineExtend,
    db: Session = Depends(get_db)
):
    service = RectificationService(db)
    item = service.extend_deadline(
        item_id=item_id,
        new_deadline=data.new_deadline,
        reason=data.reason
    )
    return {"item_id": item.item_id, "new_deadline": item.extended_deadline.isoformat()}


@router.post("/items/{item_id}/milestones", summary="创建里程碑")
def create_milestone(
    item_id: int,
    data: MilestoneCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    service = RectificationService(db)
    milestone = service.create_milestone(
        rectification_item_id=item_id,
        name=data.name,
        description=data.description,
        target_date=data.target_date
    )
    return {"milestone_id": milestone.milestone_id, "status": "created"}


@router.get("/items/{item_id}/milestones", summary="获取里程碑列表")
def list_milestones(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    service = RectificationService(db)
    milestones = service.get_milestones(item_id)
    return {
        "milestones": [
            {
                "id": ms.id,
                "milestone_id": ms.milestone_id,
                "name": ms.name,
                "description": ms.description,
                "target_date": ms.target_date.isoformat() if ms.target_date else None,
                "completed_date": ms.completed_date.isoformat() if ms.completed_date else None,
                "status": ms.status.value if ms.status else None,
                "notes": ms.notes
            }
            for ms in milestones
        ]
    }


@router.post("/milestones/{milestone_id}/complete", summary="完成里程碑")
def complete_milestone(
    milestone_id: int,
    data: MilestoneComplete,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    service = RectificationService(db)
    milestone = service.complete_milestone(
        milestone_id=milestone_id,
        notes=data.notes,
        evidence_files=data.evidence_files
    )
    return {"milestone_id": milestone.milestone_id, "status": "completed"}


@router.post("/alerts/check", summary="检查并生成预警")
def check_alerts(
    project_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    service = RectificationService(db)
    alerts = service.check_and_generate_alerts()
    return {"alerts_generated": len(alerts)}


@router.get("/alerts", summary="获取预警列表")
def list_alerts(
    project_id: Optional[int] = None,
    unresolved_only: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    service = RectificationService(db)
    alerts = service.get_alerts(project_id=project_id, unresolved_only=unresolved_only)
    return {
        "alerts": [
            {
                "id": alert.id,
                "rectification_item_id": alert.rectification_item_id,
                "alert_type": alert.alert_type.value if alert.alert_type else None,
                "level": alert.level,
                "message": alert.message,
                "is_resolved": alert.is_resolved,
                "created_at": alert.created_at.isoformat() if alert.created_at else None
            }
            for alert in alerts
        ],
        "total": len(alerts)
    }


@router.post("/alerts/{alert_id}/resolve", summary="处理预警")
def resolve_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    service = RectificationService(db)
    alert = service.resolve_alert(alert_id)
    return {"alert_id": alert.id, "status": "resolved"}


@router.get("/report", summary="生成整改报告")
def get_report(
    project_id: Optional[int] = None,
    department: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    service = RectificationService(db)
    report = service.generate_rectification_report(project_id=project_id, department=department)
    return report
