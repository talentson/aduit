"""R184: 前端聚合 API - 一次请求获取多个资源。

为前端 SPA 设计:
  - 仪表盘数据(项目数 / 知识库 / AI 调用等)
  - 报告生成状态
  - 用户偏好

减少前端多次请求,提升首屏性能。
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.deps import get_current_user, get_current_user_optional
from app.api.response import api_success
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.infrastructure.cache import get_cache

logger = get_logger("audit.aggregate")

router = APIRouter(tags=["聚合 API"])


# ────────────── Schemas ──────────────


class DashboardData(BaseModel):
    """仪表盘聚合数据。"""

    metrics: dict[str, Any]
    recent_projects: list[dict[str, Any]]
    recent_knowledge: list[dict[str, Any]]
    ai_stats: dict[str, Any]
    system_health: dict[str, Any]
    generated_at: float


# ────────────── 辅助 ──────────────


async def _safe_call(coro, default=None):
    """安全调用,失败返回默认值。"""
    try:
        return await coro
    except AppError:
        raise
    except Exception as e:
        logger.warning(f"聚合子调用失败: {e}")
        return default


# ────────────── 端点 ──────────────


# 不要给这个端点声明 response_model=DashboardData，也不要把返回注解写成
# -> DashboardData：本函数返回的是统一信封 {code,message,data}（与 api_success
# 及前端 client.ts 的解包逻辑一致），而 FastAPI 会用 response_model/返回注解去
# 校验**实际返回值**，于是每次调用都抛 ResponseValidationError → 稳定 500。
# 全仓扫描 (app/api/*.py 共 6 处 response_model 声明) 只有这一处与信封冲突，
# 且此前没有任何测试覆盖该端点，所以一直没被发现。
# 真实的 payload 形状仍以 DashboardData 为文档，见下方构造处。
@router.get("/dashboard")
async def get_dashboard(
    user: dict | None = Depends(get_current_user_optional),
) -> dict[str, Any]:
    """仪表盘数据聚合(并发获取多源数据)。"""
    from app.core.container import get_container
    container = get_container()
    db = container.database()

    async def fetch_metrics():
        """获取核心指标统计（共享缓存 + 并行计数）。"""
        try:
            from app.core.core_counts import get_core_counts

            return await get_core_counts(db)
        except AppError:
            raise
        except Exception as e:
            logger.warning(f"metrics fetch failed: {e}")
            return {
                "projects_total": 0,
                "knowledge_total": 0,
                "evidences_total": 0,
                "reports_total": 0,
            }

    async def fetch_recent_projects():
        """获取最近的审计项目。"""
        try:
            from sqlalchemy import desc, select

            from app.infrastructure.models import Project
            async with db.session() as session:
                result = await session.execute(
                    select(Project)
                    .order_by(desc(Project.created_at))
                    .limit(5)
                )
                projects = result.scalars().all()
            return [
                {
                    "id": str(p.id),
                    "name": p.name,
                    "status": p.status,
                    "description": p.description,
                    "created_at": p.created_at.isoformat() if p.created_at else None,
                }
                for p in projects
            ]
        except AppError:
            raise
        except Exception as e:
            logger.warning(f"recent projects fetch failed: {e}")
            return []

    async def fetch_recent_knowledge():
        """获取最近的知识库条目。"""
        try:
            from sqlalchemy import desc, select

            from app.infrastructure.models import KnowledgeItem
            async with db.session() as session:
                result = await session.execute(
                    select(KnowledgeItem)
                    .order_by(desc(KnowledgeItem.created_at))
                    .limit(5)
                )
                items = result.scalars().all()
            return [
                {
                    "id": str(item.id),
                    "title": item.title,
                    "category": item.category,
                    "created_at": item.created_at.isoformat() if item.created_at else None,
                }
                for item in items
            ]
        except AppError:
            raise
        except Exception as e:
            logger.warning(f"recent knowledge fetch failed: {e}")
            return []

    async def fetch_ai_stats():
        """获取 AI 使用统计。"""
        try:
            llm = container.llm_manager()
            stats = getattr(llm, "get_stats", lambda: {})()
            return {
                "total_calls": stats.get("total_calls", 0),
                "avg_latency_ms": stats.get("avg_latency_ms", 0),
                "cache_hits": stats.get("cache_hits", 0),
            }
        except AppError:
            raise
        except Exception as e:
            logger.warning(f"ai stats fetch failed: {e}")
            return {
                "total_calls": 0,
                "avg_latency_ms": 0,
                "cache_hits": 0,
            }

    async def fetch_health():
        """获取系统健康状态。"""
        try:
            from app.core.health import HealthChecker
            checker = HealthChecker()
            report = await checker.collect_full()
            return report.to_dict()
        except AppError:
            raise
        except Exception as e:
            logger.warning(f"health check failed: {e}")
            return {"status": "unknown"}

    # 并发执行
    metrics, projects, knowledge, ai, health = await asyncio.gather(
        fetch_metrics(),
        fetch_recent_projects(),
        fetch_recent_knowledge(),
        fetch_ai_stats(),
        fetch_health(),
        return_exceptions=False,
    )
    data = DashboardData(
        metrics=metrics or {},
        recent_projects=projects or [],
        recent_knowledge=knowledge or [],
        ai_stats=ai or {},
        system_health=health or {},
        generated_at=time.time(),
    )
    return api_success(data=data.model_dump())


@router.get("/health-summary")
async def health_summary(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    """系统健康摘要(轻量版,适合前端轮询)。"""
    return {
        "status": "ok",
        "timestamp": time.time(),
        "version": "7.0.0",
    }


@router.post("/warm-cache")
async def warm_cache(
    user: dict = Depends(get_current_user), keys: list[str] = Query(default_factory=list),
) -> dict[str, Any]:
    """预热缓存。"""
    get_cache()
    warmed = 0
    for _k in keys:
        # 占位:实际应由调用方提供 loader
        warmed += 1
    return {"warmed": warmed, "total": len(keys)}
