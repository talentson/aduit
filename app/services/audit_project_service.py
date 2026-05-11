"""
Audit Project Service - Business logic for audit project management.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime
from sqlalchemy import select, func, desc, or_
from sqlalchemy.orm import selectinload, joinedload

from app.services.base_service import CRUDService
from app.database import SessionLocal
from app.database.models import AuditProject, AuditRecord, AuditStatus, IssueSeverity
from app.core.logger import logger


class AuditProjectService(CRUDService[AuditProject]):
    """Service for managing audit projects."""
    
    def __init__(self):
        super().__init__()
        self._initialized = False
    
    async def initialize(self) -> None:
        self._initialized = True
        logger.info("AuditProjectService initialized")
    
    STATUS_MAP = {
        "draft": AuditStatus.DRAFT,
        "准备中": AuditStatus.DRAFT,
        "in_progress": AuditStatus.IN_PROGRESS,
        "进行中": AuditStatus.IN_PROGRESS,
        "completed": AuditStatus.COMPLETED,
        "已完成": AuditStatus.COMPLETED,
        "archived": AuditStatus.ARCHIVED,
        "已归档": AuditStatus.ARCHIVED
    }
    
    STATUS_STR_MAP = {
        AuditStatus.DRAFT: "准备中",
        AuditStatus.IN_PROGRESS: "进行中",
        AuditStatus.COMPLETED: "已完成",
        AuditStatus.ARCHIVED: "已归档"
    }
    
    async def get_by_id(self, entity_id: str) -> Optional[AuditProject]:
        """Get audit project by ID."""
        with SessionLocal() as session:
            query = session.query(AuditProject).options(joinedload(AuditProject.records))
            
            if entity_id.isdigit():
                query = query.filter(AuditProject.id == int(entity_id))
            else:
                query = query.filter(AuditProject.project_id == entity_id)
            
            return query.first()
    
    async def list_entities(self, skip: int = 0, limit: int = 100, 
                           status: Optional[str] = None, **filters) -> List[AuditProject]:
        """List audit projects with pagination and filters."""
        with SessionLocal() as session:
            query = session.query(AuditProject).options(joinedload(AuditProject.records))
            
            if status and status in self.STATUS_MAP:
                query = query.filter(AuditProject.status == self.STATUS_MAP[status])
            
            total = query.count()
            projects = query.order_by(desc(AuditProject.created_at)).offset(skip).limit(limit).all()
            
            return projects, total
    
    async def create_entity(self, data: Dict[str, Any]) -> AuditProject:
        """Create a new audit project."""
        with SessionLocal() as session:
            project = AuditProject(
                project_id=data.get("project_id", f"PRJ-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"),
                name=data.get("name"),
                description=data.get("description", ""),
                status=AuditStatus.DRAFT,
                extra_data=data.get("extra_data", {}),
                created_at=datetime.utcnow()
            )
            session.add(project)
            session.commit()
            session.refresh(project)
            return project
    
    async def update_entity(self, entity_id: str, data: Dict[str, Any]) -> Optional[AuditProject]:
        """Update an existing audit project."""
        project = await self.get_by_id(entity_id)
        if not project:
            return None
        
        with SessionLocal() as session:
            for key, value in data.items():
                if hasattr(project, key):
                    setattr(project, key, value)
            
            session.merge(project)
            session.commit()
            session.refresh(project)
            return project
    
    async def delete_entity(self, entity_id: str) -> bool:
        """Delete an audit project."""
        project = await self.get_by_id(entity_id)
        if not project:
            return False
        
        with SessionLocal() as session:
            session.delete(project)
            session.commit()
            return True
    
    def format_project(self, project: AuditProject) -> Dict[str, Any]:
        """Format project for API response."""
        return {
            "id": project.project_id or f"PRJ-{project.id:04d}",
            "name": project.name or "无名称",
            "description": project.description or "",
            "status": self.STATUS_STR_MAP.get(project.status, "准备中"),
            "issue_count": len(project.records) if project.records else 0,
            "created_at": project.created_at.strftime("%Y-%m-%d") if project.created_at else "",
            "fiscalYear": project.extra_data.get("fiscalYear") if project.extra_data else None,
            "leadAuditor": project.extra_data.get("leadAuditor") if project.extra_data else None,
            "teamMembers": project.extra_data.get("teamMembers") if project.extra_data else None,
        }


audit_project_service = AuditProjectService()
