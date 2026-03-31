# 审计API端点

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Dict, Any, List, Optional
from app.core.service_config import get_service
from app.core.logger import logger
from app.services.interfaces.audit_analyzer import AuditAnalyzerInterface
from app.auth.jwt import get_current_user, User
from app.database import SessionLocal
from app.database.models import AuditProject, AuditRecord, AuditStatus, IssueSeverity
from sqlalchemy import select, func, desc, or_
from sqlalchemy.orm import selectinload, joinedload
from datetime import datetime
import uuid

router = APIRouter()


def get_audit_analyzer():
    """获取审计分析器服务"""
    try:
        return get_service(AuditAnalyzerInterface)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get audit analyzer service: {str(e)}")


@router.get("/projects")
def list_projects(
    current_user: User = Depends(get_current_user),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100)
) -> Dict[str, Any]:
    """获取审计项目列表"""
    try:
        with SessionLocal() as session:
            query = session.query(AuditProject).options(joinedload(AuditProject.records))

            if status:
                status_map = {
                    "draft": AuditStatus.DRAFT,
                    "准备中": AuditStatus.DRAFT,
                    "in_progress": AuditStatus.IN_PROGRESS,
                    "进行中": AuditStatus.IN_PROGRESS,
                    "completed": AuditStatus.COMPLETED,
                    "已完成": AuditStatus.COMPLETED,
                    "archived": AuditStatus.ARCHIVED,
                    "已归档": AuditStatus.ARCHIVED
                }
                if status in status_map:
                    query = query.filter(AuditProject.status == status_map[status])

            total = query.count()

            projects = query.order_by(desc(AuditProject.created_at)).offset((page - 1) * page_size).limit(page_size).all()

            status_str_map = {
                AuditStatus.DRAFT: "准备中",
                AuditStatus.IN_PROGRESS: "进行中",
                AuditStatus.COMPLETED: "已完成",
                AuditStatus.ARCHIVED: "已归档"
            }

            project_list = []
            for project in projects:
                project_list.append({
                    "id": project.project_id or f"PRJ-{project.id:04d}",
                    "name": project.name or "无名称",
                    "description": project.description or "",
                    "status": status_str_map.get(project.status, "准备中"),
                    "issue_count": len(project.records) if project.records else 0,
                    "created_at": project.created_at.strftime("%Y-%m-%d") if project.created_at else "",
                    "fiscalYear": project.extra_data.get("fiscalYear") if project.extra_data else None,
                    "leadAuditor": project.extra_data.get("leadAuditor") if project.extra_data else None,
                    "teamMembers": project.extra_data.get("teamMembers") if project.extra_data else None,
                })

            return {
                "success": True,
                "data": project_list,
                "total": total,
                "page": page,
                "page_size": page_size
            }
    except Exception as e:
        logger.error(f"获取审计项目列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/projects/{project_id}")
