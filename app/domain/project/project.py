"""
项目领域实体定义
"""

import uuid
from datetime import datetime
from typing import List, Optional

from app.domain.project.value_objects import ProjectStatus, FiscalYear
from app.domain.project.exceptions import (
    ValidationError,
    DuplicateProjectError,
    TeamMemberError,
    LeadAuditorError
)


class Project:
    """项目领域实体"""
    
    def __init__(
        self,
        project_id: Optional[str] = None,
        name: str = "",
        fiscal_year: str = "",
        lead_auditor_id: Optional[int] = None,
        team_members: Optional[List[int]] = None,
        status: ProjectStatus = ProjectStatus.DRAFT,
        description: Optional[str] = None,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None
    ):
        """
        初始化项目实体
        
        Args:
            project_id: 项目ID(UUID格式)
            name: 项目名称
            fiscal_year: 财政年度(YYYY格式)
            lead_auditor_id: 主审人员ID
            team_members: 团队成员ID列表
            status: 项目状态
            description: 项目描述
            created_at: 创建时间
            updated_at: 更新时间
        """
        self.project_id = project_id or str(uuid.uuid4())
        self.name = name
        self.fiscal_year = fiscal_year
        self.lead_auditor_id = lead_auditor_id
        self.team_members = team_members or []
        self.status = status
        self.description = description or ""
        self.created_at = created_at or datetime.utcnow()
        self.updated_at = updated_at or datetime.utcnow()
    
    def validate(self) -> None:
        """
        验证项目数据完整性
        
        Raises:
            ValidationError: 数据验证失败
            TeamMemberError: 团队成员验证失败
            LeadAuditorError: 主审人员验证失败
        """
        # 验证项目名称
        if not self.name or len(self.name.strip()) == 0:
            raise ValidationError("项目名称不能为空", field="name")
        
        if len(self.name) > 200:
            raise ValidationError("项目名称长度不能超过200字符", field="name")
        
        # 验证财政年度
        try:
            FiscalYear(self.fiscal_year)
        except ValueError as e:
            raise ValidationError(str(e), field="fiscal_year")
        
        # 验证主审人员
        if not self.lead_auditor_id:
            raise LeadAuditorError("必须指定主审人员")
        
        if not isinstance(self.lead_auditor_id, int) or self.lead_auditor_id <= 0:
            raise LeadAuditorError("主审人员ID必须为正整数", self.lead_auditor_id)
        
        # 验证团队成员
        if not self.team_members or len(self.team_members) == 0:
            raise TeamMemberError("必须指定至少一名团队成员")
        
        for member_id in self.team_members:
            if not isinstance(member_id, int) or member_id <= 0:
                raise TeamMemberError(f"团队成员ID必须为正整数: {member_id}", [member_id])
        
        # 验证主审人员必须在团队成员中
        if self.lead_auditor_id not in self.team_members:
            raise TeamMemberError("主审人员必须在团队成员列表中", [self.lead_auditor_id])
        
        # 验证描述长度
        if self.description and len(self.description) > 1000:
            raise ValidationError("项目描述长度不能超过1000字符", field="description")
    
    def is_valid(self) -> bool:
        """
        检查项目数据是否有效
        
        Returns:
            是否有效
        """
        try:
            self.validate()
            return True
        except (ValidationError, TeamMemberError, LeadAuditorError):
            return False
    
    def start(self) -> None:
        """
        启动项目
        
        Raises:
            InvalidProjectStatusError: 状态转换无效
        """
        if self.status != ProjectStatus.DRAFT:
            from app.domain.project.exceptions import InvalidProjectStatusError
            raise InvalidProjectStatusError(self.status.value, ProjectStatus.IN_PROGRESS.value)
        
        self.status = ProjectStatus.IN_PROGRESS
        self.updated_at = datetime.utcnow()
    
    def complete(self) -> None:
        """
        完成项目
        
        Raises:
            InvalidProjectStatusError: 状态转换无效
        """
        if self.status != ProjectStatus.IN_PROGRESS:
            from app.domain.project.exceptions import InvalidProjectStatusError
            raise InvalidProjectStatusError(self.status.value, ProjectStatus.COMPLETED.value)
        
        self.status = ProjectStatus.COMPLETED
        self.updated_at = datetime.utcnow()
    
    def archive(self) -> None:
        """
        归档项目
        
        Raises:
            InvalidProjectStatusError: 状态转换无效
        """
        if self.status != ProjectStatus.COMPLETED:
            from app.domain.project.exceptions import InvalidProjectStatusError
            raise InvalidProjectStatusError(self.status.value, ProjectStatus.ARCHIVED.value)
        
        self.status = ProjectStatus.ARCHIVED
        self.updated_at = datetime.utcnow()
    
    def add_team_member(self, member_id: int) -> None:
        """
        添加团队成员
        
        Args:
            member_id: 成员ID
            
        Raises:
            TeamMemberError: 成员ID无效
        """
        if not isinstance(member_id, int) or member_id <= 0:
            raise TeamMemberError(f"团队成员ID必须为正整数: {member_id}", [member_id])
        
        if member_id not in self.team_members:
            self.team_members.append(member_id)
            self.updated_at = datetime.utcnow()
    
    def remove_team_member(self, member_id: int) -> None:
        """
        移除团队成员
        
        Args:
            member_id: 成员ID
            
        Raises:
            TeamMemberError: 不能移除主审人员或成员不存在
        """
        if member_id == self.lead_auditor_id:
            raise TeamMemberError("不能移除主审人员", [member_id])
        
        if member_id in self.team_members:
            self.team_members.remove(member_id)
            self.updated_at = datetime.utcnow()
    
    def update_info(
        self,
        name: Optional[str] = None,
        description: Optional[str] = None
    ) -> None:
        """
        更新项目信息
        
        Args:
            name: 新的项目名称
            description: 新的项目描述
            
        Raises:
            ValidationError: 数据验证失败
        """
        if name is not None:
            if not name or len(name.strip()) == 0:
                raise ValidationError("项目名称不能为空", field="name")
            if len(name) > 200:
                raise ValidationError("项目名称长度不能超过200字符", field="name")
            self.name = name
        
        if description is not None:
            if len(description) > 1000:
                raise ValidationError("项目描述长度不能超过1000字符", field="description")
            self.description = description
        
        self.updated_at = datetime.utcnow()
    
    def to_dict(self) -> dict:
        """
        转换为字典
        
        Returns:
            字典表示
        """
        return {
            "project_id": self.project_id,
            "name": self.name,
            "fiscal_year": self.fiscal_year,
            "lead_auditor_id": self.lead_auditor_id,
            "team_members": self.team_members,
            "status": self.status.value,
            "description": self.description,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'Project':
        """
        从字典创建项目实体
        
        Args:
            data: 字典数据
            
        Returns:
            项目实体
        """
        return cls(
            project_id=data.get("project_id"),
            name=data.get("name", ""),
            fiscal_year=data.get("fiscal_year", ""),
            lead_auditor_id=data.get("lead_auditor_id"),
            team_members=data.get("team_members", []),
            status=ProjectStatus(data.get("status", "draft")),
            description=data.get("description"),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            updated_at=datetime.fromisoformat(data["updated_at"]) if data.get("updated_at") else None
        )
    
    def __repr__(self) -> str:
        return f"Project(id={self.project_id}, name={self.name}, status={self.status.value})"
    
    def __eq__(self, other) -> bool:
        if isinstance(other, Project):
            return self.project_id == other.project_id
        return False
    
    def __hash__(self) -> int:
        return hash(self.project_id)
