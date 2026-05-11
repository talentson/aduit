from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

from app.api.deps import get_current_active_user
from app.api.models import success_response, error_response
from app.core.logger import logger

router = APIRouter(prefix="/audit", tags=["审计项目"], dependencies=[Depends(get_current_active_user)])


class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = ""
    audit_type: Optional[str] = "financial"
    organization: Optional[str] = ""
    period_start: Optional[str] = ""
    period_end: Optional[str] = ""


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None


class IssueUpdate(BaseModel):
    status: Optional[str] = None
    severity: Optional[str] = None
    assignee: Optional[str] = None
    resolution: Optional[str] = None


_projects_db: Dict[str, Dict[str, Any]] = {}
_issues_db: Dict[str, List[Dict[str, Any]]] = {}
_project_counter = 0


def _next_project_id() -> str:
    global _project_counter
    _project_counter += 1
    return f"proj_{_project_counter:04d}"


@router.get("/projects")
async def list_projects(
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    projects = list(_projects_db.values())
    if status:
        projects = [p for p in projects if p.get("status") == status]
    total = len(projects)
    start = (page - 1) * page_size
    end = start + page_size
    return success_response({"items": projects[start:end], "total": total, "page": page, "page_size": page_size})


@router.post("/projects")
async def create_project(data: ProjectCreate):
    pid = _next_project_id()
    project = {
        "id": pid,
        "name": data.name,
        "description": data.description,
        "audit_type": data.audit_type,
        "organization": data.organization,
        "period_start": data.period_start,
        "period_end": data.period_end,
        "status": "created",
        "created_at": __import__("datetime").datetime.now().isoformat(),
        "updated_at": __import__("datetime").datetime.now().isoformat(),
    }
    _projects_db[pid] = project
    _issues_db[pid] = []
    return success_response(project, "项目创建成功")


@router.get("/projects/{project_id}")
async def get_project(project_id: str):
    project = _projects_db.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"项目 {project_id} 不存在")
    return success_response(project)


@router.put("/projects/{project_id}")
async def update_project(project_id: str, data: ProjectUpdate):
    project = _projects_db.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"项目 {project_id} 不存在")
    update_data = data.model_dump(exclude_unset=True)
    project.update(update_data)
    project["updated_at"] = __import__("datetime").datetime.now().isoformat()
    return success_response(project, "项目更新成功")


@router.delete("/projects/{project_id}")
async def delete_project(project_id: str):
    if project_id not in _projects_db:
        raise HTTPException(status_code=404, detail=f"项目 {project_id} 不存在")
    del _projects_db[project_id]
    _issues_db.pop(project_id, None)
    return success_response(message="项目删除成功")


@router.get("/projects/{project_id}/issues")
async def get_project_issues(project_id: str):
    if project_id not in _projects_db:
        raise HTTPException(status_code=404, detail=f"项目 {project_id} 不存在")
    return success_response(_issues_db.get(project_id, []))


@router.put("/issues/{issue_id}")
async def update_issue(issue_id: str, data: IssueUpdate):
    for pid, issues in _issues_db.items():
        for issue in issues:
            if issue.get("id") == issue_id:
                update_data = data.model_dump(exclude_unset=True)
                issue.update(update_data)
                return success_response(issue, "问题更新成功")
    raise HTTPException(status_code=404, detail=f"问题 {issue_id} 不存在")


@router.get("/projects/{project_id}/sync-status")
async def get_project_sync_status(project_id: str):
    if project_id not in _projects_db:
        raise HTTPException(status_code=404, detail=f"项目 {project_id} 不存在")
    return success_response({"project_id": project_id, "sync_status": "synced", "last_sync": None})


@router.post("/projects/{project_id}/sync")
async def sync_project(project_id: str):
    if project_id not in _projects_db:
        raise HTTPException(status_code=404, detail=f"项目 {project_id} 不存在")
    return success_response(message="同步任务已启动")


@router.get("/projects/{project_id}/sync-logs")
async def get_sync_logs(project_id: str):
    if project_id not in _projects_db:
        raise HTTPException(status_code=404, detail=f"项目 {project_id} 不存在")
    return success_response([])
