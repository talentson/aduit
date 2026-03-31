"""
WeKnora API Endpoints
提供混合检索、ReACT 代理等服务
"""

import os
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from app.core.logger import logger

from app.services.weknora_knowledge import weknora_kb
from app.services.weknora_agent import weknora_agent
from app.services.document_parser import document_parser

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)


class ChatRequest(BaseModel):
    query: str
    use_reasoning: bool = True


class HybridSearchRequest(BaseModel):
    query: str
    top_k: int = 10
    use_bm25: bool = True
    use_vector: bool = True
    use_graph: bool = True


@router.get("/statistics")
async def get_knowledge_statistics():
    """获取知识库统计信息"""
    try:
        stats = weknora_kb.get_statistics()
        return {
            "success": True,
            "statistics": stats
        }
    except Exception as e:
        logger.error(f"获取知识库统计信息失败: {e}")
        raise HTTPException(status_code=500, detail="获取统计信息失败")


@router.get("/hybrid/search")
async def hybrid_search(
    query: str = Query(..., description="搜索关键词"),
    top_k: int = Query(10, description="返回结果数量"),
    use_bm25: bool = Query(True, description="使用BM25检索"),
    use_vector: bool = Query(True, description="使用向量检索"),
    use_graph: bool = Query(True, description="使用知识图谱")
):
    """混合检索"""
    try:
        results = weknora_kb.hybrid_search(
            query=query,
            top_k=top_k,
            use_bm25=use_bm25,
            use_vector=use_vector,
            use_graph=use_graph
        )
        
        return {
            "success": True,
            "query": query,
            "total": len(results),
            "results": [
                {
                    "id": r.id,
                    "type": r.type,
                    "title": r.title,
                    "content": r.content[:200] + "..." if len(r.content) > 200 else r.content,
                    "score": round(r.score, 3),
                    "source": r.source
                }
                for r in results
            ]
        }
    except Exception as e:
        logger.error(f"混合检索失败: {e}")
        raise HTTPException(status_code=500, detail="检索失败")


@router.post("/hybrid/search")
async def hybrid_search_post(request: HybridSearchRequest):
    """混合检索 POST"""
    try:
        results = weknora_kb.hybrid_search(
            query=request.query,
            top_k=request.top_k,
            use_bm25=request.use_bm25,
            use_vector=request.use_vector,
            use_graph=request.use_graph
        )
        
        return {
            "success": True,
            "query": request.query,
            "total": len(results),
            "results": [
                {
                    "id": r.id,
                    "type": r.type,
                    "title": r.title,
                    "content": r.content[:200] + "..." if len(r.content) > 200 else r.content,
                    "score": round(r.score, 3),
                    "source": r.source
                }
                for r in results
            ]
        }
    except Exception as e:
        logger.error(f"混合检索失败: {e}")
        raise HTTPException(status_code=500, detail="检索失败")


@router.post("/chat")
async def chat(request: ChatRequest):
    """ReACT 代理对话"""
    try:
        response = weknora_agent.chat(request.query, request.use_reasoning)
        
        return {
            "success": True,
            "query": response.query,
            "answer": response.answer,
            "confidence": response.confidence,
            "reasoning_steps": [
                {
                    "step": s.step,
                    "thought": s.thought,
                    "action": s.action.value,
                    "observation": s.observation,
                    "is_final": s.is_final
                }
                for s in response.reasoning_steps
            ],
            "sources": response.sources,
            "timestamp": response.timestamp
        }
    except Exception as e:
        logger.error(f"对话失败: {e}")
        raise HTTPException(status_code=500, detail="对话失败")


@router.post("/document/parse")
async def parse_document(file: UploadFile = File(...)):
    """解析上传的文档"""
    temp_path = f"uploads/{file.filename}"
    
    os.makedirs("uploads", exist_ok=True)
    
    try:
        content = await file.read()
        with open(temp_path, "wb") as f:
            f.write(content)
        
        result = document_parser.parse(temp_path)
        
        os.remove(temp_path)
        
        return {
            "success": True,
            "document": result
        }
    
    except Exception as e:
        logger.error(f"解析文档失败: {e}")
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/document/parse/batch")
async def parse_directory(directory: str = Query(..., description="文档目录路径")):
    """批量解析目录下的文档"""
    try:
        if not os.path.exists(directory):
            raise HTTPException(status_code=404, detail="目录不存在")
        
        results = document_parser.parse_directory(directory)
        
        return {
            "success": True,
            "total": len(results),
            "documents": results
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量解析文档失败: {e}")
        raise HTTPException(status_code=500, detail="解析失败")


@router.get("/graph/nodes")
async def get_graph_nodes():
    """获取知识图谱节点"""
    try:
        kg = weknora_kb.knowledge_graph
        
        nodes = []
        for node in kg.nodes.values():
            nodes.append({
                "id": node.id,
                "type": node.type,
                "name": node.name,
                "attributes": node.attributes
            })
        
        return {
            "success": True,
            "total": len(nodes),
            "nodes": nodes
        }
    except Exception as e:
        logger.error(f"获取知识图谱节点失败: {e}")
        raise HTTPException(status_code=500, detail="获取节点失败")


@router.get("/graph/relationships")
async def get_graph_relationships():
    """获取知识图谱关系"""
    try:
        kg = weknora_kb.knowledge_graph
        
        return {
            "success": True,
            "total": len(kg.relationships),
            "relationships": kg.relationships
        }
    except Exception as e:
        logger.error(f"获取知识图谱关系失败: {e}")
        raise HTTPException(status_code=500, detail="获取关系失败")


@router.get("/related/{query}")
async def get_related_knowledge(query: str):
    """获取关联知识"""
    try:
        related = weknora_kb.get_related_knowledge(query)
        
        return {
            "success": True,
            "query": query,
            "regulations": [{"title": r.title, "content": r.content[:100]} for r in related.get("regulations", [])],
            "issues": [{"title": i.title, "content": i.content[:100]} for i in related.get("issues", [])],
            "cases": [{"title": c.title, "content": c.content[:100]} for c in related.get("cases", [])]
        }
    except Exception as e:
        logger.error(f"获取关联知识失败: {e}")
        raise HTTPException(status_code=500, detail="获取关联知识失败")
