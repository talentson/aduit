"""
审计项目领域实体
"""

from datetime import datetime
from typing import Optional, List
from dataclasses import dataclass, field
from enum import Enum


class ProjectStatus(str, Enum):
    """项目状态"""
    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class AuditType(str, Enum):
    """审计类型"""
    FINANCIAL = "financial"
    COMPLIANCE = "compliance"
    OPERATIONAL = "operational"
    IT = "it"


@dataclass
class AuditProject:
    """审计项目实体"""
    id: Optional[int] = None
    name: str = ""
    description: str = ""
    audit_type: AuditType = AuditType.FINANCIAL
    status: ProjectStatus = ProjectStatus.DRAFT
    target: str = ""  # 审计对象
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None
    created_by: Optional[int] = None
    assigned_to: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    metadata: dict = field(default_factory=dict)
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now()
        if self.updated_at is None:
            self.updated_at = datetime.now()
    
    def start(self):
        """开始项目"""
        if self.status != ProjectStatus.DRAFT:
            raise ValueError("Only draft projects can be started")
        self.status = ProjectStatus.IN_PROGRESS
        self.updated_at = datetime.now()
    
    def submit_for_review(self):
        """提交审核"""
        if self.status != ProjectStatus.IN_PROGRESS:
            raise ValueError("Only in-progress projects can be submitted for review")
        self.status = ProjectStatus.REVIEW
        self.updated_at = datetime.now()
    
    def complete(self):
        """完成项目"""
        if self.status != ProjectStatus.REVIEW:
            raise ValueError("Only projects in review can be completed")
        self.status = ProjectStatus.COMPLETED
        self.completed_at = datetime.now()
        self.updated_at = datetime.now()
    
    def archive(self):
        """归档项目"""
        if self.status not in [ProjectStatus.COMPLETED, ProjectStatus.DRAFT]:
            raise ValueError("Only completed or draft projects can be archived")
        self.status = ProjectStatus.ARCHIVED
        self.updated_at = datetime.now()
    
    def update_metadata(self, key: str, value: any):
        """更新元数据"""
        self.metadata[key] = value
        self.updated_at = datetime.now()
    
    def is_active(self) -> bool:
        """检查项目是否活跃"""
        return self.status in [ProjectStatus.DRAFT, ProjectStatus.IN_PROGRESS, ProjectStatus.REVIEW]
