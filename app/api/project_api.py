"""
项目管理API接口
RESTful API端点定义
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.services.project_service import (
    ProjectService,
    ProjectCreateDTO,
    ProjectUpdateDTO,
    ProjectDTO,
    NotificationDTO
)
from app.domain.project import ProjectStatus
from app.core.dependencies import get_project_service, get_current_user
from app.core.logger import logger


# ==================== 请求/响应模型 ====================


class ProjectCreateRequest(BaseModel):
    """项目创建请求"""
    project_name: str = Field(..., max_length=200, description="项目名称")
    fiscal_year: str = Field(..., min_length=4, max_length=4, description="财政年度(YYYY)")
    lead_auditor_id: int = Field(..., gt=0, description="主审人员ID")
    team_member_ids: List[int] = Field(..., min_items=1, description="团队成员ID列表")
    description: Optional[str] = Field(None, max_length=1000, description="项目描述")


class ProjectUpdateRequest(BaseModel):
    """项目更新请求"""
    project_name: Optional[str] = Field(None, max_length=200, description="项目名称")
    description: Optional[str] = Field(None, max_length=1000, description="项目描述")
    team_member_ids: Optional[List[int]] = Field(None, min_items=1, description="团队成员ID列表")


class ProjectResponse(BaseModel):
    """项目响应"""
    project_id: str
    name: str
    fiscal_year: str
    lead_auditor_id: int
    team_members: List[int]
    status: str
    description: str
    created_at: str
    updated_at: str


class NotificationResponse(BaseModel):
    """通知书响应"""
    success: bool
    file_path: str
    filename: str
    generated_at: str


class ProjectListResponse(BaseModel):
    """项目列表响应"""
    total: int
    items: List[ProjectResponse]


class StatisticsResponse(BaseModel):
    """统计响应"""
    total: int
    by_status: dict


# ==================== API路由 ====================


router = APIRouter(prefix="/api/v1/projects", tags=["项目管理"])


@router.post("/", response_model=ProjectResponse, status_code=201)
async def create_project(
    request: ProjectCreateRequest,
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """
    创建审计项目
    
    - **project_name**: 项目名称(必填,最大200字符)
    - **fiscal_year**: 财政年度(必填,格式YYYY)
    - **lead_auditor_id**: 主审人员ID(必填)
    - **team_member_ids**: 团队成员ID列表(必填,至少1人)
    - **description**: 项目描述(可选,最大1000字符)
    """
    try:
        logger.info(f"用户 {current_user.id} 创建项目: {request.project_name}")
        
        project_dto = await project_service.create_project(
            project_name=request.project_name,
            fiscal_year=request.fiscal_year,
            lead_auditor_id=request.lead_auditor_id,
            team_member_ids=request.team_member_ids,
            description=request.description
        )
        
        return ProjectResponse(**project_dto.dict())
    
    except Exception as e:
        logger.error(f"创建项目失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: str,
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """获取项目详情"""
    try:
        project_dto = await project_service.get_project(project_id)
        return ProjectResponse(**project_dto.dict())
    
    except Exception as e:
        logger.error(f"获取项目失败: {e}")
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: str,
    request: ProjectUpdateRequest,
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """更新项目信息"""
    try:
        logger.info(f"用户 {current_user.id} 更新项目: {project_id}")
        
        project_dto = await project_service.update_project(
            project_id=project_id,
            project_name=request.project_name,
            description=request.description,
            team_member_ids=request.team_member_ids
        )
        
        return ProjectResponse(**project_dto.dict())
    
    except Exception as e:
        logger.error(f"更新项目失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{project_id}", status_code=204)
async def delete_project(
    project_id: str,
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """删除项目"""
    try:
        logger.info(f"用户 {current_user.id} 删除项目: {project_id}")
        await project_service.delete_project(project_id)
    
    except Exception as e:
        logger.error(f"删除项目失败: {e}")
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{project_id}/start", response_model=ProjectResponse)
async def start_project(
    project_id: str,
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """启动项目"""
    try:
        logger.info(f"用户 {current_user.id} 启动项目: {project_id}")
        
        project_dto = await project_service.start_project(project_id)
        return ProjectResponse(**project_dto.dict())
    
    except Exception as e:
        logger.error(f"启动项目失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{project_id}/complete", response_model=ProjectResponse)
async def complete_project(
    project_id: str,
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """完成项目"""
    try:
        logger.info(f"用户 {current_user.id} 完成项目: {project_id}")
        
        project_dto = await project_service.complete_project(project_id)
        return ProjectResponse(**project_dto.dict())
    
    except Exception as e:
        logger.error(f"完成项目失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{project_id}/archive", response_model=ProjectResponse)
async def archive_project(
    project_id: str,
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """归档项目"""
    try:
        logger.info(f"用户 {current_user.id} 归档项目: {project_id}")
        
        project_dto = await project_service.archive_project(project_id)
        return ProjectResponse(**project_dto.dict())
    
    except Exception as e:
        logger.error(f"归档项目失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/", response_model=ProjectListResponse)
async def list_projects(
    status: Optional[str] = Query(None, description="项目状态过滤"),
    fiscal_year: Optional[str] = Query(None, description="财政年度过滤"),
    limit: int = Query(100, ge=1, le=1000, description="限制数量"),
    offset: int = Query(0, ge=0, description="偏移量"),
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """列出项目"""
    try:
        # 转换状态参数
        project_status = None
        if status:
            try:
                project_status = ProjectStatus(status)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"无效的状态: {status}")
        
        projects = await project_service.list_projects(
            status=project_status,
            fiscal_year=fiscal_year,
            limit=limit,
            offset=offset
        )
        
        return ProjectListResponse(
            total=len(projects),
            items=[ProjectResponse(**p.dict()) for p in projects]
        )
    
    except Exception as e:
        logger.error(f"列出项目失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{project_id}/notification", response_model=NotificationResponse)
async def get_notification(
    project_id: str,
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """获取审计通知书"""
    try:
        notification_dto = await project_service.generate_notification(project_id)
        return NotificationResponse(**notification_dto.dict())
    
    except Exception as e:
        logger.error(f"获取通知书失败: {e}")
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{project_id}/regenerate-notification", response_model=NotificationResponse)
async def regenerate_notification(
    project_id: str,
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """重新生成审计通知书"""
    try:
        logger.info(f"用户 {current_user.id} 重新生成通知书: {project_id}")
        
        notification_dto = await project_service.regenerate_notification(project_id)
        return NotificationResponse(**notification_dto.dict())
    
    except Exception as e:
        logger.error(f"重新生成通知书失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{project_id}/notification/download")
async def download_notification(
    project_id: str,
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """下载审计通知书文档"""
    try:
        notification_dto = await project_service.generate_notification(project_id)
        
        return FileResponse(
            path=notification_dto.file_path,
            filename=notification_dto.filename,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    
    except Exception as e:
        logger.error(f"下载通知书失败: {e}")
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/statistics", response_model=StatisticsResponse)
async def get_statistics(
    current_user = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """获取项目统计信息"""
    try:
        stats = await project_service.get_project_statistics()
        return StatisticsResponse(**stats)
    
    except Exception as e:
        logger.error(f"获取统计信息失败: {e}")
        raise HTTPException(status_code=400, detail=str(e))
