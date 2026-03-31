"""
Database Models for Audit System Optimization
Defines SQLAlchemy models for exception handling, degradation strategies,
task management, evidence chain tracking, and enhanced security
"""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Column, DateTime, Index, Numeric, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import INET, UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.config import Base


def generate_uuid() -> str:
    """Generate UUID string"""
    return str(uuid.uuid4())


# ============= Enumerations =============


class ExceptionLevel(enum.Enum):
    """Exception severity level"""

    FATAL = "致命"
    SEVERE = "严重"
    GENERAL = "一般"
    MINOR = "轻微"


class DegradationLevel(enum.Enum):
    """Service degradation level"""

    FULL = "完全功能"
    CORE = "核心功能"
    MINIMAL = "最小功能"


class TaskStatus(enum.Enum):
    """Task execution status"""

    PENDING = "待执行"
    RUNNING = "执行中"
    COMPLETED = "已完成"
    FAILED = "失败"
    CANCELLED = "已取消"


class EvidenceType(enum.Enum):
    """Evidence type"""

    DOCUMENT = "文档"
    IMAGE = "图片"
    DATA = "数据"
    LOG = "日志"


class RelationType(enum.Enum):
    """Evidence relation type"""

    REFERENCE = "引用"
    DERIVATION = "推导"
    SUPPORT = "支持"
    CONTRADICTION = "矛盾"


class OptDocumentType(enum.Enum):
    """Audit document type (optimization module)"""

    AUDIT_REPORT = "审计报告"
    AUDIT_WORKING_PAPER = "审计底稿"
    AUDIT_OPINION = "审计意见书"
    AUDIT_DECISION = "审计决定书"
    AUDIT_TRANSFER = "审计移送处理书"


class OptDocumentStatus(enum.Enum):
    """Document status (optimization module)"""

    DRAFT = "草稿"
    PENDING_REVIEW = "待审核"
    REVIEWED = "已审核"
    PUBLISHED = "已发布"


class OperationResult(enum.Enum):
    """Operation result"""

    SUCCESS = "成功"
    FAILURE = "失败"
    REJECTED = "拒绝"


class CacheLevel(enum.Enum):
    """Cache level"""

    L1_MEMORY = "L1内存"
    L2_DISK = "L2磁盘"
    L3_DISTRIBUTED = "L3分布式"


class EvictionPolicy(enum.Enum):
    """Cache eviction policy"""

    LRU = "LRU"
    LFU = "LFU"
    FIFO = "FIFO"


class OCREngineType(enum.Enum):
    """OCR engine type"""

    COMMERCIAL = "商业"
    OPENSOURCE = "开源"


class OCRTaskStatus(enum.Enum):
    """OCR task status"""

    PENDING = "待处理"
    PROCESSING = "处理中"
    COMPLETED = "已完成"
    FAILED = "失败"


# ============= Models =============


class Exception(Base):
    """Exception record model"""

    __tablename__ = "exceptions"

    exception_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    exception_type = Column(String(100), nullable=False)
    exception_level = Column(SQLEnum(ExceptionLevel), nullable=False, index=True)
    exception_message = Column(Text, nullable=False)
    exception_context = Column(JSON, nullable=False)
    service_name = Column(String(100), nullable=False, index=True)
    occurred_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    resolved_at = Column(DateTime(timezone=True))
    resolution = Column(Text)

    # Indexes
    __table_args__ = (
        Index("idx_exception_type_service", "exception_type", "service_name"),
    )


