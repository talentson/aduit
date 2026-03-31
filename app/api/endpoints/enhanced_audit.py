"""
增强版审计分析API端点
提供专业审计问题识别和分析功能
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import time

from app.services.enhanced_audit_analyzer import get_enhanced_analyzer, EnhancedAuditAnalyzer
from app.services.llm_service import llm_manager
from app.core.logger import logger

from app.api.deps import get_current_active_user

router = APIRouter(prefix="/api/v1/enhanced-audit", tags=["增强审计分析"],

    dependencies=[Depends(get_current_active_user)]

)


class EnhancedAuditRequest(BaseModel):
    """增强审计分析请求"""
    document_text: str
    project_name: str = ""
    audit_target: str = ""
    audit_period: str = ""
    enable_llm_analysis: bool = True


class EnhancedAuditResponse(BaseModel):
    """增强审计分析响应"""
    success: bool
    analysis_result: Dict[str, Any]
    llm_analysis: Optional[str] = None
    processing_time: float


@router.post("/analyze", response_model=EnhancedAuditResponse)
async def enhanced_audit_analyze(request: EnhancedAuditRequest):
    """
    增强版审计分析

    对审计文档进行全面的问题识别和分析，包括：
    - 关键词提取
    - 金额信息提取
    - 日期信息提取
    - 规则匹配问题识别
    - 知识库关联分析
    - AI深度分析（可选）
    """
    start_time = time.time()

    try:
        analyzer = get_enhanced_analyzer()

        result = analyzer.analyze(
            document_text=request.document_text,
            project_name=request.project_name,
            audit_target=request.audit_target,
            audit_period=request.audit_period
        )

        llm_analysis = None
        if request.enable_llm_analysis:
            try:
                llm_analysis = analyzer.get_llm_analysis(result, llm_manager)
            except Exception as e:
                logger.error(f"LLM分析失败: {e}")

        processing_time = time.time() - start_time

        return EnhancedAuditResponse(
            success=True,
            analysis_result=result,
            llm_analysis=llm_analysis,
            processing_time=processing_time
        )

    except Exception as e:
        logger.error(f"简化审计分析失败: {e}")
        raise HTTPException(status_code=500, detail=f"分析失败: {str(e)}")


class SimpleAuditRequest(BaseModel):
    """简化审计分析请求"""
    document_text: str
    project_name: str = ""
    audit_target: str = ""
    audit_period: str = ""


@router.post("/analyze-simple")
async def simple_audit_analyze(
    document_text: str,
    project_name: str = "",
    audit_target: str = "",
    audit_period: str = ""
):
    """
    简化版审计分析 - Query参数版本

    不使用LLM的快速审计分析，适用于初步筛查
    """
    start_time = time.time()

    try:
        analyzer = get_enhanced_analyzer()

        result = analyzer.analyze(
            document_text=document_text,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period
        )

        processing_time = time.time() - start_time

        return {
            "success": True,
            "statistics": result.get("statistics", {}),
            "top_issue_categories": result.get("top_issue_categories", []),
            "matched_issues": result.get("matched_issues", [])[:10],
            "extracted_amounts": result.get("extracted_amounts", [])[:10],
            "processing_time": processing_time
        }

    except Exception as e:
        logger.error(f"简化审计分析失败: {e}")
        raise HTTPException(status_code=500, detail=f"分析失败: {str(e)}")


@router.post("/analyze-json")
async def simple_audit_analyze_json(request: SimpleAuditRequest):
    """
    简化版审计分析 - JSON Body版本

    不使用LLM的快速审计分析，适用于初步筛查
    """
    start_time = time.time()

    try:
        analyzer = get_enhanced_analyzer()

        result = analyzer.analyze(
            document_text=request.document_text,
            project_name=request.project_name,
            audit_target=request.audit_target,
            audit_period=request.audit_period
        )

        processing_time = time.time() - start_time

        return {
            "success": True,
            "statistics": result.get("statistics", {}),
            "top_issue_categories": result.get("top_issue_categories", []),
            "matched_issues": result.get("matched_issues", [])[:10],
            "extracted_amounts": result.get("extracted_amounts", [])[:10],
            "processing_time": processing_time
        }

    except Exception as e:
        logger.error(f"简化审计分析失败: {e}")
        raise HTTPException(status_code=500, detail=f"分析失败: {str(e)}")


@router.get("/knowledge-stats")
async def get_knowledge_stats():
    """
    获取知识库统计信息

    返回当前知识库的内容统计
    """
    try:
        analyzer = get_enhanced_analyzer()
        knowledge_loader = analyzer.knowledge_loader

        return {
            "success": True,
            "statistics": {
                "regulations_count": len(knowledge_loader.get_regulations()),
                "issues_count": len(knowledge_loader.get_issues()),
                "cases_count": len(knowledge_loader.get_cases()),
                "industry_knowledge": len(knowledge_loader.get_industry_knowledge())
            }
        }

    except Exception as e:
        logger.error(f"获取知识库统计失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取统计失败: {str(e)}")


@router.post("/generate-report")
async def generate_audit_report(request: EnhancedAuditRequest):
    """
    生成完整审计报告

    包括问题识别和AI深度分析
    """
    try:
        analyzer = get_enhanced_analyzer()

        result = analyzer.analyze(
            document_text=request.document_text,
            project_name=request.project_name,
            audit_target=request.audit_target,
            audit_period=request.audit_period
        )

        llm_analysis = None
        if request.enable_llm_analysis:
            try:
                llm_analysis = analyzer.get_llm_analysis(result, llm_manager)
            except Exception as e:
                logger.error(f"LLM分析失败: {e}")

        report = analyzer.generate_full_report(result, llm_analysis)

        return {
            "success": True,
            "report": report,
            "statistics": result.get("statistics", {})
        }

    except Exception as e:
        logger.error(f"生成审计报告失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成报告失败: {str(e)}")


@router.post("/match-keywords")
async def match_keywords_with_issues(keywords: List[str], top_k: int = 10):
    """
    关键词匹配问题

    根据提供的关键词列表，匹配知识库中的相关审计问题
    """
    try:
        analyzer = get_enhanced_analyzer()
        knowledge_loader = analyzer.knowledge_loader

        matched_issues = knowledge_loader.match_issues_by_keywords(keywords, top_k)

        return {
            "success": True,
            "matched_issues": matched_issues,
            "total": len(matched_issues)
        }

    except Exception as e:
        logger.error(f"关键词匹配失败: {e}")
        raise HTTPException(status_code=500, detail=f"匹配失败: {str(e)}")


@router.post("/preprocess-text")
async def preprocess_document_text(text: str):
    """
    文档文本预处理

    对审计文档进行预处理，提取关键信息
    """
    try:
        analyzer = get_enhanced_analyzer()
        preprocessor = analyzer.text_preprocessor

        normalized = preprocessor.normalize_text(text)
        keywords = preprocessor.extract_keywords(normalized, top_k=30)
        amounts = preprocessor.extract_amounts(normalized)
        dates = preprocessor.extract_dates(normalized)
        sentences = preprocessor.split_sentences(normalized)

        return {
            "success": True,
            "keywords": [{"keyword": k, "score": s} for k, s in keywords],
            "amounts": amounts[:20],
            "dates": dates[:10],
            "sentences_count": len(sentences),
            "text_length": len(normalized)
        }

    except Exception as e:
        logger.error(f"文本预处理失败: {e}")
        raise HTTPException(status_code=500, detail=f"预处理失败: {str(e)}")
