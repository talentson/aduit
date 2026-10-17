"""R191-R200: 灰度发布 + 特性开关 + A/B 测试 API 路由。

版本检查与更新提示机制 (2026-06-23):
  - GET /release/check-update: 检查版本更新
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import require_admin
from app.api.response import api_success
from app.core.ab_test import (
    get_ab_test_manager,
    z_test_proportions,
)
from app.core.canary import (
    get_canary_manager,
)
from app.core.config import get_settings
from app.core.feature_flag import (
    FlagStatus,
    get_feature_flag_manager,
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
async def list_flags(admin: dict = Depends(require_admin)) -> dict[str, Any]:
    """列出所有特性开关。"""
    manager = get_feature_flag_manager()
    flags = [flag.to_dict() | {"name": flag.name} for flag in manager.list()]
    return api_success(data={
        "flags": flags,
        "stats": manager.stats(),
    })


@router.post("/flags")
async def register_flag(admin: dict = Depends(require_admin), payload: FeatureFlagIn = ...) -> dict[str, Any]:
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
    return api_success(data=flag.to_dict())


@router.get("/flags/{name}")
async def get_flag(admin: dict = Depends(require_admin), name: str = ...) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    flag = manager.get(name)
    if not flag:
        raise HTTPException(404, f"Flag not found: {name}")
    return api_success(data=flag.to_dict())


@router.post("/flags/{name}/enable")
async def enable_flag(admin: dict = Depends(require_admin), name: str = ...) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    ok = manager.enable(name)
    if not ok:
        raise HTTPException(404, f"Flag not found: {name}")
    return api_success(data={"name": name, "status": "enabled"})


@router.post("/flags/{name}/disable")
async def disable_flag(admin: dict = Depends(require_admin), name: str = ..., hard: bool = Query(False)) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    ok = manager.disable(name, hard=hard)
    if not ok:
        raise HTTPException(404, f"Flag not found: {name}")
    return api_success(data={"name": name, "status": "disabled_hard" if hard else "disabled"})


@router.post("/flags/{name}/rollout")
async def rollout_flag(admin: dict = Depends(require_admin), name: str = ..., payload: RolloutIn = ...) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    ok = manager.rollout(
        name, payload.percentage, rollout_version=payload.rollout_version,
    )
    if not ok:
        raise HTTPException(404, f"Flag not found: {name}")
    flag = manager.get(name)
    return api_success(data=flag.to_dict() if flag else {})


@router.post("/flags/{name}/users/add")
async def add_flag_users(admin: dict = Depends(require_admin), name: str = ..., payload: UserListIn = ...) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    added = manager.add_users(name, payload.user_ids)
    return api_success(data={"name": name, "added": added})


@router.post("/flags/{name}/users/remove")
async def remove_flag_users(admin: dict = Depends(require_admin), name: str = ..., payload: UserListIn = ...) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    removed = manager.remove_users(name, payload.user_ids)
    return api_success(data={"name": name, "removed": removed})


@router.post("/flags/{name}/set-users")
async def set_flag_users(admin: dict = Depends(require_admin), name: str = ..., payload: UserListIn = ...) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    ok = manager.set_user_list(name, payload.user_ids, allow=True)
    if not ok:
        raise HTTPException(404, f"Flag not found: {name}")
    flag = manager.get(name)
    return api_success(data=flag.to_dict() if flag else {})


@router.get("/flags/{name}/evaluate")
async def evaluate_flag(
    admin: dict = Depends(require_admin), name: str = ..., user_id: str = Query(""),
) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    return api_success(data={
        "name": name,
        "user_id": user_id,
        "enabled": manager.is_enabled(name, user_id),
    })


@router.post("/flags/evaluate-all")
async def evaluate_all_flags(admin: dict = Depends(require_admin), user_id: str = Query("")) -> dict[str, Any]:
    manager = get_feature_flag_manager()
    return api_success(data={
        "user_id": user_id,
        "flags": manager.evaluate_all(user_id),
    })


# ────────────── 灰度发布 API ──────────────


@router.get("/canary")
async def list_canary(admin: dict = Depends(require_admin)) -> dict[str, Any]:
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
    return api_success(data={
        "deployments": deployments,
        "stats": manager.stats(),
    })


@router.post("/canary")
async def create_canary(admin: dict = Depends(require_admin), payload: CanaryIn = ...) -> dict[str, Any]:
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
    return api_success(data={
        "name": deployment.name,
        "status": deployment.status.value,
    })


@router.post("/canary/{name}/start")
async def start_canary(admin: dict = Depends(require_admin), name: str = ...) -> dict[str, Any]:
    manager = get_canary_manager()
    ok = await manager.start(name)
    if not ok:
        raise HTTPException(400, f"无法启动灰度: {name}")
    return api_success(data={"name": name, "status": "running"})


@router.post("/canary/{name}/rollback")
async def rollback_canary(
    admin: dict = Depends(require_admin), name: str = ..., reason: str = Query(""),
) -> dict[str, Any]:
    manager = get_canary_manager()
    ok = await manager.rollback(name, reason=reason)
    if not ok:
        raise HTTPException(404, f"Canary not found: {name}")
    return api_success(data={"name": name, "status": "rolled_back", "reason": reason})


@router.get("/canary/{name}/check")
async def check_canary(admin: dict = Depends(require_admin), name: str = ..., user_id: str = Query("")) -> dict[str, Any]:
    manager = get_canary_manager()
    in_canary = manager.in_canary(name, user_id)
    deployment = manager.get(name)
    return api_success(data={
        "name": name,
        "user_id": user_id,
        "in_canary": in_canary,
        "current_percentage": deployment.current_percentage if deployment else 0,
    })


@router.get("/canary/stats")
async def canary_stats(admin: dict = Depends(require_admin)) -> dict[str, Any]:
    manager = get_canary_manager()
    return api_success(data=manager.stats())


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
async def list_experiments(admin: dict = Depends(require_admin)) -> dict[str, Any]:
    """列出所有 A/B 实验。"""
    manager = get_ab_test_manager()
    return api_success(data={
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
    })


@router.post("/ab")
async def create_experiment(admin: dict = Depends(require_admin), payload: ABExperimentIn = ...) -> dict[str, Any]:
    """创建 A/B 实验。"""
    manager = get_ab_test_manager()
    exp = manager.create(
        payload.name,
        variants=payload.variants,
        description=payload.description,
    )
    return api_success(data={
        "name": exp.name,
        "variants": [v.name for v in exp.variants],
    })


@router.post("/ab/{name}/start")
async def start_experiment(admin: dict = Depends(require_admin), name: str = ...) -> dict[str, Any]:
    manager = get_ab_test_manager()
    ok = manager.start(name)
    if not ok:
        raise HTTPException(404, f"Experiment not found: {name}")
    return api_success(data={"name": name, "status": "running"})


@router.post("/ab/{name}/pause")
async def pause_experiment(admin: dict = Depends(require_admin), name: str = ...) -> dict[str, Any]:
    manager = get_ab_test_manager()
    ok = manager.pause(name)
    if not ok:
        raise HTTPException(404, f"Experiment not found: {name}")
    return api_success(data={"name": name, "status": "paused"})


@router.post("/ab/{name}/complete")
async def complete_experiment(admin: dict = Depends(require_admin), name: str = ...) -> dict[str, Any]:
    manager = get_ab_test_manager()
    ok = manager.complete(name)
    if not ok:
        raise HTTPException(404, f"Experiment not found: {name}")
    return api_success(data={"name": name, "status": "completed"})


@router.get("/ab/{name}/assign")
async def assign_variant(
    admin: dict = Depends(require_admin), name: str = ..., user_id: str = Query(...),
) -> dict[str, Any]:
    """为用户分配变体(主入口)。"""
    manager = get_ab_test_manager()
    variant = manager.assign(name, user_id)
    if variant is None:
        raise HTTPException(404, f"Experiment not running: {name}")
    return api_success(data={"name": name, "user_id": user_id, "variant": variant})


@router.post("/ab/{name}/conversion")
async def record_conversion(admin: dict = Depends(require_admin), name: str = ..., payload: ConversionIn = ...) -> dict[str, Any]:
    """记录转化事件。"""
    manager = get_ab_test_manager()
    ok = manager.record(name, payload.user_id, revenue=payload.revenue)
    if not ok:
        raise HTTPException(404, f"Experiment not running: {name}")
    return api_success(data={"recorded": True})


@router.get("/ab/{name}/stats")
async def get_experiment_stats(admin: dict = Depends(require_admin), name: str = ...) -> dict[str, Any]:
    """获取实验统计。"""
    manager = get_ab_test_manager()
    stats = manager.stats(name)
    if not stats:
        raise HTTPException(404, f"Experiment not found: {name}")
    return api_success(data=stats)


@router.get("/ab/{name}/significance")
async def compute_significance(
    admin: dict = Depends(require_admin), name: str = ...,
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
    return api_success(data=result)


@router.get("/ab/all-stats")
async def all_experiments_stats(admin: dict = Depends(require_admin)) -> dict[str, Any]:
    """所有实验的总览统计。"""
    manager = get_ab_test_manager()
    return api_success(data=manager.all_stats())


# ────────────── 版本检查 API ──────────────


def _compare_versions(v1: str, v2: str) -> int:
    """比较两个版本号，返回 -1/0/1。

    v1 < v2: -1
    v1 == v2: 0
    v1 > v2: 1
    """
    def normalize(v: str) -> list[int]:
        parts = []
        for p in v.split("."):
            try:
                parts.append(int(p))
            except ValueError:
                parts.append(0)
        return parts

    p1, p2 = normalize(v1), normalize(v2)
    # 补齐长度
    max_len = max(len(p1), len(p2))
    p1.extend([0] * (max_len - len(p1)))
    p2.extend([0] * (max_len - len(p2)))

    for a, b in zip(p1, p2, strict=False):
        if a < b:
            return -1
        if a > b:
            return 1
    return 0


@router.get("/check-update")
async def check_update(
    current_version: str = Query(..., description="当前客户端版本号"),
) -> dict[str, Any]:
    """检查版本更新。

    返回字段:
      - update_available: 是否有可用更新
      - version: 最新版本号
      - download_url: 下载地址
      - changelog: 更新日志
      - force_update: 是否强制更新
    """
    settings = get_settings()
    latest_version = settings.version

    # 比较版本
    update_available = _compare_versions(current_version, latest_version) < 0

    # 判断是否强制更新 (主版本号不同则强制)
    def get_major(v: str) -> int:
        try:
            return int(v.split(".")[0])
        except (ValueError, IndexError):
            return 0

    force_update = (
        get_major(current_version) < get_major(latest_version)
        if update_available
        else False
    )

    # 构造更新信息
    result = {
        "update_available": update_available,
        "version": latest_version,
        "download_url": f"/releases/audit-{latest_version}.exe" if update_available else None,
        "changelog": (
            f"版本 {latest_version} 更新内容:\n"
            f"- 性能优化与稳定性提升\n"
            f"- 修复已知问题\n"
            f"- 新增功能改进"
            if update_available
            else None
        ),
        "force_update": force_update,
    }

    return api_success(data=result)