class DegradationStrategy(Base):
    """Degradation strategy model"""

    __tablename__ = "degradation_strategies"

    strategy_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    service_name = Column(String(100), nullable=False, index=True)
    degradation_level = Column(SQLEnum(DegradationLevel), nullable=False)
    trigger_conditions = Column(JSON, nullable=False)
    fallback_actions = Column(JSON, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class TaskState(Base):
    """Task state model for checkpoint/resume"""

    __tablename__ = "task_states"

    task_id = Column(UUID(as_uuid=True), primary_key=True)
    task_type = Column(String(100), nullable=False, index=True)
    task_status = Column(SQLEnum(TaskStatus), nullable=False, index=True)
    task_progress = Column(Numeric(3, 2), nullable=False, default=0.0)
    checkpoint_data = Column(JSON)
    priority = Column(Integer, nullable=False, default=5)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    error_message = Column(Text)

    # Indexes
    __table_args__ = (Index("idx_task_type_status", "task_type", "task_status"),)


class Evidence(Base):
    """Enhanced evidence model with vector support"""

    __tablename__ = "evidences"

    evidence_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evidence_type = Column(SQLEnum(EvidenceType), nullable=False, index=True)
    evidence_content = Column(Text, nullable=False)
    source = Column(String(200), nullable=False)
    collected_at = Column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    collected_by = Column(UUID(as_uuid=True), nullable=False, index=True)
    hash_value = Column(String(64), nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    # Note: embedding vector column will be handled by pgvector extension
    # We'll use raw SQL for vector operations
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    source_relations = relationship(
        "EvidenceRelation",
        foreign_keys="EvidenceRelation.source_evidence_id",
        back_populates="source_evidence",
        cascade="all, delete-orphan",
    )
    target_relations = relationship(
        "EvidenceRelation",
        foreign_keys="EvidenceRelation.target_evidence_id",
        back_populates="target_evidence",
        cascade="all, delete-orphan",
    )


class EvidenceRelation(Base):
    """Evidence relation model for evidence chain"""

    __tablename__ = "evidence_relations"

    relation_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_evidence_id = Column(
        UUID(as_uuid=True),
        ForeignKey("evidences.evidence_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_evidence_id = Column(
        UUID(as_uuid=True),
        ForeignKey("evidences.evidence_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relation_type = Column(SQLEnum(RelationType), nullable=False, index=True)
    relation_strength = Column(Numeric(3, 2), nullable=False)
    description = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    source_evidence = relationship(
        "Evidence",
        foreign_keys=[source_evidence_id],
        back_populates="source_relations",
    )
    target_evidence = relationship(
        "Evidence",
        foreign_keys=[target_evidence_id],
        back_populates="target_relations",
    )


class AuditDocument(Base):
    """Enhanced audit document model"""

    __tablename__ = "audit_documents"

    document_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_type = Column(SQLEnum(OptDocumentType), nullable=False, index=True)
    template_id = Column(UUID(as_uuid=True), nullable=False)
    content = Column(JSON, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    status = Column(SQLEnum(OptDocumentStatus), nullable=False, index=True)
    created_by = Column(UUID(as_uuid=True), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    published_at = Column(DateTime(timezone=True))

    # Relationships
    versions = relationship(
        "DocumentVersion",
        back_populates="document",
        cascade="all, delete-orphan",
    )


class DocumentVersion(Base):
    """Document version history model"""

    __tablename__ = "document_versions"

    version_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("audit_documents.document_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version = Column(Integer, nullable=False)
    content = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    created_by = Column(UUID(as_uuid=True), nullable=False)

    # Relationships
    document = relationship("AuditDocument", back_populates="versions")

    # Unique constraint
    __table_args__ = (
        Index("idx_document_version_unique", "document_id", "version", unique=True),
    )


class AuditLog(Base):
    """Enhanced audit log model (partitioned)"""

    __tablename__ = "audit_logs"

    log_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    operation = Column(String(100), nullable=False, index=True)
    resource_type = Column(String(100), nullable=False, index=True)
    resource_id = Column(String(200))
    operation_time = Column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    ip_address = Column(INET, nullable=False)
    user_agent = Column(String(500))
    request_data = Column(JSON)
    response_data = Column(JSON)
    result = Column(SQLEnum(OperationResult), nullable=False)
    error_message = Column(Text)


class CacheConfig(Base):
    """Cache configuration model"""

    __tablename__ = "cache_config"

    cache_name = Column(String(100), primary_key=True)
    cache_level = Column(SQLEnum(CacheLevel), nullable=False)
    max_size = Column(Integer, nullable=False)
    ttl = Column(Integer, nullable=False)
    eviction_policy = Column(SQLEnum(EvictionPolicy), default=EvictionPolicy.LRU)
    is_encrypted = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class OCRTask(Base):
    """OCR task model"""

    __tablename__ = "ocr_tasks"

    ocr_task_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    engine_type = Column(SQLEnum(OCREngineType), nullable=False)
    task_status = Column(SQLEnum(OCRTaskStatus), nullable=False, index=True)
    result_data = Column(JSON)
    accuracy_score = Column(Numeric(3, 2))
    processing_time = Column(Integer)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    completed_at = Column(DateTime(timezone=True))


class Role(Base):
    """Enhanced role model"""

    __tablename__ = "roles"

    role_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    role_name = Column(String(50), unique=True, nullable=False)
    description = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    permissions = relationship(
        "Permission", back_populates="role", cascade="all, delete-orphan"
    )


class Permission(Base):
    """Enhanced permission model"""

    __tablename__ = "permissions"
    __table_args__ = {"extend_existing": True}

    permission_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    role_id = Column(
        UUID(as_uuid=True),
        ForeignKey("roles.role_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    resource_type = Column(String(100), nullable=False, index=True)
    operation = Column(String(100), nullable=False)
    is_allowed = Column(Boolean, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    role = relationship("Role", back_populates="permissions")
