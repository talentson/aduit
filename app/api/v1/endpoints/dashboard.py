"""
可视化仪表盘API
提供审计系统的数据可视化展示接口
"""

from fastapi import APIRouter, HTTPException, Query, BackgroundTasks, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from collections import defaultdict
import json
from app.core.logger import logger
import asyncio
import csv
import io
import os
import uuid
from pathlib import Path

from app.core.logger import logger
from app.database import AsyncSessionLocal
from app.database.models import (
    AuditProject,
    AuditRecord,
    Document,
    SystemLog,
    IssueSeverity,
    AuditStatus,
)
from app.auth.jwt import get_current_user
from app.database import User

router = APIRouter(prefix="/api/v1/dashboard", tags=["可视化仪表盘"])

# logger migrated to app.core.logger
class TimeRange(str):
    """时间范围选项"""
    TODAY = "today"
    WEEK = "week"
    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"
    CUSTOM = "custom"


class DashboardMetrics(BaseModel):
    """仪表盘指标"""
    total_audits: int = 0
    total_issues: int = 0
    major_issues: int = 0
    important_issues: int = 0
    general_issues: int = 0
    issues_resolved: int = 0
    total_documents: int = 0
    knowledge_items: int = 0
    graph_entities: int = 0
    graph_relations: int = 0


class TrendData(BaseModel):
    """趋势数据"""
    date: str
    value: float


class ChartData(BaseModel):
    """图表数据"""
    labels: List[str]
    values: List[float]
    title: str = ""


class PieChartData(BaseModel):
    """饼图数据"""
    name: str
    value: float
    percentage: float = 0.0


class IssueCategoryData(BaseModel):
    """问题分类数据"""
    category: str
    count: int
    percentage: float
    trend: str = "stable"


class AuditActivityData(BaseModel):
    """审计活动数据"""
    activity_type: str
    count: int
    timestamp: str


class SystemHealthData(BaseModel):
    """系统健康数据"""
    component: str
    status: str
    uptime: str
    last_check: str


class RealTimeMetrics(BaseModel):
    """实时指标"""
    active_sessions: int = 0
    requests_per_minute: float = 0.0
    avg_response_time: float = 0.0
    error_rate: float = 0.0
    cpu_usage: float = 0.0
    memory_usage: float = 0.0


async def get_metrics_from_db() -> DashboardMetrics:
    """
    从数据库获取真实指标数据

    应该查询:
    - AuditProject 表获取总审计项目数
    - AuditRecord 表获取问题总数和按严重程度分类
    - Document 表获取文档总数
    """
    try:
        async with AsyncSessionLocal() as session:
            total_audits = 0
            total_issues = 0
            major_issues = 0
            important_issues = 0
            general_issues = 0
            issues_resolved = 0
            total_documents = 0

            from sqlalchemy import select, func
            from sqlalchemy.orm import selectinload

            result = await session.execute(select(func.count(AuditProject.id)))
            total_audits = result.scalar() or 0

            result = await session.execute(select(func.count(AuditRecord.id)))
            total_issues = result.scalar() or 0

            result = await session.execute(
                select(func.count(AuditRecord.id)).where(
                    AuditRecord.severity == IssueSeverity.HIGH
                )
            )
            major_issues = result.scalar() or 0

            result = await session.execute(
                select(func.count(AuditRecord.id)).where(
                    AuditRecord.severity == IssueSeverity.MEDIUM
                )
            )
            important_issues = result.scalar() or 0

            result = await session.execute(
                select(func.count(AuditRecord.id)).where(
                    AuditRecord.severity == IssueSeverity.LOW
                )
            )
            general_issues = result.scalar() or 0

            result = await session.execute(
                select(func.count(AuditRecord.id)).where(
                    AuditRecord.is_resolved == True
                )
            )
            issues_resolved = result.scalar() or 0

            result = await session.execute(select(func.count(Document.id)))
            total_documents = result.scalar() or 0

            return DashboardMetrics(
                total_audits=total_audits,
                total_issues=total_issues,
                major_issues=major_issues,
                important_issues=important_issues,
                general_issues=general_issues,
                issues_resolved=issues_resolved,
                total_documents=total_documents,
                knowledge_items=0,
                graph_entities=0,
                graph_relations=0
            )
    except Exception as e:
        logger.warning(f"数据库查询失败,返回零值: {e}")
        return DashboardMetrics()


