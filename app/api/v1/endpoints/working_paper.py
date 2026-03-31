# 工作底稿API端点

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Dict, Any, List, Optional
from app.database import AsyncSessionLocal
from app.database.models import AuditWorkingPaper, AuditForensics, AuditProject, User
from app.services.audit_working_paper_generator import audit_working_paper_generator
from app.core.logger import logger
from app.auth.jwt import get_current_user
from sqlalchemy import select, func, desc
from sqlalchemy.orm import selectinload

router = APIRouter()


@router.post("/from-forensics")
async def generate_working_paper_from_forensics(forensics_id: str, template: str = "standard", current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """从取证单生成工作底稿"""
    try:
        result = audit_working_paper_generator.generate_from_forensics(
            forensics_id=forensics_id,
            template=template
        )
        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        logger.error(f"从取证单生成工作底稿失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/custom")
async def generate_custom_working_paper(data: Dict[str, Any], current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """生成自定义工作底稿"""
    try:
        result = audit_working_paper_generator.generate_custom_working_paper(data, "output/working_papers/custom.docx")
        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        logger.error(f"生成自定义工作底稿失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/templates")
async def get_working_paper_templates() -> Dict[str, Any]:
    """获取工作底稿模板"""
    try:
        templates = [
            {"id": "standard", "name": "标准模板", "description": "标准审计工作底稿模板"},
            {"id": "detailed", "name": "详细模板", "description": "详细审计工作底稿模板"}
        ]
        return {
            "success": True,
            "data": templates
        }
    except Exception as e:
        logger.error(f"获取工作底稿模板失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/")
async def list_working_papers(
    project_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """获取工作底稿列表"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditWorkingPaper)

            if project_id:
                if project_id.isdigit():
                    query = query.where(AuditWorkingPaper.project_id == int(project_id))
                else:
                    query = query.join(AuditProject).where(AuditProject.project_id == project_id)

            count_query = select(func.count(AuditWorkingPaper.id))
            if project_id:
                if project_id.isdigit():
                    count_query = count_query.where(AuditWorkingPaper.project_id == int(project_id))

            count_result = await session.execute(count_query)
            total = count_result.scalar() or 0

            query = query.order_by(desc(AuditWorkingPaper.created_at))
            query = query.offset((page - 1) * page_size).limit(page_size)

            result = await session.execute(query)
            papers = result.scalars().all()

            paper_list = []
            for paper in papers:
                paper_list.append({
                    "id": paper.paper_id or f"WP-{paper.id:04d}",
                    "forensics_id": paper.forensics_id,
                    "project_name": paper.project_name,
                    "template": paper.template,
                    "status": paper.status,
                    "created_at": paper.created_at.strftime("%Y-%m-%d") if paper.created_at else "",
                    "updated_at": paper.updated_at.strftime("%Y-%m-%d") if paper.updated_at else ""
                })

            return {
                "success": True,
                "data": paper_list,
                "total": total,
                "page": page,
                "page_size": page_size
            }
    except Exception as e:
        logger.error(f"获取工作底稿列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{paper_id}")
async def get_working_paper(paper_id: str, current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """获取工作底稿详情"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditWorkingPaper)
            if paper_id.isdigit():
                query = query.where(AuditWorkingPaper.id == int(paper_id))
            else:
                query = query.where(AuditWorkingPaper.paper_id == paper_id)

            result = await session.execute(query)
            paper = result.scalar_one_or_none()

            if not paper:
                raise HTTPException(status_code=404, detail="工作底稿不存在")

            return {
                "success": True,
                "data": {
                    "id": paper.paper_id or f"WP-{paper.id:04d}",
                    "forensics_id": paper.forensics_id,
                    "project_id": paper.project_id,
                    "project_name": paper.project_name,
                    "template": paper.template,
                    "status": paper.status,
                    "content": paper.content,
                    "conclusion": paper.conclusion,
                    "findings": paper.findings or [],
                    "attachments": paper.attachments or [],
                    "created_at": paper.created_at.strftime("%Y-%m-%d") if paper.created_at else "",
                    "updated_at": paper.updated_at.strftime("%Y-%m-%d") if paper.updated_at else ""
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取工作底稿详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{paper_id}")
async def update_working_paper(paper_id: str, data: Dict[str, Any], current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """更新工作底稿"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditWorkingPaper)
            if paper_id.isdigit():
                query = query.where(AuditWorkingPaper.id == int(paper_id))
            else:
                query = query.where(AuditWorkingPaper.paper_id == paper_id)

            result = await session.execute(query)
            paper = result.scalar_one_or_none()

            if not paper:
                raise HTTPException(status_code=404, detail="工作底稿不存在")

            if "content" in data:
                paper.content = data["content"]
            if "conclusion" in data:
                paper.conclusion = data["conclusion"]
            if "findings" in data:
                paper.findings = data["findings"]
            if "status" in data:
                paper.status = data["status"]

            await session.commit()
            await session.refresh(paper)

            return {
                "success": True,
                "data": {
                    "id": paper.paper_id or f"WP-{paper.id:04d}",
                    "status": paper.status
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新工作底稿失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{paper_id}")
async def delete_working_paper(paper_id: str, current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """删除工作底稿"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditWorkingPaper)
            if paper_id.isdigit():
                query = query.where(AuditWorkingPaper.id == int(paper_id))
            else:
                query = query.where(AuditWorkingPaper.paper_id == paper_id)

            result = await session.execute(query)
            paper = result.scalar_one_or_none()

            if not paper:
                raise HTTPException(status_code=404, detail="工作底稿不存在")

            await session.delete(paper)
            await session.commit()

            return {
                "success": True,
                "message": "工作底稿删除成功"
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除工作底稿失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
