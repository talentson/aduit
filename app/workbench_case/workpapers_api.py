"""底稿只读 API；不写平台操作日志、幂等记录或案卷文件。"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from app.api.response import api_success
from app.core.config import Settings, get_settings
from app.workbench_case.dependencies import require_bound_case
from app.workbench_case.paths import resolve_binding_directory
from app.workbench_case.service import BindingAccess

from .workpapers import (
    WorkpaperPathError,
    WorkpaperReadError,
    WorkpaperTooLarge,
    read_workpaper_overview,
    read_workpaper_text,
    resolve_workpaper_file,
)

router = APIRouter(prefix="/{project_id}/workpapers", tags=["workbench-workpapers"])

MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "md": "text/markdown; charset=utf-8",
}


def _project_dir(settings: Settings, case: BindingAccess) -> Path:
    binding = case.binding
    return resolve_binding_directory(settings, binding.root_key, binding.relative_dir)


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, WorkpaperPathError):
        status = 404 if isinstance(exc.__cause__, FileNotFoundError) else 422
        code = "workpaper_not_found" if status == 404 else exc.code
    elif isinstance(exc, WorkpaperTooLarge):
        status, code = 413, exc.code
    else:
        status, code = 503, "workpaper_read_failed"
    return HTTPException(status_code=status, detail={
        "message": str(exc) if status != 503 else "底稿读取失败，不能将当前结果视为完整清单",
        "data": {"code": code},
    })


@router.get("", summary="只读浏览 DG 底稿及问题证据关联")
async def get_workpapers(
    project_id: str,
    case: BindingAccess = Depends(require_bound_case),
    settings: Settings = Depends(get_settings),
):
    try:
        project_dir = _project_dir(settings, case)
        result = await run_in_threadpool(read_workpaper_overview, project_dir)
        return api_success(data=result)
    except (WorkpaperReadError, OSError, RuntimeError, ValueError) as exc:
        raise _http_error(exc) from exc


@router.get("/text", summary="读取 Markdown 或提取 DOCX 正文")
async def get_workpaper_text(
    project_id: str,
    path: str = Query(min_length=1, max_length=500),
    case: BindingAccess = Depends(require_bound_case),
    settings: Settings = Depends(get_settings),
):
    try:
        project_dir = _project_dir(settings, case)
        result = await run_in_threadpool(read_workpaper_text, project_dir, path)
        return api_success(data=result)
    except (WorkpaperPathError, WorkpaperTooLarge, WorkpaperReadError, OSError) as exc:
        raise _http_error(exc) from exc


def _file_response(project_dir: Path, path: str, *, download: bool) -> FileResponse:
    try:
        target, meta = resolve_workpaper_file(
            project_dir, path, mode="download" if download else "binary",
        )
    except (WorkpaperPathError, WorkpaperTooLarge, OSError) as exc:
        raise _http_error(exc) from exc
    disposition = "attachment" if download else "inline"
    return FileResponse(
        target,
        media_type=MEDIA_TYPES[meta["format"]],
        filename=target.name if download else None,
        content_disposition_type=disposition,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/binary", summary="受控读取 DOCX/PDF 供鉴权预览")
def get_workpaper_binary(
    project_id: str,
    path: str = Query(min_length=1, max_length=500),
    case: BindingAccess = Depends(require_bound_case),
    settings: Settings = Depends(get_settings),
):
    return _file_response(_project_dir(settings, case), path, download=False)


@router.get("/download", summary="受控下载 DOCX/PDF 原文件")
def download_workpaper(
    project_id: str,
    path: str = Query(min_length=1, max_length=500),
    case: BindingAccess = Depends(require_bound_case),
    settings: Settings = Depends(get_settings),
):
    return _file_response(_project_dir(settings, case), path, download=True)
