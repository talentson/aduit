"""准备阶段门禁与 WARN 接受 API；挂载前缀为 /{project_id}/prepare。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user, get_db
from app.api.response import api_success
from app.core.config import Settings, get_settings
from app.workbench_case.dependencies import require_bound_case
from app.workbench_case.gate_service import (
    GateServiceError,
    accept_current_warning,
    execute_gate_run,
    load_latest_gate,
    record_failed_run,
    record_successful_run,
)
from app.workbench_case.locks import project_async_lock
from app.workbench_case.paths import resolve_binding_directory
from app.workbench_case.service import BindingAccess

router = APIRouter(prefix="/{project_id}/prepare", tags=["workbench-preparation-gates"])


class WarningAcceptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fingerprint: str
    reason: str


def _paths(settings: Settings, case: BindingAccess) -> tuple[Path, Path]:
    binding = case.binding
    project_dir = resolve_binding_directory(settings, binding.root_key, binding.relative_dir)
    return project_dir.parent, project_dir


def _error(exc: GateServiceError) -> HTTPException:
    data = {"code": exc.code, **exc.data}
    return HTTPException(
        status_code=exc.status_code,
        detail={"message": str(exc), "data": data},
    )


@router.get("/gates/latest")
async def get_latest_preparation_gate(
    project_id: str,
    case: BindingAccess = Depends(require_bound_case),
    _user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    root, project_dir = _paths(settings, case)
    try:
        gate = await load_latest_gate(
            db,
            project_id=project_id,
            root=root,
            project_dir=project_dir,
            project_code=case.binding.project_code,
        )
    except GateServiceError as exc:
        raise _error(exc) from exc
    return api_success(data=gate)


@router.post("/gates/run")
async def run_preparation_gates(
    project_id: str,
    case: BindingAccess = Depends(require_bound_case),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    root, project_dir = _paths(settings, case)
    actor = str(user["id"])
    async with project_async_lock(project_id):
        try:
            result = await run_in_threadpool(
                execute_gate_run,
                root,
                project_dir,
                case.binding.project_code,
            )
        except GateServiceError as exc:
            await record_failed_run(
                db,
                project_id=project_id,
                actor=actor,
                error_type=type(exc).__name__,
            )
            raise _error(exc) from exc
        except Exception as exc:
            await db.rollback()
            await record_failed_run(
                db,
                project_id=project_id,
                actor=actor,
                error_type=type(exc).__name__,
            )
            error = GateServiceError(
                "门禁执行异常，未形成可确认的通过结果",
                data={"exit_code": None, "error_type": type(exc).__name__},
            )
            raise _error(error) from exc

        await record_successful_run(
            db,
            project_id=project_id,
            actor=actor,
            result=result,
        )
        gate = await load_latest_gate(
            db,
            project_id=project_id,
            root=root,
            project_dir=project_dir,
            project_code=case.binding.project_code,
            fresh=True,
        )
    return api_success(data=gate)


@router.post("/warnings/accept")
async def accept_preparation_warning(
    project_id: str,
    body: WarningAcceptRequest,
    case: BindingAccess = Depends(require_bound_case),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    root, project_dir = _paths(settings, case)
    async with project_async_lock(project_id):
        try:
            acceptance, gate = await accept_current_warning(
                db,
                project_id=project_id,
                actor=str(user["id"]),
                fingerprint=body.fingerprint,
                reason=body.reason,
                root=root,
                project_dir=project_dir,
                project_code=case.binding.project_code,
            )
        except GateServiceError as exc:
            await db.rollback()
            raise _error(exc) from exc
    return api_success(data={"acceptance": acceptance, "gate": gate})
