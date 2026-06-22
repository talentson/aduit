"""Cross-reference API - MT-1.

提供审计实体关系查询与图谱构建的 REST API。
"""
from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.api.response import api_success
from app.core.logging import get_logger
from app.services.crossref import CrossRefEngine, EntityType, RelationshipType

logger = get_logger("audit.crossref_api")
router = APIRouter(dependencies=[Depends(get_current_user)])

# ─── 模块级单例(线程安全懒加载) ───
_engine_lock = threading.Lock()
_engine_instance: CrossRefEngine | None = None


def get_crossref_engine() -> CrossRefEngine:
    """获取全局交叉引用引擎单例。"""
    global _engine_instance
    if _engine_instance is not None:
        return _engine_instance
    with _engine_lock:
        if _engine_instance is not None:
            return _engine_instance
        _engine_instance = CrossRefEngine()
        logger.info("交叉引用引擎已初始化")
        return _engine_instance


# ─── Pydantic Schemas ───

class EntityIndexRequest(BaseModel):
    """实体索引请求。"""

    entity_id: str | None = Field(default=None, description="实体 ID,为空时自动生成")
    entity_type: str = Field(..., description="实体类型: project|finding|case|regulation|workpaper")
    title: str = Field(default="", description="实体标题")
    metadata: dict[str, Any] = Field(default_factory=dict, description="附加元数据")


class EntityIndexResponse(BaseModel):
    """实体索引响应。"""

    entity_id: str
    entity_type: str
    title: str
    metadata: dict[str, Any]


class RelationshipCreateRequest(BaseModel):
    """关系创建请求。"""

    source_id: str = Field(..., description="源实体 ID")
    target_id: str = Field(..., description="目标实体 ID")
    relationship_type: str = Field(..., description="关系类型: references|similar_to|contradicts|supports")
    weight: float = Field(default=1.0, ge=0.0, le=1.0, description="关系权重")
    metadata: dict[str, Any] = Field(default_factory=dict, description="附加元数据")


class RelationshipResponse(BaseModel):
    """关系响应。"""

    relationship_id: str
    source_id: str
    target_id: str
    relationship_type: str
    weight: float
    metadata: dict[str, Any]


class RelatedEntityResponse(BaseModel):
    """相关实体响应。"""

    entity: EntityIndexResponse
    relationship: RelationshipResponse


class RelatedEntitiesResponse(BaseModel):
    """相关实体列表响应。"""

    entity_id: str
    related: list[RelatedEntityResponse]
    count: int


class GraphNodeResponse(BaseModel):
    """图谱节点响应。"""

    entity_id: str
    entity_type: str
    title: str
    metadata: dict[str, Any]


class GraphEdgeResponse(BaseModel):
    """图谱边响应。"""

    relationship_id: str
    source_id: str
    target_id: str
    relationship_type: str
    weight: float


class GraphResponse(BaseModel):
    """图谱响应。"""

    nodes: list[GraphNodeResponse]
    edges: list[GraphEdgeResponse]
    center_entity_id: str
    depth: int


class CrossRefStatsResponse(BaseModel):
    """交叉引用统计响应。"""

    entity_count: int
    relationship_count: int
    by_entity_type: dict[str, int]
    by_relationship_type: dict[str, int]


# ─── 端点 ───

@router.get("/{entity_type}/{entity_id}/related", summary="MT-1 查找相关实体")
async def find_related_entities(
    request: Request,
    entity_type: str,
    entity_id: str,
    target_type: str | None = Query(default=None, description="过滤目标实体类型"),
    rel_type: str | None = Query(default=None, description="过滤关系类型"),
    limit: int = Query(default=50, ge=1, le=200),
):
    """MT-1: 查找与指定实体相关的其他实体。"""
    engine = get_crossref_engine()
    # 验证实体类型
    try:
        et = EntityType(entity_type)
    except ValueError:
        raise HTTPException(400, f"未知实体类型: {entity_type}")
    # 验证目标类型
    target_et = None
    if target_type:
        try:
            target_et = EntityType(target_type)
        except ValueError:
            raise HTTPException(400, f"未知目标实体类型: {target_type}")
    # 验证关系类型
    rel_rt = None
    if rel_type:
        try:
            rel_rt = RelationshipType(rel_type)
        except ValueError:
            raise HTTPException(400, f"未知关系类型: {rel_type}")
    # 检查实体是否存在
    entity = engine.get_entity(entity_id)
    if entity is None:
        raise HTTPException(404, f"实体不存在: {entity_id}")
    # 查找相关实体
    related = engine.find_related(
        entity_id=entity_id,
        entity_type=target_et,
        relationship_type=rel_rt,
        limit=limit,
    )
    payload = RelatedEntitiesResponse(
        entity_id=entity_id,
        related=[
            RelatedEntityResponse(
                entity=EntityIndexResponse(**r["entity"]),
                relationship=RelationshipResponse(**r["relationship"]),
            )
            for r in related
        ],
        count=len(related),
    )
    return api_success(data=payload.model_dump())


