"""
增强知识库API
支持多格式文档解析、混合检索、智能问答
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends, Query
from pydantic import BaseModel

from app.core.logger import logger

from app.api.deps import get_current_active_user

router = APIRouter(prefix="/api/v1/knowledge", tags=["知识库增强"],

    dependencies=[Depends(get_current_active_user)]

)


class SearchRequest(BaseModel):
    query: str
    category: Optional[str] = None
    top_k: int = 10
    use_hybrid: bool = True


class SearchResponse(BaseModel):
    results: List[Dict[str, Any]]
    total: int
    query: str
    search_type: str


@router.post("/upload", response_model=Dict[str, Any])
async def upload_document(
    file: UploadFile = File(...),
    category: str = Form("general"),
    tags: str = Form(""),
):
    """上传并解析文档"""
    try:
        import tempfile
        import os

        from app.services.enhanced_document_parser import EnhancedDocumentParser

        parser = EnhancedDocumentParser(enable_ocr=True)

        with tempfile.NamedTemporaryFile(
            delete=False, suffix=os.path.splitext(file.filename)[1]
        ) as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name

        try:
            result = parser.parse(tmp_path)

            return {
                "success": True,
                "filename": file.filename,
                "format": result.format,
                "title": result.title,
                "content_length": len(result.content),
                "chunks_count": len(result.chunks),
                "tables_count": len(result.tables),
                "images_count": len(result.images),
                "has_error": result.error is not None,
                "error": result.error,
                "metadata": result.metadata,
            }
        finally:
            os.unlink(tmp_path)
    except Exception as e:
        logger.error(f"文档上传解析失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/search", response_model=SearchResponse)
async def search_knowledge(request: SearchRequest):
    """混合检索知识库"""
    try:
        from app.services.hybrid_search_engine import hybrid_search_engine

        if request.use_hybrid:
            results = hybrid_search_engine.search(
                query=request.query,
                top_k=request.top_k,
                category=request.category,
            )
            search_type = "hybrid"
        else:
            results = hybrid_search_engine._keyword_search(
                query=request.query,
                top_k=request.top_k,
                category=request.category,
            )
            search_type = "keyword"

        return SearchResponse(
            results=[
                {
                    "id": r.id if hasattr(r, "id") else r.get("id", ""),
                    "title": r.title if hasattr(r, "title") else r.get("title", ""),
                    "content": r.content
                    if hasattr(r, "content")
                    else r.get("content", "")[:200],
                    "score": r.score
                    if hasattr(r, "score")
                    else r.get("keyword_score", 0),
                    "category": r.category
                    if hasattr(r, "category")
                    else r.get("category", ""),
                }
                for r in results
            ],
            total=len(results),
            query=request.query,
            search_type=search_type,
        )
    except Exception as e:
        logger.error(f"知识检索失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stats")
async def get_knowledge_stats():
    """获取知识库统计"""
    try:
        from app.services.hybrid_search_engine import hybrid_search_engine

        return {
            "success": True,
            "stats": hybrid_search_engine.get_stats(),
        }
    except Exception as e:
        logger.error(f"获取统计失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/formats")
async def get_supported_formats():
    """获取支持的文档格式"""
    return {
        "success": True,
        "formats": [
            {
                "extension": ".pdf",
                "name": "PDF文档",
                "features": ["文本提取", "表格提取", "图片提取", "OCR"],
            },
            {
                "extension": ".docx",
                "name": "Word文档",
                "features": ["文本提取", "表格提取", "图片提取"],
            },
            {
                "extension": ".xlsx",
                "name": "Excel表格",
                "features": ["多工作表", "表格数据"],
            },
            {
                "extension": ".md",
                "name": "Markdown",
                "features": ["文本提取", "标题提取"],
            },
            {"extension": ".txt", "name": "纯文本", "features": ["文本提取"]},
            {"extension": ".jpg/.png", "name": "图片", "features": ["OCR文字识别"]},
        ],
    }
