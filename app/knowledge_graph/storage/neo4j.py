from typing import Dict, List, Any, Optional
from app.knowledge_graph.models import Entity, Relation
from app.knowledge_graph.storage.base import StorageBackend


class Neo4jBackend(StorageBackend):
    backend_name = "neo4j"

    def __init__(self, uri: str = None, user: str = None, password: str = None):
        self._available = False
        try:
            import os
            from neo4j import GraphDatabase
            self.uri = uri or os.environ.get("NEO4J_URI", "bolt://localhost:7687")
            self.user = user or os.environ.get("NEO4J_USER", "neo4j")
            self.password = password or os.environ.get("NEO4J_PASSWORD", "password")
            self._driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
            self._driver.verify_connectivity()
            self._available = True
        except ImportError:
            pass
        except Exception:
            pass

    def _check_available(self):
        if not self._available:
            raise RuntimeError("Neo4j is not available")

    def add_entity(self, entity: Entity) -> bool:
        self._check_available()
        try:
            with self._driver.session() as session:
                result = session.run(
                    "MERGE (e:Entity {id: $id}) SET e.name = $name, e.entity_type = $type",
                    id=entity.id, name=entity.name,
                    type=entity.entity_type.value if hasattr(entity.entity_type, 'value') else entity.entity_type,
                )
                return result.consume().counters.nodes_created > 0
        except Exception:
            return False

    def add_entities_batch(self, entities: List[Entity]) -> int:
        self._check_available()
        count = 0
        for e in entities:
            if self.add_entity(e):
                count += 1
        return count

    def get_entity(self, entity_id: str) -> Optional[Entity]:
        self._check_available()
        try:
            with self._driver.session() as session:
                result = session.run(
                    "MATCH (e:Entity {id: $id}) RETURN e.name as name, e.entity_type as type",
                    id=entity_id
                )
                record = result.single()
                if record:
                    return Entity(id=entity_id, name=record["name"], entity_type=record["type"])
        except Exception:
            pass
        return None

    def find_entities(self, name: str = None, entity_type: str = None) -> List[Entity]:
        self._check_available()
        if not self._available:
            return []

    def delete_entity(self, entity_id: str) -> bool:
        self._check_available()
        try:
            with self._driver.session() as session:
                result = session.run("MATCH (e:Entity {id: $id}) DETACH DELETE e", id=entity_id)
                return result.consume().counters.nodes_deleted > 0
        except Exception:
            return False

    def add_relation(self, relation: Relation) -> bool:
        self._check_available()
        try:
            with self._driver.session() as session:
                result = session.run(
                    "MATCH (s:Entity {id: $sid}), (t:Entity {id: $tid}) "
                    "MERGE (s)-[r:RELATES {type: $type}]->(t)",
                    sid=relation.source_id, tid=relation.target_id,
                    type=relation.relation_type.value if hasattr(relation.relation_type, 'value') else relation.relation_type,
                )
                return result.consume().counters.relationships_created > 0
        except Exception:
            return False

    def add_relations_batch(self, relations: List[Relation]) -> int:
        count = 0
        for r in relations:
            if self.add_relation(r):
                count += 1
        return count

    def get_relations(self, entity_id: str, direction: str = "both") -> List[Relation]:
        self._check_available()
        return []

    def find_path(self, source_id: str, target_id: str, max_depth: int) -> List[List[str]]:
        self._check_available()
        return []

    def count(self) -> Dict[str, int]:
        self._check_available()
        try:
            with self._driver.session() as session:
                nodes = session.run("MATCH (n:Entity) RETURN count(n) as c").single()["c"]
                rels = session.run("MATCH ()-[r:RELATES]->() RETURN count(r) as c").single()["c"]
                return {"entities": nodes, "relations": rels}
        except Exception:
            return {"entities": 0, "relations": 0}

    def clear(self):
        self._check_available()
        try:
            with self._driver.session() as session:
                session.run("MATCH (n) DETACH DELETE n")
        except Exception:
            pass

    def export_all(self) -> Dict[str, Any]:
        self._check_available()
        return {"entities": [], "relations": []}

    def import_all(self, data: Dict[str, Any]):
        self._check_available()
        self.add_entities_batch([
            Entity(
                id=e["id"], name=e["name"],
                entity_type=e.get("entity_type", e.get("type", "自定义")),
                properties=e.get("properties", {}),
                labels=e.get("labels", []),
            ) for e in data.get("entities", [])
        ])