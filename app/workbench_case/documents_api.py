"""准备文书渲染与下载 API。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user, get_db
from app.api.response import api_success
from app.core.config import Settings, get_settings
from app.workbench_case.audit import record_operation
from app.workbench_case.dependencies import require_bound_case
from app.workbench_case.locks import project_sync_lock
from app.workbench_case.paths import resolve_binding_directory
from app.workbench_case.service import BindingAccess

from .documents import (
    DocumentConflict,
    DocumentInputError,
    document_text,
    render_documents,
    resolve_preparation_source,
    resolve_registered_download,
)

router = APIRouter(prefix="/{project_id}/prepare/documents", tags=["workbench-documents"])


class RenderRequest(BaseModel):
    expected_md_hashes: dict[str, str | None] = Field(default_factory=dict)
    only: str | None = None


def _project_dir(settings: Settings, case: BindingAccess) -> Path:
    binding = case.binding
    return resolve_binding_directory(settings, binding.root_key, binding.relative_dir)


def _error(exc: Exception, status: int = 409) -> HTTPException:
    data = dict(getattr(exc, "data", {}) or {})
    data.setdefault("code", getattr(exc, "code", "document_conflict"))
    return HTTPException(status_code=status, detail={"message": str(exc), "data": data})


@router.post("/render")
async def render_preparation_documents(
    body: RenderRequest,
    case: BindingAccess = Depends(require_bound_case),
    settings: Settings = Depends(get_settings),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project_dir = _project_dir(settings, case)
    try:
        def render() -> dict[str, Any]:
            with project_sync_lock(case.binding.project_id):
                return render_documents(project_dir, body.expected_md_hashes, only=body.only)

        result = await run_in_threadpool(render)
        await record_operation(
            db,
            project_id=case.binding.project_id,
            actor=str(user["id"]),
            action="prepare.documents.render",
            result=result["status"],
            metadata={
                "only": body.only,
                "documents": [
                    {"document": item["document"], "status": item["status"], "code": item.get("code")}
                    for item in result["documents"]
                ],
            },
        )
        await db.commit()
    except DocumentConflict as exc:
        await db.rollback()
        raise _error(exc, 409) from exc
    except DocumentInputError as exc:
        await db.rollback()
        raise _error(exc, 422) from exc
    except SQLAlchemyError as exc:
        # 文书已落盘但平台审计未提交，必须明确未全部完成，不能假称平台记录完整。
        await db.rollback()
        raise _error(exc, 503) from exc
    return api_success(data=result)


@router.get("/download")
def download_preparation_document(
    path: str = Query(min_length=1, max_length=300),
    case: BindingAccess = Depends(require_bound_case),
    settings: Settings = Depends(get_settings),
    _user: dict[str, Any] = Depends(get_current_user),
):
    project_dir = _project_dir(settings, case)
    try:
        target, entry = resolve_registered_download(project_dir, path)
    except DocumentConflict as exc:
        raise _error(exc, 409) from exc
    except DocumentInputError as exc:
        raise _error(exc, 422) from exc
    return FileResponse(
        target,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=target.name,
        headers={
            "X-Document-SHA256": str(entry.get("docx_sha256") or ""),
            "Cache-Control": "no-store",
        },
    )


@router.get("/source")
def download_preparation_markdown(
    path: str = Query(min_length=1, max_length=300),
    case: BindingAccess = Depends(require_bound_case),
    settings: Settings = Depends(get_settings),
    _user: dict[str, Any] = Depends(get_current_user),
):
    project_dir = _project_dir(settings, case)
    try:
        target, entry = resolve_preparation_source(project_dir, path)
    except DocumentInputError as exc:
        raise _error(exc, 422) from exc
    return FileResponse(
        target,
        media_type="text/markdown; charset=utf-8",
        filename=target.name,
        headers={
            "X-Document-SHA256": str(entry.get("md_sha256") or ""),
            "Cache-Control": "no-store",
        },
    )


@router.get("/text")
def inspect_preparation_docx(
    path: str = Query(min_length=1, max_length=300),
    case: BindingAccess = Depends(require_bound_case),
    settings: Settings = Depends(get_settings),
    _user: dict[str, Any] = Depends(get_current_user),
):
    project_dir = _project_dir(settings, case)
    try:
        return api_success(data=document_text(project_dir, path))
    except DocumentInputError as exc:
        raise _error(exc, 422) from exc
    except DocumentConflict as exc:
        raise _error(exc, 409) from exc