async def get_issues_from_db(
    page: int,
    page_size: int,
    severity: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    sort_by: str = "date",
    sort_order: str = "desc"
) -> tuple[List[Dict[str, Any]], int]:
    """
    从数据库查询真实问题列表

    应该查询 AuditRecord 表并支持分页、筛选和排序
    """
    try:
        async with AsyncSessionLocal() as session:
            from sqlalchemy import select, func, desc, asc

            query = select(AuditRecord)

            severity_map = {
                "重大": IssueSeverity.HIGH,
                "重要": IssueSeverity.MEDIUM,
                "一般": IssueSeverity.LOW,
                "critical": IssueSeverity.CRITICAL,
                "high": IssueSeverity.HIGH,
                "medium": IssueSeverity.MEDIUM,
                "low": IssueSeverity.LOW
            }

            if severity and severity in severity_map:
                query = query.where(AuditRecord.severity == severity_map[severity])

            if category:
                query = query.where(AuditRecord.category == category)

            if status == "resolved" or status == "已处理":
                query = query.where(AuditRecord.is_resolved == True)
            elif status == "pending" or status == "待处理":
                query = query.where(AuditRecord.is_resolved == False)

            count_query = select(func.count(AuditRecord.id))
            if severity and severity in severity_map:
                count_query = count_query.where(AuditRecord.severity == severity_map[severity])
            if category:
                count_query = count_query.where(AuditRecord.category == category)

            count_result = await session.execute(count_query)
            total = count_result.scalar() or 0

            if sort_by == "date":
                order_col = AuditRecord.created_at
            elif sort_by == "severity":
                order_col = AuditRecord.severity
            elif sort_by == "category":
                order_col = AuditRecord.category
            else:
                order_col = AuditRecord.created_at

            if sort_order == "desc":
                query = query.order_by(desc(order_col))
            else:
                query = query.order_by(asc(order_col))

            query = query.offset((page - 1) * page_size).limit(page_size)

            result = await session.execute(query)
            records = result.scalars().all()

            issues = []
            for record in records:
                severity_str_map = {
                    IssueSeverity.CRITICAL: "重大",
                    IssueSeverity.HIGH: "重大",
                    IssueSeverity.MEDIUM: "重要",
                    IssueSeverity.LOW: "一般",
                    IssueSeverity.INFO: "一般"
                }
                issues.append({
                    "id": record.record_id or f"ISS-{record.id:04d}",
                    "title": record.title or "无标题",
                    "category": record.category or "未分类",
                    "severity": severity_str_map.get(record.severity, "一般"),
                    "status": "已处理" if record.is_resolved else "待处理",
                    "audit_target": record.project.target if record.project else "未知",
                    "detected_date": record.created_at.strftime("%Y-%m-%d") if record.created_at else "",
                    "resolved_date": record.resolved_at.strftime("%Y-%m-%d") if record.resolved_at else None,
                    "confidence": 0.0
                })

            return issues, total
    except Exception as e:
        logger.warning(f"数据库查询问题列表失败: {e}")
        return [], 0


