"""Core audit models — projects, records, evidence, documents, regulations, rules, transactions, logs, results, detection history."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, Index, Integer, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.config import Base
from app.database.models_pkg.enums import (
    AuditStatus,
    IssueSeverity,
)


def generate_uuid() -> str:
    """Generate UUID string"""
    return str(uuid.uuid4())


class AuditProject(Base):
    """Audit project model"""

    __tablename__ = "audit_projects"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text)
    authority = Column(String(255), index=True)
    target = Column(String(255), index=True)
    period_start = Column(DateTime, index=True)
    period_end = Column(DateTime, index=True)
    status = Column(SQLEnum(AuditStatus), default=AuditStatus.DRAFT, index=True)
    extra_data = Column(JSON, default=dict)
    created_by = Column(Integer, ForeignKey("users.id"), index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), index=True)

    # Relationships
    owner = relationship("User", back_populates="audit_projects")
    records = relationship("AuditRecord", back_populates="project")
    documents = relationship("Document", back_populates="project")


class AuditRecord(Base):
    """Audit record/issue model"""

    __tablename__ = "audit_records"

    id = Column(Integer, primary_key=True, index=True)
    record_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"), nullable=False, index=True)
    auditor_id = Column(Integer, ForeignKey("users.id"), index=True)

    # Issue details
    issue_code = Column(String(50), index=True)
    category = Column(String(100), index=True)
    title = Column(String(500), index=True)
    description = Column(Text)
    severity = Column(SQLEnum(IssueSeverity), default=IssueSeverity.MEDIUM, index=True)

    # Evidence
    evidence_files = Column(JSON, default=list)
    evidence_content = Column(Text)

    # Regulations
    violated_regulations = Column(JSON, default=list)
    suggestions = Column(Text)

    # Status
    is_resolved = Column(Boolean, default=False, index=True)
    resolved_at = Column(DateTime(timezone=True), index=True)
    notes = Column(Text)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), index=True)

    # Relationships
    project = relationship("AuditProject", back_populates="records")
    auditor = relationship("User", back_populates="audit_records")
    evidence = relationship("AuditEvidence", back_populates="record")

    # Composite indexes
    __table_args__ = (
        Index("idx_audit_record_project_severity", "project_id", "severity"),
        Index("idx_audit_record_project_resolved", "project_id", "is_resolved"),
        Index("idx_audit_record_category_severity", "category", "severity"),
    )


class AuditEvidence(Base):
    """Audit evidence model"""

    __tablename__ = "audit_evidence"

    id = Column(Integer, primary_key=True, index=True)
    evidence_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    record_id = Column(Integer, ForeignKey("audit_records.id"), nullable=False)

    # Evidence details
    evidence_type = Column(String(50))
    title = Column(String(255))
    content = Column(Text)
    source_file = Column(String(500))
    page_number = Column(Integer)
    paragraph = Column(String(100))

    # File info
    file_name = Column(String(255))
    file_type = Column(String(50))
    file_size = Column(Integer)
    file_path = Column(String(500))

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    record = relationship("AuditRecord", back_populates="evidence")


class Document(Base):
    """Document model for storing uploaded documents"""

    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"), index=True)

    # Document info
    file_name = Column(String(255), nullable=False, index=True)
    original_name = Column(String(255), index=True)
    file_type = Column(String(50), index=True)
    file_size = Column(Integer, index=True)
    file_path = Column(String(500))

    # OCR and extraction
    extracted_text = Column(Text)
    ocr_confidence = Column(Integer, index=True)

    # Status
    is_processed = Column(Boolean, default=False, index=True)
    processing_error = Column(Text)

    extra_data = Column(JSON, default=dict)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), index=True)

    # Relationships
    project = relationship("AuditProject", back_populates="documents")

    # Composite indexes
    __table_args__ = (
        Index("idx_document_project_type", "project_id", "file_type"),
        Index("idx_document_project_processed", "project_id", "is_processed"),
    )


class Regulation(Base):
    """Audit regulation/rule model"""

    __tablename__ = "regulations"

    id = Column(Integer, primary_key=True, index=True)
    regulation_id = Column(String(36), default=generate_uuid, unique=True, index=True)

    # Regulation info
    title = Column(String(500), nullable=False)
    code = Column(String(100))
    category = Column(String(100))
    content = Column(Text)

    # Source
    source = Column(String(255))
    effective_date = Column(DateTime)
    issued_date = Column(DateTime)

    # Keywords for matching
    keywords = Column(JSON, default=list)

    # Status
    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class AuditRule(Base):
    """Audit detection rules model"""

    __tablename__ = "audit_rules"

    id = Column(Integer, primary_key=True, index=True)
    rule_id = Column(String(36), default=generate_uuid, unique=True, index=True)

    # Rule info
    name = Column(String(255), nullable=False)
    code = Column(String(50), unique=True)
    description = Column(Text)
    category = Column(String(100))
    severity = Column(SQLEnum(IssueSeverity))

    # Detection logic
    detection_pattern = Column(Text)
    keywords = Column(JSON, default=list)
    model_config = Column(JSON, default=dict)

    # Related regulations
    related_regulations = Column(JSON, default=list)

    # Status
    is_active = Column(Boolean, default=True)
    version = Column(String(20), default="1.0.0")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class BankTransaction(Base):
    """Bank transaction records"""

    __tablename__ = "bank_transactions"

    id = Column(Integer, primary_key=True, index=True)
    transaction_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"))

    # Transaction data
    date = Column(DateTime)
    description = Column(String(500))
    amount = Column(String(50))
    balance = Column(String(50))
    transaction_type = Column(String(50))
    counterparty = Column(String(255))

    # Analysis
    is_anomaly = Column(Boolean, default=False)
    anomaly_type = Column(String(100))
    risk_score = Column(Integer)

    extra_data = Column(JSON, default=dict)

    created_at = Column(DateTime(timezone=True), server_default=func.now())


class SystemLog(Base):
    """System operation logs"""

    __tablename__ = "system_logs"

    id = Column(Integer, primary_key=True, index=True)

    # Log info
    level = Column(String(20))
    message = Column(Text)
    module = Column(String(100))
    function = Column(String(100))
    line_number = Column(Integer)

    # Context
    user_id = Column(Integer, ForeignKey("users.id"))
    request_path = Column(String(500))
    ip_address = Column(String(50))
    user_agent = Column(String(500))

    # Extra data
    extra = Column(JSON, default=dict)

    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AuditResult(Base):
    """Audit detection result model"""

    __tablename__ = "audit_results"

    id = Column(Integer, primary_key=True, index=True)
    result_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"))

    # Result details
    issue_type = Column(String(100))
    severity = Column(SQLEnum(IssueSeverity), default=IssueSeverity.MEDIUM)
    confidence = Column(Integer)
    description = Column(Text)

    # Evidence
    evidence = Column(JSON, default=list)

    # Status
    is_resolved = Column(Boolean, default=False)
    resolution_date = Column(DateTime(timezone=True))
    resolution_notes = Column(Text)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class DetectionHistory(Base):
    """Detection history model"""

    __tablename__ = "detection_history"

    id = Column(Integer, primary_key=True, index=True)
    history_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"))

    # Detection info
    detection_type = Column(String(100))
    model_used = Column(String(255))
    detection_date = Column(DateTime(timezone=True), server_default=func.now())

    # Results
    total_issues = Column(Integer, default=0)
    critical_issues = Column(Integer, default=0)
    high_issues = Column(Integer, default=0)
    medium_issues = Column(Integer, default=0)
    low_issues = Column(Integer, default=0)

    # Performance
    execution_time = Column(Integer)
    accuracy = Column(Integer)

    # Extra data
    extra = Column(JSON, default=dict)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
