"""
项目领域异常定义
"""

from typing import Optional, List


class ProjectDomainError(Exception):
    """项目领域异常基类"""
    
    def __init__(self, message: str, details: Optional[dict] = None):
        self.message = message
        self.details = details or {}
        super().__init__(self.message)


class ValidationError(ProjectDomainError):
    """数据验证异常"""
    
    def __init__(self, message: str, field: Optional[str] = None, details: Optional[dict] = None):
        self.field = field
        super().__init__(message, details)


class DuplicateProjectError(ProjectDomainError):
    """项目名称重复异常"""
    
    def __init__(self, project_name: str, fiscal_year: str):
        message = f"项目名称 '{project_name}' 在财政年度 {fiscal_year} 中已存在"
        super().__init__(message, {"project_name": project_name, "fiscal_year": fiscal_year})


class ProjectNotFoundError(ProjectDomainError):
    """项目不存在异常"""
    
    def __init__(self, project_id: str):
        message = f"项目 {project_id} 不存在"
        super().__init__(message, {"project_id": project_id})


class InvalidProjectStatusError(ProjectDomainError):
    """无效的项目状态异常"""
    
    def __init__(self, current_status: str, target_status: str):
        message = f"无法从状态 '{current_status}' 转换到 '{target_status}'"
        super().__init__(message, {"current_status": current_status, "target_status": target_status})


class TeamMemberError(ProjectDomainError):
    """团队成员异常"""
    
    def __init__(self, message: str, member_ids: Optional[List[int]] = None):
        self.member_ids = member_ids or []
        super().__init__(message, {"member_ids": self.member_ids})


class LeadAuditorError(ProjectDomainError):
    """主审人员异常"""
    
    def __init__(self, message: str, lead_auditor_id: Optional[int] = None):
        self.lead_auditor_id = lead_auditor_id
        super().__init__(message, {"lead_auditor_id": lead_auditor_id})


class NotificationGenerationError(ProjectDomainError):
    """通知书生成异常"""
    
    def __init__(self, message: str, project_id: Optional[str] = None):
        self.project_id = project_id
        super().__init__(message, {"project_id": project_id})


class TemplateNotFoundError(ProjectDomainError):
    """模板不存在异常"""
    
    def __init__(self, template_name: str):
        message = f"模板 '{template_name}' 不存在"
        super().__init__(message, {"template_name": template_name})


class DocumentGenerationError(ProjectDomainError):
    """文档生成异常"""
    
    def __init__(self, message: str, document_type: Optional[str] = None):
        self.document_type = document_type
        super().__init__(message, {"document_type": document_type})