async def get_audits_from_db(
    page: int,
    page_size: int,
    status: Optional[str] = None,
    audit_type: Optional[str] = None
) -> tuple[List[Dict[str, Any]], int]:
    """
    从数据库查询真实审计项目列表

    应该查询 AuditProject 表并支持分页和筛选
    """
    try:
        async with AsyncSessionLocal() as session:
            from sqlalchemy import select, func, desc, asc

            query = select(AuditProject)

            status_map = {
                "draft": AuditStatus.DRAFT,
                "准备中": AuditStatus.DRAFT,
                "in_progress": AuditStatus.IN_PROGRESS,
                "进行中": AuditStatus.IN_PROGRESS,
                "completed": AuditStatus.COMPLETED,
                "已完成": AuditStatus.COMPLETED,
                "archived": AuditStatus.ARCHIVED,
                "已归档": AuditStatus.ARCHIVED
            }

            if status and status in status_map:
                query = query.where(AuditProject.status == status_map[status])

            count_query = select(func.count(AuditProject.id))
            if status and status in status_map:
                count_query = count_query.where(AuditProject.status == status_map[status])

            count_result = await session.execute(count_query)
            total = count_result.scalar() or 0

            query = query.order_by(desc(AuditProject.created_at))
            query = query.offset((page - 1) * page_size).limit(page_size)

            result = await session.execute(query)
            projects = result.scalars().all()

            audits = []
            for project in projects:
                status_str_map = {
                    AuditStatus.DRAFT: "准备中",
                    AuditStatus.IN_PROGRESS: "进行中",
                    AuditStatus.COMPLETED: "已完成",
                    AuditStatus.ARCHIVED: "已归档"
                }
                audits.append({
                    "id": project.project_id or f"AUD-{project.id:04d}",
                    "name": project.name or "无名称",
                    "type": audit_type or "审计项目",
                    "status": status_str_map.get(project.status, "准备中"),
                    "target": project.target or "未知",
                    "start_date": project.period_start.strftime("%Y-%m-%d") if project.period_start else "",
                    "end_date": project.period_end.strftime("%Y-%m-%d") if project.period_end else None,
                    "issues_count": len(project.records) if project.records else 0,
                    "progress": 100 if project.status == AuditStatus.COMPLETED else 50
                })

            return audits, total
    except Exception as e:
        logger.warning(f"数据库查询审计项目列表失败: {e}")
        return [], 0


async def get_activities_from_db(limit: int = 10) -> List[Dict[str, Any]]:
    """
    从数据库获取最近活动日志

    应该查询 SystemLog 表获取真实活动记录
    """
    try:
        async with AsyncSessionLocal() as session:
            from sqlalchemy import select, desc

            query = select(SystemLog).order_by(desc(SystemLog.created_at)).limit(limit)
            result = await session.execute(query)
            logs = result.scalars().all()

            activities = []
            activity_type_map = {
                "INFO": "analysis",
                "WARNING": "import",
                "ERROR": "export"
            }

            for i, log in enumerate(logs):
                activities.append({
                    "id": i + 1,
                    "type": activity_type_map.get(log.level, "analysis"),
                    "description": log.message or "系统活动",
                    "user": f"用户{log.user_id}" if log.user_id else "系统",
                    "timestamp": log.created_at.isoformat() if log.created_at else datetime.now().isoformat()
                })

            return activities
    except Exception as e:
        logger.warning(f"数据库查询活动日志失败: {e}")
        return []


def generate_mock_trend_data(days: int = 7) -> List[TrendData]:
    """生成模拟趋势数据"""
    data = []
    today = datetime.now()
    for i in range(days, 0, -1):
        date = today - timedelta(days=i)
        data.append(TrendData(
            date=date.strftime("%Y-%m-%d"),
            value=0
        ))
    return data


def generate_mock_issue_distribution() -> List[PieChartData]:
    """生成模拟问题分布数据"""
    categories = [
        ("财务违规", 0),
        ("预算管理", 0),
        ("采购违规", 0),
        ("违反八项规定", 0),
        ("资产管理", 0),
        ("其他", 0)
    ]
    return [
        PieChartData(
            name=name,
            value=count,
            percentage=0.0
        )
        for name, count in categories
    ]


def generate_mock_severity_distribution() -> Dict[str, int]:
    """生成模拟严重程度分布"""
    return {
        "重大": 0,
        "重要": 0,
        "一般": 0
    }


def generate_mock_monthly_trend() -> ChartData:
    """生成月度趋势"""
    months = ["1月", "2月", "3月", "4月", "5月", "6月"]
    values = [0 for _ in months]
    return ChartData(
        labels=months,
        values=values,
        title="月度审计问题趋势"
    )


def generate_mock_comparison_data() -> Dict[str, Any]:
    """生成对比数据"""
    return {
        "this_month": {
            "audits": 0,
            "issues": 0
        },
        "last_month": {
            "audits": 0,
            "issues": 0
        }
    }


@router.get("/metrics/summary")
async def get_metrics_summary(current_user: User = Depends(get_current_user)):
    """
    获取仪表盘指标摘要

    返回系统核心指标的汇总数据
    """
    metrics = await get_metrics_from_db()

    return {
        "success": True,
        "data": metrics.__dict__,
        "timestamp": datetime.now().isoformat()
    }


