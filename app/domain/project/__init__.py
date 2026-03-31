"""
项目领域模块
"""

from app.domain.project.project import Project
from app.domain.project.value_objects import (
    ProjectStatus,
    ReportStatus,
    ReviewResult,
    DocumentType,
    IssueSeverity,
    FiscalYear
)
from app.domain.project.exceptions import (
    ProjectDomainError,
    ValidationError,
    DuplicateProjectError,
    ProjectNotFoundError,
    InvalidProjectStatusError,
    TeamMemberError,
    LeadAuditorError,
    NotificationGenerationError,
    TemplateNotFoundError,
    DocumentGenerationError
)

__all__ = [
    # 实体
    "Project",
    
    # 值对象
    "ProjectStatus",
    "ReportStatus",
    "ReviewResult",
    "DocumentType",
    "IssueSeverity",
    "FiscalYear",
    
    # 异常
    "ProjectDomainError",
    "ValidationError",
    "DuplicateProjectError",
    "ProjectNotFoundError",
    "InvalidProjectStatusError",
    "TeamMemberError",
    "LeadAuditorError",
    "NotificationGenerationError",
    "TemplateNotFoundError",
    "DocumentGenerationError"
]
