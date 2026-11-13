"""R154: 知识图谱 API 路由。"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.core.exceptions import AppError
from app.core.graph_builder import GraphBuilder
from app.core.graph_reasoner import GraphReasoner
from app.core.knowledge_graph import (
    Entity,
    EntityType,
    KnowledgeGraph,
    RelationType,
    get_global_graph,
)
from app.services.graph_extractor import GraphExtractor, validate_graph_quality

logger = logging.getLogger(__name__)

router = APIRouter(tags=["knowledge-graph"], dependencies=[Depends(get_current_user)])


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
    items: list[dict[str, Any]] | None = None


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

# GraphExtractor 实体类型 → 系统 EntityType 映射
_EXTRACTOR_TYPE_MAP = {
    "person": EntityType.PERSON,
    "organization": EntityType.ORGANIZATION,
    "amount": EntityType.TERM,
    "date": EntityType.TERM,
    "regulation": EntityType.REGULATION,
    "project": EntityType.PROJECT,
    "account": EntityType.TERM,
    "document": EntityType.TERM,
    "issue": EntityType.TERM,
    "fund": EntityType.TERM,
}

# GraphExtractor 关系类型 → 系统 RelationType 映射
_EXTRACTOR_REL_MAP = {
    "belongs_to": RelationType.BELONGS_TO,
    "audits": RelationType.AUDITS,
    "involves": RelationType.INVOLVES,
    "violates": RelationType.PUNISHES,
    "reports_to": RelationType.BELONGS_TO,
    "manages": RelationType.BELONGS_TO,
    "transfers": RelationType.INVOLVES,
    "refers": RelationType.BASED_ON,
    "occurs_at": RelationType.INVOLVES,
    "relates_to": RelationType.SIMILAR_TO,
    "approved_by": RelationType.BELONGS_TO,
    "responsible_for": RelationType.BELONGS_TO,
    "funded_to": RelationType.INVOLVES,
    "regulated_by": RelationType.BASED_ON,
    "found_in": RelationType.EVIDENCES,
    "causes": RelationType.CAUSES,
    "similar_to": RelationType.SIMILAR_TO,
}

# 安全ID生成
_SAFE_ID_RE = re.compile(r"[^\w\u4e00-\u9fa5]+")


def _safe_id(name: str) -> str:
    """生成安全的实体ID。"""
    return _SAFE_ID_RE.sub("_", name.strip())[:48]


def _map_extractor_type(ext_type: str) -> EntityType:
    """将GraphExtractor的实体类型映射为系统EntityType。"""
    if ext_type in _EXTRACTOR_TYPE_MAP:
        return _EXTRACTOR_TYPE_MAP[ext_type]
    # 尝试直接匹配系统枚举
    try:
        return EntityType(ext_type)
    except ValueError:
        return EntityType.TERM  # 默认映射为术语


def _map_extractor_rel(rel_type: str) -> RelationType | None:
    """将GraphExtractor的关系类型映射为系统RelationType。"""
    if rel_type in _EXTRACTOR_REL_MAP:
        return _EXTRACTOR_REL_MAP[rel_type]
    try:
        return RelationType(rel_type)
    except ValueError:
        # 返回通用关系
        try:
            return RelationType.SIMILAR_TO
        except AppError:
            raise
        except Exception:
            return None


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


async def _get_llm_provider() -> Any:
    """获取LLM provider实例(用于GraphExtractor)。"""
    from app.core.container import get_container
    container = get_container()
    if container.has("llm_manager"):
        mgr = container.llm_manager()
        if hasattr(mgr, "ensure_provider"):
            return mgr.ensure_provider()
    return None


async def _write_extraction_to_graph(
    result: Any,
    g: KnowledgeGraph | None = None,
) -> dict[str, int]:
    """将GraphExtractor提取结果写入图谱存储。

    Args:
        result: ExtractionResult 对象
        g: 目标图谱(默认使用全局图谱)

    Returns:
        {"entities_added": N, "relations_added": N}
    """
    if g is None:
        g = get_global_graph()

    stats = {"entities_added": 0, "relations_added": 0}

    # 写入实体
    for ent in result.entities or []:
        name = ent.get("name", "").strip()
        if not name:
            continue
        ent_id = f"extracted-{_safe_id(name)}"
        etype = _map_extractor_type(ent.get("type", ""))
        description = ent.get("description", "")
        source = result.source or ""
        confidence = ent.get("confidence", 1.0)

        entity = Entity(
            id=ent_id,
            name=name,
            type=etype,
            description=description,
            attributes={"confidence": str(confidence), "extraction_source": source},
            source=source,
        )
        if g.add_entity(entity):
            stats["entities_added"] += 1

    # 写入关系(需要先建立名称→ID映射)
    name_to_id: dict[str, str] = {}
    for ent in result.entities or []:
        name = ent.get("name", "").strip()
        if name:
            name_to_id[name] = f"extracted-{_safe_id(name)}"

    for rel in result.relations or []:
        src_name = (rel.get("source") or "").strip()
        dst_name = (rel.get("target") or "").strip()
        if not src_name or not dst_name:
            continue

        src_id = name_to_id.get(src_name)
        dst_id = name_to_id.get(dst_name)
        # 如果名称未在本次提取中找到，尝试从已有图谱查找
        if not src_id:
            existing = g.find_by_name(src_name)
            if existing:
                src_id = existing.id
        if not dst_id:
            existing = g.find_by_name(dst_name)
            if existing:
                dst_id = existing.id
        if not src_id or not dst_id:
            continue

        rtype = _map_extractor_rel(rel.get("relation_type", ""))
        if rtype is None:
            continue

        evidence = rel.get("description", "")
        weight = float(rel.get("confidence", 0.8))

        if g.add_relation(src_id, dst_id, rtype, weight=weight, evidence=evidence):
            stats["relations_added"] += 1

    return stats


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
        all_ents = g.entities_by_type(etype)
        total = len(all_ents)
        ents = all_ents[:limit]
    else:
        all_ents = list(g._entities.values())
        total = g.entity_count
        ents = all_ents[:limit]
    return {
        "items": [_entity_to_dict(e) for e in ents],
        "total": total,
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
async def build_from_kb(payload: BuildFromKBIn) -> dict[str, Any]:
    """从知识库构建图谱。items为空时自动从数据库加载全部知识库条目。

    构建流程:
      1. 先使用GraphExtractor(LLM)提取实体和关系
      2. LLM不可用时降级为GraphBuilder(规则提取)
      3. 验证图谱质量
    """
    items = payload.items
    auto_loaded = False
    if not items:
        from app.core.container import get_container
        container = get_container()
        repo = container.knowledge_repository()
        db = container.database()
        async with db.session() as sess:
            rows = await repo.list_all(sess)
        items = []
        for r in rows:
            items.append({
                "id": getattr(r, "id", "") if hasattr(r, "id") else r.get("id", ""),
                "title": getattr(r, "title", "") if hasattr(r, "title") else r.get("title", ""),
                "content": getattr(r, "content", "") if hasattr(r, "content") else r.get("content", ""),
                "category": getattr(r, "category", "") if hasattr(r, "category") else r.get("category", ""),
            })
        auto_loaded = True

    g = get_global_graph()
    result: dict[str, Any] = {"auto_loaded": auto_loaded}

    # 第一阶段: 使用GraphExtractor(LLM)提取实体和关系
    llm_provider = await _get_llm_provider()
    extractor = GraphExtractor(llm_provider=llm_provider)

    total_entities = 0
    total_relations = 0
    llm_extracted = 0
    rule_extracted = 0
    mock_extracted = 0
    extraction_errors = []

    for item in items:
        doc_id = item.get("id", "")
        title = (item.get("title") or "").strip()
        content = (item.get("content") or "").strip()
        item.get("category", "")
        if not title or not content:
            continue

        text = f"{title}\n{content}"
        try:
            extraction = await extractor.extract(text, source=doc_id)
            write_stats = await _write_extraction_to_graph(extraction, g)
            total_entities += write_stats["entities_added"]
            total_relations += write_stats["relations_added"]
            if extraction.method == "llm":
                llm_extracted += 1
            elif extraction.method == "mock":
                # N111：provider=mock 时产物是 MockProvider 的正则命中，不能记进
                # `llm_extracted`（那会把“canned 正则”说成“大模型抽取”）。单独立一列，
                # 三个计数相加仍等于提取过的文档数。
                mock_extracted += 1
            else:
                rule_extracted += 1
        except AppError:
            raise
        except Exception as e:
            extraction_errors.append(f"文档 {doc_id}: {e}")

    # 第二阶段: 使用GraphBuilder(规则)补充关系
    # 即使LLM提取成功,也用规则补充结构化字段(法规引用、方法引用等)
    builder = GraphBuilder(g)
    builder.build_from_knowledge_base(items)
    # GraphBuilder会自行去重,无需额外处理

    # 第三阶段: 验证图谱质量
    all_entities = list(g._entities.values())
    all_relations = g.get_all_relations(limit=5000)
    # 构建ID→名称映射
    id_to_name = {e.id: e.name for e in all_entities}
    # 转换为validate_graph_quality需要的格式
    entities_for_validation = [
        {"name": e.name, "type": e.type.value, "description": e.description, "confidence": float(e.attributes.get("confidence", 1.0))}
        for e in all_entities
    ]
    relations_for_validation = [
        {"source": id_to_name.get(r.src, r.src), "target": id_to_name.get(r.dst, r.dst), "relation_type": r.type.value, "confidence": r.weight}
        for r in all_relations
    ]
    quality = validate_graph_quality(entities_for_validation, relations_for_validation)

    result.update({
        "documents": len(items),
        "entities_added": total_entities,
        "relations_added": total_relations,
        "llm_extracted": llm_extracted,
        # N111：mock 产物单独计数，不冒充 llm_extracted；
        # `llm_extracted + mock_extracted + rule_extracted == 成功处理的文档数`。
        "mock_extracted": mock_extracted,
        "rule_extracted": rule_extracted,
        "extraction_errors": extraction_errors[:10],
        "quality": quality,
        "stats": g.stats(),
    })

    try:
        g.save("./data/knowledge_graph.json")
        result["saved"] = True
    except AppError:
        raise
    except Exception:
        result["saved"] = False
    return result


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
        export_dot,
        export_graphml,
        export_html,
        export_json,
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


@router.get("/relations")
def list_relations(
    limit: int = Query(default=500, ge=1, le=2000),
) -> dict[str, Any]:
    """列出全部关系（供可视化使用）。"""
    g = get_global_graph()
    rels = g.get_all_relations(limit=limit)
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
        "total": g.relation_count,
    }


@router.get("/graph-data")
def get_graph_data(
    type: str | None = Query(default=None),
    relation_type: str | None = Query(default=None, description="按关系类型过滤边(逗号分隔多个)"),
    limit: int = Query(default=500, ge=1, le=2000),
) -> dict[str, Any]:
    """一次性获取图谱全部节点和边（供可视化使用）。"""
    g = get_global_graph()
    if type:
        etype = _parse_type(type)
        if etype is None:
            raise HTTPException(400, f"无效实体类型: {type}")
        ents = g.entities_by_type(etype)[:limit]
        # 只获取这些实体相关的边
        ent_ids = {e.id for e in ents}
        rels = [r for r in g.get_all_relations(limit=2000) if r.src in ent_ids or r.dst in ent_ids]
    else:
        ents = list(g._entities.values())[:limit]
        rels = g.get_all_relations(limit=limit * 4)

    # 按关系类型过滤(支持逗号分隔的多个类型)
    if relation_type:
        allowed_rtypes: set[RelationType] = set()
        for rt_str in relation_type.split(","):
            rt_str = rt_str.strip()
            if not rt_str:
                continue
            rt = _parse_rel(rt_str)
            if rt is not None:
                allowed_rtypes.add(rt)
        if allowed_rtypes:
            rels = [r for r in rels if r.type in allowed_rtypes]
            # 只保留有边关联的节点
            connected_ids: set[str] = set()
            for r in rels:
                connected_ids.add(r.src)
                connected_ids.add(r.dst)
            ents = [e for e in ents if e.id in connected_ids]

    return {
        "nodes": [_entity_to_dict(e) for e in ents],
        "edges": [
            {"src": r.src, "dst": r.dst, "type": r.type.value, "weight": r.weight}
            for r in rels
        ],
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


# ────────────── 增量构建 & 新增端点 ──────────────


@router.post("/incremental-build", summary="增量构建知识图谱")
async def incremental_build_graph(
    category: str | None = Query(default=None, description="可选:仅处理指定分类的文档"),
) -> dict[str, Any]:
    """仅处理知识库中文档的图谱构建，不重建全部。

    逻辑:
      1. 从数据库加载知识库条目
      2. 对每篇文档使用GraphExtractor提取实体和关系
      3. 将新实体/关系合并到现有图谱(调用deduplicate去重)
      4. 返回新增的实体/关系数量
    """
    from app.core.container import get_container
    container = get_container()
    repo = container.knowledge_repository()
    db = container.database()

    async with db.session() as sess:
        rows = await repo.list_all(sess, category=category)

    if not rows:
        return {
            "processed": 0,
            "entities_added": 0,
            "relations_added": 0,
            "message": "无待处理的文档",
        }

    g = get_global_graph()
    llm_provider = await _get_llm_provider()
    extractor = GraphExtractor(llm_provider=llm_provider)

    total_entities = 0
    total_relations = 0
    processed = 0
    errors: list[str] = []

    for item in rows:
        doc_id = getattr(item, "id", "") or ""
        title = (item.title or "").strip()
        content = (item.content or "").strip()
        getattr(item, "category", "")

        if not title or not content:
            continue

        text = f"{title}\n{content}"
        try:
            extraction = await extractor.extract(text, source=doc_id)
            # 写入前先去重
            dedup_entities = extractor.deduplicate_entities(extraction.entities)
            dedup_relations = extractor.deduplicate_relations(extraction.relations)
            # 创建一个临时ExtractionResult用于写入
            from dataclasses import replace
            result_to_write = replace(extraction, entities=dedup_entities, relations=dedup_relations)
            write_stats = await _write_extraction_to_graph(result_to_write, g)
            total_entities += write_stats["entities_added"]
            total_relations += write_stats["relations_added"]
            processed += 1
        except AppError:
            raise
        except Exception as e:
            errors.append(f"文档 {doc_id or title}: {e}")

    try:
        g.save("./data/knowledge_graph.json")
    except AppError:
        raise
    except Exception as e:
        logger.warning("知识图谱保存失败(数据未持久化): %s", e)

    return {
        "processed": processed,
        "total_documents": len(rows),
        "entities_added": total_entities,
        "relations_added": total_relations,
        "errors": errors[:10],
        "stats": g.stats(),
    }


@router.get("/relation-types", summary="获取当前图谱中的关系类型列表")
def get_relation_types() -> dict[str, Any]:
    """获取当前图谱中所有存在的关系类型(供前端下拉过滤使用)。"""
    g = get_global_graph()
    rels = g.get_all_relations(limit=5000)
    type_counts: dict[str, int] = {}
    for r in rels:
        t = r.type.value
        type_counts[t] = type_counts.get(t, 0) + 1

    # 返回所有系统定义的关系类型 + 实际存在的类型
    all_types = [rt.value for rt in RelationType]
    items = [
        {"type": t, "label": t, "count": type_counts.get(t, 0), "exists": t in type_counts}
        for t in all_types
    ]
    # 按实际存在数量排序
    items.sort(key=lambda x: -x["count"])

    return {
        "items": items,
        "active_count": len(type_counts),
        "total_defined": len(all_types),
    }


@router.get("/search-entities", summary="搜索实体名称")
def search_entities(
    q: str = Query(..., min_length=1, description="搜索关键词"),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """按名称模糊搜索实体(供前端实体搜索功能使用)。"""
    g = get_global_graph()
    keyword = q.strip().lower()

    matched: list[Entity] = []
    for ent in list(g._entities.values()):
        if ent.matches(keyword):
            matched.append(ent)
        if len(matched) >= limit:
            break

    return {
        "items": [_entity_to_dict(e) for e in matched],
        "total": len(matched),
        "query": q,
    }
