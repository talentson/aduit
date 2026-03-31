"""Working paper models — AuditWorkingPaper, AuditEvidenceForm, AuditReport."""

import uuid

from sqlalchemy import JSON, Column, DateTime, Integer, String, Text
from sqlalchemy import ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.config import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


class AuditWorkingPaper(Base):
    """审计工作底稿模型"""

    __tablename__ = "audit_working_papers"

    id = Column(Integer, primary_key=True, index=True)
    paper_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    forensics_id = Column(String(36), index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"), index=True)
    project_name = Column(String(255))
    template = Column(String(50), default="standard")
    status = Column(String(20), default="draft")
    content = Column(Text)
    conclusion = Column(Text)
    findings = Column(JSON, default=list)
    attachments = Column(JSON, default=list)
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("AuditProject")
    creator = relationship("User")


class AuditEvidenceForm(Base):
    """审计证据表单模型"""

    __tablename__ = "audit_evidence_forms"

    id = Column(Integer, primary_key=True, index=True)
    evidence_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"), index=True)
    document_id = Column(String(255))
    issue_title = Column(String(255))
    issue_description = Column(Text)
    evidence_content = Column(Text)
    source_file = Column(String(500))
    file_path = Column(String(500))
    status = Column(String(20), default="draft")
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("AuditProject")
    creator = relationship("User")


class AuditReport(Base):
    """审计报告模型"""

    __tablename__ = "audit_reports"

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"), index=True)
    report_type = Column(String(50))
    title = Column(String(255))
    content = Column(Text)
    sections = Column(JSON, default=list)
    issues_found = Column(JSON, default=list)
    suggestions = Column(JSON, default=list)
    status = Column(String(20), default="draft")
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("AuditProject")
    creator = relationship("User")
