import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from app.knowledge_graph.engine import get_knowledge_graph_engine, KnowledgeGraphEngine
from app.knowledge_graph.models import Entity, Relation, EntityType, RelationType


class _LegacyAdapter:
    def __init__(self):
        self._engine = get_knowledge_graph_engine()

    def get_all_graph(self) -> Dict[str, Any]:
        data = self._engine.export_data()
        nodes = []
        edges = []
        for e_data in data.get("entities", []):
            nodes.append({
                "id": e_data["id"],
                "name": e_data["name"],
                "type": e_data.get("entity_type", e_data.get("type", "自定义")),
                "properties": e_data.get("properties", {}),
                "labels": e_data.get("labels", []),
                "created_at": e_data.get("created_at", datetime.now().isoformat()),
                "updated_at": e_data.get("updated_at", datetime.now().isoformat()),
            })
        for r_data in data.get("relations", []):
            edges.append({
                "id": r_data["id"],
                "source": r_data["source_id"],
                "target": r_data["target_id"],
                "type": r_data.get("relation_type", r_data.get("type", "相关")),
                "properties": r_data.get("properties", {}),
                "created_at": r_data.get("created_at", datetime.now().isoformat()),
                "updated_at": r_data.get("updated_at", datetime.now().isoformat()),
            })
        return {"nodes": nodes, "edges": edges}

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        entity = self._engine.get_entity(node_id)
        if not entity:
            return None
        return {
            "id": entity.id,
            "name": entity.name,
            "type": entity.entity_type.value if hasattr(entity.entity_type, 'value') else entity.entity_type,
            "properties": entity.properties,
            "labels": entity.labels,
            "created_at": entity.created_at,
            "updated_at": entity.updated_at,
        }

    def create_node(self, data: Dict[str, Any]) -> Dict[str, Any]:
        node_id = data.get("id", str(uuid.uuid4()))
        entity_type_str = data.get("type", data.get("entity_type", "自定义"))
        try:
            entity_type = EntityType(entity_type_str)
        except ValueError:
            entity_type = EntityType.CUSTOM
        entity = Entity(
            id=node_id,
            name=data["name"],
            entity_type=entity_type,
            properties=data.get("properties", {}),
            labels=data.get("labels", []),
            source="manual",
        )
        self._engine.add_entity(entity)
        return self.get_node(node_id)

    def update_node(self, node_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        entity = self._engine.get_entity(node_id)
        if not entity:
            return None
        if "name" in data:
            entity.name = data["name"]
        if "type" in data or "entity_type" in data:
            t = data.get("type", data.get("entity_type", ""))
            try:
                entity.entity_type = EntityType(t)
            except ValueError:
                pass
        if "properties" in data:
            entity.properties.update(data["properties"])
        if "labels" in data:
            entity.labels = data["labels"]
        entity.updated_at = datetime.now().isoformat()
        self._engine.add_entity(entity)
        return self.get_node(node_id)

    def delete_node(self, node_id: str) -> bool:
        return self._engine.delete_entity(node_id)

    def search_nodes(self, keyword: str) -> List[Dict[str, Any]]:
        entities = self._engine.find_entities(name=keyword)
        return [{
            "id": e.id,
            "name": e.name,
            "type": e.entity_type.value if hasattr(e.entity_type, 'value') else e.entity_type,
            "properties": e.properties,
            "labels": e.labels,
            "created_at": e.created_at,
            "updated_at": e.updated_at,
        } for e in entities]

    def get_stats(self) -> Dict[str, Any]:
        stats = self._engine.get_stats()
        return {
            "node_count": stats["entity_count"],
            "edge_count": stats["relation_count"],
        }


_legacy_service: Optional[_LegacyAdapter] = None


def get_knowledge_graph_service():
    global _legacy_service
    if _legacy_service is None:
        _legacy_service = _LegacyAdapter()
    return _legacy_service