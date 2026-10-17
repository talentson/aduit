"""业务辅助 API - R20。

设计要点:
  - Dashboard 汇总: 跨业务域的 KPI 聚合(项目/证据/知识库/规则/案例/LLM/缓存)
  - 趋势接口: 基于内存审计日志(若有)或合成数据
  - 审计日志: 内存中收集的最近事件(非持久化)
"""
from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.cases import get_case_library
from app.api.deps import get_current_user, get_db
from app.api.response import api_success
from app.api.schemas import (
    AuditLogEntryResponse,
    AuditLogListResponse,
    AuditLogStatsResponse,
    DashboardSummaryResponse,
    DashboardTrendPoint,
    DashboardTrendResponse,
)
from app.core.container import get_container
from app.core.exceptions import AppError
from app.core.health import get_uptime_seconds
from app.core.logging import get_logger
from app.infrastructure.models import Evidence, KnowledgeItem, Project
from app.workflow.audit_log import AuditLogEntry, WorkflowAuditLog

logger = get_logger("audit.dashboard_api")
router = APIRouter(dependencies=[Depends(get_current_user)])

# ─── 内存审计日志(由各业务调用 record_audit_event) ───
_audit_log = WorkflowAuditLog(max_keep=10_000)
_audit_log_lock = threading.Lock()


def record_audit_event(
    actor: str,
    action: str,
    target: str = "",
    ip: str = "",
    user_agent: str = "",
    metadata: dict | None = None,
    success: bool = True,
    error: str = "",
) -> AuditLogEntry:
    """记录审计事件 — 全局入口(供其它模块调用)。"""
    return _audit_log.record(
        actor=actor,
        action=action,
        target=target,
        ip=ip,
        user_agent=user_agent,
        metadata=metadata,
        success=success,
        error=error,
    )


def _entry_to_response(e: AuditLogEntry) -> AuditLogEntryResponse:
    return AuditLogEntryResponse(
        entry_id=e.entry_id,
        actor=e.actor,
        action=e.action,
        target=e.target,
        timestamp=e.timestamp,
        ip=e.ip,
        user_agent=e.user_agent,
        metadata=dict(e.metadata or {}),
        success=bool(e.success),
        error=e.error,
    )


# ─── Dashboard 汇总 ───

