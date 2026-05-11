"""
增强版合同风险分析API路由

支持多文档上传、OCR识别、AI辅助和网络搜索
"""
from app.core.logger import logger
import shutil
import uuid
import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, UploadFile, File, HTTPException, Query, Depends, BackgroundTasks, Form
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel
import aiofiles

from app.contract_risk.models import (
    ContractDocument, ContractMetadata, ContractClause,
    RiskAnalysisReport, BatchAnalysisResult, ContractType,
    RiskLevel, RiskCategory, ClauseType
)
from app.contract_risk.core.enhanced_analyzer import EnhancedContractRiskAnalyzer
from app.api.deps import get_current_active_user
from app.core.rbac import require_permission, Permission
from app.database.config import get_db
from sqlalchemy.ext.asyncio import AsyncSession

# logger migrated to app.core.logger
router = APIRouter(
    prefix="/contract-risk",
    tags=["contract_risk"],
    dependencies=[Depends(get_current_active_user)]
)

# 目录配置
UPLOAD_DIR = Path("uploads/contract_risk")
OUTPUT_DIR = Path("outputs/contract_risk")
TEMP_DIR = Path("temp/contract_risk")

for d in [UPLOAD_DIR, OUTPUT_DIR, TEMP_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# 初始化增强版分析器
enhanced_analyzer = EnhancedContractRiskAnalyzer(
    enable_ocr=True,
    enable_ai=True,
    enable_web_search=True
)


# 请求/响应模型
class AnalyzeResponse(BaseModel):
    """分析响应模型"""
    report_id: str
    contract_id: str
    contract_name: str
    risk_level: str
    risk_score: float
    total_risks: int
    high_risks: int
    medium_risks: int
    low_risks: int
    key_findings: List[str]
    recommendations: List[str]


class BatchAnalyzeResponse(BaseModel):
    """批量分析响应模型"""
    batch_id: str
    total_contracts: int
    analyzed_contracts: int
    failed_contracts: int
    analysis_time: float
    average_risk_score: float
    risk_distribution: Dict[str, int]
    reports: List[Dict[str, Any]]


class ProgressResponse(BaseModel):
    """进度响应模型"""
    total: int
    completed: int
    current_file: str
    status: str
    percentage: float


class MultiAnalyzeRequest(BaseModel):
    """多文档分析请求"""
    enable_ocr: bool = True
    enable_ai: bool = True
    enable_web_search: bool = True
    enable_semantic: bool = True
    max_concurrent: int = 3


# 存储分析任务状态
analysis_tasks: Dict[str, Dict[str, Any]] = {}


@router.post("/analyze-multiple", response_model=BatchAnalyzeResponse)
@require_permission(Permission.AUDIT_EXECUTE)
async def analyze_multiple_contracts(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(..., description="合同文件列表（支持多选）"),
    enable_ocr: bool = Query(True, description="启用OCR识别"),
    enable_ai: bool = Query(True, description="启用AI辅助分析"),
    enable_web_search: bool = Query(True, description="启用网络搜索"),
    enable_semantic: bool = Query(True, description="启用语义分析"),
    max_concurrent: int = Query(3, description="最大并发数", ge=1, le=10),
    db: AsyncSession = Depends(get_db)
) -> BatchAnalyzeResponse:
    """
    批量分析多个合同（增强版）

    支持同时上传多个合同文件，并发分析，集成OCR、AI和网络搜索。

    Args:
        files: 合同文件列表（支持PDF、DOCX、TXT、图片格式）
        enable_ocr: 是否启用OCR识别（用于图片和扫描件）
        enable_ai: 是否启用AI辅助分析
        enable_web_search: 是否启用网络搜索法律依据
        enable_semantic: 是否启用语义分析
        max_concurrent: 最大并发分析数

    Returns:
        批量分析结果
    """
    if len(files) > 50:
        raise HTTPException(status_code=400, detail="最多支持上传50个文件")

    # 保存上传文件
    file_paths = []
    contract_names = []

    for file in files:
        file_id = str(uuid.uuid4())
        file_path = UPLOAD_DIR / f"{file_id}_{file.filename}"

        # 异步保存文件
        async with aiofiles.open(file_path, "wb") as f:
            content = await file.read()
            await f.write(content)

        file_paths.append(str(file_path))
        contract_names.append(file.filename or f"合同_{file_id[:8]}")

    try:
        # 创建增强版分析器
        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=enable_ocr,
            enable_ai=enable_ai,
            enable_web_search=enable_web_search
        )

        # 执行批量分析
        result = await analyzer.analyze_multiple_contracts(
            file_paths=file_paths,
            contract_names=contract_names,
            enable_semantic=enable_semantic,
            max_concurrent=max_concurrent
        )

        # 保存报告
        for report in result.results:
            report_path = OUTPUT_DIR / f"{report.report_id}.json"
            async with aiofiles.open(report_path, "w", encoding="utf-8") as f:
                await f.write(json.dumps(report.dict(), ensure_ascii=False, indent=2, default=str))

        # 构建响应
        return BatchAnalyzeResponse(
            batch_id=result.batch_id,
            total_contracts=result.total_contracts,
            analyzed_contracts=result.analyzed_contracts,
            failed_contracts=result.failed_contracts,
            analysis_time=result.analysis_time,
            average_risk_score=result.summary.get("average_risk_score", 0),
            risk_distribution=result.summary.get("risk_distribution", {}),
            reports=[
                {
                    "report_id": r.report_id,
                    "contract_name": r.contract_name,
                    "risk_level": r.risk_level.value,
                    "risk_score": r.risk_score,
                    "total_risks": len(r.risk_indicators)
                }
                for r in result.results
            ]
        )

    except Exception as e:
        logger.error(f"Batch analysis failed: {e}")
        raise HTTPException(status_code=500, detail=f"批量分析失败: {str(e)}")

    finally:
        # 清理临时文件
        for path in file_paths:
            try:
                Path(path).unlink()
            except OSError:
                logger.warning(f"Contract risk API: failed to clean up temp file: {path}")


