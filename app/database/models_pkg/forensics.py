"""Forensics models — AuditForensics, EvidenceItem, LegalProvision."""

import uuid

from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.config import Base
from app.database.models_pkg.enums import ForensicsStatus


def generate_uuid() -> str:
    return str(uuid.uuid4())


class AuditForensics(Base):
    """Audit forensics document model"""

    __tablename__ = "audit_forensics"

    id = Column(Integer, primary_key=True, index=True)
    forensics_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"), index=True)

    # Forensics info
    forensics_number = Column(String(50), unique=True, index=True)
    project_name = Column(String(255), index=True)
    audit_target = Column(String(255), index=True)
    audit_period = Column(String(100), index=True)
    forensics_date = Column(DateTime, index=True)
    matters = Column(Text)

    # Signatures
    auditor_signature = Column(String(100))
    audit_date = Column(DateTime)
    auditee_signature = Column(String(100))
    auditee_date = Column(DateTime)

    # Status
    status = Column(SQLEnum(ForensicsStatus), default=ForensicsStatus.DRAFT, index=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), index=True)

    # Relationships
    evidence_items = relationship("EvidenceItem", back_populates="forensics", cascade="all, delete-orphan")
    legal_provisions = relationship("LegalProvision", back_populates="forensics", cascade="all, delete-orphan")


class EvidenceItem(Base):
    """Evidence item model"""

    __tablename__ = "evidence_items"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    forensics_id = Column(Integer, ForeignKey("audit_forensics.id"), nullable=False)

    # Evidence details
    description = Column(String(500))
    evidence_type = Column(String(50))
    source_file = Column(String(500))
    content = Column(Text)
    page_number = Column(Integer)

    # Timestamps
    extracted_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    forensics = relationship("AuditForensics", back_populates="evidence_items")


class LegalProvision(Base):
    """Legal provision model"""

    __tablename__ = "legal_provisions"

    id = Column(Integer, primary_key=True, index=True)
    provision_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    forensics_id = Column(Integer, ForeignKey("audit_forensics.id"), nullable=False)

    # Legal details
    regulation_name = Column(String(500))
    article_number = Column(String(100))
    specific_content = Column(Text)
    application_reason = Column(Text)

    # Relationships
    forensics = relationship("AuditForensics", back_populates="legal_provisions")
