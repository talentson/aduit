"""项目状态同步 API - MT-5。

设计要点:
  - 从 .planning/STATE.md 解析结构化项目状态
  - 提供当前状态、关键指标、手动同步触发三个端点
  - 复用 scripts/sync_state.py 的解析逻辑
"""
from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_current_user
from app.api.response import api_success
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger("audit.state_api")
router = APIRouter(dependencies=[Depends(get_current_user)])

# 项目根目录
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_STATE_FILE = _PROJECT_ROOT / ".planning" / "STATE.md"
_SNAPSHOT_FILE = _PROJECT_ROOT / "data" / "state_snapshot.json"


def _parse_state() -> dict:
    """委托给 scripts/sync_state.py 的解析逻辑（通过 importlib 加载，避免 scripts 缺少 __init__.py）。"""
    script_path = _PROJECT_ROOT / "scripts" / "sync_state.py"
    spec = importlib.util.spec_from_file_location("_sync_state", script_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    # 落点由调用方给（#30）：写点长在 scripts/sync_state.py 的模块常量上，
    # 而这里每次读都用 importlib 现加载一个新模块对象 ⇒ 换那个常量不管用，必须传进来。
    return mod.sync_state(_STATE_FILE, snapshot_file=_SNAPSHOT_FILE)


def _load_snapshot() -> dict | None:
    """加载已有的快照文件（若存在）。"""
    if _SNAPSHOT_FILE.exists():
        try:
            return json.loads(_SNAPSHOT_FILE.read_text(encoding="utf-8"))
        except AppError:
            raise
        except Exception as e:
            logger.warning("加载状态快照失败: %s", e)
    return None


@router.get("/current", summary="获取当前项目状态")
async def get_current_state(request: Request):
    """读取 .planning/STATE.md 并返回解析后的当前项目状态。"""
    t0 = time.time()
    try:
        state = _parse_state()
    except FileNotFoundError:
        state = {"error": "STATE.md 文件不存在"}
    state["read_ms"] = round((time.time() - t0) * 1000, 2)
    return api_success(data=state)


@router.get("/metrics", summary="获取关键指标")
async def get_metrics(request: Request):
    """返回版本、阶段进度、风险等关键指标。"""
    try:
        state = _parse_state()
    except FileNotFoundError:
        state = {}

    # 计算阶段完成度
    phases = state.get("phases", [])
    total_phases = len(phases)
    completed_phases = sum(1 for p in phases if p.get("completed"))
    pending_phases = sum(1 for p in phases if p.get("pending"))

    # 计算任务完成度
    tasks = state.get("current_tasks", [])
    total_tasks = len(tasks)
    done_tasks = sum(1 for t in tasks if t.get("done"))

    # 风险统计
    risks = state.get("risks", [])
    total_risks = len(risks)
    resolved_risks = sum(1 for r in risks if r.get("resolved"))

    metrics = {
        "backend_version": state.get("backend_version", ""),
        "frontend_version": state.get("frontend_version", ""),
        "status": state.get("status", ""),
        "architecture_era": state.get("architecture_era", ""),
        "phase_progress": {
            "total": total_phases,
            "completed": completed_phases,
            "pending": pending_phases,
        },
        "task_progress": {
            "total": total_tasks,
            "done": done_tasks,
            "remaining": total_tasks - done_tasks,
        },
        "risks": {
            "total": total_risks,
            "resolved": resolved_risks,
            "open": total_risks - resolved_risks,
        },
    }
    return api_success(data=metrics)


@router.post("/sync", summary="触发状态同步")
async def trigger_sync(request: Request):
    """手动触发状态同步，重新解析 STATE.md 并生成 JSON 快照。"""
    t0 = time.time()
    try:
        state = _parse_state()
        duration = round((time.time() - t0) * 1000, 2)
        return api_success(
            data={"synced": True, "snapshot_path": str(_SNAPSHOT_FILE), **state},
            message=f"状态同步完成 ({duration}ms)",
        )
    except FileNotFoundError as e:
        return api_success(
            data={"synced": False, "error": str(e)},
            message="同步失败：STATE.md 不存在",
        )


__all__ = ["router"]