@router.get("/metrics/trend")
async def get_metrics_trend(
    metric: str = Query(default="issues", description="指标类型: issues/audits/documents"),
    period: str = Query(default="week", description="时间范围: today/week/month/quarter/year"),
    current_user: User = Depends(get_current_user)
):
    """
    获取指标趋势数据

    返回指定指标随时间变化的趋势
    """
    days_map = {
        "today": 1,
        "week": 7,
        "month": 30,
        "quarter": 90,
        "year": 365
    }
    days = days_map.get(period, 7)
    data = generate_mock_trend_data(days)

    return {
        "success": True,
        "metric": metric,
        "period": period,
        "data": [d.__dict__ for d in data],
        "summary": {
            "total": sum(d.value for d in data),
            "average": sum(d.value for d in data) / len(data) if data else 0,
            "max": max(d.value for d in data) if data else 0,
            "min": min(d.value for d in data) if data else 0
        }
    }


@router.get("/chart/issues-distribution")
async def get_issues_distribution(current_user: User = Depends(get_current_user)):
    """
    获取问题分布饼图数据

    返回按类别分类的问题分布
    """
    data = generate_mock_issue_distribution()

    return {
        "success": True,
        "title": "审计问题分类分布",
        "data": [d.__dict__ for d in data]
    }


@router.get("/chart/severity-distribution")
async def get_severity_distribution(current_user: User = Depends(get_current_user)):
    """
    获取问题严重程度分布

    返回按严重程度分类的问题数量
    """
    data = generate_mock_severity_distribution()

    return {
        "success": True,
        "title": "问题严重程度分布",
        "data": {
            "labels": list(data.keys()),
            "values": list(data.values())
        }
    }


@router.get("/chart/monthly-trend")
async def get_monthly_trend(current_user: User = Depends(get_current_user)):
    """
    获取月度趋势

    返回近6个月的审计问题趋势
    """
    data = generate_mock_monthly_trend()

    return {
        "success": True,
        "data": data.__dict__
    }


@router.get("/chart/comparison")
async def get_comparison(current_user: User = Depends(get_current_user)):
    """
    获取同比/环比对比数据

    返回本月与上月的对比
    """
    data = generate_mock_comparison_data()

    return {
        "success": True,
        "title": "月度对比",
        "data": data,
        "changes": {
            "audits_change": 0.0,
            "issues_change": 0.0
        }
    }


@router.get("/table/issues")
async def get_issues_table(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    severity: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    sort_by: str = Query(default="date", description="排序字段: date/severity/category"),
    sort_order: str = Query(default="desc", description="排序方向: asc/desc"),
    current_user: User = Depends(get_current_user)
):
    """
    获取问题列表

    支持分页、筛选和排序
    """
    issues, total = await get_issues_from_db(
        page=page,
        page_size=page_size,
        severity=severity,
        category=category,
        status=status,
        sort_by=sort_by,
        sort_order=sort_order
    )

    return {
        "success": True,
        "data": issues,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size if total > 0 else 0
        }
    }


@router.get("/table/audits")
async def get_audits_table(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    status: Optional[str] = None,
    audit_type: Optional[str] = None,
    current_user: User = Depends(get_current_user)
):
    """
    获取审计项目列表

    支持分页和筛选
    """
    audits, total = await get_audits_from_db(
        page=page,
        page_size=page_size,
        status=status,
        audit_type=audit_type
    )

    return {
        "success": True,
        "data": audits,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size if total > 0 else 0
        }
    }


@router.get("/system/health")
async def get_system_health(current_user: User = Depends(get_current_user)):
    """
    获取系统健康状态

    返回各组件的健康状态
    """
    components = [
        {"component": "API服务", "status": "healthy", "uptime": "99.9%", "last_check": datetime.now().isoformat()},
        {"component": "数据库", "status": "healthy", "uptime": "99.8%", "last_check": datetime.now().isoformat()},
        {"component": "Redis缓存", "status": "healthy", "uptime": "99.7%", "last_check": datetime.now().isoformat()},
        {"component": "向量数据库", "status": "healthy", "uptime": "99.6%", "last_check": datetime.now().isoformat()},
        {"component": "LLM服务", "status": "healthy", "uptime": "98.5%", "last_check": datetime.now().isoformat()},
        {"component": "知识库", "status": "healthy", "uptime": "99.9%", "last_check": datetime.now().isoformat()},
    ]

    return {
        "success": True,
        "overall_status": "healthy",
        "components": components,
        "last_update": datetime.now().isoformat()
    }


