"""R154: 知识图谱 API 路由。"""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.graph_builder import GraphBuilder
from app.core.graph_reasoner import GraphReasoner
from app.core.knowledge_graph import (
    Entity,
    EntityType,
    KnowledgeGraph,
    RelationType,
    get_global_graph,
)


router = APIRouter(tags=["knowledge-graph"])


# ────────────── Schemas ──────────────


class EntityIn(BaseModel):
    id: str
    name: str
    type: str
    description: str = ""
    aliases: list[str] = Field(default_factory=list)
    attributes: dict[str, str] = Field(default_factory=dict)
    source: str = ""


class RelationIn(BaseModel):
    src: str
    dst: str
    type: str
    weight: float = 1.0
    evidence: str = ""


class BuildFromDocIn(BaseModel):
    doc_id: str
    title: str
    content: str
    category: str = ""


class BuildFromKBIn(BaseModel):
    items: list[dict[str, Any]]


class QAIn(BaseModel):
    question: str


# ────────────── 工具 ──────────────


def _entity_to_dict(e: Entity) -> dict[str, Any]:
    return {
        "id": e.id,
        "name": e.name,
        "type": e.type.value,
        "description": e.description,
        "aliases": list(e.aliases),
        "attributes": e.attributes,
        "source": e.source,
    }


def _parse_type(s: str) -> EntityType | None:
    try:
        return EntityType(s)
    except ValueError:
        return None


def _parse_rel(s: str) -> RelationType | None:
    try:
        return RelationType(s)
    except ValueError:
        return None


# ────────────── 路由 ──────────────


@router.post("/entities")
def add_entity(payload: EntityIn) -> dict[str, Any]:
    """添加实体。"""
    g = get_global_graph()
    etype = _parse_type(payload.type)
    if etype is None:
        raise HTTPException(400, f"无效实体类型: {payload.type}")
    ent = Entity(
        id=payload.id,
        name=payload.name,
        type=etype,
        description=payload.description,
        aliases=set(payload.aliases),
        attributes=payload.attributes,
        source=payload.source,
    )
    created = g.add_entity(ent)
    return {"created": created, "entity": _entity_to_dict(g.get_entity(payload.id))}


@router.get("/entities/{entity_id}")
def get_entity(entity_id: str) -> dict[str, Any]:
    g = get_global_graph()
    ent = g.get_entity(entity_id)
    if ent is None:
        raise HTTPException(404, "实体不存在")
    return _entity_to_dict(ent)


@router.get("/entities")
def list_entities(
    type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
) -> dict[str, Any]:
    g = get_global_graph()
    if type:
        etype = _parse_type(type)
        if etype is None:
            raise HTTPException(400, f"无效实体类型: {type}")
        ents = g.entities_by_type(etype)[:limit]
    else:
        ents = list(g._entities.values())[:limit]
    return {
        "items": [_entity_to_dict(e) for e in ents],
        "total": g.entity_count,
    }


@router.post("/relations")
def add_relation(payload: RelationIn) -> dict[str, Any]:
    g = get_global_graph()
    rtype = _parse_rel(payload.type)
    if rtype is None:
        raise HTTPException(400, f"无效关系类型: {payload.type}")
    ok = g.add_relation(
        payload.src, payload.dst, rtype,
        weight=payload.weight, evidence=payload.evidence,
    )
    return {"created": ok}


@router.get("/entities/{entity_id}/relations")
def get_relations(
    entity_id: str,
    direction: str = Query(default="both"),
    type: str | None = Query(default=None),
) -> dict[str, Any]:
    g = get_global_graph()
    if g.get_entity(entity_id) is None:
        raise HTTPException(404, "实体不存在")
    rtype = _parse_rel(type) if type else None
    rels = g.get_relations(entity_id, direction=direction, rel_type=rtype)
    return {
        "items": [
            {
                "src": r.src, "dst": r.dst,
                "type": r.type.value,
                "weight": r.weight,
                "evidence": r.evidence,
            }
            for r in rels
        ],
        "count": len(rels),
    }