def get_project(
    project_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """获取项目详情"""
    try:
        with SessionLocal() as session:
            query = session.query(AuditProject).options(joinedload(AuditProject.records))
            
            if project_id.isdigit():
                query = query.filter(AuditProject.id == int(project_id))
            else:
                query = query.filter(or_(AuditProject.project_id == project_id, AuditProject.id == int(project_id) if project_id.isdigit() else None))

            project = query.first()

            if not project:
                raise HTTPException(status_code=404, detail="Project not found")

            status_str_map = {
                AuditStatus.DRAFT: "准备中",
                AuditStatus.IN_PROGRESS: "进行中",
                AuditStatus.COMPLETED: "已完成",
                AuditStatus.ARCHIVED: "已归档"
            }

            return {
                "success": True,
                "data": {
                    "id": project.project_id or f"PRJ-{project.id:04d}",
                    "name": project.name,
                    "description": project.description,
                    "status": status_str_map.get(project.status, "准备中"),
                    "issue_count": len(project.records) if project.records else 0,
                    "created_at": project.created_at.strftime("%Y-%m-%d") if project.created_at else "",
                    "fiscalYear": project.extra_data.get("fiscalYear") if project.extra_data else None,
                    "leadAuditor": project.extra_data.get("leadAuditor") if project.extra_data else None,
                    "teamMembers": project.extra_data.get("teamMembers") if project.extra_data else None,
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取项目详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects")
def create_project(
    data: Dict[str, Any],
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """创建审计项目"""
    try:
        with SessionLocal() as session:
            extra_data = {
                "fiscalYear": data.get("fiscalYear"),
                "leadAuditor": data.get("leadAuditor"),
                "teamMembers": data.get("teamMembers")
            }
            
            new_project = AuditProject(
                project_id=f"PRJ-{uuid.uuid4().hex[:8].upper()}",
                name=data.get("name"),
                description=data.get("description", ""),
                status=AuditStatus.DRAFT,
                created_by=current_user.id,
                extra_data=extra_data
            )
            session.add(new_project)
            session.commit()
            session.refresh(new_project)

            return {
                "success": True,
                "data": {
                    "id": new_project.project_id or f"PRJ-{new_project.id:04d}",
                    "name": new_project.name,
                    "description": new_project.description,
                    "status": "准备中",
                    "issue_count": 0,
                    "created_at": new_project.created_at.strftime("%Y-%m-%d") if new_project.created_at else "",
                },
                "message": "项目创建成功"
            }
    except Exception as e:
        logger.error(f"创建项目失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/projects/{project_id}")
def update_project(
    project_id: str,
    data: Dict[str, Any],
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """更新审计项目"""
    try:
        with SessionLocal() as session:
            query = session.query(AuditProject)
            if project_id.isdigit():
                query = query.filter(AuditProject.id == int(project_id))
            else:
                query = query.filter(AuditProject.project_id == project_id)

            project = query.first()
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")

            if data.get("name"):
                project.name = data["name"]
            if data.get("description"):
                project.description = data["description"]
            
            if project.extra_data:
                extra_data = project.extra_data.copy()
            else:
                extra_data = {}
            
            if data.get("fiscalYear"):
                extra_data["fiscalYear"] = data["fiscalYear"]
            if data.get("leadAuditor"):
                extra_data["leadAuditor"] = data["leadAuditor"]
            if data.get("teamMembers"):
                extra_data["teamMembers"] = data["teamMembers"]
            
            project.extra_data = extra_data
            session.commit()
            session.refresh(project)

            return {
                "success": True,
                "data": {
                    "id": project.project_id or f"PRJ-{project.id:04d}",
                    "name": project.name,
                    "description": project.description,
                },
                "message": "项目更新成功"
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新项目失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{project_id}/start")
def start_project(
    project_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """启动审计项目"""
    try:
        with SessionLocal() as session:
            query = session.query(AuditProject)
            if project_id.isdigit():
                query = query.filter(AuditProject.id == int(project_id))
            else:
                query = query.filter(AuditProject.project_id == project_id)

            project = query.first()
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")

            project.status = AuditStatus.IN_PROGRESS
            session.commit()

            return {
                "success": True,
                "message": "项目已启动"
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启动项目失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{project_id}/generate-notification")
def generate_notification(
    project_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """生成审计通知书"""
    try:
        with SessionLocal() as session:
            query = session.query(AuditProject)
            if project_id.isdigit():
                query = query.filter(AuditProject.id == int(project_id))
            else:
                query = query.filter(AuditProject.project_id == project_id)

            project = query.first()
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")

            from app.services.document_generator import document_generator
            import base64
            import io
            import tempfile

            notification_data = {
                "project_name": project.name,
                "audit_target": project.description or "",
                "fiscal_year": project.extra_data.get("fiscalYear", "2024") if project.extra_data else "2024",
                "lead_auditor": project.extra_data.get("leadAuditor", "") if project.extra_data else "",
                "team_members": project.extra_data.get("teamMembers", "") if project.extra_data else "",
                "notification_date": datetime.now().strftime("%Y年%m月%d日"),
            }

            with tempfile.NamedTemporaryFile(suffix='.docx', delete=False) as tmp:
                output_path = tmp.name
            
            doc_buffer = document_generator.create_audit_notification(notification_data, output_path)
            with open(output_path, 'rb') as f:
                doc_content = f.read()
            doc_base64 = base64.b64encode(doc_content).decode('utf-8')
            
            import os
            os.remove(output_path)

            return {
                "success": True,
                "data": {
                    "filename": f"审计通知书_{project.name}.docx",
                    "content": doc_base64,
                    "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"生成审计通知书失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{project_id}/generate-plan")
def generate_plan(
    project_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """生成审计实施方案"""
    try:
        with SessionLocal() as session:
            query = session.query(AuditProject)
            if project_id.isdigit():
                query = query.filter(AuditProject.id == int(project_id))
            else:
                query = query.filter(AuditProject.project_id == project_id)

            project = query.first()
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")

            from app.services.document_generator import document_generator
            import base64
            import tempfile
            import os

            plan_data = {
                "project_name": project.name,
                "audit_target": project.description or "",
                "fiscal_year": project.extra_data.get("fiscalYear", "2024") if project.extra_data else "2024",
                "lead_auditor": project.extra_data.get("leadAuditor", "") if project.extra_data else "",
                "team_members": project.extra_data.get("teamMembers", "") if project.extra_data else "",
                "plan_date": datetime.now().strftime("%Y年%m月%d日"),
            }

            with tempfile.NamedTemporaryFile(suffix='.docx', delete=False) as tmp:
                output_path = tmp.name
            
            document_generator.create_audit_implementation_plan(plan_data, output_path)
            with open(output_path, 'rb') as f:
                doc_content = f.read()
            doc_base64 = base64.b64encode(doc_content).decode('utf-8')
            os.remove(output_path)

            return {
                "success": True,
                "data": {
                    "filename": f"审计实施方案_{project.name}.docx",
                    "content": doc_base64,
                    "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"生成审计实施方案失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/projects/{project_id}")
def delete_project(
    project_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """删除审计项目"""
    try:
        with SessionLocal() as session:
            query = session.query(AuditProject)
            if project_id.isdigit():
                query = query.filter(AuditProject.id == int(project_id))
            else:
                query = query.filter(AuditProject.project_id == project_id)

            project = query.first()
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")

            session.delete(project)
            session.commit()

            return {
                "success": True,
                "message": "项目已删除"
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除项目失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/records")
def list_records(
    project_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """获取审计记录列表"""
    try:
        with SessionLocal() as session:
            query = session.query(AuditRecord)
            if project_id:
                if project_id.isdigit():
                    query = query.filter(AuditRecord.project_id == int(project_id))
                else:
                    project = session.query(AuditProject).filter(AuditProject.project_id == project_id).first()
                    if project:
                        query = query.filter(AuditRecord.project_id == project.id)

            records = query.all()

            severity_map = {
                IssueSeverity.LOW: "低",
                IssueSeverity.MEDIUM: "中",
                IssueSeverity.HIGH: "高",
                IssueSeverity.CRITICAL: "严重"
            }

            record_list = []
            for record in records:
                record_list.append({
                    "id": record.record_id or f"REC-{record.id:04d}",
                    "title": record.title,
                    "description": record.description,
                    "severity": severity_map.get(record.severity, "中"),
                    "status": record.status or "待处理",
                    "created_at": record.created_at.strftime("%Y-%m-%d") if record.created_at else "",
                })

            return {
                "success": True,
                "data": record_list
            }
    except Exception as e:
        logger.error(f"获取审计记录失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