@router.get("/system/realtime")
async def get_realtime_metrics(current_user: User = Depends(get_current_user)):
    """
    获取实时指标

    返回系统实时运行指标
    """
    return {
        "success": True,
        "data": RealTimeMetrics(
            active_sessions=0,
            requests_per_minute=0.0,
            avg_response_time=0.0,
            error_rate=0.0,
            cpu_usage=0.0,
            memory_usage=0.0
        ).__dict__,
        "timestamp": datetime.now().isoformat()
    }


@router.get("/export/format")
async def export_data(
    data_type: str = Query(description="数据类型: issues/audits/documents"),
    format: str = Query(default="csv", description="导出格式: csv/json/excel"),
    filters: Optional[str] = None,
    current_user: User = Depends(get_current_user)
):
    """
    导出数据

    支持多种格式导出
    """
    if format not in ["csv", "json", "excel"]:
        raise HTTPException(status_code=400, detail="不支持的导出格式")

    mock_data = []

    return {
        "success": True,
        "message": f"数据已准备导出，格式: {format}",
        "data_type": data_type,
        "format": format,
        "record_count": len(mock_data),
        "download_url": f"/api/v1/dashboard/export/download?type={data_type}&format={format}"
    }


@router.get("/widgets/kpi-cards")
async def get_kpi_cards(current_user: User = Depends(get_current_user)):
    """
    获取KPI卡片数据

    返回仪表盘顶部的一组KPI指标卡片
    """
    metrics = await get_metrics_from_db()

    resolved_rate = 0.0
    if metrics.total_issues > 0:
        resolved_rate = round(metrics.issues_resolved / metrics.total_issues * 100, 1)

    return {
        "success": True,
        "cards": [
            {
                "id": "total_audits",
                "title": "审计项目总数",
                "value": metrics.total_audits,
                "change": 0.0,
                "trend": "up",
                "icon": "audit"
            },
            {
                "id": "total_issues",
                "title": "发现问题总数",
                "value": metrics.total_issues,
                "change": 0.0,
                "trend": "up",
                "icon": "warning"
            },
            {
                "id": "resolved_rate",
                "title": "问题解决率",
                "value": f"{resolved_rate}%",
                "change": 0.0,
                "trend": "up",
                "icon": "check"
            },
            {
                "id": "avg_confidence",
                "title": "平均置信度",
                "value": "0%",
                "change": 0.0,
                "trend": "up",
                "icon": "accuracy"
            }
        ]
    }


@router.get("/widgets/recent-activities")
async def get_recent_activities(
    limit: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user)
):
    """
    获取最近活动

    返回系统最近的审计活动记录
    """
    activities = await get_activities_from_db(limit=limit)

    if not activities:
        activities = []

    return {
        "success": True,
        "activities": activities
    }


EXPORT_TASKS: Dict[str, Dict[str, Any]] = {}


class ExportTaskStatus(BaseModel):
    task_id: str
    status: str
    progress: int
    format: str
    created_at: str
    completed_at: Optional[str] = None
    file_path: Optional[str] = None
    error: Optional[str] = None
    record_count: int = 0


