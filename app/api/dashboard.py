"""业务辅助 API - R20。

设计要点:
  - Dashboard 汇总: 跨业务域的 KPI 聚合(项目/证据/知识库/规则/案例/LLM/缓存)
  - 趋势接口: 按 `created_at`（`audit` 用内存日志的时间戳）真实分桶，各桶之和恒等于总量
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


def _to_utc(value: Any) -> datetime | None:
    """把"一个时间点"归一成 aware UTC。

    不是洁癖：同一张表里 `created_at` 与 `updated_at` 实测回来过两种脸
    （`2026-10-30T03:17:21.739235` 与 `2026-10-30T03:17:21.757756+00:00` —— 前者 naive），
    而内存审计日志的 `timestamp` 是 ISO 字符串（`app/workflow/audit_log.py:21`）。
    naive 与 aware 直接比会在 Python 里抛 `TypeError`，字符串比又会把带时区后缀的排在后面。
    归一不了的一律返回 None，由调用方**如实计入 `unplaced`**，不许静默丢。
    """
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _spread_into_buckets(stamps: list[datetime], ends: list[datetime]) -> list[int]:
    """按"每桶的上端"分桶。第一桶下端开放，最后一桶上端开放 ⇒ 任何时间点都必落进某一桶。

    `ends[j]` 就是第 j 桶的**上端**（也就是打给前端的那个日期，`bucket`/`label` 沿用原口径，
    最后一桶的端点是"现在"）。一个时刻归到**第一个上端大于它的桶**；
    全都小于等于它时归最后一桶（未来的时钟差不许凭空丢行）。
    这一处写错过一次：把 `idx` 取成 `i - 1` 之后，"刚刚"的事件会掉进倒数第二桶，
    图上表现为最近一根柱永远空着 —— 由 `tests/test_dashboard_faces.py` 的第一条用例抓到。
    """
    counts = [0] * len(ends)
    last = len(ends) - 1
    for moment in stamps:
        idx = last
        for j in range(len(ends)):
            if moment < ends[j]:
                idx = j
                break
        counts[idx] += 1
    return counts


# ─── Dashboard 趋势 ───

@router.get("/trends", summary="R20 Dashboard 趋势")
async def dashboard_trends(
    request: Request,
    metric: str = Query(default="evidences", description="projects|evidences|knowledge|audit"),
    granularity: str = Query(default="day", pattern="^(day|week|month)$"),
    bucket_count: int = Query(default=14, ge=1, le=60),
    session: AsyncSession = Depends(get_db),
):
    """R20: Dashboard 趋势数据 —— **每一桶是"那一段时间里真正产生了多少条"**。

    2026-10-30 改掉的行为（任务 #35 / 待入册行 N105）：原来这里不查时间，
    把当前总量除成等差数列铺满所有桶（`per_bucket = total // n`，最后一桶给余数），
    而 label/bucket 却是真日期 —— 首页（`Dashboard.tsx`）把它当历史趋势画出来。
    `tests/test_dashboard_faces.py` 在改之前先钉住了那条摊派律，改它的人必须看见它变红。

    口径：桶边界由 `granularity` 从"现在"往回推；第一桶下端开放（"更早的全部"），
    最后一桶上端开放（未来的时钟差也不会凭空丢数据），所以
    **`sum(points.value) + summary.unplaced == summary.current_total`** 恒成立 ——
    这条不变式由测试从 HTTP 面钉住，不靠本段说明自证。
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

    edges = [now - delta * (bucket_count - 1 - i) for i in range(bucket_count)]

    unplaced = 0
    if metric == "audit":
        raw_stamps: list[Any] = [e.timestamp for e in _audit_log._entries]  # noqa: SLF001
    elif metric in ("evidences", "projects", "knowledge"):
        model = {
            "evidences": Evidence,
            "projects": Project,
            "knowledge": KnowledgeItem,
        }[metric]
        raw_stamps = list((await session.execute(select(model.created_at))).scalars().all())
    else:
        raise HTTPException(400, f"未知指标: {metric}")

    stamps: list[datetime] = []
    for raw in raw_stamps:
        moment = _to_utc(raw)
        if moment is None:
            unplaced += 1
        else:
            stamps.append(moment)

    counts = _spread_into_buckets(stamps, edges)
    current_total = len(stamps) + unplaced

    points: list[DashboardTrendPoint] = [
        DashboardTrendPoint(
            bucket=edges[i].isoformat(),
            label=label_fn(edges[i]),
            value=counts[i],
            extra={},
        )
        for i in range(bucket_count)
    ]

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
            "unplaced": unplaced,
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
