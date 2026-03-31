"""
Database Models for Audit System
Defines all SQLAlchemy models for PostgreSQL
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, Index
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.config import Base


def generate_uuid() -> str:
    """Generate UUID string"""
    return str(uuid.uuid4())


class UserRole(enum.Enum):
    """User role enumeration"""

    ADMIN = "admin"
    AUDITOR = "auditor"
    VIEWER = "viewer"
    GUEST = "guest"


class IssueSeverity(enum.Enum):
    """Audit issue severity"""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class AuditStatus(enum.Enum):
    """Audit status"""

    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class PermissionModel(Base):
    """Permission model for fine-grained access control"""

    __tablename__ = "permissions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)  # 权限名称
    description = Column(String(255))  # 权限描述
    resource = Column(String(100), nullable=False)  # 资源类型
    action = Column(String(50), nullable=False)  # 操作类型

    # Relationships
    role_permissions = relationship("RolePermission", back_populates="permission")
    user_permissions = relationship("UserPermission", back_populates="permission")


class RolePermission(Base):
    """Role-permission mapping"""

    __tablename__ = "role_permissions"

    id = Column(Integer, primary_key=True, index=True)
    role = Column(SQLEnum(UserRole), nullable=False)
    permission_id = Column(Integer, ForeignKey("permissions.id"), nullable=False)

    # Relationships
    permission = relationship("PermissionModel", back_populates="role_permissions")


class UserPermission(Base):
    """User-specific permissions"""

    __tablename__ = "user_permissions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    permission_id = Column(Integer, ForeignKey("permissions.id"), nullable=False)

    # Relationships
    user = relationship("User", back_populates="user_permissions")
    permission = relationship("PermissionModel", back_populates="user_permissions")


class User(Base):
    """User model for authentication and authorization"""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), index=True)
    role = Column(
        SQLEnum(UserRole), default=UserRole.VIEWER, nullable=False, index=True
    )
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    is_superuser = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_login = Column(DateTime(timezone=True), index=True)
    mfa_secret = Column(String(100))  # 用于TOTP的密钥
    mfa_enabled = Column(Boolean, default=False, nullable=False)  # 是否启用MFA
    mfa_recovery_codes = Column(JSON, default=list)  # 恢复代码

    # Relationships
    audit_projects = relationship("AuditProject", back_populates="owner")
    audit_records = relationship("AuditRecord", back_populates="auditor")
    user_permissions = relationship("UserPermission", back_populates="user")


class AuditProject(Base):
    """Audit project model"""

    __tablename__ = "audit_projects"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text)
    authority = Column(String(255), index=True)  # 审计机关
    target = Column(String(255), index=True)  # 审计对象
    period_start = Column(DateTime, index=True)
    period_end = Column(DateTime, index=True)
    status = Column(SQLEnum(AuditStatus), default=AuditStatus.DRAFT, index=True)
    extra_data = Column(JSON, default=dict)  # Use extra_data instead of metadata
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
    project_id = Column(
        Integer, ForeignKey("audit_projects.id"), nullable=False, index=True
    )
    auditor_id = Column(Integer, ForeignKey("users.id"), index=True)

    # Issue details
    issue_code = Column(String(50), index=True)  # 问题编号
    category = Column(String(100), index=True)  # 问题类别
    title = Column(String(500), index=True)  # 问题标题
    description = Column(Text)
    severity = Column(SQLEnum(IssueSeverity), default=IssueSeverity.MEDIUM, index=True)

    # Evidence
    evidence_files = Column(JSON, default=list)  # 证据文件列表
    evidence_content = Column(Text)  # 证据内容摘要

    # Regulations
    violated_regulations = Column(JSON, default=list)  # 违反的法规
    suggestions = Column(Text)  # 整改建议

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

    # 复合索引优化常见查询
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
    evidence_type = Column(String(50))  # 证据类型
    title = Column(String(255))  # 证据标题
    content = Column(Text)  # 证据内容
    source_file = Column(String(500))  # 源文件路径
    page_number = Column(Integer)  # 页码
    paragraph = Column(String(100))  # 段落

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
    file_type = Column(String(50), index=True)  # docx, pdf, etc.
    file_size = Column(Integer, index=True)
    file_path = Column(String(500))  # Storage path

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

    # 复合索引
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
    code = Column(String(100))  # 法规编号
    category = Column(String(100))  # 法规类别
    content = Column(Text)  # 法规内容摘要

    # Source
    source = Column(String(255))  # 发布机关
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
    detection_pattern = Column(Text)  # Regex or pattern
    keywords = Column(JSON, default=list)
    model_config = Column(JSON, default=dict)  # ML model config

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
    transaction_type = Column(String(50))  # credit, debit
    counterparty = Column(String(255))  # 交易对手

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
    level = Column(String(20))  # INFO, WARNING, ERROR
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
    confidence = Column(Integer)  # 0-100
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
    execution_time = Column(Integer)  # in milliseconds
    accuracy = Column(Integer)  # 0-100

    # Extra data
    extra = Column(JSON, default=dict)

    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ForensicsStatus(enum.Enum):
    """Forensics status"""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"


class AuditForensics(Base):
    """Audit forensics document model"""

    __tablename__ = "audit_forensics"

    id = Column(Integer, primary_key=True, index=True)
    forensics_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"), index=True)

    # Forensics info
    forensics_number = Column(String(50), unique=True, index=True)  # 取证单编号
    project_name = Column(String(255), index=True)
    audit_target = Column(String(255), index=True)
    audit_period = Column(String(100), index=True)
    forensics_date = Column(DateTime, index=True)
    matters = Column(Text)  # 取证事项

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
    evidence_items = relationship(
        "EvidenceItem", back_populates="forensics", cascade="all, delete-orphan"
    )
    legal_provisions = relationship(
        "LegalProvision", back_populates="forensics", cascade="all, delete-orphan"
    )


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
    regulation_name = Column(String(500))  # 法规名称
    article_number = Column(String(100))  # 条款编号
    specific_content = Column(Text)  # 具体内容
    application_reason = Column(Text)  # 适用原因

    # Relationships
    forensics = relationship("AuditForensics", back_populates="legal_provisions")


class AuditWorkingPaper(Base):
    """审计工作底稿模型"""

    __tablename__ = "audit_working_papers"

    id = Column(Integer, primary_key=True, index=True)
    paper_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    forensics_id = Column(String(36), index=True)  # 关联取证单
    project_id = Column(Integer, ForeignKey("audit_projects.id"), index=True)
    project_name = Column(String(255))
    template = Column(String(50), default="standard")  # standard/detailed
    status = Column(String(20), default="draft")  # draft/generating/completed
    content = Column(Text)  # 工作底稿内容
    conclusion = Column(Text)  # 审计结论
    findings = Column(JSON, default=list)  # 发现的问题
    attachments = Column(JSON, default=list)  # 附件列表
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
    document_id = Column(String(255))  # 来源文档ID
    issue_title = Column(String(255))  # 问题标题
    issue_description = Column(Text)  # 问题描述
    evidence_content = Column(Text)  # 证据内容
    source_file = Column(String(500))  # 来源文件路径
    file_path = Column(String(500))  # 生成的证据文件路径
    status = Column(String(20), default="draft")  # draft/reviewed/approved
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
    report_type = Column(String(50))  # 征求意见稿/正式报告
    title = Column(String(255))
    content = Column(Text)  # 报告内容
    sections = Column(JSON, default=list)  # 报告章节
    issues_found = Column(JSON, default=list)  # 发现的问题
    suggestions = Column(JSON, default=list)  # 审计建议
    status = Column(String(20), default="draft")  # draft/reviewed/approved/final
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("AuditProject")
    creator = relationship("User")


class RectificationStatus(enum.Enum):
    """整改状态"""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"
    EXTENDED = "extended"  # 已延期
    CANCELLED = "cancelled"


class RectificationItem(Base):
    """整改项模型"""

    __tablename__ = "rectification_items"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("audit_projects.id"), index=True)
    issue_id = Column(Integer, ForeignKey("audit_records.id"), index=True)  # 关联审计问题
    issue_title = Column(String(500))  # 问题标题
    issue_description = Column(Text)  # 问题描述
    severity = Column(SQLEnum(IssueSeverity), default=IssueSeverity.MEDIUM, index=True)

    responsible_department = Column(String(255), index=True)  # 责任部门
    responsible_person = Column(String(100), index=True)  # 责任人
    contact_phone = Column(String(50))  # 联系电话

    deadline = Column(DateTime(timezone=True), index=True)  # 整改期限
    extended_deadline = Column(DateTime(timezone=True))  # 延期后期限
    extension_reason = Column(Text)  # 延期原因

    status = Column(
        SQLEnum(RectificationStatus),
        default=RectificationStatus.PENDING,
        index=True,
    )

    rectification_plan = Column(Text)  # 整改方案
    rectification_result = Column(Text)  # 整改结果
    verification_result = Column(Text)  # 核查结果

    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("AuditProject")
    issue = relationship("AuditRecord")
    creator = relationship("User")
    milestones = relationship(
        "RectificationMilestone", back_populates="rectification_item"
    )
    alerts = relationship("RectificationAlert", back_populates="rectification_item")

    __table_args__ = (
        Index("idx_rectification_project_status", "project_id", "status"),
        Index("idx_rectification_deadline_status", "deadline", "status"),
    )


class MilestoneStatus(enum.Enum):
    """里程碑状态"""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"
    SKIPPED = "skipped"


class RectificationMilestone(Base):
    """整改里程碑模型"""

    __tablename__ = "rectification_milestones"

    id = Column(Integer, primary_key=True, index=True)
    milestone_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    rectification_item_id = Column(
        Integer, ForeignKey("rectification_items.id"), index=True
    )

    name = Column(String(255), nullable=False)  # 里程碑名称
    description = Column(Text)  # 里程碑描述
    target_date = Column(DateTime(timezone=True), index=True)  # 目标日期
    completed_date = Column(DateTime(timezone=True))  # 完成日期

    status = Column(
        SQLEnum(MilestoneStatus), default=MilestoneStatus.PENDING, index=True
    )

    evidence_files = Column(JSON, default=list)  # 完成证据
    notes = Column(Text)  # 备注

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    rectification_item = relationship(
        "RectificationItem", back_populates="milestones"
    )


class AlertType(enum.Enum):
    """预警类型"""

    DEADLINE_WARNING = "deadline_warning"  # 到期预警
    DEADLINE_CRITICAL = "deadline_critical"  # 紧急预警
    OVERDUE = "overdue"  # 已逾期
    MILESTONE_OVERDUE = "milestone_overdue"  # 里程碑逾期
    STATUS_STUCK = "status_stuck"  # 状态停滞


class RectificationAlert(Base):
    """整改预警模型"""

    __tablename__ = "rectification_alerts"

    id = Column(Integer, primary_key=True, index=True)
    alert_id = Column(String(36), default=generate_uuid, unique=True, index=True)
    rectification_item_id = Column(
        Integer, ForeignKey("rectification_items.id"), index=True
    )

    alert_type = Column(SQLEnum(AlertType), index=True)
    alert_level = Column(String(20), index=True)  # info/warning/critical
    message = Column(Text)

    is_read = Column(Boolean, default=False, index=True)
    is_resolved = Column(Boolean, default=False, index=True)
    resolved_at = Column(DateTime(timezone=True))
    resolved_by = Column(Integer, ForeignKey("users.id"))

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    rectification_item = relationship("RectificationItem", back_populates="alerts")
    resolver = relationship("User")


class RegulationStatus(enum.Enum):
    """法规状态枚举"""
    ACTIVE = "有效"       # 有效
    ABOLISHED = "废止"    # 废止
    REVISED = "修订"      # 修订中
    DRAFT = "草案"        # 草案


class KnowledgeCategory(enum.Enum):
    """知识类别"""
    REGULATION = "法规"       # 法规
    CASE = "案例"             # 案例
    BEST_PRACTICE = "最佳实践"  # 最佳实践
    TECHNICAL = "技术文档"    # 技术文档
    ISSUE = "审计问题"        # 审计问题


class KnowledgeItem(Base):
    """知识条目模型 - PostgreSQL版本"""
    
    __tablename__ = "knowledge_items"
    
    id = Column(Integer, primary_key=True, index=True)
    knowledge_id = Column(String(36), unique=True, default=generate_uuid, index=True)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    category = Column(SQLEnum(KnowledgeCategory), nullable=False, index=True)
    
    # 法规特有字段
    regulation_number = Column(String(50))  #法规编号
    issuing_authority = Column(String(100)) #发文机关
    issue_date = Column(DateTime(timezone=True)) #发文日期
    effective_date = Column(DateTime(timezone=True)) #生效日期
    status = Column(SQLEnum(RegulationStatus), default=RegulationStatus.ACTIVE, index=True) #法规状态
    level = Column(String(20), default="中央") #央地层级: 中央/地方
    
    # 通用字段
    tags = Column(JSON)    #标签数组
    keywords = Column(JSON) #关键词数组
    
    # 向量嵌入 (用于pgvector)
    embedding = Column(Text)  #存储向量JSON字符串
    
    version = Column(Integer, default=1)
    is_sensitive = Column(Boolean, default=False)
    access_level = Column(String(20), default="内部")  # 公开/内部/机密
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_by = Column(Integer, ForeignKey("users.id"), index=True)
    
    # Relationships
    creator = relationship("User", foreign_keys=[created_by])
    versions = relationship("KnowledgeVersion", back_populates="knowledge_item", cascade="all, delete-orphan")
    outgoing_relations = relationship("KnowledgeRelation", 
                                       foreign_keys="KnowledgeRelation.source_knowledge_id",
                                       back_populates="source")
    incoming_relations = relationship("KnowledgeRelation", 
                                      foreign_keys="KnowledgeRelation.target_knowledge_id",
                                      back_populates="target")


class KnowledgeVersion(Base):
    """知识版本历史"""
    
    __tablename__ = "knowledge_versions"
    
    id = Column(Integer, primary_key=True, index=True)
    version_id = Column(String(36), unique=True, default=generate_uuid)
    knowledge_id = Column(Integer, ForeignKey("knowledge_items.id"), nullable=False)
    version = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    change_summary = Column(Text)  #变更摘要
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    created_by = Column(Integer, ForeignKey("users.id"))
    
    # Relationships
    knowledge_item = relationship("KnowledgeItem", back_populates="versions")


class KnowledgeRelation(Base):
    """知识关联关系"""
    
    __tablename__ = "knowledge_relations"
    
    id = Column(Integer, primary_key=True, index=True)
    relation_id = Column(String(36), unique=True, default=generate_uuid)
    source_knowledge_id = Column(Integer, ForeignKey("knowledge_items.id"), nullable=False)
    target_knowledge_id = Column(Integer, ForeignKey("knowledge_items.id"), nullable=False)
    relation_type = Column(String(20), nullable=False)  # 引用/包含/相关/矛盾
    strength = Column(Integer, default=100)  # 关联强度 0-100
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    source = relationship("KnowledgeItem", foreign_keys=[source_knowledge_id], back_populates="outgoing_relations")
    target = relationship("KnowledgeItem", foreign_keys=[target_knowledge_id], back_populates="incoming_relations")


class AuditKnowledgeLog(Base):
    """知识库操作审计日志"""
    
    __tablename__ = "knowledge_audit_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    knowledge_id = Column(String(36), index=True)
    action = Column(String(20), nullable=False)  # create/update/delete/version
    changed_fields = Column(JSON)  #变更字段
    old_values = Column(JSON)     #旧值
    new_values = Column(JSON)     #新值
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    created_by = Column(Integer, ForeignKey("users.id"), index=True)
    
    # Relationships
    operator = relationship("User")