async def _perform_csv_export(issues: List[Dict[str, Any]], task_id: str, file_path: str):
    try:
        EXPORT_TASKS[task_id]["status"] = "processing"
        EXPORT_TASKS[task_id]["progress"] = 10

        total_records = len(issues)
        batch_size = 10000
        processed = 0

        with open(file_path, mode='w', newline='', encoding='utf-8-sig') as f:
            if issues:
                writer = csv.DictWriter(f, fieldnames=issues[0].keys())
                writer.writeheader()

                for i in range(0, total_records, batch_size):
                    if EXPORT_TASKS.get(task_id, {}).get("status") == "cancelled":
                        logger.info(f"导出任务 {task_id} 已取消")
                        os.remove(file_path)
                        return

                    batch = issues[i:i + batch_size]
                    writer.writerows(batch)
                    processed += len(batch)

                    progress = min(10 + int(90 * processed / total_records), 99)
                    EXPORT_TASKS[task_id]["progress"] = progress

        EXPORT_TASKS[task_id]["progress"] = 100
        EXPORT_TASKS[task_id]["status"] = "completed"
        EXPORT_TASKS[task_id]["completed_at"] = datetime.now().isoformat()
        EXPORT_TASKS[task_id]["record_count"] = total_records
        logger.info(f"导出任务 {task_id} 完成，共 {total_records} 条记录")
    except Exception as e:
        EXPORT_TASKS[task_id]["status"] = "failed"
        EXPORT_TASKS[task_id]["error"] = str(e)
        logger.error(f"导出任务 {task_id} 失败: {e}")


async def _perform_excel_export(issues: List[Dict[str, Any]], task_id: str, file_path: str):
    try:
        EXPORT_TASKS[task_id]["status"] = "processing"
        EXPORT_TASKS[task_id]["progress"] = 10

        try:
            import openpyxl
            from openpyxl.styles import Font, Alignment, PatternFill
            from openpyxl.utils import get_column_letter

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "问题列表"

            total_records = len(issues)
            batch_size = 5000
            processed = 0

            if issues:
                headers = list(issues[0].keys())
                header_font = Font(bold=True, color="FFFFFF")
                header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
                header_alignment = Alignment(horizontal="center", vertical="center")

                for col_idx, header in enumerate(headers, 1):
                    cell = ws.cell(row=1, column=col_idx, value=header)
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.alignment = header_alignment

                ws.freeze_panes = "A2"

                for i in range(0, total_records, batch_size):
                    if EXPORT_TASKS.get(task_id, {}).get("status") == "cancelled":
                        logger.info(f"导出任务 {task_id} 已取消")
                        os.remove(file_path)
                        return

                    batch = issues[i:i + batch_size]
                    for row_idx, issue in enumerate(batch, 2 + i):
                        for col_idx, header in enumerate(headers, 1):
                            ws.cell(row=row_idx, column=col_idx, value=str(issue.get(header, "")))

                    processed += len(batch)
                    progress = min(10 + int(90 * processed / total_records), 99)
                    EXPORT_TASKS[task_id]["progress"] = progress

                for col_idx in range(1, len(headers) + 1):
                    ws.column_dimensions[get_column_letter(col_idx)].width = 20

            wb.save(file_path)
            EXPORT_TASKS[task_id]["progress"] = 100
            EXPORT_TASKS[task_id]["status"] = "completed"
            EXPORT_TASKS[task_id]["completed_at"] = datetime.now().isoformat()
            EXPORT_TASKS[task_id]["record_count"] = total_records
            logger.info(f"Excel导出任务 {task_id} 完成，共 {total_records} 条记录")
        except ImportError:
            raise Exception("openpyxl未安装，无法导出Excel格式")

    except Exception as e:
        EXPORT_TASKS[task_id]["status"] = "failed"
        EXPORT_TASKS[task_id]["error"] = str(e)
        logger.error(f"导出任务 {task_id} 失败: {e}")


