"""R191-R200: 灰度发布 + 特性开关 + A/B 测试 API 路由。"""
from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.ab_test import (
    ABTestManager, Experiment, ExperimentStatus, Variant,
    get_ab_test_manager, z_test_proportions,
)
from app.core.canary import (
    CanaryDeployment, CanaryManager, CanaryStatus, get_canary_manager,
)
from app.core.feature_flag import (
    FeatureFlag, FeatureFlagManager, FlagStatus, get_feature_flag_manager,
)


router = APIRouter(tags=["灰度发布 / A/B测试"])


# ────────────── Schemas ──────────────


class FeatureFlagIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str = ""
    status: str = "disabled"
    percentage: float = 0.0
    allow: bool = True
    user_list: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    rollout_version: str = "v1"


class CanaryIn(BaseModel):
    name: str
    version_old: str
    version_new: str
    initial_percentage: float = 5.0
    target_percentage: float = 100.0
    step_percentage: float = 10.0
    step_interval_sec: float = 60.0


class UserListIn(BaseModel):
    user_ids: list[str]


class RolloutIn(BaseModel):
    percentage: float = Field(..., ge=0, le=100)
    rollout_version: str | None = None


# ────────────── 特性开关 API ──────────────


@router.get("/flags")
async def list_flags() -> dict[str, Any]:
    """列出所有特性开关。"""
    manager = get_feature_flag_manager()
    flags = [flag.to_dict() | {"name": flag.name} for flag in manager.list()]
    return {
        "flags": flags,
        "stats": manager.stats(),
    }


@router.post("/flags")
async def register_flag(payload: FeatureFlagIn) -> dict[str, Any]:
    """注册/更新特性开关。"""
    try:
        status_enum = FlagStatus(payload.status)
    except ValueError:
        raise HTTPException(400, f"无效状态: {payload.status}")
    manager = get_feature_flag_manager()
    flag = manager.register(
        payload.name,
        status=status_enum,
        description=payload.description,
        percentage=payload.percentage,
        allow=payload.allow,
        user_list=set(payload.user_list),
        tags=payload.tags,
        rollout_version=payload.rollout_version,
    )
    return flag.to_dict()


@router.get("/flags/{name}")
async def get_flag(name: str) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    flag = manager.get(name)
    if not flag:
        raise HTTPException(404, f"Flag not found: {name}")
    return flag.to_dict()


@router.post("/flags/{name}/enable")
async def enable_flag(name: str) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    ok = manager.enable(name)
    if not ok:
        raise HTTPException(404, f"Flag not found: {name}")
    return {"name": name, "status": "enabled"}


@router.post("/flags/{name}/disable")
async def disable_flag(name: str, hard: bool = Query(False)) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    ok = manager.disable(name, hard=hard)
    if not ok:
        raise HTTPException(404, f"Flag not found: {name}")
    return {"name": name, "status": "disabled_hard" if hard else "disabled"}


@router.post("/flags/{name}/rollout")
async def rollout_flag(name: str, payload: RolloutIn) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    ok = manager.rollout(
        name, payload.percentage, rollout_version=payload.rollout_version,
    )
    if not ok:
        raise HTTPException(404, f"Flag not found: {name}")
    flag = manager.get(name)
    return flag.to_dict() if flag else {}


@router.post("/flags/{name}/users/add")
async def add_flag_users(name: str, payload: UserListIn) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    added = manager.add_users(name, payload.user_ids)
    return {"name": name, "added": added}


@router.post("/flags/{name}/users/remove")
async def remove_flag_users(name: str, payload: UserListIn) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    removed = manager.remove_users(name, payload.user_ids)
    return {"name": name, "removed": removed}


@router.post("/flags/{name}/set-users")
async def set_flag_users(name: str, payload: UserListIn) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    ok = manager.set_user_list(name, payload.user_ids, allow=True)
    if not ok:
        raise HTTPException(404, f"Flag not found: {name}")
    flag = manager.get(name)
    return flag.to_dict() if flag else {}


@router.get("/flags/{name}/evaluate")
async def evaluate_flag(
    name: str, user_id: str = Query(""),
) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    return {
        "name": name,
        "user_id": user_id,
        "enabled": manager.is_enabled(name, user_id),
    }


@router.post("/flags/evaluate-all")
async def evaluate_all_flags(user_id: str = Query("")) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    return {
        "user_id": user_id,
        "flags": manager.evaluate_all(user_id),
    }


# ────────────── 灰度发布 API ──────────────


@router.get("/canary")
async def list_canary() -> dict[str, Any]:
    """列出所有灰度部署。"""
    manager = get_canary_manager()
    deployments = [
        {
            "name": d.name,
            "version_old": d.version_old,
            "version_new": d.version_new,
            "status": d.status.value,
            "current_percentage": d.current_percentage,
            "target_percentage": d.target_percentage,
            "started_at": d.started_at,
            "completed_at": d.completed_at,
            "last_health": d.last_health.__dict__ if d.last_health else None,
        }
        for d in manager.list()
    ]
    return {
        "deployments": deployments,
        "stats": manager.stats(),
    }


@router.post("/canary")
async def create_canary(payload: CanaryIn) -> dict[str, Any]:
    """创建灰度部署。"""
    manager = get_canary_manager()
    deployment = manager.create(
        payload.name,
        version_old=payload.version_old,
        version_new=payload.version_new,
        initial_percentage=payload.initial_percentage,
        target_percentage=payload.target_percentage,
        step_percentage=payload.step_percentage,
        step_interval_sec=payload.step_interval_sec,
    )
    return {
        "name": deployment.name,
        "status": deployment.status.value,
    }


