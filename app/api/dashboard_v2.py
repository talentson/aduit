"""R141-R150: 综合指标仪表盘 — 单一端点暴露系统全部运行指标。

供:
  - 运维监控(Grafana / Prometheus 自定义 exporter)
  - 健康检查
  - 性能调优参考
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.api.response import api_success
from app.core.audit_log import get_audit_logger
from app.core.config import get_settings
from app.core.container import get_container
from app.core.profiling import (
    get_module_sizes,
    take_memory_snapshot,
)
from app.core.logging import get_logger
from app.infrastructure.cache import get_cache
from app.services.ai_enhance import get_prompt_cache

logger = get_logger("audit.dashboard")
router = APIRouter(tags=["内部仪表盘"])


@router.get("/overview", response_model=None)
async def overview(user: dict = Depends(get_current_user)):
    """R141: 系统综合指标 — 单次请求获取所有关键数据。"""
    settings = get_settings()
    container = get_container()

    # 内存
    mem = take_memory_snapshot().to_dict()

    # 缓存
    cache = get_cache()
    cache_stats = cache.stats()

    # Prompt 缓存
    prompt_cache_stats = get_prompt_cache().stats()

    # 审计
    audit_stats = get_audit_logger().stats()

    # 容器
    services = container.list() if hasattr(container, "list") else []

    return api_success(data={
        "uptime": {
            "version": settings.version,
            "env": settings.environment,
            "db": settings.database_url.split("+")[0],
        },
        "memory": mem,
        "cache": cache_stats,
        "prompt_cache": prompt_cache_stats,
        "audit_log": audit_stats,
        "services": services,
        "timestamp": time.time(),
    })


@router.get("/modules", response_model=None)
async def modules(user: dict = Depends(get_current_user)):
    """R142: 模块大小 Top 20(诊断 bundle 体积)。"""
    return api_success(data={"modules": get_module_sizes()})


@router.get("/health-deep", response_model=None)
async def health_deep(user: dict = Depends(get_current_user)):
    """R143: 深度健康检查 — 逐个组件检测。"""
    results: dict = {}
    overall = "ok"

    # 缓存
    try:
        cache = get_cache()
        await cache.set("__health__", "ok", ttl=10)
        v = await cache.get("__health__")
        results["cache"] = {"ok": v == "ok", "stats": cache.stats()}
    except Exception as e:
        results["cache"] = {"ok": False, "error": str(e)}
        overall = "degraded"

    # 数据库
    try:
        db = get_container().database()
        health = await db.health()
        results["database"] = health
        if health.get("status") != "connected":
            overall = "degraded"
    except Exception as e:
        results["database"] = {"ok": False, "error": str(e)}
        overall = "degraded"

    # 内存
    mem = take_memory_snapshot()
    results["memory"] = mem.to_dict()

    return api_success(data={
        "overall": overall,
        "checks": results,
        "timestamp": time.time(),
    })


__all__ = ["router"]
