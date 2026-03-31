"""
项目管理服务
应用服务层,编排领域对象和仓储操作
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel

from app.domain.project import (
    Project,
    ProjectStatus,
    ValidationError,
    DuplicateProjectError,
    ProjectNotFoundError
)
from app.repositories.project_repository import ProjectRepository
from app.services.notification_generator import NotificationGenerator
from app.core.logger import logger


# ==================== 数据传输对象 ====================


class ProjectCreateDTO(BaseModel):
    """项目创建DTO"""
    project_name: str
    fiscal_year: str
    lead_auditor_id: int
    team_member_ids: List[int]
    description: Optional[str] = None


class ProjectUpdateDTO(BaseModel):
    """项目更新DTO"""
    project_name: Optional[str] = None
    description: Optional[str] = None
    team_member_ids: Optional[List[int]] = None


class ProjectDTO(BaseModel):
    """项目DTO"""
    project_id: str
    name: str
    fiscal_year: str
    lead_auditor_id: int
    team_members: List[int]
    status: str
    description: str
    created_at: str
    updated_at: str


class NotificationDTO(BaseModel):
    """通知书DTO"""
    success: bool
    file_path: str
    filename: str
    generated_at: str


# ==================== 项目服务 ====================


class ProjectService:
    """项目管理服务"""
    
    def __init__(
        self,
        project_repo: ProjectRepository,
        notification_generator: NotificationGenerator
    ):
        """
        初始化项目服务
        
        Args:
            project_repo: 项目仓储
            notification_generator: 通知书生成器
        """
        self.project_repo = project_repo
        self.notification_generator = notification_generator
    
    async def create_project(
        self,
        project_name: str,
        fiscal_year: str,
        lead_auditor_id: int,
        team_member_ids: List[int],
        description: Optional[str] = None
    ) -> ProjectDTO:
        """
        创建审计项目
        
        Args:
            project_name: 项目名称
            fiscal_year: 财政年度(格式YYYY)
            lead_auditor_id: 主审人员ID
            team_member_ids: 团队成员ID列表
            description: 项目描述(可选)
            
        Returns:
            ProjectDTO: 创建的项目数据传输对象
            
        Raises:
            ValidationError: 数据验证失败
            DuplicateProjectError: 项目名称重复
        """
        logger.info(f"创建项目: {project_name} ({fiscal_year})")
        
        # 创建项目实体
        project = Project(
            name=project_name,
            fiscal_year=fiscal_year,
            lead_auditor_id=lead_auditor_id,
            team_members=team_member_ids,
            description=description
        )
        
        # 验证项目数据
        project.validate()
        
        # 保存项目
        saved_project = await self.project_repo.create(project)
        
        logger.info(f"项目创建成功: {saved_project.project_id}")
        
        # 自动生成审计通知书
        try:
            notification_result = await self.notification_generator.generate(
                saved_project
            )
            logger.info(f"审计通知书生成成功: {notification_result['file_path']}")
        except Exception as e:
            logger.error(f"审计通知书生成失败: {e}")
            # 通知书生成失败不影响项目创建
        
        return self._to_dto(saved_project)
    
    async def get_project(self, project_id: str) -> ProjectDTO:
        """
        获取项目详情
        
        Args:
            project_id: 项目ID
            
        Returns:
            ProjectDTO: 项目数据
            
        Raises:
            ProjectNotFoundError: 项目不存在
        """
        project = await self.project_repo.get_by_id(project_id)
        return self._to_dto(project)
    
    async def update_project(
        self,
        project_id: str,
        project_name: Optional[str] = None,
        description: Optional[str] = None,
        team_member_ids: Optional[List[int]] = None
    ) -> ProjectDTO:
        """
        更新项目
        
        Args:
            project_id: 项目ID
            project_name: 项目名称
            description: 项目描述
            team_member_ids: 团队成员ID列表
            
        Returns:
            ProjectDTO: 更新后的项目数据
            
        Raises:
            ProjectNotFoundError: 项目不存在
            ValidationError: 数据验证失败
        """
        logger.info(f"更新项目: {project_id}")
        
        # 获取现有项目
        project = await self.project_repo.get_by_id(project_id)
        
        # 更新项目信息
        if project_name is not None:
            project.update_info(name=project_name)
        
        if description is not None:
            project.update_info(description=description)
        
        if team_member_ids is not None:
            # 更新团队成员
            project.team_members = team_member_ids
            project.updated_at = datetime.utcnow()
        
        # 验证更新后的数据
        project.validate()
        
        # 保存更新
        updated_project = await self.project_repo.update(project)
        
        logger.info(f"项目更新成功: {project_id}")
        
        return self._to_dto(updated_project)
    
    async def start_project(self, project_id: str) -> ProjectDTO:
        """
        启动项目
        
        Args:
            project_id: 项目ID
            
        Returns:
            ProjectDTO: 更新后的项目数据
            
        Raises:
            ProjectNotFoundError: 项目不存在
            InvalidProjectStatusError: 状态转换无效
        """
        logger.info(f"启动项目: {project_id}")
        
        project = await self.project_repo.get_by_id(project_id)
        project.start()
        
        updated_project = await self.project_repo.update(project)
        
        logger.info(f"项目启动成功: {project_id}")
        
        return self._to_dto(updated_project)
    
    async def complete_project(self, project_id: str) -> ProjectDTO:
        """
        完成项目
        
        Args:
            project_id: 项目ID
            
        Returns:
            ProjectDTO: 更新后的项目数据
        """
        logger.info(f"完成项目: {project_id}")
        
        project = await self.project_repo.get_by_id(project_id)
        project.complete()
        
        updated_project = await self.project_repo.update(project)
        
        logger.info(f"项目完成成功: {project_id}")
        
        return self._to_dto(updated_project)
    
    async def archive_project(self, project_id: str) -> ProjectDTO:
        """
        归档项目
        
        Args:
            project_id: 项目ID
            
        Returns:
            ProjectDTO: 更新后的项目数据
        """
        logger.info(f"归档项目: {project_id}")
        
        project = await self.project_repo.get_by_id(project_id)
        project.archive()
        
        updated_project = await self.project_repo.update(project)
        
        logger.info(f"项目归档成功: {project_id}")
        
        return self._to_dto(updated_project)
    
    async def list_projects(
        self,
        status: Optional[ProjectStatus] = None,
        fiscal_year: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[ProjectDTO]:
        """
        列出项目
        
        Args:
            status: 项目状态过滤
            fiscal_year: 财政年度过滤
            limit: 限制数量
            offset: 偏移量
            
        Returns:
            项目列表
        """
        if status:
            projects = await self.project_repo.list_by_status(status, limit, offset)
        elif fiscal_year:
            projects = await self.project_repo.list_by_fiscal_year(fiscal_year, limit, offset)
        else:
            projects = await self.project_repo.list_all(limit, offset)
        
        return [self._to_dto(project) for project in projects]
    
    async def delete_project(self, project_id: str) -> None:
        """
        删除项目
        
        Args:
            project_id: 项目ID
            
        Raises:
            ProjectNotFoundError: 项目不存在
        """
        logger.info(f"删除项目: {project_id}")
        
        await self.project_repo.delete(project_id)
        
        logger.info(f"项目删除成功: {project_id}")
    
    async def generate_notification(
        self,
        project_id: str
    ) -> NotificationDTO:
        """
        生成审计通知书
        
        Args:
            project_id: 项目ID
            
        Returns:
            NotificationDTO: 通知书数据
            
        Raises:
            ProjectNotFoundError: 项目不存在
            NotificationGenerationError: 生成失败
        """
        logger.info(f"生成审计通知书: {project_id}")
        
        project = await self.project_repo.get_by_id(project_id)
        
        result = await self.notification_generator.generate(project)
        
        return NotificationDTO(**result)
    
    async def regenerate_notification(
        self,
        project_id: str
    ) -> NotificationDTO:
        """
        重新生成审计通知书
        
        Args:
            project_id: 项目ID
            
        Returns:
            NotificationDTO: 通知书数据
        """
        logger.info(f"重新生成审计通知书: {project_id}")
        
        project = await self.project_repo.get_by_id(project_id)
        
        result = await self.notification_generator.regenerate(project)
        
        return NotificationDTO(**result)
    
    async def get_project_statistics(self) -> Dict[str, Any]:
        """
        获取项目统计信息
        
        Returns:
            统计信息
        """
        stats = {}
        
        for status in ProjectStatus:
            count = await self.project_repo.count_by_status(status)
            stats[status.value] = count
        
        return {
            "total": sum(stats.values()),
            "by_status": stats
        }
    
    def _to_dto(self, project: Project) -> ProjectDTO:
        """
        将项目实体转换为DTO
        
        Args:
            project: 项目实体
            
        Returns:
            ProjectDTO
        """
        return ProjectDTO(
            project_id=project.project_id,
            name=project.name,
            fiscal_year=project.fiscal_year,
            lead_auditor_id=project.lead_auditor_id,
            team_members=project.team_members,
            status=project.status.value,
            description=project.description,
            created_at=project.created_at.isoformat(),
            updated_at=project.updated_at.isoformat()
        )
