"""所有案卷 API 共用的登录、启用状态与显式项目 ACL 依赖。"""
from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.config import Settings, get_settings
from app.workbench_case.paths import CasePathError
from app.workbench_case.service import BindingAccess, ensure_binding_directory, get_binding_access


async def require_bound_case(
    project_id: str,
    user: dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BindingAccess:
    if not settings.workbench_case_enabled:
        raise HTTPException(status_code=404, detail="工作台案卷功能未启用")
    access = await get_binding_access(session, project_id=project_id, user=user)
    try:
        # 每次访问都重新做根内解析；目录被移走、替换成链接或逃逸时 fail-closed。
        ensure_binding_directory(settings, access.binding)
    except CasePathError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return access
