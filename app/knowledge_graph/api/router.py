from fastapi import APIRouter, HTTPException
from app.knowledge_graph.api.schemas import (
    EntityCreate, EntityUpdate, GraphBuildRequest, PathQuery, RecommendRequest
)
from app.knowledge_graph.engine import get_knowledge_graph_engine

router = APIRouter(tags=["知识图谱"])


@router.post("/build")
async def build_graph(req: GraphBuildRequest):
    engine = get_knowledge_graph_engine()
    if not req.texts:
        raise HTTPException(400, "No texts provided")
    result = engine.build_from_texts(req.texts)
    return result


@router.get("/entities")
async def list_entities(type: str = None, page: int = 1, size: int = 50):
    engine = get_knowledge_graph_engine()
    entities = engine.find_entities(entity_type=type)
    start = (page - 1) * size
    end = start + size
    total = len(entities)
    page_entities = entities[start:end]
    return {
        "items": [e.to_dict() for e in page_entities],
        "total": total,
        "page": page,
        "size": size,
    }


@router.get("/entities/{entity_id}")
async def get_entity(entity_id: str):
    engine = get_knowledge_graph_engine()
    entity = engine.get_entity(entity_id)
    if not entity:
        raise HTTPException(404, f"Entity {entity_id} not found")
    relations = engine.get_relations(entity_id)
    return {
        "entity": entity.to_dict(),
        "relations": [r.to_dict() for r in relations],
    }


@router.post("/entities")
async def create_entity(req: EntityCreate):
    engine = get_knowledge_graph_engine()
    from app.knowledge_graph.models import Entity
    entity = Entity(
        id=Entity.generate_id(req.name, req.entity_type),
        name=req.name,
        entity_type=req.entity_type,
        properties=req.properties,
        labels=req.labels,
        source="manual",
    )
    engine.add_entity(entity)
    return entity.to_dict()


@router.delete("/entities/{entity_id}")
async def delete_entity(entity_id: str):
    engine = get_knowledge_graph_engine()
    if engine.delete_entity(entity_id):
        return {"status": "deleted"}
    raise HTTPException(404, f"Entity {entity_id} not found")


@router.get("/path")
async def find_path(source: str, target: str, max_depth: int = 3):
    engine = get_knowledge_graph_engine()
    paths = engine.find_path(source, target, max_depth)
    return {"paths": paths}


@router.get("/recommend")
async def recommend(entity: str, top_k: int = 5):
    engine = get_knowledge_graph_engine()
    results = engine.recommend(entity, top_k)
    return {
        "recommendations": [
            {"entity": entity.to_dict(), "score": round(score, 4)}
            for entity, score in results
        ]
    }


@router.get("/stats")
async def get_stats():
    engine = get_knowledge_graph_engine()
    return engine.get_stats()


@router.get("/export/{format}")
async def export_graph(format: str = "json"):
    engine = get_knowledge_graph_engine()
    if format == "json":
        return engine.export_data()
    raise HTTPException(400, f"Unsupported format: {format}")