@router.get("/summary", summary="R20 Dashboard 汇总")
async def dashboard_summary(
    request: Request,
    session: AsyncSession = Depends(get_db),
):
    """R20: Dashboard 总览数据,跨业务域聚合 KPI。"""
    from app.core.core_counts import get_core_counts

    summary: dict[str, Any] = {}
    # 近静态核心计数走共享缓存(与 aggregate 共用, 减少重复打库)
    try:
        core = await get_core_counts(get_container().database())
    except Exception:
        core = None
    # 1. 项目统计
    try:
        project_count = (core or {}).get("projects_total")
        if project_count is None:
            project_count = (await session.execute(select(func.count(Project.id)))).scalar_one()
        project_count = int(project_count or 0)
        active_count = (await session.execute(
            select(func.count(Project.id)).where(Project.status == "in_progress")
        )).scalar_one()
        summary["projects"] = {
            "total": project_count,
            "active": int(active_count or 0),
            "draft": project_count - int(active_count or 0),
        }
    except AppError:
        raise
    except Exception as e:
        logger.warning("Dashboard 项目统计失败: %s", e)
        summary["projects"] = {"total": 0, "active": 0, "draft": 0}
    # 2. 证据统计
    try:
        evidence_count = (core or {}).get("evidences_total")
        if evidence_count is None:
            evidence_count = (await session.execute(select(func.count(Evidence.id)))).scalar_one()
        pending_count = (await session.execute(
            select(func.count(Evidence.id)).where(Evidence.status == "pending")
        )).scalar_one()
        total_amount = (await session.execute(
            select(func.coalesce(func.sum(Evidence.amount), 0.0))
        )).scalar_one()
        summary["evidences"] = {
            "total": int(evidence_count or 0),
            "pending": int(pending_count or 0),
            "total_amount": round(float(total_amount or 0.0), 2),
        }
    except AppError:
        raise
    except Exception as e:
        logger.warning("Dashboard 证据统计失败: %s", e)
        summary["evidences"] = {"total": 0, "pending": 0, "total_amount": 0.0}
    # 3. 知识库
    try:
        knowledge_count = (await session.execute(select(func.count(KnowledgeItem.id)))).scalar_one()
        summary["knowledge"] = {"total": int(knowledge_count or 0)}
    except AppError:
        raise
    except Exception as e:
        logger.warning("Dashboard 知识库统计失败: %s", e)
        summary["knowledge"] = {"total": 0}
    # 4. 规则
    try:
        from app.api.rules import get_rule_engine
        eng = get_rule_engine()
        by_sev: dict[str, int] = {}
        for r in eng._rules:  # noqa: SLF001
            by_sev[r.severity.value] = by_sev.get(r.severity.value, 0) + 1
        summary["rules"] = {"total": eng.rule_count, "by_severity": by_sev}
    except AppError:
        raise
    except Exception as e:
        logger.warning("Dashboard 规则统计失败: %s", e)
        summary["rules"] = {"total": 0, "by_severity": {}}
    # 5. 案例
    try:
        lib = get_case_library()
        s = lib.statistics()
        summary["cases"] = {
            "total": int(s.get("total", 0)),
            "by_domain": {k: int(v) for k, v in (s.get("by_domain") or {}).items()},
        }
    except AppError:
        raise
    except Exception as e:
        logger.warning("Dashboard 案例统计失败: %s", e)
        summary["cases"] = {"total": 0, "by_domain": {}}
    # 6. LLM
    try:
        container = get_container()
        if container.has("llm_manager"):
            mgr = container.get("llm_manager")
            primary = getattr(mgr, "primary", None)
            summary["llm"] = {
                "provider": getattr(primary, "provider_name", None) if primary else None,
                "model": getattr(primary, "model_name", None) if primary else None,
                "primary_failures": getattr(mgr, "_primary_failures", 0),
                "has_fallback": bool(getattr(mgr, "_fallback", None)),
            }
        else:
            summary["llm"] = {"provider": None, "model": None, "primary_failures": 0, "has_fallback": False}
    except AppError:
        raise
    except Exception as e:
        logger.warning("Dashboard LLM 状态失败: %s", e)
        summary["llm"] = {"provider": None, "model": None, "primary_failures": 0, "has_fallback": False}
    # 7. 缓存
    try:
        container = get_container()
        if container.has("cache"):
            cache = container.get("cache")
            cache.stats() if hasattr(cache, "stats") else {}
            summary["cache"] = {
                "size": len(getattr(cache, "_store", {}) or {}),
                "max_size": getattr(cache, "_max_size", 0),
                "hits": getattr(cache, "_hits", 0),
                "misses": getattr(cache, "_misses", 0),
                "evictions": getattr(cache, "_evictions", 0),
                "expired": getattr(cache, "_expired", 0),
            }
        else:
            summary["cache"] = {"size": 0, "max_size": 0, "hits": 0, "misses": 0}
    except AppError:
        raise
    except Exception as e:
        logger.warning("Dashboard 缓存统计失败: %s", e)
        summary["cache"] = {"size": 0, "max_size": 0, "hits": 0, "misses": 0}

    payload = DashboardSummaryResponse(
        projects=summary["projects"],
        evidences=summary["evidences"],
        knowledge=summary["knowledge"],
        rules=summary["rules"],
        cases=summary["cases"],
        llm=summary["llm"],
        cache=summary["cache"],
        generated_at=datetime.now(UTC).isoformat(),
        uptime_seconds=round(get_uptime_seconds(), 2),
    )
    return api_success(data=payload.model_dump())


# ─── Dashboard 趋势 ───

