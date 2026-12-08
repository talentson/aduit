"""Task2 工作台案卷入口与绑定查询。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db_transaction
from app.api.response import api_success
from app.core.config import Settings, get_settings
from app.infrastructure.models import Project
from app.workbench_case.audit import record_operation
from app.workbench_case.dependencies import require_bound_case
from app.workbench_case.idempotency import (
    IdempotencyConflict,
    find_idempotent,
    fingerprint_request,
    replay_response,
    save_idempotent,
)
from app.workbench_case.locks import project_async_lock
from app.workbench_case.paths import (
    APPROVED_DRILL_PROJECT_CODE,
    CasePathError,
    resolve_project_directory,
)
from app.workbench_case.service import (
    BindingAccess,
    binding_data,
    can_access_binding,
    find_binding_by_code,
    new_binding,
    new_project_for_drill,
)

router = APIRouter()
ENTER_ACTION = "case.enter"
DEFAULT_ROOT_KEY = "drill"


class EnterDrillRequest(BaseModel):
    """只接受项目编号；root_key 由路由/服务端选择，path 等额外字段一律拒绝。"""

    model_config = ConfigDict(extra="forbid")

    project_code: str = Field(default=APPROVED_DRILL_PROJECT_CODE, max_length=32)


def _http_error(exc: CasePathError | IdempotencyConflict) -> HTTPException:
    status = getattr(exc, "status_code", 409 if isinstance(exc, IdempotencyConflict) else 400)
    return HTTPException(status_code=status, detail=str(exc))


async def _enter(
    *,
    root_key: str,
    body: EnterDrillRequest | None,
    idempotency_key: str | None,
    user: dict[str, Any],
    session: AsyncSession,
    settings: Settings,
):
    if not settings.workbench_case_enabled:
        raise HTTPException(status_code=404, detail="工作台案卷功能未启用")
    payload = body or EnterDrillRequest()
    project_code = payload.project_code
    actor = str(user["id"])
    key = (idempotency_key or "").strip() or None
    request_hash = fingerprint_request(ENTER_ACTION, {"root_key": root_key, "project_code": project_code})

    # 根解析不读案卷正文，也不创建目录；先于数据库写入拒绝非法输入。
    try:
        resolved = resolve_project_directory(settings, root_key, project_code)
    except CasePathError as exc:
        # 不把原始 root_key/project_code 或路径写进日志，只记录稳定错误码。
        await record_operation(
            session, actor=actor, action=ENTER_ACTION, result="rejected",
            metadata={"reason": exc.code},
        )
        await session.commit()
        raise _http_error(exc) from exc

    lock_key = f"{resolved.root_key}:{resolved.project_code}"
    async with project_async_lock(lock_key):
        try:
            existing = await find_binding_by_code(
                session, root_key=resolved.root_key, project_code=resolved.project_code,
            )
            if existing is not None and not can_access_binding(user, existing):
                # 必须先于幂等结果重放做当前 ACL 校验，避免降权后旧响应绕过授权。
                await record_operation(
                    session, actor=actor, action=ENTER_ACTION, result="forbidden",
                    project_id=existing.project_id,
                    metadata={"project_code": resolved.project_code, "root_key": resolved.root_key},
                )
                await session.commit()
                raise HTTPException(status_code=403, detail="无权进入该案卷；仅绑定创建者或管理员可访问")
            if existing is not None and existing.relative_dir != resolved.relative_dir:
                await record_operation(
                    session, actor=actor, action=ENTER_ACTION, result="conflict",
                    project_id=existing.project_id,
                    metadata={"root_key": resolved.root_key, "reason": "project_directory_changed"},
                )
                await session.commit()
                raise HTTPException(
                    status_code=409,
                    detail="当前唯一项目目录与首次绑定不一致；为避免绑错案卷，已阻止进入，请联系管理员核对绑定",
                )

            # 幂等重放前必须验证当前绑定、Project 和 ACL；不能只信旧 response_json。
            project: Project | None = None
            if existing is not None:
                project = await session.get(Project, existing.project_id)
                if project is None:
                    raise HTTPException(status_code=404, detail="绑定对应的平台项目不存在")

            previous = await find_idempotent(
                session, actor=actor, key=key or "", action=ENTER_ACTION, request_hash=request_hash,
            ) if key else None
            if previous is not None:
                if existing is None or project is None:
                    raise HTTPException(
                        status_code=409,
                        detail="原幂等请求对应的绑定已失效，禁止重放旧项目结果",
                    )
                if previous.project_id != existing.project_id:
                    raise HTTPException(
                        status_code=409,
                        detail="幂等记录与当前绑定不一致，禁止重放旧项目结果",
                    )
                replay = replay_response(previous)
                if replay is not None:
                    if replay.get("project_id") != existing.project_id:
                        raise HTTPException(
                            status_code=409,
                            detail="幂等响应中的项目与当前绑定不一致，禁止重放",
                        )
                    await record_operation(
                        session, actor=actor, action=ENTER_ACTION, result="idempotent_replay",
                        project_id=existing.project_id,
                        metadata={"root_key": resolved.root_key, "project_code": resolved.project_code},
                    )
                    await session.commit()
                    return api_success(data=replay, message="重复请求已返回首次结果")
                raise HTTPException(status_code=409, detail="同一幂等请求仍在处理中，请稍后重试")

            if existing is not None:
                assert project is not None  # 上面已对缺失 Project 返回 404
                data = binding_data(existing, project, created=False)
                await record_operation(
                    session, actor=actor, action=ENTER_ACTION, result="reused",
                    project_id=existing.project_id,
                    metadata={"project_code": resolved.project_code, "root_key": resolved.root_key},
                )
                if key:
                    await save_idempotent(
                        session, actor=actor, key=key, action=ENTER_ACTION,
                        request_hash=request_hash, response=data, status="succeeded",
                        project_id=existing.project_id,
                    )
                # 必须在项目锁内提交；否则锁释放后、外层依赖提交前，后入者仍看不到绑定。
                await session.commit()
                return api_success(data=data, message="已复用现有演练项目绑定")

            project = new_project_for_drill(actor)
            session.add(project)
            await session.flush()
            binding = new_binding(project, resolved, actor)
            session.add(binding)
            await session.flush()
            data = binding_data(binding, project, created=True)
            await record_operation(
                session, actor=actor, action=ENTER_ACTION, result="created",
                project_id=project.id,
                metadata={"project_code": resolved.project_code, "root_key": resolved.root_key},
            )
            if key:
                await save_idempotent(
                    session, actor=actor, key=key, action=ENTER_ACTION,
                    request_hash=request_hash, response=data, status="succeeded", project_id=project.id,
                )
            await session.commit()
            return api_success(data=data, message="演练项目已绑定；未复制或改动案卷文件")
        except IdempotencyConflict as exc:
            raise _http_error(exc) from exc
        except IntegrityError as exc:
            # 唯一约束是跨进程的最后防线；单 worker 正常并发由上面的锁串行化。
            await session.rollback()
            raise HTTPException(status_code=409, detail="项目正在被并发创建，请刷新后重试") from exc


@router.post("/drill/enter", summary="进入 2026-101 隔离演练项目")
async def enter_default_drill_case(
    body: EnterDrillRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=200),
    user: dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    settings: Settings = Depends(get_settings),
):
    return await _enter(
        root_key=DEFAULT_ROOT_KEY, body=body, idempotency_key=idempotency_key,
        user=user, session=session, settings=settings,
    )


@router.get("/{project_id}/binding", summary="查询工作台案卷绑定")
async def get_case_binding(
    access: BindingAccess = Depends(require_bound_case),
    user: dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    await record_operation(
        session, actor=str(user["id"]), action="case.binding.read", result="succeeded",
        project_id=access.binding.project_id,
        metadata={"root_key": access.binding.root_key, "project_code": access.binding.project_code},
    )
    return api_success(data=binding_data(access.binding, access.project))
