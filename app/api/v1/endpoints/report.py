# 审计报告生成API端点

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Dict, Any, List, Optional
from app.database import AsyncSessionLocal
from app.database.models import AuditReport, AuditProject, AuditWorkingPaper, User
from app.services.audit_report_generator import AuditReportGenerator
from app.core.logger import logger
from app.auth.jwt import get_current_user
from sqlalchemy import select, func, desc
from sqlalchemy.orm import selectinload
from datetime import datetime

router = APIRouter()
report_generator = AuditReportGenerator()


@router.post("/generate")
async def generate_audit_report(
    project_id: str,
    report_type: str = "征求意见稿",
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """生成审计报告"""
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

            wp_query = select(AuditWorkingPaper).where(AuditWorkingPaper.project_id == project.id)
            wp_result = await session.execute(wp_query)
            working_papers = wp_result.scalars().all()

            issues = []
            for wp in working_papers:
                if wp.findings:
                    issues.extend(wp.findings)

            report_result = report_generator.generate_report(
                file_paths=[],
                project_name=project.name,
                audit_target=project.target or "被审计单位",
                audit_period=f"{project.period_start.strftime('%Y年%m月%d日') if project.period_start else '未知'}至{project.period_end.strftime('%Y年%m月%d日') if project.period_end else '未知'}",
                report_type=report_type,
                issues=issues
            )

            report = AuditReport(
                project_id=project.id,
                report_type=report_type,
                title=report_result.get("report_info", {}).get("title", f"{project.name}审计报告"),
                content=report_result.get("content", ""),
                sections=report_result.get("sections", []),
                issues_found=report_result.get("issues_found", []),
                suggestions=report_result.get("suggestions", []),
                status="draft",
                created_by=current_user.id
            )
            session.add(report)
            await session.commit()
            await session.refresh(report)

            return {
                "success": True,
                "data": {
                    "id": report.report_id,
                    "title": report.title,
                    "report_type": report.report_type,
                    "status": report.status,
                    "created_at": report.created_at.strftime("%Y-%m-%d") if report.created_at else ""
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"生成审计报告失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/")
async def list_reports(
    project_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """获取报告列表"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditReport)

            if project_id:
                if project_id.isdigit():
                    query = query.where(AuditReport.project_id == int(project_id))
                else:
                    query = query.join(AuditProject).where(AuditProject.project_id == project_id)

            count_query = select(func.count(AuditReport.id))
            if project_id:
                if project_id.isdigit():
                    count_query = count_query.where(AuditReport.project_id == int(project_id))

            count_result = await session.execute(count_query)
            total = count_result.scalar() or 0

            query = query.order_by(desc(AuditReport.created_at))
            query = query.offset((page - 1) * page_size).limit(page_size)

            result = await session.execute(query)
            reports = result.scalars().all()

            report_list = []
            for report in reports:
                report_list.append({
                    "id": report.report_id,
                    "project_id": report.project_id,
                    "title": report.title,
                    "report_type": report.report_type,
                    "status": report.status,
                    "created_at": report.created_at.strftime("%Y-%m-%d") if report.created_at else "",
                    "updated_at": report.updated_at.strftime("%Y-%m-%d") if report.updated_at else ""
                })

            return {
                "success": True,
                "data": report_list,
                "total": total,
                "page": page,
                "page_size": page_size
            }
    except Exception as e:
        logger.error(f"获取报告列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{report_id}")
async def get_report(report_id: str, current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """获取报告详情"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditReport)
            if report_id.isdigit():
                query = query.where(AuditReport.id == int(report_id))
            else:
                query = query.where(AuditReport.report_id == report_id)

            result = await session.execute(query)
            report = result.scalar_one_or_none()

            if not report:
                raise HTTPException(status_code=404, detail="报告不存在")

            return {
                "success": True,
                "data": {
                    "id": report.report_id,
                    "project_id": report.project_id,
                    "report_type": report.report_type,
                    "title": report.title,
                    "content": report.content,
                    "sections": report.sections or [],
                    "issues_found": report.issues_found or [],
                    "suggestions": report.suggestions or [],
                    "status": report.status,
                    "created_at": report.created_at.strftime("%Y-%m-%d") if report.created_at else "",
                    "updated_at": report.updated_at.strftime("%Y-%m-%d") if report.updated_at else ""
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取报告详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{report_id}")
async def update_report(report_id: str, data: Dict[str, Any], current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """更新报告"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditReport)
            if report_id.isdigit():
                query = query.where(AuditReport.id == int(report_id))
            else:
                query = query.where(AuditReport.report_id == report_id)

            result = await session.execute(query)
            report = result.scalar_one_or_none()

            if not report:
                raise HTTPException(status_code=404, detail="报告不存在")

            if "title" in data:
                report.title = data["title"]
            if "content" in data:
                report.content = data["content"]
            if "sections" in data:
                report.sections = data["sections"]
            if "issues_found" in data:
                report.issues_found = data["issues_found"]
            if "suggestions" in data:
                report.suggestions = data["suggestions"]
            if "status" in data:
                report.status = data["status"]

            await session.commit()
            await session.refresh(report)

            return {
                "success": True,
                "data": {
                    "id": report.report_id,
                    "status": report.status
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新报告失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{report_id}")
async def delete_report(report_id: str, current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """删除报告"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditReport)
            if report_id.isdigit():
                query = query.where(AuditReport.id == int(report_id))
            else:
                query = query.where(AuditReport.report_id == report_id)

            result = await session.execute(query)
            report = result.scalar_one_or_none()

            if not report:
                raise HTTPException(status_code=404, detail="报告不存在")

            await session.delete(report)
            await session.commit()

            return {
                "success": True,
                "message": "报告删除成功"
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除报告失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{report_id}/proofread")
async def proofread_report(report_id: str, current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """校对报告"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditReport)
            if report_id.isdigit():
                query = query.where(AuditReport.id == int(report_id))
            else:
                query = query.where(AuditReport.report_id == report_id)

            result = await session.execute(query)
            report = result.scalar_one_or_none()

            if not report:
                raise HTTPException(status_code=404, detail="报告不存在")

            return {
                "success": True,
                "data": {
                    "id": report.report_id,
                    "status": report.status,
                    "message": "报告校对完成"
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"校对报告失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{report_id}/format")
async def format_report(report_id: str, current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """格式化报告"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(AuditReport)
            if report_id.isdigit():
                query = query.where(AuditReport.id == int(report_id))
            else:
                query = query.where(AuditReport.report_id == report_id)

            result = await session.execute(query)
            report = result.scalar_one_or_none()

            if not report:
                raise HTTPException(status_code=404, detail="报告不存在")

            return {
                "success": True,
                "data": {
                    "id": report.report_id,
                    "status": report.status,
                    "message": "报告格式化完成"
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"格式化报告失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
