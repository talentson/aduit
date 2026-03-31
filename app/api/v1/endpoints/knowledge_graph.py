"""
知识图谱RESTful API端点
提供图谱数据的CRUD操作和搜索功能
"""

from fastapi import APIRouter, HTTPException, Query, Depends
from typing import Dict, Any, List, Optional

from app.services.knowledge_graph_service import get_knowledge_graph_service
from app.auth.jwt import get_current_user
from app.database import User

router = APIRouter()


@router.get("", response_model=Dict[str, Any])
async def get_graph(current_user: User = Depends(get_current_user)):
    """
    获取图谱数据
    返回所有节点和边
    """
    try:
        service = get_knowledge_graph_service()
        data = service.get_all_graph()
        return {"success": True, "data": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/nodes/{node_id}", response_model=Dict[str, Any])
async def get_node(
    node_id: str,
    current_user: User = Depends(get_current_user)
):
    """
    获取节点详情
    返回特定节点的详细信息和关联关系
    """
    try:
        service = get_knowledge_graph_service()
        node = service.get_node(node_id)

        if not node:
            raise HTTPException(status_code=404, detail=f"节点 {node_id} 不存在")

        return {"success": True, "data": node}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/nodes", response_model=Dict[str, Any])
async def create_node(data: Dict[str, Any]):
    """
    创建节点
    创建新的图谱节点
    """
    try:
        if "name" not in data:
            raise HTTPException(status_code=400, detail="节点名称是必填字段")

        service = get_knowledge_graph_service()
        node = service.create_node(data)

        return {"success": True, "data": node, "message": "节点创建成功"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/nodes/{node_id}", response_model=Dict[str, Any])
async def update_node(
    node_id: str,
    data: Dict[str, Any],
    current_user: User = Depends(get_current_user)
):
    """
    更新节点
    更新现有节点信息
    """
    try:
        service = get_knowledge_graph_service()
        node = service.update_node(node_id, data)

        if not node:
            raise HTTPException(status_code=404, detail=f"节点 {node_id} 不存在")

        return {"success": True, "data": node, "message": "节点更新成功"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/nodes/{node_id}", response_model=Dict[str, Any])
async def delete_node(
    node_id: str,
    current_user: User = Depends(get_current_user)
):
    """
    删除节点
    删除节点及其关联边
    """
    try:
        service = get_knowledge_graph_service()
        success = service.delete_node(node_id)

        if not success:
            raise HTTPException(status_code=404, detail=f"节点 {node_id} 不存在")

        return {"success": True, "message": f"节点 {node_id} 删除成功"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/search", response_model=Dict[str, Any])
async def search_nodes(
    keyword: str = Query(..., min_length=1, description="搜索关键词"),
    current_user: User = Depends(get_current_user)
):
    """
    图谱搜索
    根据关键词搜索节点
    """
    try:
        service = get_knowledge_graph_service()
        results = service.search_nodes(keyword)

        return {
            "success": True,
            "data": results,
            "total": len(results),
            "keyword": keyword
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stats", response_model=Dict[str, Any])
async def get_stats():
    """
    图谱统计
    返回节点数量、边数量等统计信息
    """
    try:
        service = get_knowledge_graph_service()
        stats = service.get_stats()

        return {"success": True, "data": stats}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))