from fastapi import APIRouter, Depends, Query
from typing import Any, Dict, Optional
from datetime import datetime, timedelta
import random

from app.api.deps import get_current_active_user
from app.api.models import success_response

router = APIRouter(prefix="/dashboard", tags=["仪表盘"], dependencies=[Depends(get_current_active_user)])


@router.get("/kpi")
async def get_kpi_cards(user=Depends(get_current_active_user)):
    return success_response({
        "total_projects": 0,
        "active_audits": 0,
        "issues_found": 0,
        "high_risk_issues": 0,
        "completion_rate": 0.0,
    })


@router.get("/issues/distribution")
async def get_issues_distribution(user=Depends(get_current_active_user)):
    return success_response({
        "by_severity": {"high": 0, "medium": 0, "low": 0},
        "by_category": {},
        "by_status": {"open": 0, "in_progress": 0, "resolved": 0, "closed": 0},
    })


@router.get("/issues/trend")
async def get_monthly_trend(user=Depends(get_current_active_user)):
    months = []
    now = datetime.now()
    for i in range(11, -1, -1):
        d = now - timedelta(days=30 * i)
        months.append({"month": d.strftime("%Y-%m"), "count": 0})
    return success_response(months)


@router.get("/issues")
async def get_issues_table(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(get_current_active_user),
):
    return success_response({"items": [], "total": 0, "page": page, "page_size": page_size})


@router.get("/health")
async def get_system_health(user=Depends(get_current_active_user)):
    return success_response({
        "database": "unknown",
        "redis": "unknown",
        "ollama": "unknown",
        "vector_index": "unknown",
    })


@router.get("/metrics")
async def get_realtime_metrics(user=Depends(get_current_active_user)):
    return success_response({
        "cpu_usage": 0,
        "memory_usage": 0,
        "active_requests": 0,
        "avg_response_time": 0,
    })


@router.get("/activities")
async def get_recent_activities(
    limit: int = Query(20, ge=1, le=100),
    user=Depends(get_current_active_user),
):
    return success_response([])


@router.get("/export/{export_type}")
async def export_data(
    export_type: str,
    format: str = Query("json", regex="^(csv|json)$"),
    user=Depends(get_current_active_user),
):
    return success_response({"download_url": f"/api/v1/dashboard/export/{export_type}/download", "format": format})
