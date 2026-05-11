"""
合同风险分析API路由

提供合同风险分析的RESTful API接口
"""
import json
from app.core.logger import logger
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, UploadFile, File, HTTPException, Query, Depends, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from app.contract_risk.models import (
    ContractDocument, ContractMetadata, ContractClause,
    RiskAnalysisReport, BatchAnalysisResult, ContractType,
    RiskLevel, RiskCategory, ClauseType
)
from app.contract_risk.core.analyzer import ContractRiskAnalyzer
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

for d in [UPLOAD_DIR, OUTPUT_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# 初始化分析器
analyzer = ContractRiskAnalyzer()


# 请求模型
class AnalyzeRequest(BaseModel):
    """分析请求模型"""
    contract_id: str
    enable_semantic_analysis: bool = True
    enable_llm_analysis: bool = False


class BatchAnalyzeRequest(BaseModel):
    """批量分析请求模型"""
    contract_ids: List[str]
    enable_semantic_analysis: bool = True
    enable_llm_analysis: bool = False


# 响应模型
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


class ReportDetailResponse(BaseModel):
    """报告详情响应模型"""
    report: RiskAnalysisReport
    download_url: Optional[str] = None


@router.post("/analyze", response_model=AnalyzeResponse)
@require_permission(Permission.AUDIT_EXECUTE)
async def analyze_contract(
    background_tasks: BackgroundTasks,
    contract_file: UploadFile = File(..., description="合同文件"),
    contract_name: str = Query(..., description="合同名称"),
    contract_type: ContractType = Query(ContractType.OTHER, description="合同类型"),
    enable_semantic: bool = Query(True, description="启用语义分析"),
    enable_llm: bool = Query(False, description="启用LLM分析"),
    db: AsyncSession = Depends(get_db)
) -> AnalyzeResponse:
    """
    分析合同风险

    上传合同文件并进行风险分析，返回风险分析报告。

    Args:
        contract_file: 合同文件（支持PDF、DOCX、TXT格式）
        contract_name: 合同名称
        contract_type: 合同类型
        enable_semantic: 是否启用语义分析
        enable_llm: 是否启用LLM分析

    Returns:
        风险分析结果摘要
    """
    # 保存上传文件
    file_id = str(uuid.uuid4())
    file_path = UPLOAD_DIR / f"{file_id}_{contract_file.filename}"

    try:
        with open(file_path, "wb") as f:
            shutil.copyfileobj(contract_file.file, f)

        # 读取文件内容
        content = await _read_contract_file(file_path)

        # 创建合同文档对象
        contract_id = str(uuid.uuid4())
        metadata = ContractMetadata(
            contract_id=contract_id,
            contract_name=contract_name,
            contract_type=contract_type,
            total_pages=1,
            file_path=str(file_path),
            file_size=file_path.stat().st_size
        )

        # 解析条款（简化版）
        clauses = _parse_clauses(content, contract_id)

        contract = ContractDocument(
            metadata=metadata,
            clauses=clauses,
            full_text=content
        )

        # 执行分析
        report = analyzer.analyze_contract(
            contract,
            enable_semantic_analysis=enable_semantic,
            enable_llm_analysis=enable_llm
        )

        # 保存报告
        report_path = OUTPUT_DIR / f"{report.report_id}.json"
        _save_report(report, report_path)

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
        logger.error(f"Contract analysis failed: {e}")
        raise HTTPException(status_code=500, detail=f"分析失败: {str(e)}")
    finally:
        # 清理临时文件
        if file_path.exists():
            file_path.unlink()


@router.post("/batch-analyze", response_model=BatchAnalysisResult)
@require_permission(Permission.AUDIT_EXECUTE)
async def batch_analyze_contracts(
    background_tasks: BackgroundTasks,
    contract_files: List[UploadFile] = File(..., description="合同文件列表"),
    enable_semantic: bool = Query(True, description="启用语义分析"),
    enable_llm: bool = Query(False, description="启用LLM分析"),
    db: AsyncSession = Depends(get_db)
) -> BatchAnalysisResult:
    """
    批量分析合同风险

    上传多个合同文件并批量进行风险分析。

    Args:
        contract_files: 合同文件列表
        enable_semantic: 是否启用语义分析
        enable_llm: 是否启用LLM分析

    Returns:
        批量分析结果
    """
    contracts = []
    file_paths = []

    try:
        for idx, file in enumerate(contract_files):
            # 保存文件
            file_id = str(uuid.uuid4())
            file_path = UPLOAD_DIR / f"{file_id}_{file.filename}"
            file_paths.append(file_path)

            with open(file_path, "wb") as f:
                shutil.copyfileobj(file.file, f)

            # 读取内容
            content = await _read_contract_file(file_path)

            # 创建合同对象
            contract_id = str(uuid.uuid4())
            metadata = ContractMetadata(
                contract_id=contract_id,
                contract_name=file.filename,
                contract_type=ContractType.OTHER,
                total_pages=1,
                file_path=str(file_path),
                file_size=file_path.stat().st_size
            )

            clauses = _parse_clauses(content, contract_id)

            contract = ContractDocument(
                metadata=metadata,
                clauses=clauses,
                full_text=content
            )
            contracts.append(contract)

        # 批量分析
        result = analyzer.batch_analyze(
            contracts,
            enable_semantic_analysis=enable_semantic,
            enable_llm_analysis=enable_llm
        )

        # 保存报告
        for report in result.results:
            report_path = OUTPUT_DIR / f"{report.report_id}.json"
            _save_report(report, report_path)

        return result

    except Exception as e:
        logger.error(f"Batch analysis failed: {e}")
        raise HTTPException(status_code=500, detail=f"批量分析失败: {str(e)}")
    finally:
        # 清理临时文件
        for path in file_paths:
            if path.exists():
                path.unlink()


@router.get("/report/{report_id}", response_model=ReportDetailResponse)
@require_permission(Permission.AUDIT_VIEW)
async def get_report_detail(
    report_id: str,
    db: AsyncSession = Depends(get_db)
) -> ReportDetailResponse:
    """
    获取风险分析报告详情

    Args:
        report_id: 报告ID

    Returns:
        报告详情
    """
    report_path = OUTPUT_DIR / f"{report_id}.json"

    if not report_path.exists():
        raise HTTPException(status_code=404, detail="报告不存在")

    try:
        report = _load_report(report_path)
        return ReportDetailResponse(
            report=report,
            download_url=f"/api/contract-risk/report/{report_id}/download"
        )
    except Exception as e:
        logger.error(f"Failed to load report: {e}")
        raise HTTPException(status_code=500, detail="加载报告失败")


@router.get("/report/{report_id}/download")
@require_permission(Permission.AUDIT_VIEW)
async def download_report(
    report_id: str,
    format: str = Query("json", description="报告格式: json, html, pdf"),
    db: AsyncSession = Depends(get_db)
):
    """
    下载风险分析报告

    Args:
        report_id: 报告ID
        format: 报告格式

    Returns:
        报告文件
    """
    report_path = OUTPUT_DIR / f"{report_id}.json"

    if not report_path.exists():
        raise HTTPException(status_code=404, detail="报告不存在")

    if format == "json":
        return FileResponse(
            report_path,
            media_type="application/json",
            filename=f"contract_risk_report_{report_id}.json"
        )
    else:
        try:
            from app.services.document.manager import document_manager
            supported = ['.' + f for f in document_manager.supported_formats()]
        except ImportError:
            supported = [".pdf", ".docx", ".xlsx", ".doc", ".txt", ".png", ".jpg", ".tiff"]
        if format not in supported:
            raise HTTPException(status_code=400, detail=f"不支持的格式: {format}. 支持: {supported}")
        raise HTTPException(status_code=400, detail=f"导出格式 {format} 暂未实现")


@router.get("/rules")
@require_permission(Permission.AUDIT_VIEW)
async def get_risk_rules(
    category: Optional[RiskCategory] = Query(None, description="风险类别"),
    severity: Optional[RiskLevel] = Query(None, description="风险等级"),
    db: AsyncSession = Depends(get_db)
):
    """
    获取风险识别规则列表

    Args:
        category: 风险类别过滤
        severity: 风险等级过滤

    Returns:
        规则列表
    """
    rules = list(analyzer.rule_engine.rules.values())

    if category:
        rules = [r for r in rules if r.category == category]
    if severity:
        rules = [r for r in rules if r.severity == severity]

    return {
        "total": len(rules),
        "rules": [
            {
                "rule_id": r.rule_id,
                "category": r.category.value,
                "name": r.name,
                "description": r.description,
                "severity": r.severity.value,
                "legal_basis": r.legal_basis,
                "enabled": r.enabled
            }
            for r in rules
        ]
    }


@router.get("/statistics")
@require_permission(Permission.AUDIT_VIEW)
async def get_statistics(
    db: AsyncSession = Depends(get_db)
):
    """
    获取分析统计信息

    Returns:
        统计信息
    """
    # 统计报告数量
    report_files = list(OUTPUT_DIR.glob("*.json"))
    total_reports = len(report_files)

    # 统计风险分布
    risk_distribution = {
        RiskLevel.HIGH: 0,
        RiskLevel.MEDIUM: 0,
        RiskLevel.LOW: 0,
        RiskLevel.NONE: 0
    }

    for file in report_files:
        try:
            report = _load_report(file)
            risk_distribution[report.risk_level] += 1
        except (json.JSONDecodeError, OSError, IOError):
            logger.warning(f"Contract risk API: failed to load report file: {file}")

    return {
        "total_reports": total_reports,
        "risk_distribution": {k.value: v for k, v in risk_distribution.items()},
        "total_rules": len(analyzer.rule_engine.rules)
    }


# 辅助函数
async def _read_contract_file(file_path: Path) -> str:
    """读取合同文件内容"""
    suffix = file_path.suffix.lower()

    if suffix == ".txt":
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()
    elif suffix == ".pdf":
        # 使用PDF解析器
        try:
            from app.bid_review.core.document_parser import DocumentParser
            parser = DocumentParser()
            doc = parser.parse_pdf(str(file_path))
            return doc.full_text
        except Exception as e:
            logger.error(f"PDF parsing failed: {e}")
            raise HTTPException(status_code=400, detail="PDF解析失败")
    elif suffix in [".docx", ".doc"]:
        # 使用DOCX解析器
        try:
            from app.bid_review.core.document_parser import DocumentParser
            parser = DocumentParser()
            doc = parser.parse_docx(str(file_path))
            return doc.full_text
        except Exception as e:
            logger.error(f"DOCX parsing failed: {e}")
            raise HTTPException(status_code=400, detail="DOCX解析失败")
    else:
        raise HTTPException(status_code=400, detail=f"不支持的文件格式: {suffix}")


def _parse_clauses(text: str, contract_id: str) -> List[ContractClause]:
    """解析合同条款（简化版）"""
    import re

    clauses = []
    clause_id = 1

    # 简单的条款分割（按段落或编号）
    patterns = [
        r"第[一二三四五六七八九十]+条[：:](.*?)(?=第[一二三四五六七八九十]+条|$)",
        r"\d+[\.、](.*?)(?=\d+[\.、]|$)",
    ]

    for pattern in patterns:
        matches = re.findall(pattern, text, re.DOTALL)
        for match in matches:
            content = match.strip()
            if len(content) > 20:  # 忽略太短的内容
                # 判断条款类型
                clause_type = _determine_clause_type(content)

                clause = ContractClause(
                    clause_id=f"{contract_id}_C{clause_id:03d}",
                    clause_type=clause_type,
                    content=content,
                    page_num=1,
                    position=text.find(content),
                    is_key_clause=_is_key_clause(content)
                )
                clauses.append(clause)
                clause_id += 1

    return clauses


def _determine_clause_type(content: str) -> ClauseType:
    """判断条款类型"""
    type_keywords = {
        ClauseType.PRICE: ["价格", "价款", "金额", "费用"],
        ClauseType.PAYMENT: ["付款", "支付", "结算", "付款方式"],
        ClauseType.DELIVERY: ["交付", "交货", "提供", "交付时间"],
        ClauseType.QUALITY: ["质量", "品质", "标准", "验收"],
        ClauseType.WARRANTY: ["保证", "保修", "质保", "担保"],
        ClauseType.LIABILITY: ["责任", "赔偿", "损失", "损害"],
        ClauseType.BREACH: ["违约", "违约金", "违约责任"],
        ClauseType.CONFIDENTIALITY: ["保密", "商业秘密", "机密"],
        ClauseType.TERMINATION: ["解除", "终止", "撤销", "解除条件"],
        ClauseType.DISPUTE: ["争议", "纠纷", "仲裁", "诉讼", "管辖"],
        ClauseType.INTELLECTUAL: ["知识产权", "专利", "著作权", "商标"],
    }

    for clause_type, keywords in type_keywords.items():
        for keyword in keywords:
            if keyword in content:
                return clause_type

    return ClauseType.SCOPE


def _is_key_clause(content: str) -> bool:
    """判断是否为关键条款"""
    key_keywords = [
        "价格", "价款", "付款", "违约", "责任",
        "解除", "终止", "争议", "管辖"
    ]
    return any(kw in content for kw in key_keywords)


def _save_report(report: RiskAnalysisReport, path: Path):
    """保存报告"""
    import json
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report.dict(), f, ensure_ascii=False, indent=2, default=str)


def _load_report(path: Path) -> RiskAnalysisReport:
    """加载报告"""
    import json
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return RiskAnalysisReport(**data)
