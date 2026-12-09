"""准备字段 API。所有路径均来自绑定，不接受浏览器传入目录。"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.api.response import api_success
from app.core.config import Settings, get_settings
from app.infrastructure.models import CaseBinding
from app.workbench_case.audit import record_operation
from app.workbench_case.dependencies import require_bound_case
from app.workbench_case.fields import FieldValidationError, UnknownFieldError
from app.workbench_case.idempotency import (
    IdempotencyConflict,
    begin_or_replay,
    complete,
    request_hash,
)
from app.workbench_case.locks import project_sync_lock
from app.workbench_case.paths import resolve_binding_directory
from app.workbench_case.service import BindingAccess

from .preparation import (
    PreparationConflict,
    PreparationValidation,
    current_hashes,
    load_suggestions,
    read_preparation,
    save_preparation,
)

router = APIRouter(prefix="/{project_id}/preparation", tags=["workbench-preparation"])
logger = logging.getLogger(__name__)


class PreparationPut(BaseModel):
    values: dict[str, Any]
    expected_version: int
    base_hashes: dict[str, str | None] = Field(default_factory=dict)


class PreparationPreflight(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    base_hashes: dict[str, str | None] | None = None


def _error(status: int, message: str, data: dict[str, Any]) -> HTTPException:
    return HTTPException(status_code=status, detail={"message": message, "data": data})


def _project_dir(settings: Settings, binding: CaseBinding) -> Path:
    return resolve_binding_directory(settings, binding.root_key, binding.relative_dir)


def _with_draft_suggestions(data: dict[str, Any], settings: Settings) -> dict[str, Any]:
    suggestions, source, draft_warnings = load_suggestions(settings.workbench_case_draft_file)
    data["suggested_values"] = suggestions
    data["suggested_source"] = source
    draft_codes = {"DRAFT_NOT_CONFIGURED", "DRAFT_INVALID"}
    data["warnings"] = [
        warning for warning in data.get("warnings", [])
        if warning.get("code") not in draft_codes
    ]
    data["warnings"].extend(draft_warnings)
    return data


@router.get("")
async def get_preparation(
    project_id: str,
    case: BindingAccess = Depends(require_bound_case),
    settings: Settings = Depends(get_settings),
):
    binding = case.binding
    try:
        data = read_preparation(_project_dir(settings, binding), binding.project_code, binding.version)
        return api_success(data=_with_draft_suggestions(data, settings))
    except (OSError, RuntimeError, ValueError) as exc:
        raise _error(503, "案卷准备信息读取失败，未将缺失字段视为空值", {
            "code": "preparation_read_failed", "message": type(exc).__name__,
        }) from exc


@router.post("/preflight")
async def post_preparation_preflight(
    project_id: str,
    body: PreparationPreflight,
    case: BindingAccess = Depends(require_bound_case),
    settings: Settings = Depends(get_settings),
):
    """只读检查：不写案卷、不创建台账库、不写平台审计或幂等记录。"""
    from starlette.concurrency import run_in_threadpool

    from .preparation_preflight import run_preflight

    binding = case.binding
    try:
        result = await run_in_threadpool(
            run_preflight,
            _project_dir(settings, binding),
            binding.project_code,
            body.values,
            current_version=binding.version,
            base_hashes=body.base_hashes,
        )
        return api_success(data=result)
    except Exception as exc:
        # 不回显可能包含业务值/绝对路径的引擎异常；完整堆栈仅进入服务端日志。
        logger.exception("Preparation preflight failed project_id=%s", project_id)
        raise _error(503, "预检未能完成，不能据此认定可以保存", {
            "code": "preflight_incomplete",
            "error_type": type(exc).__name__,
            "can_save": False,
        }) from exc


@router.put("")
async def put_preparation(
    project_id: str,
    body: PreparationPut,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    case: BindingAccess = Depends(require_bound_case),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    binding = case.binding
    project_dir = _project_dir(settings, binding)
    actor_id = str(user["id"])
    if not idempotency_key or len(idempotency_key.strip()) < 8:
        raise _error(400, "写操作需要至少8字符的 Idempotency-Key", {"code": "idempotency_key_required"})
    key = idempotency_key.strip()
    # 网络重试通常发生在 GET 刷新前；版本/哈希是并发控制，不属于业务请求身份。
    digest = request_hash({"values": body.values})
    with project_sync_lock(project_id):
        current_binding = await db.get(CaseBinding, binding.id)
        if current_binding is None:
            await db.rollback()
            raise _error(404, "案卷绑定已失效", {"code": "binding_missing"})
        try:
            replay, record = await begin_or_replay(
                db, actor_id, key, "preparation.save", digest, project_id=project_id,
            )
        except IdempotencyConflict as exc:
            await db.rollback()
            raise _error(409, str(exc), {"code": "idempotency_conflict"}) from exc
        if replay is not None:
            await db.rollback()
            return api_success(data=replay)
        try:
            result = save_preparation(
                project_dir,
                binding.project_code,
                body.values,
                expected_version=body.expected_version,
                base_hashes=body.base_hashes,
                current_version=current_binding.version,
                backup_dir=Path(settings.backup_dir) / "workbench-case" / project_id,
            )
        except (UnknownFieldError, FieldValidationError) as exc:
            await db.rollback()
            field = getattr(exc, "field", "")
            raise _error(422, str(exc), {
                "code": "validation_failed",
                "errors": [{"field": field, "code": "INVALID_VALUE", "message": str(exc)}],
            }) from exc
        except PreparationValidation as exc:
            await db.rollback()
            raise _error(422, "准备信息校验失败，未保存", {
                "code": "validation_failed", "errors": exc.errors,
            }) from exc
        except PreparationConflict as exc:
            await db.rollback()
            raise _error(409, exc.message, {
                "code": exc.code, "version": exc.version, "file_hashes": exc.file_hashes,
            }) from exc
        except RuntimeError as exc:
            await db.rollback()
            try:
                detail = json.loads(str(exc))
            except json.JSONDecodeError:
                detail = {"message": "保存失败且恢复状态未知", "recovery": {"status": "unknown"}}
            raise _error(503, detail.get("message", "保存未全部完成"), {
                "code": "save_incomplete", "recovery": detail.get("recovery"),
                "file_hashes": current_hashes(project_dir),
            }) from exc
        except (OSError, ValueError) as exc:
            await db.rollback()
            raise _error(503, "保存失败，未确认完整写入", {
                "code": "save_failed", "message": type(exc).__name__,
                "file_hashes": current_hashes(project_dir),
            }) from exc

        _with_draft_suggestions(result, settings)
        current_binding.version += 1
        await record_operation(
            db, project_id=project_id, actor=actor_id,
            action="preparation.save", result="success",
            metadata={
                "version": current_binding.version,
                "changed_files": result.get("changed_files", []),
                "ledger_items_updated": result.get("ledger_items_updated", 0),
                "operation_id": result.get("recovery", {}).get("operation_id"),
            },
        )
        await complete(db, record, result)
        await db.commit()
        return api_success(data=result)
