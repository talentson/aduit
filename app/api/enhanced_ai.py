from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Body
from pydantic import BaseModel

from app.services.enhanced_ai_service import enhanced_ai_service, text_analysis_service

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)


class TextClassificationRequest(BaseModel):
    text: str
    categories: List[str]


class SentimentRequest(BaseModel):
    text: str


class EntityExtractionRequest(BaseModel):
    text: str
    entity_types: Optional[List[str]] = None


class SummaryRequest(BaseModel):
    text: str
    max_length: Optional[int] = 500


class KeywordRequest(BaseModel):
    text: str
    top_n: Optional[int] = 10


class SimilarityRequest(BaseModel):
    text1: str
    text2: str


class RiskScoreRequest(BaseModel):
    issues: List[Dict[str, Any]]


class TextAnalysisRequest(BaseModel):
    text: str
    analysis_types: Optional[List[str]] = None


class DocumentCompareRequest(BaseModel):
    doc1: str
    doc2: str


@router.post("/ai/text_classification")
async def text_classification(request: TextClassificationRequest):
    """文本分类"""
    result = enhanced_ai_service.text_classification(request.text, request.categories)
    return {"success": True, "data": result}


@router.post("/ai/sentiment_analysis")
async def sentiment_analysis(request: SentimentRequest):
    """情感分析"""
    result = enhanced_ai_service.sentiment_analysis(request.text)
    return {"success": True, "data": result}


@router.post("/ai/entity_extraction")
async def entity_extraction(request: EntityExtractionRequest):
    """实体识别"""
    result = enhanced_ai_service.extract_entities(request.text, request.entity_types)
    return {"success": True, "data": result}


@router.post("/ai/summary")
async def generate_summary(request: SummaryRequest):
    """文本摘要生成"""
    result = enhanced_ai_service.generate_summary(request.text, request.max_length)
    return {"success": True, "data": result}


@router.post("/ai/keywords")
async def keyword_extraction(request: KeywordRequest):
    """关键词提取"""
    result = enhanced_ai_service.keyword_extraction(request.text, request.top_n)
    return {"success": True, "data": result}


@router.post("/ai/similarity")
async def similarity_compare(request: SimilarityRequest):
    """文本相似度比较"""
    result = enhanced_ai_service.similarity_compare(request.text1, request.text2)
    return {"success": True, "data": result}


@router.post("/ai/risk_score")
async def audit_risk_score(request: RiskScoreRequest):
    """审计风险评分"""
    result = enhanced_ai_service.audit_risk_score(request.issues)
    return {"success": True, "data": result}


@router.post("/ai/text_analysis")
async def analyze_text(request: TextAnalysisRequest):
    """综合文本分析"""
    result = text_analysis_service.analyze_text(request.text, request.analysis_types)
    return {"success": True, "data": result}


@router.post("/ai/compare_documents")
async def compare_documents(request: DocumentCompareRequest):
    """文档比较"""
    result = text_analysis_service.compare_documents(request.doc1, request.doc2)
    return {"success": True, "data": result}


@router.get("/ai/capabilities")
async def get_ai_capabilities():
    """获取AI能力列表"""
    return {
        "success": True,
        "data": {
            "capabilities": [
                {
                    "id": "text_classification",
                    "name": "文本分类",
                    "description": "对文本进行自动分类",
                },
                {
                    "id": "sentiment_analysis",
                    "name": "情感分析",
                    "description": "分析文本的情感倾向",
                },
                {
                    "id": "entity_extraction",
                    "name": "实体识别",
                    "description": "从文本中提取关键实体信息",
                },
                {"id": "summary", "name": "文本摘要", "description": "生成文本摘要"},
                {"id": "keywords", "name": "关键词提取", "description": "提取文本关键词"},
                {"id": "similarity", "name": "相似度比较", "description": "比较两个文本的相似度"},
                {"id": "risk_score", "name": "风险评分", "description": "计算审计风险评分"},
                {"id": "text_analysis", "name": "综合分析", "description": "综合文本分析"},
                {"id": "compare_documents", "name": "文档比较", "description": "比较两个文档"},
            ],
            "supported_categories": ["财务", "合规", "采购", "项目", "人事", "IT", "资产", "风险"],
            "entity_types": ["金额", "日期", "公司", "人物", "地点", "法规", "文件号"],
        },
    }
