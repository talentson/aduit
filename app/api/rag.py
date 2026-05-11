from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import get_current_active_user
from app.core.logger import logger

router = APIRouter(tags=["Enhanced RAG"], dependencies=[Depends(get_current_active_user)])


class RAGQuery(BaseModel):
    query: str
    k: Optional[int] = 5
    include_citations: Optional[bool] = True
    model: Optional[str] = None


class IssueRecommendationQuery(BaseModel):
    issue_name: str
    issue_category: str
    limit: Optional[int] = 5


class VerifyCitationQuery(BaseModel):
    citation_text: str


@router.post("/search")
async def rag_search(query: RAGQuery):
    result = await _get_rag_service().search_with_citations(
        query=query.query, k=query.k, include_verification=True
    )
    return {
        "success": True,
        "query": result.query,
        "citations": [
            {
                "regulation_name": c.regulation_name,
                "article_number": c.article_number,
                "content": c.content[:300],
                "relevance_score": c.relevance_score,
                "is_verified": c.is_verified,
                "verification_status": c.verification_status,
                "source": c.source,
            }
            for c in result.citations
        ],
        "related_issues": result.related_issues,
        "related_cases": result.related_cases,
        "verification_result": result.verification_result,
        "confidence_score": result.confidence_score,
        "timestamp": result.timestamp,
    }


@router.post("/generate")
async def rag_generate(query: RAGQuery):
    try:
        llm_service = _get_llm_service(query.model)
        result = await _get_rag_service().generate_with_rag(
            query=query.query, llm_service=llm_service, include_citations=query.include_citations
        )
        return {
            "success": True,
            "query": result.query,
            "answer": result.answer,
            "citations": [
                {
                    "regulation_name": c.regulation_name,
                    "article_number": c.article_number,
                    "is_verified": c.is_verified,
                    "verification_status": c.verification_status,
                }
                for c in result.citations
            ],
            "confidence_score": result.confidence_score,
            "timestamp": result.timestamp,
        }
    except Exception as e:
        logger.error(f"RAG generate error: {e}")
        return {"success": False, "error": str(e), "answer": ""}


@router.post("/verify-citation")
async def verify_citation(query: VerifyCitationQuery):
    result = _get_rag_service().verify_citation(query.citation_text)
    return {"success": True, **result}


@router.post("/suggest-regulations")
async def suggest_regulations(query: IssueRecommendationQuery):
    results = _get_rag_service().suggest_regulations_for_issue(
        issue_name=query.issue_name, issue_category=query.issue_category, limit=query.limit
    )
    return {"success": True, "count": len(results), "regulations": results}


@router.get("/stats")
async def rag_stats():
    try:
        rag_service = _get_rag_service()
        stats = rag_service.get_regulation_statistics()
        return {"success": True, "statistics": stats}
    except Exception as e:
        # 优雅降级，返回默认统�?        logger.error(f"RAG stats error: {e}")
        return {
            "success": True,
            "statistics": {
                "knowledge_base": 0,
                "legal_db": 0,
                "vector_store": 0,
                "error": "RAG service unavailable",
            },
        }


def _get_rag_service():
    from app.services.enhanced_rag_service import get_enhanced_rag_service

    return get_enhanced_rag_service()


def _get_llm_service(model_name: Optional[str] = None):
    """Get LLM service for RAG generation"""
    try:
        from app.services.llm import get_llm_service

        return get_llm_service(model_name)
    except Exception:
        return None
