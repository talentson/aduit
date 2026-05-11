import os
from typing import Dict, List, Any, Optional
from dataclasses import asdict

try:
    from neo4j import GraphDatabase
    NEO4J_AVAILABLE = True
except ImportError:
    NEO4J_AVAILABLE = False

from app.services.knowledge_graph import (
    KnowledgeGraphService as InMemoryKGService,
    KnowledgeGraphBuilder,
    KnowledgeGraphQueryEngine
)
from app.services.interfaces.retrieval import IKnowledgeGraphStorage
from app.core.container import injectable


@injectable()
class Neo4jKnowledgeGraphService(IKnowledgeGraphStorage):
    """Neo4j知识图谱服务"""

    def __init__(
        self,
        uri: str = None,
        username: str = None,
        password: str = None,
        database: str = "neo4j"
    ):
        self.uri = uri or os.environ.get("NEO4J_URI", "bolt://localhost:7687")
        self.username = username or os.environ.get("NEO4J_USER", "neo4j")
        self.password = password or os.environ.get("NEO4J_PASSWORD", "password")
        self.database = database
        
        self._driver = None
        self._in_memory_service = InMemoryKGService()
        self._use_neo4j = False
        self._connect()

    def _connect(self):
        if not NEO4J_AVAILABLE:
            logger.info("Neo4j驱动未安装，使用内存知识图谱")
            self._use_neo4j = False
            return

        try:
            self._driver = GraphDatabase.driver(
                self.uri,
                auth=(self.username, self.password)
            )
            self._driver.verify_connectivity()
            self._use_neo4j = True
            self._init_schema()
            logger.info("Neo4j连接成功")
        except Exception as e:
            logger.info(f"Neo4j连接失败，使用内存知识图谱: {e}")
            self._use_neo4j = False

    def _init_schema(self):
        if not self._use_neo4j or not self._driver:
            return

        with self._driver.session(database=self.database) as session:
            session.run("""
                CREATE CONSTRAINT IF NOT EXISTS FOR (e:Entity) 
                REQUIRE e.id IS UNIQUE
            """)
            session.run("""
                CREATE CONSTRAINT IF NOT EXISTS FOR (r:Relation) 
                REQUIRE r.id IS UNIQUE
            """)

    def add_entity(self, entity: Dict[str, Any]) -> bool:
        if not self._use_neo4j or not self._driver:
            return self._in_memory_add_entity(entity)

        try:
            with self._driver.session(database=self.database) as session:
                session.run("""
                    MERGE (e:Entity {id: $id})
                    SET e.name = $name,
                        e.entity_type = $entity_type,
                        e.properties = $properties,
                        e.confidence = $confidence
                """, **entity)
            return True
        except Exception as e:
            logger.info(f"添加实体失败: {e}")
            return False

    def _in_memory_add_entity(self, entity: Dict[str, Any]) -> bool:
        from app.services.knowledge_graph import Entity
        try:
            ent = Entity(
                id=entity.get("id", ""),
                name=entity.get("name", ""),
                entity_type=entity.get("entity_type", ""),
                properties=entity.get("properties", {}),
                confidence=entity.get("confidence", 1.0)
            )
            self._in_memory_service.graph.entities[ent.id] = ent
            return True
        except Exception as e:
            logger.info(f"内存模式添加实体失败: {e}")
            return False

    def add_relation(self, relation: Dict[str, Any]) -> bool:
        if not self._use_neo4j or not self._driver:
            return self._in_memory_add_relation(relation)

        try:
            with self._driver.session(database=self.database) as session:
                session.run("""
                    MATCH (s:Entity {id: $source_id})
                    MATCH (t:Entity {id: $target_id})
                    MERGE (s)-[r:RELATES]->(t)
                    SET r.id = $id,
                        r.relation_type = $relation_type,
                        r.properties = $properties,
                        r.confidence = $confidence
                """, **relation)
            return True
        except Exception as e:
            logger.info(f"添加关系失败: {e}")
            return False

    def _in_memory_add_relation(self, relation: Dict[str, Any]) -> bool:
        from app.services.knowledge_graph import Relation
        try:
            rel = Relation(
                id=relation.get("id", ""),
                source_id=relation.get("source_id", ""),
                target_id=relation.get("target_id", ""),
                relation_type=relation.get("relation_type", ""),
                properties=relation.get("properties", {}),
                confidence=relation.get("confidence", 1.0)
            )
            self._in_memory_service.graph.relations[rel.id] = rel
            return True
        except Exception as e:
            logger.info(f"内存模式添加关系失败: {e}")
            return False

    def query_entity(self, name: str) -> List[Dict[str, Any]]:
        if not self._use_neo4j or not self._driver:
            return self._in_memory_query_entity(name)

        try:
            with self._driver.session(database=self.database) as session:
                result = session.run("""
                    MATCH (e:Entity)
                    WHERE e.name CONTAINS $name OR e.entity_type CONTAINS $name
                    RETURN e.id as id, e.name as name, e.entity_type as entity_type,
                           e.properties as properties, e.confidence as confidence
                """, name=name)

                entities = []
                for record in result:
                    entities.append(dict(record))
                return entities
        except Exception as e:
            logger.info(f"查询实体失败: {e}")
            return []

    def _in_memory_query_entity(self, name: str) -> List[Dict[str, Any]]:
        result = self._in_memory_service.query_entity(name)
        entities = []
        for item in result.get("results", []):
            entities.append(item.get("entity", {}))
        return entities

    def query_path(self, source: str, target: str, max_depth: int = 3) -> List[List[Dict[str, Any]]]:
        source_entities = self.query_entity(source)
        target_entities = self.query_entity(target)

        if not source_entities or not target_entities:
            return []

        source_id = source_entities[0].get("id")
        target_id = target_entities[0].get("id")

        if not self._use_neo4j or not self._driver:
            return self._in_memory_query_path(source_id, target_id, max_depth)

        try:
            with self._driver.session(database=self.database) as session:
                result = session.run("""
                    MATCH path = (s:Entity {id: $source_id})-[:RELATES*1..$max_depth]->(t:Entity {id: $target_id})
                    RETURN path
                    LIMIT 10
                """, source_id=source_id, target_id=target_id, max_depth=max_depth)

                paths = []
                for record in result:
                    path = record["path"]
                    path_data = []
                    for node in path.nodes:
                        path_data.append({
                            "id": node.get("id"),
                            "name": node.get("name"),
                            "entity_type": node.get("entity_type")
                        })
                    paths.append(path_data)
                return paths
        except Exception as e:
            logger.info(f"查询路径失败: {e}")
            return []

    def _in_memory_query_path(self, source_id: str, target_id: str, max_depth: int) -> List[List[Dict[str, Any]]]:
        result = self._in_memory_service.query_path(source_id, target_id, max_depth)
        return result.get("paths", [])

    def get_related_entities(self, entity_id: str, max_hops: int = 2) -> List[Dict[str, Any]]:
        if not self._use_neo4j or not self._driver:
            return self._in_memory_get_related_entities(entity_id, max_hops)

        try:
            with self._driver.session(database=self.database) as session:
                result = session.run("""
                    MATCH (e:Entity {id: $entity_id})-[r:RELATES*1..$max_hops]-(related:Entity)
                    RETURN DISTINCT related.id as id, related.name as name,
                           related.entity_type as entity_type
                """, entity_id=entity_id, max_hops=max_hops)

                entities = []
                for record in result:
                    entities.append(dict(record))
                return entities
        except Exception as e:
            logger.info(f"查询相关实体失败: {e}")
            return []

    def _in_memory_get_related_entities(self, entity_id: str, max_hops: int) -> List[Dict[str, Any]]:
        if not self._in_memory_service.query_engine:
            return []
        
        related = self._in_memory_service.query_engine.find_related_entities(entity_id, max_hops)
        return [
            {"id": e[0].id, "name": e[0].name, "entity_type": e[0].entity_type, "hops": e[1]}
            for e in related
        ]

    def build_from_texts(self, texts: List[str]) -> bool:
        result = self._in_memory_service.build_graph_from_texts(texts)
        if not result.get("success"):
            return False

        for entity in self._in_memory_service.graph.entities.values():
            self.add_entity(asdict(entity))

        for relation in self._in_memory_service.graph.relations.values():
            self.add_relation(asdict(relation))

        return True

    def close(self):
        if self._driver:
            self._driver.close()

    def __del__(self):
        self.close()


_neo4j_kg_service: Optional[Neo4jKnowledgeGraphService] = None


def get_neo4j_kg_service() -> Neo4jKnowledgeGraphService:
    global _neo4j_kg_service
    if _neo4j_kg_service is None:
        _neo4j_kg_service = Neo4jKnowledgeGraphService()
    return _neo4j_kg_service