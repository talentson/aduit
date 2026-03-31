"""Rectification models — RectificationItem, RectificationMilestone, RectificationAlert."""

import uuid

from sqlalchemy import JSON, Boolean, Column, DateTime, Index, Integer, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.config import Base
from app.database.models_pkg.enums import AlertType, IssueSeverity, MilestoneStatus, RectificationStatus


def generate_uuid() -> str:
    return str(uuid.uuid4())


class RectificationItem(Base):
    """整改项模型"""

    __tablename__ = "rectification_items"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"), index=True)
    issue_id = Column(Integer, ForeignKey("audit_records.id"), index=True)
    issue_title = Column(String(500))
    issue_description = Column(Text)
    severity = Column(SQLEnum(IssueSeverity), default=IssueSeverity.MEDIUM, index=True)

    responsible_department = Column(String(255), index=True)
    responsible_person = Column(String(100), index=True)
    contact_phone = Column(String(50))

    deadline = Column(DateTime(timezone=True), index=True)
    extended_deadline = Column(DateTime(timezone=True))
    extension_reason = Column(Text)

    status = Column(
        SQLEnum(RectificationStatus),
        default=RectificationStatus.PENDING,
        index=True,
    )

    rectification_plan = Column(Text)
    rectification_result = Column(Text)
    verification_result = Column(Text)

    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("AuditProject")
    issue = relationship("AuditRecord")
    creator = relationship("User")
    milestones = relationship("RectificationMilestone", back_populates="rectification_item")
    alerts = relationship("RectificationAlert", back_populates="rectification_item")

    __table_args__ = (
        Index("idx_rectification_project_status", "project_id", "status"),
        Index("idx_rectification_deadline_status", "deadline", "status"),
    )


class RectificationMilestone(Base):
    """整改里程碑模型"""

    __tablename__ = "rectification_milestones"

    id = Column(Integer, primary_key=True, index=True)
    milestone_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    rectification_item_id = Column(Integer, ForeignKey("rectification_items.id"), index=True)

    name = Column(String(255), nullable=False)
    description = Column(Text)
    target_date = Column(DateTime(timezone=True), index=True)
    completed_date = Column(DateTime(timezone=True))

    status = Column(SQLEnum(MilestoneStatus), default=MilestoneStatus.PENDING, index=True)

    evidence_files = Column(JSON, default=list)
    notes = Column(Text)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    rectification_item = relationship("RectificationItem", back_populates="milestones")


class RectificationAlert(Base):
    """整改预警模型"""

    __tablename__ = "rectification_alerts"

    id = Column(Integer, primary_key=True, index=True)
    alert_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    rectification_item_id = Column(Integer, ForeignKey("rectification_items.id"), index=True)

    alert_type = Column(SQLEnum(AlertType), index=True)
    alert_level = Column(String(20), index=True)
    message = Column(Text)

    is_read = Column(Boolean, default=False, index=True)
    is_resolved = Column(Boolean, default=False, index=True)
    resolved_at = Column(DateTime(timezone=True))
    resolved_by = Column(Integer, ForeignKey("users.id"))

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    rectification_item = relationship("RectificationItem", back_populates="alerts")
    resolver = relationship("User")
