from fastapi import APIRouter, UploadFile, File, HTTPException, Query, Depends
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request
from typing import List, Optional
from datetime import datetime
import shutil
from pathlib import Path

from app.bid_review import BidReviewSystem
from app.bid_review.models import CollusionDetectionReport, ComplianceReviewReport
from app.bid_review.models.report_models import (
    ReportType, ReportStatus, RiskLevel
)
from app.api.deps import get_current_active_user
from app.bid_review.core.report_manager import ReportManager
from app.core.rbac import require_permission, Permission
from app.database.config import get_db
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/bid-review", tags=["bid_review"],

    dependencies=[Depends(get_current_active_user)]

)

UPLOAD_DIR = Path("uploads/bid_review")
OUTPUT_DIR = Path("outputs/bid_review")

for d in [UPLOAD_DIR, OUTPUT_DIR]:
    d.mkdir(parents=True, exist_ok=True)

report_manager = ReportManager(str(OUTPUT_DIR))


def cleanup_files(*paths: Optional[Path]) -> None:
    for path in paths:
        if path is None:
            continue
        try:
            if path.exists():
                if path.is_file():
                    path.unlink()
                elif path.is_dir():
                    shutil.rmtree(path)
        except OSError:
            pass


@router.post("/compliance-review")
@require_permission(Permission.BID_REVIEW_EXECUTE)
async def compliance_review(
    request: Request,
    tender_file: UploadFile = File(...),
    bid_file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
) -> dict:
    """
    投标符合性审查接口

    对招标文件和投标文件进行AI智能审查，检测投标文件是否满足招标要求。
    支持PDF、DOCX、TXT格式的文档。

    Args:
        tender_file: 招标文件
        bid_file: 投标文件

    Returns:
        审查结果字典，包含符合性统计和报告路径
    """
    tender_path = UPLOAD_DIR / f"tender_{tender_file.filename}"
    bid_path = UPLOAD_DIR / f"bid_{bid_file.filename}"

    try:
        with open(tender_path, "wb") as f:
            shutil.copyfileobj(tender_file.file, f)
        with open(bid_path, "wb") as f:
            shutil.copyfileobj(bid_file.file, f)

        system = BidReviewSystem()

        def progress_callback(stage: str, current: int, total: int) -> None:
            logger.info(f"[{stage}] {current}/{total}")

        report = system.review_compliance(
            str(tender_path),
            str(bid_path),
            str(OUTPUT_DIR),
            progress_callback
        )

        report_path = OUTPUT_DIR / f"{bid_file.filename}_compliance_report.md"
        
        critical_count = len(report.critical_violations)
        risk_level = RiskLevel.HIGH if critical_count > 0 else RiskLevel.LOW
        risk_score = critical_count / max(report.total_requirements, 1)
        
        report_id = report_manager.register_report(
            report_name=f"符合性审查 - {bid_file.filename}",
            report_type=ReportType.COMPLIANCE,
            file_path=str(report_path),
            summary=f"招标文件: {tender_file.filename}, 投标文件: {bid_file.filename}",
            risk_level=risk_level,
            risk_score=risk_score,
            tags=["符合性审查", bid_file.filename]
        )

        return {
            "status": "success",
            "report_id": report_id,
            "tender_file": tender_file.filename,
            "bid_file": bid_file.filename,
            "total_requirements": report.total_requirements,
            "compliance_stats": {k.value: v for k, v in report.compliance_stats.items()},
            "critical_violations_count": len(report.critical_violations),
            "report_path": str(report_path)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cleanup_files(tender_path, bid_path)


@router.post("/collusion-detection")
@require_permission(Permission.BID_REVIEW_EXECUTE)
async def collusion_detection(
    request: Request,
    bid_files: List[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db)
) -> dict:
    """
    串通投标检测接口

    对多份投标文件进行八维度串标分析，检测是否存在串通投标行为。
    至少需要2份投标文件才能进行检测。

    Args:
        bid_files: 投标文件列表（至少2份）

    Returns:
        检测结果字典，包含风险分布和报告路径
    """
    if len(bid_files) < 2:
        raise HTTPException(status_code=400, detail="需要至少2份投标文件进行串标检测")

    bid_paths: List[Path] = []
    try:
        for i, bid_file in enumerate(bid_files):
            path = UPLOAD_DIR / f"bid{i}_{bid_file.filename}"
            with open(path, "wb") as f:
                shutil.copyfileobj(bid_file.file, f)
            bid_paths.append(path)

        system = BidReviewSystem()

        def progress_callback(stage: str, current: int, total: int) -> None:
            logger.info(f"[{stage}] {current}/{total}")

        report = system.detect_collusion(
            [str(p) for p in bid_paths],
            str(OUTPUT_DIR),
            progress_callback
        )

        report_path = OUTPUT_DIR / "collusion_detection_report.md"
        
        high_risk = report.risk_distribution.get(RiskLevel.HIGH, 0)
        medium_risk = report.risk_distribution.get(RiskLevel.MEDIUM, 0)
        
        if high_risk > 0:
            risk_level = RiskLevel.HIGH
            risk_score = 1.0
        elif medium_risk > 0:
            risk_level = RiskLevel.MEDIUM
            risk_score = 0.5
        else:
            risk_level = RiskLevel.LOW
            risk_score = 0.1
        
        filenames = [f.filename for f in bid_files]
        report_id = report_manager.register_report(
            report_name=f"串标检测 - {', '.join(filenames[:2])}",
            report_type=ReportType.COLLUSION,
            file_path=str(report_path),
            summary=f"分析了 {len(filenames)} 份投标文件，共 {report.total_pairs} 对",
            risk_level=risk_level,
            risk_score=risk_score,
            tags=["串标检测"] + filenames
        )

        return {
            "status": "success",
            "report_id": report_id,
            "bid_files": filenames,
            "total_pairs": report.total_pairs,
            "risk_distribution": {k.value: v for k, v in report.risk_distribution.items()},
            "report_path": str(report_path)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cleanup_files(*bid_paths)


@router.post("/full-review")
@require_permission(Permission.BID_REVIEW_EXECUTE)
async def full_review(
    request: Request,
    tender_file: Optional[UploadFile] = File(None),
    bid_files: List[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db)
) -> dict:
    """
    完整审查接口

    同时执行符合性审查和串标检测，生成综合审查报告。

    Args:
        tender_file: 招标文件（可选）
        bid_files: 投标文件列表

    Returns:
        完整审查结果字典，包含综合风险等级和建议
    """
    tender_path: Optional[Path] = None
    bid_paths: List[Path] = []

    try:
        if tender_file:
            tender_path = UPLOAD_DIR / f"tender_{tender_file.filename}"
            with open(tender_path, "wb") as f:
                shutil.copyfileobj(tender_file.file, f)

        for i, bid_file in enumerate(bid_files):
            path = UPLOAD_DIR / f"bid{i}_{bid_file.filename}"
            with open(path, "wb") as f:
                shutil.copyfileobj(bid_file.file, f)
            bid_paths.append(path)

        system = BidReviewSystem()

        def progress_callback(stage: str, current: int, total: int) -> None:
            logger.info(f"[{stage}] {current}/{total}")

        report = system.full_review(
            str(tender_path) if tender_path else None,
            [str(p) for p in bid_paths],
            str(OUTPUT_DIR),
            progress_callback
        )

        report_path = OUTPUT_DIR / "full_review_report.md"
        
        risk_level_map = {
            RiskLevel.HIGH: RiskLevel.HIGH,
            RiskLevel.MEDIUM: RiskLevel.MEDIUM,
            RiskLevel.LOW: RiskLevel.LOW,
        }
        risk_level = risk_level_map.get(report.overall_risk_level, RiskLevel.LOW)
        
        filenames = [f.filename for f in bid_files]
        report_id = report_manager.register_report(
            report_name=f"完整审查 - {', '.join(filenames[:2])}",
            report_type=ReportType.FULL,
            file_path=str(report_path),
            summary=report.summary,
            risk_level=risk_level,
            risk_score=0.5,
            tags=["完整审查"] + filenames
        )

        return {
            "status": "success",
            "report_id": report_id,
            "overall_risk_level": report.overall_risk_level.value,
            "summary": report.summary,
            "recommendations": report.recommendations,
            "report_path": str(report_path)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cleanup_files(*bid_paths, tender_path)


@router.get("/report/{report_name}")
async def get_report(report_name: str) -> FileResponse:
    """
    获取审查报告接口

    根据报告名称获取已生成的审查报告文件。

    Args:
        report_name: 报告文件名

    Returns:
        报告文件响应
    """
    report_path = OUTPUT_DIR / report_name
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="报告不存在")
    return FileResponse(report_path)


@router.get("/system/status")
async def system_status() -> dict:
    """
    系统状态查询接口

    获取投标审查模块的运行状态和功能列表。

    Returns:
        系统状态字典
    """
    return {
        "status": "running",
        "module": "bid_review",
        "version": "1.2.0",
        "features": [
            "compliance_review",
            "collusion_detection",
            "full_review",
            "extended_rules",
            "legal_database",
            "batch_import",
            "report_management"
        ]
    }


@router.get("/reports")
@require_permission(Permission.BID_REVIEW_ACCESS)
async def list_reports(
    request: Request,
    report_type: Optional[str] = Query(None, description="报告类型: compliance, collusion, full, audit, other"),
    status: Optional[str] = Query(None, description="报告状态: generating, completed, failed, archived"),
    risk_level: Optional[str] = Query(None, description="风险等级: high, medium, low, none"),
    search: Optional[str] = Query(None, description="搜索关键词"),
    start_date: Optional[str] = Query(None, description="开始日期 (ISO格式)"),
    end_date: Optional[str] = Query(None, description="结束日期 (ISO格式)"),
    tags: Optional[str] = Query(None, description="标签，多个用逗号分隔"),
    sort_by: str = Query("created_at", description="排序字段: created_at, report_name, risk_score, file_size"),
    sort_order: str = Query("desc", description="排序方向: asc, desc"),
    limit: Optional[int] = Query(None, description="返回数量限制"),
    offset: int = Query(0, description="偏移量"),
    db: AsyncSession = Depends(get_db)
) -> dict:
    """
    获取报告列表接口

    支持多种筛选和排序条件查询报告列表。

    Args:
        report_type: 报告类型筛选
        status: 状态筛选
        risk_level: 风险等级筛选
        search: 搜索关键词
        start_date: 开始日期
        end_date: 结束日期
        tags: 标签筛选
        sort_by: 排序字段
        sort_order: 排序方向
        limit: 返回数量限制
        offset: 偏移量

    Returns:
        报告列表和统计信息
    """
    try:
        report_type_enum = ReportType(report_type) if report_type else None
    except ValueError:
        report_type_enum = None
    
    try:
        status_enum = ReportStatus(status) if status else None
    except ValueError:
        status_enum = None
    
    try:
        risk_level_enum = RiskLevel(risk_level) if risk_level else None
    except ValueError:
        risk_level_enum = None
    
    start_date_obj = None
    if start_date:
        try:
            start_date_obj = datetime.fromisoformat(start_date)
        except ValueError:
            pass
    
    end_date_obj = None
    if end_date:
        try:
            end_date_obj = datetime.fromisoformat(end_date)
        except ValueError:
            pass
    
    tag_list = tags.split(",") if tags else None
    
    reports = report_manager.list_reports(
        report_type=report_type_enum,
        status=status_enum,
        risk_level=risk_level_enum,
        search_keyword=search,
        start_date=start_date_obj,
        end_date=end_date_obj,
        tags=tag_list,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset
    )
    
    statistics = report_manager.get_statistics()
    all_tags = report_manager.get_all_tags()
    
    return {
        "status": "success",
        "data": [
            {
                "report_id": r.report_id,
                "report_name": r.report_name,
                "report_type": r.report_type.value,
                "status": r.status.value,
                "created_at": r.created_at.isoformat(),
                "file_path": r.file_path,
                "file_size": r.file_size,
                "summary": r.summary,
                "risk_level": r.risk_level.value if r.risk_level else None,
                "risk_score": r.risk_score,
                "tags": r.tags
            }
            for r in reports
        ],
        "statistics": statistics,
        "all_tags": all_tags
    }


@router.get("/reports/{report_id}")
@require_permission(Permission.BID_REVIEW_ACCESS)
async def get_report_detail(
    request: Request,
    report_id: str,
    db: AsyncSession = Depends(get_db)
) -> dict:
    """
    获取报告详情接口

    根据报告ID获取报告的详细信息和内容。

    Args:
        report_id: 报告ID

    Returns:
        报告详细信息
    """
    report = report_manager.get_report_detail(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    
    return {
        "status": "success",
        "data": {
            "report_id": report.report_id,
            "report_name": report.report_name,
            "report_type": report.report_type.value,
            "status": report.status.value,
            "created_at": report.created_at.isoformat(),
            "updated_at": report.updated_at.isoformat(),
            "created_by": report.created_by,
            "file_path": report.file_path,
            "file_size": report.file_size,
            "content": report.content,
            "summary": report.summary,
            "risk_level": report.risk_level.value if report.risk_level else None,
            "risk_score": report.risk_score,
            "tags": report.tags
        }
    }


@router.get("/reports/{report_id}/download")
@require_permission(Permission.BID_REVIEW_ACCESS)
async def download_report(
    request: Request,
    report_id: str,
    db: AsyncSession = Depends(get_db)
) -> FileResponse:
    """
    下载报告文件接口

    根据报告ID下载报告文件。

    Args:
        report_id: 报告ID

    Returns:
        报告文件
    """
    report = report_manager.get_report_summary(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    
    file_path = Path(report.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="报告文件不存在")
    
    return FileResponse(
        str(file_path),
        filename=file_path.name,
        media_type="text/markdown"
    )


@router.put("/reports/{report_id}")
@require_permission(Permission.BID_REVIEW_MANAGE)
async def update_report(
    request: Request,
    report_id: str,
    report_name: Optional[str] = Query(None, description="报告名称"),
    status: Optional[str] = Query(None, description="报告状态"),
    summary: Optional[str] = Query(None, description="报告摘要"),
    risk_level: Optional[str] = Query(None, description="风险等级"),
    risk_score: Optional[float] = Query(None, description="风险评分"),
    tags: Optional[str] = Query(None, description="标签，多个用逗号分隔"),
    db: AsyncSession = Depends(get_db)
) -> dict:
    """
    更新报告信息接口

    更新报告的元数据信息。

    Args:
        report_id: 报告ID
        report_name: 报告名称
        status: 报告状态
        summary: 报告摘要
        risk_level: 风险等级
        risk_score: 风险评分
        tags: 标签

    Returns:
        更新结果
    """
    status_enum = None
    if status:
        try:
            status_enum = ReportStatus(status)
        except ValueError:
            pass
    
    risk_level_enum = None
    if risk_level:
        try:
            risk_level_enum = RiskLevel(risk_level)
        except ValueError:
            pass
    
    tag_list = tags.split(",") if tags else None
    
    success = report_manager.update_report(
        report_id,
        report_name=report_name,
        status=status_enum,
        summary=summary,
        risk_level=risk_level_enum,
        risk_score=risk_score,
        tags=tag_list
    )
    
    if not success:
        raise HTTPException(status_code=404, detail="报告不存在")
    
    return {"status": "success", "message": "报告更新成功"}


@router.delete("/reports/{report_id}")
@require_permission(Permission.BID_REVIEW_MANAGE)
async def delete_report(
    request: Request,
    report_id: str,
    db: AsyncSession = Depends(get_db)
) -> dict:
    """
    删除报告接口

    删除指定的报告及其文件。

    Args:
        report_id: 报告ID

    Returns:
        删除结果
    """
    success = report_manager.delete_report(report_id)
    if not success:
        raise HTTPException(status_code=404, detail="报告不存在")
    
    return {"status": "success", "message": "报告删除成功"}


@router.get("/reports/statistics/summary")
@require_permission(Permission.BID_REVIEW_ACCESS)
async def get_report_statistics(
    request: Request,
    db: AsyncSession = Depends(get_db)
) -> dict:
    """
    获取报告统计信息接口

    获取报告的统计信息，包括总数、按类型/状态/风险等级的分布。

    Returns:
        统计信息
    """
    statistics = report_manager.get_statistics()
    return {"status": "success", "data": statistics}


templates = Jinja2Templates(directory="app/templates")


@router.get("/report-manager", response_class=HTMLResponse)
@require_permission(Permission.BID_REVIEW_ACCESS)
async def report_manager_page(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    报告管理页面
    """
    return templates.TemplateResponse("report_manager.html", {"request": request})
