# 审计证据表单API端点

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Dict, Any, List, Optional
from app.database import AsyncSessionLocal
from app.database.models import AuditEvidenceForm, AuditProject, User
from app.services.evidence_generator import EvidenceGenerator
from app.core.logger import logger
from app.auth.jwt import get_current_user
from sqlalchemy import select, func, desc
from sqlalchemy.orm import selectinload

router = APIRouter()
evidence_generator = EvidenceGenerator()


@router.post("/generate")
async def generate_evidence_from_analysis(
    analysis_result: Dict[str, Any],
    project_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """根据分析结果生成证据表单"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditProject)
            if project_id.isdigit():
                query = query.where(AuditProject.id == int(project_id))
            else:
                query = query.where(AuditProject.project_id == project_id)

            result = await session.execute(query)
            project = result.scalar_one_or_none()

            if not project:
                raise HTTPException(status_code=404, detail="项目不存在")

            evidences = await evidence_generator.generate_from_analysis(
                analysis_result=analysis_result,
                project_id=str(project.id),
                output_dir=f"output/evidences/{project.id}"
            )

            evidence_list = []
            for evidence_data in evidences:
                evidence = AuditEvidenceForm(
                    project_id=project.id,
                    document_id=evidence_data.get("document_id", ""),
                    issue_title=evidence_data.get("issue_title", ""),
                    issue_description=evidence_data.get("issue_description", ""),
                    evidence_content=evidence_data.get("evidence_content", ""),
                    source_file=evidence_data.get("source_file", ""),
                    file_path=evidence_data.get("file_path", ""),
                    status="draft",
                    created_by=current_user.id
                )
                session.add(evidence)
                await session.flush()

                evidence_list.append({
                    "id": evidence.evidence_id,
                    "issue_title": evidence.issue_title,
                    "status": evidence.status,
                    "file_path": evidence.file_path
                })

            await session.commit()

            return {
                "success": True,
                "data": {
                    "evidences": evidence_list,
                    "total": len(evidence_list)
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"生成证据表单失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/")
async def list_evidence_forms(
    project_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """获取证据表单列表"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditEvidenceForm)

            if project_id:
                if project_id.isdigit():
                    query = query.where(AuditEvidenceForm.project_id == int(project_id))
                else:
                    query = query.join(AuditProject).where(AuditProject.project_id == project_id)

            count_query = select(func.count(AuditEvidenceForm.id))
            if project_id:
                if project_id.isdigit():
                    count_query = count_query.where(AuditEvidenceForm.project_id == int(project_id))

            count_result = await session.execute(count_query)
            total = count_result.scalar() or 0

            query = query.order_by(desc(AuditEvidenceForm.created_at))
            query = query.offset((page - 1) * page_size).limit(page_size)

            result = await session.execute(query)
            evidences = result.scalars().all()

            evidence_list = []
            for evidence in evidences:
                evidence_list.append({
                    "id": evidence.evidence_id,
                    "project_id": evidence.project_id,
                    "issue_title": evidence.issue_title,
                    "status": evidence.status,
                    "created_at": evidence.created_at.strftime("%Y-%m-%d") if evidence.created_at else "",
                    "updated_at": evidence.updated_at.strftime("%Y-%m-%d") if evidence.updated_at else ""
                })

            return {
                "success": True,
                "data": evidence_list,
                "total": total,
                "page": page,
                "page_size": page_size
            }
    except Exception as e:
        logger.error(f"获取证据表单列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{evidence_id}")
async def get_evidence_form(evidence_id: str, current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """获取证据表单详情"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditEvidenceForm)
            if evidence_id.isdigit():
                query = query.where(AuditEvidenceForm.id == int(evidence_id))
            else:
                query = query.where(AuditEvidenceForm.evidence_id == evidence_id)

            result = await session.execute(query)
            evidence = result.scalar_one_or_none()

            if not evidence:
                raise HTTPException(status_code=404, detail="证据表单不存在")

            return {
                "success": True,
                "data": {
                    "id": evidence.evidence_id,
                    "project_id": evidence.project_id,
                    "document_id": evidence.document_id,
                    "issue_title": evidence.issue_title,
                    "issue_description": evidence.issue_description,
                    "evidence_content": evidence.evidence_content,
                    "source_file": evidence.source_file,
                    "file_path": evidence.file_path,
                    "status": evidence.status,
                    "created_at": evidence.created_at.strftime("%Y-%m-%d") if evidence.created_at else "",
                    "updated_at": evidence.updated_at.strftime("%Y-%m-%d") if evidence.updated_at else ""
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取证据表单详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{evidence_id}")
async def update_evidence_form(evidence_id: str, data: Dict[str, Any], current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """更新证据表单"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditEvidenceForm)
            if evidence_id.isdigit():
                query = query.where(AuditEvidenceForm.id == int(evidence_id))
            else:
                query = query.where(AuditEvidenceForm.evidence_id == evidence_id)

            result = await session.execute(query)
            evidence = result.scalar_one_or_none()

            if not evidence:
                raise HTTPException(status_code=404, detail="证据表单不存在")

            if "issue_title" in data:
                evidence.issue_title = data["issue_title"]
            if "issue_description" in data:
                evidence.issue_description = data["issue_description"]
            if "evidence_content" in data:
                evidence.evidence_content = data["evidence_content"]
            if "status" in data:
                evidence.status = data["status"]

            await session.commit()
            await session.refresh(evidence)

            return {
                "success": True,
                "data": {
                    "id": evidence.evidence_id,
                    "status": evidence.status
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新证据表单失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{evidence_id}")
async def delete_evidence_form(evidence_id: str, current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """删除证据表单"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditEvidenceForm)
            if evidence_id.isdigit():
                query = query.where(AuditEvidenceForm.id == int(evidence_id))
            else:
                query = query.where(AuditEvidenceForm.evidence_id == evidence_id)

            result = await session.execute(query)
            evidence = result.scalar_one_or_none()

            if not evidence:
                raise HTTPException(status_code=404, detail="证据表单不存在")

            await session.delete(evidence)
            await session.commit()

            return {
                "success": True,
                "message": "证据表单删除成功"
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除证据表单失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