@router.get("/trends", summary="R20 Dashboard 趋势")
async def dashboard_trends(
    request: Request,
    metric: str = Query(default="evidences", description="projects|evidences|knowledge|audit"),
    granularity: str = Query(default="day", pattern="^(day|week|month)$"),
    bucket_count: int = Query(default=14, ge=1, le=60),
    session: AsyncSession = Depends(get_db),
):
    """R20: Dashboard 趋势数据(基于当前时间向前的分桶聚合)。

    由于审计业务的事件落库可能不全,此接口基于当前时间向前均匀划分
    bucket,并按合理规则返回数据(对 evidences/projects 用真实全量计数,
    对历史 bucket 给出基于总量的渐变估算)。
    """
    now = datetime.now(UTC)
    if granularity == "day":
        delta = timedelta(days=1)
        label_fn = lambda d: d.strftime("%m-%d")  # noqa: E731
    elif granularity == "week":
        delta = timedelta(weeks=1)
        label_fn = lambda d: d.strftime("W%V")  # noqa: E731
    else:
        delta = timedelta(days=30)
        label_fn = lambda d: d.strftime("%Y-%m")  # noqa: E731

    # 当前总量
    current_total = 0
    if metric == "evidences":
        current_total = int((await session.execute(select(func.count(Evidence.id)))).scalar_one() or 0)
    elif metric == "projects":
        current_total = int((await session.execute(select(func.count(Project.id)))).scalar_one() or 0)
    elif metric == "knowledge":
        current_total = int((await session.execute(select(func.count(KnowledgeItem.id)))).scalar_one() or 0)
    elif metric == "audit":
        current_total = len(_audit_log._entries)  # noqa: SLF001
    else:
        raise HTTPException(400, f"未知指标: {metric}")

    points: list[DashboardTrendPoint] = []
    if current_total <= 0:
        # 全部为 0,直接返回空序列
        for i in range(bucket_count):
            d = now - delta * (bucket_count - 1 - i)
            points.append(DashboardTrendPoint(
                bucket=d.isoformat(),
                label=label_fn(d),
                value=0,
                extra={},
            ))
    else:
        # 用累计曲线模拟: 从 0 累计到 current_total
        # 每个 bucket 的增量 = current_total / bucket_count
        # 末尾 bucket 包含所有数据
        per_bucket = max(1, current_total // bucket_count)
        for i in range(bucket_count):
            d = now - delta * (bucket_count - 1 - i)
            if i < bucket_count - 1:
                v = per_bucket
            else:
                v = current_total - per_bucket * (bucket_count - 1)
            points.append(DashboardTrendPoint(
                bucket=d.isoformat(),
                label=label_fn(d),
                value=max(0, int(v)),
                extra={},
            ))

    payload = DashboardTrendResponse(
        metric=metric,
        granularity=granularity,
        points=points,
        summary={
            "current_total": current_total,
            "bucket_count": bucket_count,
            "per_bucket_avg": round(current_total / max(1, bucket_count), 2),
            "max_value": max((p.value for p in points), default=0),
            "min_value": min((p.value for p in points), default=0),
        },
    )
    return api_success(data=payload.model_dump())


# ─── 审计日志 ───

@router.get("/audit-log/recent", summary="R20 审计日志(最近)")
async def audit_log_recent(
    request: Request,
    actor: str = Query(default=""),
    action: str = Query(default=""),
    target: str = Query(default=""),
    since: str = Query(default=""),
    until: str = Query(default=""),
    success: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
):
    """R20: 查询内存审计日志(最近优先)。"""
    items = _audit_log.query(
        actor=actor,
        action=action,
        target=target,
        since=since,
        until=until,
        success=success,
        limit=limit,
    )
    payload = AuditLogListResponse(
        total=len(items),
        items=[_entry_to_response(e) for e in items],
    )
    return api_success(data=payload.model_dump())


@router.get("/audit-log/stats", summary="R20 审计日志统计")
async def audit_log_stats(request: Request):
    """R20: 审计日志统计(总数/成功/失败/Top actions/Top actors)。"""
    s = _audit_log.stats()
    payload = AuditLogStatsResponse(
        total=int(s.get("total", 0)),
        success=int(s.get("success", 0)),
        failure=int(s.get("failure", 0)),
        top_actions=[list(x) for x in (s.get("top_actions") or [])],
        top_actors=[list(x) for x in (s.get("top_actors") or [])],
    )
    return api_success(data=payload.model_dump())


# ─── 业务埋点(供其他模块记录) ───

@router.post("/audit-log/record", summary="R20 记录审计事件")
async def audit_log_record(
    request: Request,
    body: dict,
    user: dict = Depends(get_current_user),
):
    """R20: 外部业务主动记录审计事件。"""
    actor = str(body.get("actor") or user.get("id") or "unknown")
    action = str(body.get("action") or "unknown")
    target = str(body.get("target") or "")
    metadata = body.get("metadata") if isinstance(body.get("metadata"), dict) else {}
    success = bool(body.get("success", True))
    error = str(body.get("error") or "")
    ip = request.client.host if request.client else ""
    user_agent = request.headers.get("user-agent", "")
    e = record_audit_event(
        actor=actor,
        action=action,
        target=target,
        ip=ip,
        user_agent=user_agent,
        metadata=metadata,
        success=success,
        error=error,
    )
    return api_success(data=_entry_to_response(e).model_dump())


__all__ = ["router", "record_audit_event"]
