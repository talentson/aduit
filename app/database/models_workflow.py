"""
Database Models for Audit System Workflow Refactor
工作流重构相关的数据库模型定义
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, Index, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.config import Base


def generate_uuid() -> str:
    """Generate UUID string"""
    return str(uuid.uuid4())


# ==================== 枚举定义 ====================


class ProjectStatus(str, enum.Enum):
    """项目状态枚举"""
    DRAFT = "draft"              # 创建中
    IN_PROGRESS = "in_progress"  # 进行中
    COMPLETED = "completed"      # 已完成
    ARCHIVED = "archived"        # 已归档


class ReportStatus(str, enum.Enum):
    """报告状态枚举"""
    DRAFT = "draft"                    # 草稿
    PENDING_REVIEW = "pending_review"  # 待审查
    APPROVED = "approved"              # 已批准
    PUBLISHED = "published"            # 已发布


class ReviewResult(str, enum.Enum):
    """审查结果枚举"""
    APPROVED = "approved"   # 通过
    REJECTED = "rejected"   # 不通过


class DocumentType(str, enum.Enum):
    """文档类型枚举"""
    AUDIT_PLAN = "audit_plan"           # 审计计划
    EVIDENCE_FORM = "evidence_form"     # 证据表单
    WORKPAPER = "workpaper"             # 工作底稿
    AUDIT_REPORT = "audit_report"       # 审计报告


# ==================== 项目管理模型 ====================


class AuditProjectWorkflow(Base):
    """审计项目表(工作流重构)"""
    __tablename__ = "audit_projects_workflow"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(String(36), default=generate_uuid, unique=True, index=True, nullable=False)
    project_name = Column(String(200), nullable=False, index=True)
    fiscal_year = Column(String(4), nullable=False, index=True)  # 财政年度(YYYY格式)
    lead_auditor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    team_members = Column(JSON, nullable=False)  # 存储团队成员ID列表
    status = Column(SQLEnum(ProjectStatus), default=ProjectStatus.DRAFT, index=True)
    description = Column(String(1000))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), index=True)

    # 关系
    notification = relationship("AuditNotification", back_populates="project", uselist=False)
    plans = relationship("AuditPlan", back_populates="project")
    documents = relationship("UploadedDocument", back_populates="project")
    evidences = relationship("AuditEvidenceForm", back_populates="project")
    workpapers = relationship("Workpaper", back_populates="project")
    reports = relationship("AuditReport", back_populates="project")

    # 复合索引
    __table_args__ = (
        Index("idx_project_workflow_fiscal_name", "fiscal_year", "project_name"),
        Index("idx_project_workflow_status_created", "status", "created_at"),
    )


class AuditNotification(Base):
    """审计通知书表"""
    __tablename__ = "audit_notifications"

    id = Column(Integer, primary_key=True, index=True)
    notification_id = Column(String(36), default=generate_uuid, unique=True, index=True, nullable=False)
    project_id = Column(String(36), ForeignKey("audit_projects_workflow.project_id"), nullable=False)
    document_path = Column(String(500), nullable=False)  # docx文件路径
    generated_at = Column(DateTime(timezone=True), server_default=func.now())
    generated_by = Column(Integer, ForeignKey("users.id"), nullable=False)

    # 关系
    project = relationship("AuditProjectWorkflow", back_populates="notification")


# ==================== 审计计划模型 ====================


class AuditPlan(Base):
    """审计实施方案表"""
    __tablename__ = "audit_plans"

    id = Column(Integer, primary_key=True, index=True)
    plan_id = Column(String(36), default=generate_uuid, unique=True, index=True, nullable=False)
    project_id = Column(String(36), ForeignKey("audit_projects_workflow.project_id"), nullable=False)
    version = Column(Integer, default=1, nullable=False)
    content = Column(JSON, nullable=False)  # 计划内容(JSON格式)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # 关系
    project = relationship("AuditProjectWorkflow", back_populates="plans")
    versions = relationship("PlanVersionHistory", back_populates="plan")

    # 复合索引
    __table_args__ = (
        Index("idx_plan_project_version", "project_id", "version"),
    )


class PlanVersionHistory(Base):
    """计划版本历史表"""
    __tablename__ = "plan_version_history"

    id = Column(Integer, primary_key=True, index=True)
    plan_id = Column(String(36), ForeignKey("audit_plans.plan_id"), nullable=False)
    version_number = Column(Integer, nullable=False)
    content = Column(JSON, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # 关系
    plan = relationship("AuditPlan", back_populates="versions")

    # 复合索引
    __table_args__ = (
        Index("idx_plan_version_history", "plan_id", "version_number"),
    )


# ==================== 文档处理模型 ====================


class UploadedDocument(Base):
    """上传文档表"""
    __tablename__ = "uploaded_documents"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(String(36), default=generate_uuid, unique=True, index=True, nullable=False)
    project_id = Column(String(36), ForeignKey("audit_projects_workflow.project_id"), nullable=False)
    original_name = Column(String(500), nullable=False)
    original_format = Column(String(50), nullable=False)
    original_path = Column(String(500), nullable=False)
    converted_path = Column(String(500), nullable=False)  # docx格式路径
    ocr_result = Column(Text)  # OCR识别结果
    analysis_result = Column(JSON)  # 智能分析结果
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    # 关系
    project = relationship("AuditProjectWorkflow", back_populates="documents")

    # 复合索引
    __table_args__ = (
        Index("idx_uploaded_document_project", "project_id", "uploaded_at"),
    )


# ==================== 审计证据和工作底稿模型 ====================


class AuditEvidenceForm(Base):
    """审计证据表单表"""
    __tablename__ = "audit_evidence_forms"

    id = Column(Integer, primary_key=True, index=True)
    evidence_id = Column(String(36), default=generate_uuid, unique=True, index=True, nullable=False)
    project_id = Column(String(36), ForeignKey("audit_projects_workflow.project_id"), nullable=False)
    evidence_title = Column(String(200), nullable=False)
    evidence_content = Column(Text, nullable=False)
    issue_type = Column(String(50))  # 问题类型
    severity = Column(String(20))  # 严重程度
    attachments = Column(JSON, nullable=False)  # 附件文档ID列表
    version = Column(Integer, default=1)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # 关系
    project = relationship("AuditProjectWorkflow", back_populates="evidences")
    workpapers = relationship("Workpaper", back_populates="evidence")
    versions = relationship("EvidenceVersionHistory", back_populates="evidence")

    # 复合索引
    __table_args__ = (
        Index("idx_evidence_project_created", "project_id", "created_at"),
    )


class EvidenceVersionHistory(Base):
    """证据版本历史表"""
    __tablename__ = "evidence_version_history"

    id = Column(Integer, primary_key=True, index=True)
    evidence_id = Column(String(36), ForeignKey("audit_evidence_forms.evidence_id"), nullable=False)
    version_number = Column(Integer, nullable=False)
    content = Column(JSON, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # 关系
    evidence = relationship("AuditEvidenceForm", back_populates="versions")

    # 复合索引
    __table_args__ = (
        Index("idx_evidence_version_history", "evidence_id", "version_number"),
    )


class Workpaper(Base):
    """审计工作底稿表"""
    __tablename__ = "workpapers"

    id = Column(Integer, primary_key=True, index=True)
    workpaper_id = Column(String(36), default=generate_uuid, unique=True, index=True, nullable=False)
    project_id = Column(String(36), ForeignKey("audit_projects_workflow.project_id"), nullable=False)
    evidence_id = Column(String(36), ForeignKey("audit_evidence_forms.evidence_id"), nullable=False)
    content = Column(Text, nullable=False)
    version = Column(Integer, default=1)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # 关系
    project = relationship("AuditProjectWorkflow", back_populates="workpapers")
    evidence = relationship("AuditEvidenceForm", back_populates="workpapers")
    versions = relationship("WorkpaperVersionHistory", back_populates="workpaper")

    # 复合索引
    __table_args__ = (
        Index("idx_workpaper_project_created", "project_id", "created_at"),
    )


class WorkpaperVersionHistory(Base):
    """工作底稿版本历史表"""
    __tablename__ = "workpaper_version_history"

    id = Column(Integer, primary_key=True, index=True)
    workpaper_id = Column(String(36), ForeignKey("workpapers.workpaper_id"), nullable=False)
    version_number = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # 关系
    workpaper = relationship("Workpaper", back_populates="versions")

    # 复合索引
    __table_args__ = (
        Index("idx_workpaper_version_history", "workpaper_id", "version_number"),
    )


# ==================== 审计报告模型 ====================


class AuditReport(Base):
    """审计报告表"""
    __tablename__ = "audit_reports"

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(String(36), default=generate_uuid, unique=True, index=True, nullable=False)
    project_id = Column(String(36), ForeignKey("audit_projects_workflow.project_id"), nullable=False)
    content = Column(Text, nullable=False)
    issue_list = Column(JSON, nullable=False)  # 问题清单
    status = Column(SQLEnum(ReportStatus), default=ReportStatus.DRAFT, index=True)
    document_path = Column(String(500))  # 正式文档路径
    is_optimized = Column(Boolean, default=False)  # 是否已优化
    is_compliance_verified = Column(Boolean, default=False)  # 是否已验证合规
    version = Column(Integer, default=1)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    published_at = Column(DateTime(timezone=True))

    # 关系
    project = relationship("AuditProjectWorkflow", back_populates="reports")
    reviews = relationship("ReportReview", back_populates="report")
    versions = relationship("ReportVersionHistory", back_populates="report")

    # 复合索引
    __table_args__ = (
        Index("idx_report_project_status", "project_id", "status"),
        Index("idx_report_created", "created_at"),
    )


class ReportReview(Base):
    """报告审查表"""
    __tablename__ = "report_reviews"

    id = Column(Integer, primary_key=True, index=True)
    review_id = Column(String(36), default=generate_uuid, unique=True, index=True, nullable=False)
    report_id = Column(String(36), ForeignKey("audit_reports.report_id"), nullable=False)
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    result = Column(SQLEnum(ReviewResult))  # 通过/不通过
    opinion = Column(Text, nullable=False)  # 审查意见
    suggestions = Column(JSON)  # 修改建议
    reviewed_at = Column(DateTime(timezone=True), server_default=func.now())

    # 关系
    report = relationship("AuditReport", back_populates="reviews")

    # 复合索引
    __table_args__ = (
        Index("idx_review_report_reviewer", "report_id", "reviewer_id"),
    )


class ReportVersionHistory(Base):
    """报告版本历史表"""
    __tablename__ = "report_version_history"

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(String(36), ForeignKey("audit_reports.report_id"), nullable=False)
    version_number = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # 关系
    report = relationship("AuditReport", back_populates="versions")

    # 复合索引
    __table_args__ = (
        Index("idx_report_version_history", "report_id", "version_number"),
    )


# ==================== 通用版本历史模型 ====================


class DocumentVersionHistory(Base):
    """通用文档版本历史表"""
    __tablename__ = "document_version_history"

    id = Column(Integer, primary_key=True, index=True)
    version_id = Column(String(36), default=generate_uuid, unique=True, index=True, nullable=False)
    document_type = Column(SQLEnum(DocumentType), nullable=False)  # 文档类型
    document_id = Column(String(36), nullable=False)  # 文档ID
    version_number = Column(Integer, nullable=False)
    content = Column(JSON, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # 复合索引
    __table_args__ = (
        Index("idx_document_version", "document_type", "document_id", "version_number"),
    )