@router.get("/entities/{entity_id}/related")
def get_related(
    entity_id: str,
    top_k: int = Query(default=10, ge=1, le=50),
) -> dict[str, Any]:
    g = get_global_graph()
    if g.get_entity(entity_id) is None:
        raise HTTPException(404, "实体不存在")
    related = g.related_entities(entity_id, top_k=top_k)
    return {
        "items": [
            {"entity": _entity_to_dict(e), "score": s}
            for e, s in related
        ],
    }


@router.get("/path")
def get_path(
    src: str = Query(...),
    dst: str = Query(...),
    max_depth: int = Query(default=4, ge=1, le=8),
) -> dict[str, Any]:
    g = get_global_graph()
    path = g.shortest_path(src, dst, max_depth=max_depth)
    return {
        "src": src,
        "dst": dst,
        "path": path,
        "found": bool(path),
        "length": len(path) - 1 if path else 0,
    }


@router.post("/build/from-document")
def build_from_doc(payload: BuildFromDocIn) -> dict[str, Any]:
    builder = GraphBuilder()
    return builder.build_from_document(
        payload.doc_id, payload.title, payload.content, payload.category,
    )


@router.post("/build/from-knowledge-base")
def build_from_kb(payload: BuildFromKBIn) -> dict[str, Any]:
    builder = GraphBuilder()
    return builder.build_from_knowledge_base(payload.items)


@router.post("/qa")
def qa(payload: QAIn) -> dict[str, Any]:
    """智能问答。"""
    reasoner = GraphReasoner()
    result = reasoner.answer(payload.question)
    return {
        "question": result.question,
        "intent": result.intent,
        "answer": result.answer,
        "entities": [_entity_to_dict(e) for e in result.entities],
        "evidence": result.evidence,
        "confidence": result.confidence,
        "elapsed_ms": result.elapsed_ms,
    }


@router.get("/entities/{entity_id}/suggest-relations")
def suggest_relations(
    entity_id: str,
    top_k: int = Query(default=5, ge=1, le=20),
) -> dict[str, Any]:
    """推荐潜在关系。"""
    g = get_global_graph()
    if g.get_entity(entity_id) is None:
        raise HTTPException(404, "实体不存在")
    from app.core.graph_reasoner import GraphReasoner
    reasoner = GraphReasoner(g)
    suggestions = reasoner.suggest_relations(entity_id, top_k=top_k)
    return {
        "items": [
            {"entity": _entity_to_dict(e), "score": s}
            for e, s in suggestions
        ],
    }


@router.get("/export/{fmt}")
def export_graph(fmt: str) -> dict[str, Any]:
    """导出图谱为指定格式。"""
    g = get_global_graph()
    from app.core.graph_exporter import (
        export_dot, export_graphml, export_html, export_json,
    )
    if fmt == "json":
        return {"format": "json", "data": json.loads(export_json(g))}
    if fmt == "graphml":
        return {"format": "graphml", "data": export_graphml(g)}
    if fmt == "dot":
        return {"format": "dot", "data": export_dot(g)}
    if fmt == "html":
        return {"format": "html", "data": export_html(g)}
    raise HTTPException(400, f"不支持的格式: {fmt}")


@router.post("/export-to-file")
def export_to_file_endpoint(
    out_dir: str = Query(default="./data/graph_exports"),
    formats: str = Query(default="json,html,dot"),
) -> dict[str, Any]:
    """导出图谱到文件。"""
    from app.core.graph_exporter import export_to_file
    g = get_global_graph()
    fmt_list = tuple(f for f in formats.split(",") if f)
    paths = export_to_file(g, out_dir, formats=fmt_list)
    return {
        "files": {k: str(v) for k, v in paths.items()},
        "stats": g.stats(),
    }


@router.get("/stats")
def stats() -> dict[str, Any]:
    g = get_global_graph()
    return g.stats()


@router.post("/reset")
def reset() -> dict[str, str]:
    """清空图谱(测试用)。"""
    from app.core.knowledge_graph import reset_global_graph
    reset_global_graph()
    return {"status": "reset"}
