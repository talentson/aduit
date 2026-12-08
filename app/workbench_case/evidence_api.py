"""工作台案卷证据只读 API；不写平台操作日志、幂等表或案卷文件。"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from starlette.concurrency import run_in_threadpool

from app.api.response import api_success
from app.core.config import Settings, get_settings
from app.workbench_case.dependencies import require_bound_case
from app.workbench_case.evidence import EvidenceReadError, read_evidence_overview
from app.workbench_case.paths import resolve_binding_directory
from app.workbench_case.service import BindingAccess

router = APIRouter(prefix="/{project_id}/evidence", tags=["workbench-evidence"])
logger = logging.getLogger(__name__)


@router.get("", summary="只读浏览证据台账、关联事项与文件状态")
async def get_evidence_overview(
    project_id: str,
    case: BindingAccess = Depends(require_bound_case),
    settings: Settings = Depends(get_settings),
):
    binding = case.binding
    try:
        project_dir = resolve_binding_directory(
            settings, binding.root_key, binding.relative_dir,
        )
        result = await run_in_threadpool(
            read_evidence_overview,
            project_dir,
            binding.project_code,
            root=project_dir.parent,
        )
        return api_success(data=result)
    except EvidenceReadError as exc:
        raise HTTPException(status_code=503, detail={
            "message": str(exc),
            "data": {"code": "evidence_read_failed"},
        }) from exc
    except (OSError, RuntimeError, ValueError) as exc:
        logger.exception("Evidence overview failed project_id=%s", project_id)
        raise HTTPException(status_code=503, detail={
            "message": "证据读取失败，不能将当前结果视为完整清单",
            "data": {"code": "evidence_read_failed", "error_type": type(exc).__name__},
        }) from exc
