"""Cross-reference engine for audit entities - MT-1.

索引审计实体间的关系(项目、发现、案例、法规、底稿),
支持关系查询与图谱构建。
"""
from __future__ import annotations

import threading
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EntityType(str, Enum):
    """审计实体类型。"""

    PROJECT = "project"
    FINDING = "finding"
    CASE = "case"
    REGULATION = "regulation"
    WORKPAPER = "workpaper"


class RelationshipType(str, Enum):
    """关系类型。"""

    REFERENCES = "references"
    SIMILAR_TO = "similar_to"
    CONTRADICTS = "contradicts"
    SUPPORTS = "supports"


@dataclass(slots=True)
class Entity:
    """审计实体。"""

    entity_id: str
    entity_type: EntityType
    title: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


@dataclass(slots=True)
class Relationship:
    """实体间的关系。"""

    relationship_id: str
    source_id: str
    source_type: EntityType
    target_id: str
    target_type: EntityType
    relationship_type: RelationshipType
    weight: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)


class CrossRefEngine:
    """交叉引用引擎:索引审计实体间的关系。

    支持:
      - 实体索引与查询
      - 关系创建与查询
      - 关系图谱构建
    """

    def __init__(self) -> None:
        self._entities: dict[str, Entity] = {}
        self._relationships: dict[str, Relationship] = {}
        # 索引: entity_id -> set[relationship_id]
        self._entity_rels: dict[str, set[str]] = defaultdict(set)
        # 索引: (entity_type, entity_id) -> set[entity_id] (通过关系关联)
        self._related_by_type: dict[tuple[str, str], set[str]] = defaultdict(set)
        self._lock = threading.RLock()

    @property
    def entity_count(self) -> int:
        return len(self._entities)

    @property
    def relationship_count(self) -> int:
        return len(self._relationships)

    def index_entity(
        self,
        entity_id: str,
        entity_type: EntityType | str,
        title: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """索引一个实体,返回实体 ID。

        Args:
            entity_id: 实体 ID,为空时自动生成
            entity_type: 实体类型
            title: 实体标题
            metadata: 附加元数据

        Returns:
            实体 ID
        """
        if isinstance(entity_type, str):
            entity_type = EntityType(entity_type)
        with self._lock:
            if not entity_id:
                entity_id = str(uuid.uuid4())
            entity = Entity(
                entity_id=entity_id,
                entity_type=entity_type,
                title=title,
                metadata=metadata or {},
            )
            self._entities[entity_id] = entity
            return entity_id

    def add_relationship(
        self,
        source_id: str,
        target_id: str,
        relationship_type: RelationshipType | str,
        weight: float = 1.0,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """添加实体间的关系。

        Args:
            source_id: 源实体 ID
            target_id: 目标实体 ID
            relationship_type: 关系类型
            weight: 关系权重(0-1)
            metadata: 附加元数据

        Returns:
            关系 ID

        Raises:
            ValueError: 源或目标实体不存在
        """
        if isinstance(relationship_type, str):
            relationship_type = RelationshipType(relationship_type)
        with self._lock:
            source = self._entities.get(source_id)
            target = self._entities.get(target_id)
            if source is None:
                raise ValueError(f"源实体不存在: {source_id}")
            if target is None:
                raise ValueError(f"目标实体不存在: {target_id}")
            rel_id = str(uuid.uuid4())
            rel = Relationship(
                relationship_id=rel_id,
                source_id=source_id,
                source_type=source.entity_type,
                target_id=target_id,
                target_type=target.entity_type,
                relationship_type=relationship_type,
                weight=weight,
                metadata=metadata or {},
            )
            self._relationships[rel_id] = rel
            self._entity_rels[source_id].add(rel_id)
            self._entity_rels[target_id].add(rel_id)
            self._related_by_type[(source.entity_type.value, source_id)].add(target_id)
            self._related_by_type[(target.entity_type.value, target_id)].add(source_id)
            return rel_id

    def get_entity(self, entity_id: str) -> Entity | None:
        """获取实体。"""
        return self._entities.get(entity_id)

    def find_related(
        self,
        entity_id: str,
        entity_type: EntityType | str | None = None,
        relationship_type: RelationshipType | str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """查找与指定实体相关的其他实体。

        Args:
            entity_id: 实体 ID
            entity_type: 过滤目标实体类型
            relationship_type: 过滤关系类型
            limit: 最大返回数

        Returns:
            相关实体列表,每项包含 entity 和 relationship 信息
        """
        if isinstance(entity_type, str):
            entity_type = EntityType(entity_type)
        if isinstance(relationship_type, str):
            relationship_type = RelationshipType(relationship_type)

        results: list[dict[str, Any]] = []
        rel_ids = self._entity_rels.get(entity_id, set())
        for rel_id in rel_ids:
            rel = self._relationships.get(rel_id)
            if rel is None:
                continue
            if relationship_type is not None and rel.relationship_type != relationship_type:
                continue
            # 确定目标实体
            if rel.source_id == entity_id:
                target_id = rel.target_id
            else:
                target_id = rel.source_id
            target = self._entities.get(target_id)
            if target is None:
                continue
            if entity_type is not None and target.entity_type != entity_type:
                continue
            results.append({
                "entity": {
                    "entity_id": target.entity_id,
                    "entity_type": target.entity_type.value,
                    "title": target.title,
                    "metadata": target.metadata,
                },
                "relationship": {
                    "relationship_id": rel.relationship_id,
                    "relationship_type": rel.relationship_type.value,
                    "weight": rel.weight,
                    "source_id": rel.source_id,
                    "target_id": rel.target_id,
                    "metadata": rel.metadata,
                },
            })
        # 按权重降序排序
        results.sort(key=lambda x: x["relationship"]["weight"], reverse=True)
        return results[:limit]

    def get_cross_references(
        self,
        entity_id: str,
        depth: int = 1,
    ) -> dict[str, Any]:
        """获取实体的交叉引用图谱。

        Args:
            entity_id: 实体 ID
            depth: 遍历深度(1=直接关联,2=二跳关联)

        Returns:
            图谱数据,包含 nodes 和 edges
        """
        nodes: dict[str, dict[str, Any]] = {}
        edges: list[dict[str, Any]] = []
        visited: set[str] = set()
        added_edges: set[str] = set()

        def _traverse(eid: str, current_depth: int) -> None:
            if eid in visited:
                return
            visited.add(eid)
            entity = self._entities.get(eid)
            if entity is None:
                return
            nodes[eid] = {
                "entity_id": entity.entity_id,
                "entity_type": entity.entity_type.value,
                "title": entity.title,
                "metadata": entity.metadata,
            }
            # 只在 current_depth < depth 时展开边
            if current_depth >= depth:
                return
            rel_ids = self._entity_rels.get(eid, set())
            for rel_id in rel_ids:
                rel = self._relationships.get(rel_id)
                if rel is None:
                    continue
                if rel_id not in added_edges:
                    edges.append({
                        "relationship_id": rel.relationship_id,
                        "source_id": rel.source_id,
                        "target_id": rel.target_id,
                        "relationship_type": rel.relationship_type.value,
                        "weight": rel.weight,
                    })
                    added_edges.add(rel_id)
                # 确定下一跳目标
                next_id = rel.target_id if rel.source_id == eid else rel.source_id
                if next_id not in visited:
                    _traverse(next_id, current_depth + 1)

        _traverse(entity_id, 0)
        return {
            "nodes": list(nodes.values()),
            "edges": edges,
            "center_entity_id": entity_id,
            "depth": depth,
        }

    def statistics(self) -> dict[str, Any]:
        """返回引擎统计信息。"""
        by_type: dict[str, int] = defaultdict(int)
        for e in self._entities.values():
            by_type[e.entity_type.value] += 1
        by_rel_type: dict[str, int] = defaultdict(int)
        for r in self._relationships.values():
            by_rel_type[r.relationship_type.value] += 1
        return {
            "entity_count": self.entity_count,
            "relationship_count": self.relationship_count,
            "by_entity_type": dict(by_type),
            "by_relationship_type": dict(by_rel_type),
        }

    def reset(self) -> None:
        """重置引擎（测试/调试用）。"""
        with self._lock:
            self._entities.clear()
            self._relationships.clear()
            self._entity_rels.clear()
            self._related_by_type.clear()

    def remove_entity(self, entity_id: str) -> bool:
        """移除实体及其所有关系。"""
        with self._lock:
            entity = self._entities.pop(entity_id, None)
            if entity is None:
                return False
            rel_ids = self._entity_rels.pop(entity_id, set())
            for rel_id in rel_ids:
                rel = self._relationships.pop(rel_id, None)
                if rel is None:
                    continue
                # 清理对端索引
                other_id = rel.target_id if rel.source_id == entity_id else rel.source_id
                self._entity_rels[other_id].discard(rel_id)
                self._related_by_type[(entity.entity_type.value, entity_id)].discard(other_id)
                self._related_by_type[(rel.target_type.value if rel.source_id == entity_id else rel.source_type.value, other_id)].discard(entity_id)
            # 清理类型索引
            self._related_by_type.pop((entity.entity_type.value, entity_id), None)
            return True

    def remove_relationship(self, relationship_id: str) -> bool:
        """移除关系。"""
        with self._lock:
            rel = self._relationships.pop(relationship_id, None)
            if rel is None:
                return False
            self._entity_rels[rel.source_id].discard(relationship_id)
            self._entity_rels[rel.target_id].discard(relationship_id)
            self._related_by_type[(rel.source_type.value, rel.source_id)].discard(rel.target_id)
            self._related_by_type[(rel.target_type.value, rel.target_id)].discard(rel.source_id)
            return True


__all__ = [
    "EntityType",
    "RelationshipType",
    "Entity",
    "Relationship",
    "CrossRefEngine",
]