@router.get("/graph", summary="MT-1 获取关系图谱")
async def get_relationship_graph(
    request: Request,
    entity_id: str = Query(..., description="中心实体 ID"),
    depth: int = Query(default=1, ge=1, le=3, description="遍历深度"),
):
    """MT-1: 获取以指定实体为中心的关系图谱。"""
    engine = get_crossref_engine()
    entity = engine.get_entity(entity_id)
    if entity is None:
        raise HTTPException(404, f"实体不存在: {entity_id}")
    graph_data = engine.get_cross_references(entity_id=entity_id, depth=depth)
    payload = GraphResponse(
        nodes=[GraphNodeResponse(**n) for n in graph_data["nodes"]],
        edges=[GraphEdgeResponse(**e) for e in graph_data["edges"]],
        center_entity_id=graph_data["center_entity_id"],
        depth=graph_data["depth"],
    )
    return api_success(data=payload.model_dump())


@router.post("/index", summary="MT-1 索引实体或关系")
async def index_entity_or_relationship(
    request: Request,
    body: dict[str, Any],
):
    """MT-1: 手动索引实体或创建关系。

    请求体格式:
      - 索引实体: {"entity_id": "...", "entity_type": "...", "title": "...", "metadata": {...}}
      - 创建关系: {"source_id": "...", "target_id": "...", "relationship_type": "...", "weight": 0.8}
    """
    engine = get_crossref_engine()
    # 判断是索引实体还是创建关系
    if "entity_type" in body:
        # 索引实体
        try:
            et = EntityType(body["entity_type"])
        except ValueError:
            raise HTTPException(400, f"未知实体类型: {body['entity_type']}")
        entity_id = engine.index_entity(
            entity_id=body.get("entity_id", ""),
            entity_type=et,
            title=body.get("title", ""),
            metadata=body.get("metadata", {}),
        )
        entity = engine.get_entity(entity_id)
        payload = EntityIndexResponse(
            entity_id=entity.entity_id,
            entity_type=entity.entity_type.value,
            title=entity.title,
            metadata=entity.metadata,
        )
        return api_success(data=payload.model_dump(), message="实体已索引")
    elif "source_id" in body and "target_id" in body and "relationship_type" in body:
        # 创建关系
        try:
            rt = RelationshipType(body["relationship_type"])
        except ValueError:
            raise HTTPException(400, f"未知关系类型: {body['relationship_type']}")
        try:
            rel_id = engine.add_relationship(
                source_id=body["source_id"],
                target_id=body["target_id"],
                relationship_type=rt,
                weight=body.get("weight", 1.0),
                metadata=body.get("metadata", {}),
            )
        except ValueError as e:
            raise HTTPException(400, str(e))
        # 获取关系详情
        rel = engine._relationships.get(rel_id)  # noqa: SLF001
        payload = RelationshipResponse(
            relationship_id=rel.relationship_id,
            source_id=rel.source_id,
            target_id=rel.target_id,
            relationship_type=rel.relationship_type.value,
            weight=rel.weight,
            metadata=rel.metadata,
        )
        return api_success(data=payload.model_dump(), message="关系已创建")
    else:
        raise HTTPException(400, "请求体格式错误: 需要 entity_type 或 (source_id, target_id, relationship_type)")


@router.get("/stats", summary="MT-1 交叉引用统计")
async def get_stats(request: Request):
    """MT-1: 获取交叉引用引擎统计信息。"""
    engine = get_crossref_engine()
    stats = engine.statistics()
    payload = CrossRefStatsResponse(
        entity_count=stats["entity_count"],
        relationship_count=stats["relationship_count"],
        by_entity_type=stats["by_entity_type"],
        by_relationship_type=stats["by_relationship_type"],
    )
    return api_success(data=payload.model_dump())


__all__ = ["router", "get_crossref_engine"]