@router.post("/analyze-with-progress")
@require_permission(Permission.AUDIT_EXECUTE)
async def analyze_with_progress(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(..., description="合同文件列表"),
    enable_ocr: bool = Query(True, description="启用OCR识别"),
    enable_ai: bool = Query(True, description="启用AI辅助分析"),
    enable_web_search: bool = Query(True, description="启用网络搜索"),
    db: AsyncSession = Depends(get_db)
):
    """
    带进度的批量分析（流式响应）

    返回Server-Sent Events (SSE)格式的进度更新
    """
    if len(files) > 50:
        raise HTTPException(status_code=400, detail="最多支持上传50个文件")

    # 生成任务ID
    task_id = str(uuid.uuid4())

    # 保存文件
    file_paths = []
    contract_names = []

    for file in files:
        file_id = str(uuid.uuid4())
        file_path = UPLOAD_DIR / f"{file_id}_{file.filename}"

        async with aiofiles.open(file_path, "wb") as f:
            content = await file.read()
            await f.write(content)

        file_paths.append(str(file_path))
        contract_names.append(file.filename or f"合同_{file_id[:8]}")

    # 存储任务状态
    analysis_tasks[task_id] = {
        "status": "pending",
        "progress": None,
        "result": None
    }

    async def progress_generator():
        """生成进度事件流"""
        try:
            # 创建分析器
            analyzer = EnhancedContractRiskAnalyzer(
                enable_ocr=enable_ocr,
                enable_ai=enable_ai,
                enable_web_search=enable_web_search
            )

            # 进度回调
            def update_progress(progress):
                analysis_tasks[task_id]["progress"] = progress

            # 执行分析
            result = await analyzer.analyze_multiple_contracts(
                file_paths=file_paths,
                contract_names=contract_names,
                enable_semantic=True,
                max_concurrent=3,
                progress_callback=update_progress
            )

            # 发送进度更新
            for i in range(len(file_paths)):
                progress_data = {
                    "total": len(file_paths),
                    "completed": i + 1,
                    "current_file": contract_names[i],
                    "status": "分析中",
                    "percentage": ((i + 1) / len(file_paths)) * 100
                }
                yield f"data: {json.dumps(progress_data)}\n\n"
                await asyncio.sleep(0.1)

            # 发送完成事件
            completion_data = {
                "status": "completed",
                "batch_id": result.batch_id,
                "total_contracts": result.total_contracts,
                "analyzed_contracts": result.analyzed_contracts,
                "average_risk_score": result.summary.get("average_risk_score", 0)
            }
            yield f"data: {json.dumps(completion_data)}\n\n"

            # 保存结果
            analysis_tasks[task_id]["result"] = result
            analysis_tasks[task_id]["status"] = "completed"

        except Exception as e:
            error_data = {
                "status": "error",
                "error": str(e)
            }
            yield f"data: {json.dumps(error_data)}\n\n"

        finally:
            # 清理文件
            for path in file_paths:
                try:
                    Path(path).unlink()
                except OSError:
                    logger.warning(f"Contract risk API: failed to clean up temp file: {path}")

    return StreamingResponse(
        progress_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )


@router.post("/analyze-single-enhanced", response_model=AnalyzeResponse)
@require_permission(Permission.AUDIT_EXECUTE)
async def analyze_single_enhanced(
    background_tasks: BackgroundTasks,
    contract_file: UploadFile = File(..., description="合同文件"),
    contract_name: str = Form(..., description="合同名称"),
    contract_type: ContractType = Form(ContractType.OTHER, description="合同类型"),
    enable_ocr: bool = Form(True, description="启用OCR识别"),
    enable_ai: bool = Form(True, description="启用AI辅助分析"),
    enable_web_search: bool = Form(True, description="启用网络搜索"),
    enable_semantic: bool = Form(True, description="启用语义分析"),
    db: AsyncSession = Depends(get_db)
) -> AnalyzeResponse:
    """
    单个合同分析（增强版）

    集成OCR识别、AI辅助分析和网络搜索功能。

    Args:
        contract_file: 合同文件
        contract_name: 合同名称
        contract_type: 合同类型
        enable_ocr: 是否启用OCR
        enable_ai: 是否启用AI分析
        enable_web_search: 是否启用网络搜索
        enable_semantic: 是否启用语义分析

    Returns:
        分析结果
    """
    # 保存文件
    file_id = str(uuid.uuid4())
    file_path = UPLOAD_DIR / f"{file_id}_{contract_file.filename}"

    async with aiofiles.open(file_path, "wb") as f:
        content = await contract_file.read()
        await f.write(content)

    try:
        # 创建分析器
        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=enable_ocr,
            enable_ai=enable_ai,
            enable_web_search=enable_web_search
        )

        # 执行分析
        report = await analyzer.analyze_single_contract(
            file_path=str(file_path),
            contract_name=contract_name,
            contract_type=contract_type,
            enable_semantic=enable_semantic
        )

        # 保存报告
        report_path = OUTPUT_DIR / f"{report.report_id}.json"
        async with aiofiles.open(report_path, "w", encoding="utf-8") as f:
            await f.write(json.dumps(report.dict(), ensure_ascii=False, indent=2, default=str))

        # 返回结果
        return AnalyzeResponse(
            report_id=report.report_id,
            contract_id=report.contract_id,
            contract_name=report.contract_name,
            risk_level=report.risk_level.value,
            risk_score=report.risk_score,
            total_risks=len(report.risk_indicators),
            high_risks=report.risk_distribution.get(RiskLevel.HIGH, 0),
            medium_risks=report.risk_distribution.get(RiskLevel.MEDIUM, 0),
            low_risks=report.risk_distribution.get(RiskLevel.LOW, 0),
            key_findings=report.key_findings[:5],
            recommendations=report.recommendations[:5]
        )

    except Exception as e:
        logger.error(f"Enhanced analysis failed: {e}")
        raise HTTPException(status_code=500, detail=f"分析失败: {str(e)}")

    finally:
        # 清理文件
        try:
            file_path.unlink()
        except OSError:
            logger.warning(f"Contract risk API: failed to clean up temp file: {file_path}")


@router.get("/task/{task_id}/status")
@require_permission(Permission.AUDIT_VIEW)
async def get_task_status(
    task_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    获取任务状态

    Args:
        task_id: 任务ID

    Returns:
        任务状态和进度
    """
    if task_id not in analysis_tasks:
        raise HTTPException(status_code=404, detail="任务不存在")

    task = analysis_tasks[task_id]

    return {
        "task_id": task_id,
        "status": task["status"],
        "progress": task["progress"].__dict__ if task["progress"] else None,
        "has_result": task["result"] is not None
    }


@router.get("/task/{task_id}/result")
@require_permission(Permission.AUDIT_VIEW)
async def get_task_result(
    task_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    获取任务结果

    Args:
        task_id: 任务ID

    Returns:
        分析结果
    """
    if task_id not in analysis_tasks:
        raise HTTPException(status_code=404, detail="任务不存在")

    task = analysis_tasks[task_id]

    if task["status"] != "completed":
        raise HTTPException(status_code=400, detail="任务尚未完成")

    result = task["result"]

    return {
        "batch_id": result.batch_id,
        "total_contracts": result.total_contracts,
        "analyzed_contracts": result.analyzed_contracts,
        "analysis_time": result.analysis_time,
        "summary": result.summary,
        "reports": [
            {
                "report_id": r.report_id,
                "contract_name": r.contract_name,
                "risk_level": r.risk_level.value,
                "risk_score": r.risk_score,
                "risk_indicators": [
                    {
                        "category": i.category.value,
                        "description": i.description,
                        "severity": i.severity.value
                    }
                    for i in r.risk_indicators
                ]
            }
            for r in result.results
        ]
    }


@router.get("/capabilities")
async def get_capabilities():
    """
    获取系统能力

    Returns:
        支持的功能列表
    """
    return {
        "supported_formats": [
            {"format": "PDF", "extensions": [".pdf"], "ocr_support": True},
            {"format": "Word", "extensions": [".docx", ".doc"], "ocr_support": False},
            {"format": "文本", "extensions": [".txt"], "ocr_support": False},
            {"format": "图片", "extensions": [".jpg", ".jpeg", ".png", ".bmp"], "ocr_support": True}
        ],
        "features": {
            "multi_document": True,
            "ocr": enhanced_analyzer.ocr_service is not None,
            "ai_analysis": enhanced_analyzer.ai_service is not None,
            "web_search": enhanced_analyzer.web_search_service is not None,
            "semantic_analysis": True,
            "concurrent_analysis": True,
            "progress_tracking": True
        },
        "limits": {
            "max_files_per_batch": 50,
            "max_concurrent_analyses": 10,
            "max_file_size_mb": 100
        }
    }