@router.post("/canary/{name}/start")
async def start_canary(name: str) -> dict[str, Any]:
    manager = get_canary_manager()
    ok = await manager.start(name)
    if not ok:
        raise HTTPException(400, f"无法启动灰度: {name}")
    return {"name": name, "status": "running"}


@router.post("/canary/{name}/rollback")
async def rollback_canary(
    name: str, reason: str = Query(""),
) -> dict[str, Any]:
    manager = get_canary_manager()
    ok = await manager.rollback(name, reason=reason)
    if not ok:
        raise HTTPException(404, f"Canary not found: {name}")
    return {"name": name, "status": "rolled_back", "reason": reason}


@router.get("/canary/{name}/check")
async def check_canary(name: str, user_id: str = Query("")) -> dict[str, Any]:
    manager = get_canary_manager()
    in_canary = manager.in_canary(name, user_id)
    deployment = manager.get(name)
    return {
        "name": name,
        "user_id": user_id,
        "in_canary": in_canary,
        "current_percentage": deployment.current_percentage if deployment else 0,
    }


@router.get("/canary/stats")
async def canary_stats() -> dict[str, Any]:
    manager = get_canary_manager()
    return manager.stats()


# ────────────── A/B 测试 (R196-R200) ──────────────


class ABExperimentIn(BaseModel):
    name: str
    variants: list[dict] = Field(default_factory=lambda: [
        {"name": "control", "weight": 1.0},
        {"name": "treatment", "weight": 1.0},
    ])
    description: str = ""


class ConversionIn(BaseModel):
    user_id: str
    variant: str | None = None
    revenue: float = 0.0


@router.get("/ab")
async def list_experiments() -> dict[str, Any]:
    """列出所有 A/B 实验。"""
    manager = get_ab_test_manager()
    return {
        "experiments": [
            {
                "name": e.name,
                "status": e.status.value,
                "variants": [v.name for v in e.variants],
                "started_at": e.started_at,
                "ended_at": e.ended_at,
            }
            for e in manager.list()
        ],
    }


@router.post("/ab")
async def create_experiment(payload: ABExperimentIn) -> dict[str, Any]:
    """创建 A/B 实验。"""
    manager = get_ab_test_manager()
    exp = manager.create(
        payload.name,
        variants=payload.variants,
        description=payload.description,
    )
    return {
        "name": exp.name,
        "variants": [v.name for v in exp.variants],
    }


@router.post("/ab/{name}/start")
async def start_experiment(name: str) -> dict[str, Any]:
    manager = get_ab_test_manager()
    ok = manager.start(name)
    if not ok:
        raise HTTPException(404, f"Experiment not found: {name}")
    return {"name": name, "status": "running"}


@router.post("/ab/{name}/pause")
async def pause_experiment(name: str) -> dict[str, Any]:
    manager = get_ab_test_manager()
    ok = manager.pause(name)
    if not ok:
        raise HTTPException(404, f"Experiment not found: {name}")
    return {"name": name, "status": "paused"}


@router.post("/ab/{name}/complete")
async def complete_experiment(name: str) -> dict[str, Any]:
    manager = get_ab_test_manager()
    ok = manager.complete(name)
    if not ok:
        raise HTTPException(404, f"Experiment not found: {name}")
    return {"name": name, "status": "completed"}


@router.get("/ab/{name}/assign")
async def assign_variant(
    name: str, user_id: str = Query(...),
) -> dict[str, Any]:
    """为用户分配变体(主入口)。"""
    manager = get_ab_test_manager()
    variant = manager.assign(name, user_id)
    if variant is None:
        raise HTTPException(404, f"Experiment not running: {name}")
    return {"name": name, "user_id": user_id, "variant": variant}


@router.post("/ab/{name}/conversion")
async def record_conversion(name: str, payload: ConversionIn) -> dict[str, Any]:
    """记录转化事件。"""
    manager = get_ab_test_manager()
    ok = manager.record(name, payload.user_id, revenue=payload.revenue)
    if not ok:
        raise HTTPException(404, f"Experiment not running: {name}")
    return {"recorded": True}


@router.get("/ab/{name}/stats")
async def get_experiment_stats(name: str) -> dict[str, Any]:
    """获取实验统计。"""
    manager = get_ab_test_manager()
    stats = manager.stats(name)
    if not stats:
        raise HTTPException(404, f"Experiment not found: {name}")
    return stats


@router.get("/ab/{name}/significance")
async def compute_significance(
    name: str,
    variant1: str = Query(..., description="基准变体(对照组)"),
    variant2: str = Query(..., description="对比变体(实验组)"),
) -> dict[str, Any]:
    """计算两变体转化率统计显著性。"""
    manager = get_ab_test_manager()
    exp = manager.get(name)
    if not exp:
        raise HTTPException(404, f"Experiment not found: {name}")
    stats = exp.variant_stats()
    v1 = stats.get(variant1)
    v2 = stats.get(variant2)
    if not v1 or not v2:
        raise HTTPException(404, "变体不存在")
    n1 = v1["exposures"]
    n2 = v2["exposures"]
    p1 = v1["conversion_rate"]
    p2 = v2["conversion_rate"]
    result = z_test_proportions(p1, n1, p2, n2)
    result["variant1"] = variant1
    result["variant2"] = variant2
    return result


@router.get("/ab/all-stats")
async def all_experiments_stats() -> dict[str, Any]:
    """所有实验的总览统计。"""
    manager = get_ab_test_manager()
    return manager.all_stats()
