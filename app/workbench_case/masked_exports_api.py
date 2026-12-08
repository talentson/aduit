"""脱敏外发批次 API。生成是受控写操作；预览不等于下载授权。"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user, get_db
from app.api.response import api_success
from app.core.config import Settings, get_settings
from app.workbench_case.audit import record_operation
from app.workbench_case.dependencies import require_bound_case
from app.workbench_case.idempotency import IdempotencyConflict, begin_or_replay, complete
from app.workbench_case.locks import project_async_lock
from app.workbench_case.paths import resolve_binding_directory
from app.workbench_case.service import BindingAccess

from .masked_exports import (
    MEDIA_TYPES,
    MaskedExportError,
    create_batch,
    discard_uncommitted_batch,
    get_batch,
    read_masked_preview,
    review_batch,
    serialize_batch,
    verify_rule_version,
    verify_source_and_copy,
)

router = APIRouter(prefix="/{project_id}/masked-exports", tags=["workbench-masked-exports"])


class GenerateRequest(BaseModel):
    source_path: str = Field(min_length=1, max_length=500)
    # 不在 Pydantic 层限制数量/单值长度：标准 422 可能回显用户提交的敏感精确词。
    extra_terms: list[str] = Field(default_factory=list)


class ReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str = Field(min_length=1, max_length=2000)
    confirmation_checked: bool = False


def _project_dir(settings: Settings, case: BindingAccess) -> Path:
    return resolve_binding_directory(settings, case.binding.root_key, case.binding.relative_dir)


def _http_error(exc: MaskedExportError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail={
        "message": exc.message,
        "data": {"code": exc.code},
    })


def _require_review_content(body: ReviewRequest) -> None:
    note = body.note.strip()
    if not note:
        raise HTTPException(status_code=422, detail={
            "message": "通过或退回都必须填写复核意见/原因",
            "data": {"code": "review_note_required"},
        })
    if body.decision == "approved" and not body.confirmation_checked:
        raise HTTPException(status_code=422, detail={
            "message": "复核通过前必须确认已检查副本并理解遗漏风险",
            "data": {"code": "review_confirmation_required"},
        })
    if body.decision == "rejected" and body.confirmation_checked:
        # 退回不要求勾选确认；勾选本身不产生额外业务含义，无需拒绝。
        return


@router.get("")
async def list_exports(
    project_id: str,
    case: BindingAccess = Depends(require_bound_case),
    db: AsyncSession = Depends(get_db),
):
    from app.infrastructure.models import WorkbenchMaskedExport

    result = await db.scalars(
        select(WorkbenchMaskedExport)
        .where(WorkbenchMaskedExport.project_id == str(project_id))
        .order_by(WorkbenchMaskedExport.created_at.desc())
        .limit(100)
    )
    return api_success(data={
        "items": [serialize_batch(row, include_note=True) for row in result.all()],
        "review_warning": "复核通过不代表系统证明无敏感信息；下载前仍会核对原件和副本哈希。",
    })


@router.post("")
async def generate_export(
    project_id: str,
    body: GenerateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    case: BindingAccess = Depends(require_bound_case),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if not idempotency_key or len(idempotency_key.strip()) < 8:
        raise HTTPException(status_code=400, detail={
            "message": "生成脱敏副本需要至少 8 字符的 Idempotency-Key",
            "data": {"code": "idempotency_key_required"},
        })
    if len(body.extra_terms) > 100 or any(len(term) > 200 for term in body.extra_terms):
        raise _http_error(MaskedExportError(422, "invalid_extra_terms", "附加词数量或长度超限"))

    # HMAC 只用于请求冲突识别；不把附加词原文或普通摘要写入幂等表。
    secret = settings.secret_key.encode("utf-8")
    canonical_terms = json.dumps(body.extra_terms, ensure_ascii=False, sort_keys=True)
    terms_fingerprint = hmac.new(secret, canonical_terms.encode("utf-8"), hashlib.sha256).hexdigest()
    digest_payload = {"source_path": body.source_path, "terms_hmac": terms_fingerprint}
    from .idempotency import request_hash

    digest = request_hash(digest_payload)
    actor_id = str(user["id"])
    key = idempotency_key.strip()
    project_dir = _project_dir(settings, case)
    created_export_id: str | None = None

    async with project_async_lock(project_id):
        try:
            replay, record = await begin_or_replay(
                db, actor_id, key, "masked_export.generate", digest, project_id=project_id,
            )
        except IdempotencyConflict as exc:
            await db.rollback()
            raise HTTPException(status_code=409, detail={
                "message": str(exc), "data": {"code": "idempotency_conflict"},
            }) from exc
        if replay is not None:
            await db.rollback()
            return api_success(data=replay)
        try:
            result = await create_batch(
                db,
                project_id=project_id,
                actor_id=actor_id,
                project_dir=project_dir,
                settings=settings,
                source_path=body.source_path,
                extra_terms=body.extra_terms,
            )
            created_export_id = result["id"]
            await record_operation(
                db, project_id=project_id, actor=actor_id,
                action="masked_export.generate", result="success",
                metadata={
                    "export_id": result["id"],
                    "rule_version": result["rule_version"],
                    "replacement_total": result["replacement_total"],
                    "extra_term_count": len([term for term in body.extra_terms if term.strip()]),
                },
            )
            await complete(db, record, result)
            await db.commit()
            return api_success(data=result)
        except MaskedExportError as exc:
            await db.rollback()
            if created_export_id is not None:
                await run_in_threadpool(
                    discard_uncommitted_batch, settings, project_id, created_export_id,
                )
            raise _http_error(exc) from exc
        except Exception as exc:
            await db.rollback()
            if created_export_id is not None:
                await run_in_threadpool(
                    discard_uncommitted_batch, settings, project_id, created_export_id,
                )
            raise HTTPException(status_code=503, detail={
                "message": "脱敏副本生成失败，未确认完整写入",
                "data": {"code": "masked_export_generate_failed", "error_type": type(exc).__name__},
            }) from exc


@router.get("/{export_id}")
async def get_export(
    project_id: str,
    export_id: str,
    case: BindingAccess = Depends(require_bound_case),
    db: AsyncSession = Depends(get_db),
):
    try:
        row = await get_batch(db, project_id=project_id, export_id=export_id)
        return api_success(data=serialize_batch(row, include_note=True))
    except MaskedExportError as exc:
        raise _http_error(exc) from exc


@router.get("/{export_id}/preview")
async def preview_export(
    project_id: str,
    export_id: str,
    case: BindingAccess = Depends(require_bound_case),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        row = await get_batch(db, project_id=project_id, export_id=export_id)
        preview = await run_in_threadpool(read_masked_preview, settings, row)
        return api_success(data=preview)
    except MaskedExportError as exc:
        raise _http_error(exc) from exc


@router.post("/{export_id}/review")
async def review_export(
    project_id: str,
    export_id: str,
    body: ReviewRequest,
    case: BindingAccess = Depends(require_bound_case),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _require_review_content(body)
    actor_id = str(user["id"])
    project_dir = _project_dir(settings, case)
    async with project_async_lock(project_id):
        try:
            row = await get_batch(db, project_id=project_id, export_id=export_id)
            result = await review_batch(
                db,
                row=row,
                actor_id=actor_id,
                role=str(user.get("role", "")),
                decision=body.decision,
                note=body.note.strip(),
                confirmation_checked=body.confirmation_checked,
                project_dir=project_dir,
                settings=settings,
            )
            await record_operation(
                db, project_id=project_id, actor=actor_id,
                action=f"masked_export.{body.decision}", result="success",
                metadata={"export_id": export_id, "status": body.decision},
            )
            await db.commit()
            return api_success(data=result)
        except MaskedExportError as exc:
            await db.rollback()
            raise _http_error(exc) from exc


@router.get("/{export_id}/download")
async def download_export(
    project_id: str,
    export_id: str,
    case: BindingAccess = Depends(require_bound_case),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        row = await get_batch(db, project_id=project_id, export_id=export_id)
        verify_rule_version(row)
        if row.status != "approved" or not row.reviewed_by or row.reviewed_by == row.created_by:
            raise MaskedExportError(409, "review_required", "仅经他人复核通过的批次可以下载")
        project_dir = _project_dir(settings, case)
        data = await run_in_threadpool(verify_source_and_copy, project_dir, settings, row)
        actor_id = str(user["id"])
        now = datetime.now(UTC)
        row.downloaded_at = now
        await record_operation(
            db, project_id=project_id, actor=actor_id,
            action="masked_export.download", result="success",
            metadata={"export_id": export_id, "reviewed_by": row.reviewed_by},
        )
        await db.commit()
        return Response(
            content=data,
            media_type=MEDIA_TYPES[row.media_type],
            headers={
                "Content-Disposition": f'attachment; filename="masked-{export_id}.{row.media_type}"',
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )
    except MaskedExportError as exc:
        await db.rollback()
        raise _http_error(exc) from exc
