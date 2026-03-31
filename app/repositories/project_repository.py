"""
项目仓储实现
"""

from typing import List, Optional
from datetime import datetime
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models_workflow import AuditProjectWorkflow
from app.domain.project import (
    Project,
    ProjectStatus,
    DuplicateProjectError,
    ProjectNotFoundError
)


class ProjectRepository:
    """项目仓储"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, project: Project) -> Project:
        """
        创建项目
        
        Args:
            project: 项目实体
            
        Returns:
            创建的项目实体
            
        Raises:
            DuplicateProjectError: 项目名称重复
        """
        # 检查项目名称是否重复
        if await self.check_duplicate(project.name, project.fiscal_year):
            raise DuplicateProjectError(project.name, project.fiscal_year)
        
        # 创建数据库模型
        db_project = AuditProjectWorkflow(
            project_id=project.project_id,
            project_name=project.name,
            fiscal_year=project.fiscal_year,
            lead_auditor_id=project.lead_auditor_id,
            team_members=project.team_members,
            status=project.status,
            description=project.description,
            created_at=project.created_at,
            updated_at=project.updated_at
        )
        
        self.session.add(db_project)
        await self.session.commit()
        await self.session.refresh(db_project)
        
        return self._to_entity(db_project)
    
    async def get_by_id(self, project_id: str) -> Project:
        """
        根据ID获取项目
        
        Args:
            project_id: 项目ID
            
        Returns:
            项目实体
            
        Raises:
            ProjectNotFoundError: 项目不存在
        """
        result = await self.session.execute(
            select(AuditProjectWorkflow).where(
                AuditProjectWorkflow.project_id == project_id
            )
        )
        db_project = result.scalar_one_or_none()
        
        if not db_project:
            raise ProjectNotFoundError(project_id)
        
        return self._to_entity(db_project)
    
    async def get_by_name_and_fiscal_year(
        self,
        name: str,
        fiscal_year: str
    ) -> Optional[Project]:
        """
        根据名称和财政年度获取项目
        
        Args:
            name: 项目名称
            fiscal_year: 财政年度
            
        Returns:
            项目实体或None
        """
        result = await self.session.execute(
            select(AuditProjectWorkflow).where(
                and_(
                    AuditProjectWorkflow.project_name == name,
                    AuditProjectWorkflow.fiscal_year == fiscal_year
                )
            )
        )
        db_project = result.scalar_one_or_none()
        
        return self._to_entity(db_project) if db_project else None
    
    async def list_by_status(
        self,
        status: ProjectStatus,
        limit: int = 100,
        offset: int = 0
    ) -> List[Project]:
        """
        根据状态列出项目
        
        Args:
            status: 项目状态
            limit: 限制数量
            offset: 偏移量
            
        Returns:
            项目列表
        """
        result = await self.session.execute(
            select(AuditProjectWorkflow)
            .where(AuditProjectWorkflow.status == status)
            .order_by(AuditProjectWorkflow.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        db_projects = result.scalars().all()
        
        return [self._to_entity(db_project) for db_project in db_projects]
    
    async def list_by_fiscal_year(
        self,
        fiscal_year: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[Project]:
        """
        根据财政年度列出项目
        
        Args:
            fiscal_year: 财政年度
            limit: 限制数量
            offset: 偏移量
            
        Returns:
            项目列表
        """
        result = await self.session.execute(
            select(AuditProjectWorkflow)
            .where(AuditProjectWorkflow.fiscal_year == fiscal_year)
            .order_by(AuditProjectWorkflow.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        db_projects = result.scalars().all()
        
        return [self._to_entity(db_project) for db_project in db_projects]
    
    async def list_all(
        self,
        limit: int = 100,
        offset: int = 0
    ) -> List[Project]:
        """
        列出所有项目
        
        Args:
            limit: 限制数量
            offset: 偏移量
            
        Returns:
            项目列表
        """
        result = await self.session.execute(
            select(AuditProjectWorkflow)
            .order_by(AuditProjectWorkflow.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        db_projects = result.scalars().all()
        
        return [self._to_entity(db_project) for db_project in db_projects]
    
    async def update(self, project: Project) -> Project:
        """
        更新项目
        
        Args:
            project: 项目实体
            
        Returns:
            更新后的项目实体
            
        Raises:
            ProjectNotFoundError: 项目不存在
        """
        result = await self.session.execute(
            select(AuditProjectWorkflow).where(
                AuditProjectWorkflow.project_id == project.project_id
            )
        )
        db_project = result.scalar_one_or_none()
        
        if not db_project:
            raise ProjectNotFoundError(project.project_id)
        
        # 更新字段
        db_project.project_name = project.name
        db_project.fiscal_year = project.fiscal_year
        db_project.lead_auditor_id = project.lead_auditor_id
        db_project.team_members = project.team_members
        db_project.status = project.status
        db_project.description = project.description
        db_project.updated_at = datetime.utcnow()
        
        await self.session.commit()
        await self.session.refresh(db_project)
        
        return self._to_entity(db_project)
    
    async def delete(self, project_id: str) -> None:
        """
        删除项目
        
        Args:
            project_id: 项目ID
            
        Raises:
            ProjectNotFoundError: 项目不存在
        """
        result = await self.session.execute(
            select(AuditProjectWorkflow).where(
                AuditProjectWorkflow.project_id == project_id
            )
        )
        db_project = result.scalar_one_or_none()
        
        if not db_project:
            raise ProjectNotFoundError(project_id)
        
        await self.session.delete(db_project)
        await self.session.commit()
    
    async def check_duplicate(
        self,
        name: str,
        fiscal_year: str,
        exclude_project_id: Optional[str] = None
    ) -> bool:
        """
        检查项目名称是否重复
        
        Args:
            name: 项目名称
            fiscal_year: 财政年度
            exclude_project_id: 排除的项目ID(用于更新时检查)
            
        Returns:
            是否重复
        """
        query = select(AuditProjectWorkflow).where(
            and_(
                AuditProjectWorkflow.project_name == name,
                AuditProjectWorkflow.fiscal_year == fiscal_year
            )
        )
        
        if exclude_project_id:
            query = query.where(
                AuditProjectWorkflow.project_id != exclude_project_id
            )
        
        result = await self.session.execute(query)
        db_project = result.scalar_one_or_none()
        
        return db_project is not None
    
    async def count_by_status(self, status: ProjectStatus) -> int:
        """
        统计指定状态的项目数量
        
        Args:
            status: 项目状态
            
        Returns:
            项目数量
        """
        from sqlalchemy import func
        
        result = await self.session.execute(
            select(func.count(AuditProjectWorkflow.id)).where(
                AuditProjectWorkflow.status == status
            )
        )
        return result.scalar() or 0
    
    async def count_by_fiscal_year(self, fiscal_year: str) -> int:
        """
        统计指定财政年度的项目数量
        
        Args:
            fiscal_year: 财政年度
            
        Returns:
            项目数量
        """
        from sqlalchemy import func
        
        result = await self.session.execute(
            select(func.count(AuditProjectWorkflow.id)).where(
                AuditProjectWorkflow.fiscal_year == fiscal_year
            )
        )
        return result.scalar() or 0
    
    def _to_entity(self, db_project: AuditProjectWorkflow) -> Project:
        """
        将数据库模型转换为领域实体
        
        Args:
            db_project: 数据库模型
            
        Returns:
            领域实体
        """
        return Project(
            project_id=db_project.project_id,
            name=db_project.project_name,
            fiscal_year=db_project.fiscal_year,
            lead_auditor_id=db_project.lead_auditor_id,
            team_members=db_project.team_members,
            status=db_project.status,
            description=db_project.description,
            created_at=db_project.created_at,
            updated_at=db_project.updated_at
        )