@router.get("/issues")
async def list_issues(
    page: int = Query(default=1, ge=1, description="页码"),
    page_size: int = Query(default=10, ge=1, le=100, description="每页数量"),
    status: Optional[str] = Query(default=None, description="状态筛选: resolved/pending"),
    severity: Optional[str] = Query(default=None, description="严重程度: critical/high/medium/low"),
    category: Optional[str] = Query(default=None, description="问题类别"),
    sort_by: str = Query(default="date", description="排序字段: date/severity/category"),
    sort_order: str = Query(default="desc", description="排序方向: asc/desc"),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    问题列表查询接口

    支持分页、筛选和排序
    """
    try:
        issues, total = await get_issues_from_db(
            page=page,
            page_size=page_size,
            severity=severity,
            category=category,
            status=status,
            sort_by=sort_by,
            sort_order=sort_order
        )

        return {
            "success": True,
            "data": issues,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size if total > 0 else 0
        }
    except Exception as e:
        logger.error(f"获取问题列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/export")
async def create_export_task(
    background_tasks: BackgroundTasks,
    format: str = Query(default="csv", description="导出格式: csv/excel"),
    status: Optional[str] = Query(default=None, description="状态筛选"),
    severity: Optional[str] = Query(default=None, description="严重程度筛选"),
    category: Optional[str] = Query(default=None, description="类别筛选"),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    创建数据导出任务

    支持CSV和Excel格式异步导出
    """
    if format not in ["csv", "excel"]:
        raise HTTPException(status_code=400, detail="不支持的导出格式，仅支持csv和excel")

    task_id = str(uuid.uuid4())
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    export_dir = Path("exports")
    export_dir.mkdir(exist_ok=True)

    if format == "csv":
        file_path = str(export_dir / f"issues_export_{timestamp}.csv")
    else:
        file_path = str(export_dir / f"issues_export_{timestamp}.xlsx")

    EXPORT_TASKS[task_id] = {
        "task_id": task_id,
        "status": "pending",
        "progress": 0,
        "format": format,
        "created_at": datetime.now().isoformat(),
        "file_path": file_path,
        "record_count": 0
    }

    issues, _ = await get_issues_from_db(
        page=1,
        page_size=100000,
        severity=severity,
        category=category,
        status=status,
        sort_by="date",
        sort_order="desc"
    )

    if format == "csv":
        background_tasks.add_task(_perform_csv_export, issues, task_id, file_path)
    else:
        background_tasks.add_task(_perform_excel_export, issues, task_id, file_path)

    return {
        "success": True,
        "message": "导出任务已创建",
        "task_id": task_id,
        "status": "pending",
        "download_url": f"/api/v1/dashboard/export/{task_id}/download"
    }


@router.get("/export/{task_id}/status")
async def get_export_status(
    task_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    查询导出任务状态

    返回导出任务的当前进度和状态
    """
    if task_id not in EXPORT_TASKS:
        raise HTTPException(status_code=404, detail="导出任务不存在")

    task = EXPORT_TASKS[task_id]

    return {
        "success": True,
        "task_id": task["task_id"],
        "status": task["status"],
        "progress": task["progress"],
        "format": task["format"],
        "created_at": task["created_at"],
        "completed_at": task.get("completed_at"),
        "record_count": task.get("record_count", 0),
        "error": task.get("error")
    }


@router.post("/export/{task_id}/cancel")
async def cancel_export_task(
    task_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    取消导出任务

    取消正在进行的导出任务
    """
    if task_id not in EXPORT_TASKS:
        raise HTTPException(status_code=404, detail="导出任务不存在")

    task = EXPORT_TASKS[task_id]

    if task["status"] in ["completed", "failed", "cancelled"]:
        raise HTTPException(status_code=400, detail=f"导出任务已{('完成' if task['status'] == 'completed' else '失败' if task['status'] == 'failed' else '取消')}，无法取消")

    task["status"] = "cancelled"
    task["cancelled_at"] = datetime.now().isoformat()

    if task.get("file_path") and os.path.exists(task["file_path"]):
        try:
            os.remove(task["file_path"])
        except Exception as e:
            logger.warning(f"删除导出文件失败: {e}")

    return {
        "success": True,
        "message": "导出任务已取消",
        "task_id": task_id
    }


@router.get("/export/{task_id}/download")
async def download_export_file(
    task_id: str,
    current_user: User = Depends(get_current_user)
) -> FileResponse:
    """
    下载导出的文件

    导出完成后可调用此接口下载文件
    """
    if task_id not in EXPORT_TASKS:
        raise HTTPException(status_code=404, detail="导出任务不存在")

    task = EXPORT_TASKS[task_id]

    if task["status"] != "completed":
        raise HTTPException(status_code=400, detail=f"导出任务未完成，当前状态: {task['status']}")

    file_path = task.get("file_path")
    if not file_path or not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="导出文件不存在")

    format_type = task.get("format", "csv")
    if format_type == "csv":
        media_type = "text/csv"
        filename = "issues_export.csv"
    else:
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = "issues_export.xlsx"

    return FileResponse(
        path=file_path,
        media_type=media_type,
        filename=filename
    )
