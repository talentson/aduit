"""R151: 知识图谱核心数据结构。

定义:
  - Entity: 实体(法规、项目、案例等)
  - Relation: 实体间关系
  - KnowledgeGraph: 图谱主类
"""
from __future__ import annotations

import math
import re
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable


class EntityType(str, Enum):
    """实体类型。"""

    REGULATION = "法规"
    CASE = "案例"
    METHOD = "方法"
    PROJECT = "项目"
    ISSUE = "问题"
    RISK = "风险"
    CONTROL = "控制点"
    TERM = "术语"
    ORGANIZATION = "机构"
    PERSON = "人员"


class RelationType(str, Enum):
    """关系类型。"""

    REFERENCES = "引用"          # 案例 -> 法规
    APPLIES = "适用"             # 方法 -> 法规
    DETECTS = "发现"             # 方法 -> 问题
    INVOLVES = "涉及"             # 案例 -> 项目
    HAS_RISK = "存在风险"        # 项目 -> 风险
    MITIGATED_BY = "缓解自"      # 风险 -> 控制点
    BELONGS_TO = "属于"          # 子类 -> 父类
    SIMILAR_TO = "相似"          # 同义/近义
    PREREQUISITE = "前置"        # 前置条件
    FOLLOWS = "后续"             # 后续步骤


@dataclass(slots=True)
class Entity:
    """图谱实体。"""

    id: str
    name: str
    type: EntityType
    description: str = ""
    aliases: set[str] = field(default_factory=set)
    attributes: dict[str, str] = field(default_factory=dict)
    source: str = ""            # 来源(法规/案例/方法 ID)
    created_at: float = field(default_factory=time.time)

    def matches(self, query: str) -> bool:
        """模糊匹配名称或别名。"""
        if not query:
            return False
        q = query.strip().lower()
        if q in self.name.lower():
            return True
        return any(q in a.lower() for a in self.aliases)


@dataclass(slots=True)
class Relation:
    """实体间关系。"""

    src: str                    # 源实体 ID
    dst: str                    # 目标实体 ID
    type: RelationType
    weight: float = 1.0         # 关系强度
    evidence: str = ""          # 证据文本
    created_at: float = field(default_factory=time.time)


class KnowledgeGraph:
    """轻量级知识图谱(内存实现 + 可选持久化)。"""

    def __init__(self, *, max_entities: int = 50_000) -> None:
        self._entities: dict[str, Entity] = {}
        self._relations: list[Relation] = []
        # 邻接表
        self._out_edges: dict[str, list[Relation]] = defaultdict(list)
        self._in_edges: dict[str, list[Relation]] = defaultdict(list)
        # 类型索引
        self._by_type: dict[EntityType, set[str]] = defaultdict(set)
        # 名称索引(用于查询)
        self._name_index: dict[str, str] = {}
        self._max_entities = max_entities
        self._lock = threading.RLock()

    # ────────────────── 实体管理 ──────────────────

    def add_entity(self, entity: Entity) -> bool:
        """添加实体。返回是否新增。"""
        with self._lock:
            if entity.id in self._entities:
                # 已存在 → 更新属性
                existing = self._entities[entity.id]
                existing.aliases.update(entity.aliases)
                existing.attributes.update(entity.attributes)
                if entity.description:
                    existing.description = entity.description
                return False
            if len(self._entities) >= self._max_entities:
                return False
            self._entities[entity.id] = entity
            self._by_type[entity.type].add(entity.id)
            self._name_index[entity.name.lower()] = entity.id
            for alias in entity.aliases:
                self._name_index[alias.lower()] = entity.id
            return True

    def get_entity(self, entity_id: str) -> Entity | None:
        return self._entities.get(entity_id)

    def find_by_name(self, name: str) -> Entity | None:
        """按名称或别名查找实体。"""
        if not name:
            return None
        eid = self._name_index.get(name.lower())
        if eid:
            return self._entities.get(eid)
        # 模糊匹配
        for ent in self._entities.values():
            if ent.matches(name):
                return ent
        return None

    def entities_by_type(self, etype: EntityType) -> list[Entity]:
        return [self._entities[eid] for eid in self._by_type.get(etype, set())]

    @property
    def entity_count(self) -> int:
        return len(self._entities)

    @property
    def relation_count(self) -> int:
        return len(self._relations)

    # ────────────────── 关系管理 ──────────────────

    def add_relation(
        self,
        src: str,
        dst: str,
        rel_type: RelationType,
        *,
        weight: float = 1.0,
        evidence: str = "",
    ) -> bool:
        """添加关系。返回是否新增。"""
        with self._lock:
            if src not in self._entities or dst not in self._entities:
                return False
            # 去重(同源+同目标+同类型)
            for r in self._out_edges.get(src, []):
                if r.dst == dst and r.type == rel_type:
                    r.weight = max(r.weight, weight)
                    return False
            rel = Relation(
                src=src, dst=dst, type=rel_type,
                weight=weight, evidence=evidence,
            )
            self._relations.append(rel)
            self._out_edges[src].append(rel)
            self._in_edges[dst].append(rel)
            return True

    def get_relations(
        self,
        entity_id: str,
        *,
        direction: str = "out",
        rel_type: RelationType | None = None,
    ) -> list[Relation]:
        """获取实体的关系。direction: out/in/both。"""
        out_rels = self._out_edges.get(entity_id, [])
        in_rels = self._in_edges.get(entity_id, [])
        if direction == "out":
            rels = out_rels
        elif direction == "in":
            rels = in_rels
        else:
            rels = out_rels + in_rels
        if rel_type is not None:
            rels = [r for r in rels if r.type == rel_type]
        return rels

    def neighbors(
        self,
        entity_id: str,
        *,
        rel_type: RelationType | None = None,
        max_hops: int = 1,
    ) -> dict[str, list[Relation]]:
        """BFS 获取 N 跳邻居。"""
        if max_hops < 1:
            return {}
        visited: dict[str, list[Relation]] = {entity_id: []}
        frontier = [entity_id]
        for _ in range(max_hops):
            next_frontier: list[str] = []
            for node in frontier:
                rels = self.get_relations(node, direction="both", rel_type=rel_type)
                for r in rels:
                    nb = r.dst if r.src == node else r.src
                    if nb not in visited:
                        visited[nb] = visited.get(nb, []) + [r]
                        next_frontier.append(nb)
            frontier = next_frontier
        return visited

    # ────────────────── 图查询 ──────────────────

    def shortest_path(self, src: str, dst: str, *, max_depth: int = 4) -> list[str]:
        """BFS 最短路径。返回节点 ID 列表。"""
        if src not in self._entities or dst not in self._entities:
            return []
        if src == dst:
            return [src]
        visited = {src}
        frontier = [(src, [src])]
        for _ in range(max_depth):
            next_frontier: list[tuple[str, list[str]]] = []
            for node, path in frontier:
                for r in self.get_relations(node, direction="both"):
                    nb = r.dst if r.src == node else r.src
                    if nb in visited:
                        continue
                    new_path = path + [nb]
                    if nb == dst:
                        return new_path
                    visited.add(nb)
                    next_frontier.append((nb, new_path))
            frontier = next_frontier
            if not frontier:
                break
        return []

    def related_entities(
        self,
        entity_id: str,
        *,
        rel_type: RelationType | None = None,
        top_k: int = 10,
    ) -> list[tuple[Entity, float]]:
        """获取相关实体,按 PageRank-like 分数排序。"""
        neighbors = self.neighbors(entity_id, rel_type=rel_type, max_hops=2)
        scores: dict[str, float] = defaultdict(float)
        for nb_id, rels in neighbors.items():
            if nb_id == entity_id:
                continue
            for r in rels:
                scores[nb_id] += r.weight
        # 加上类型多样性奖励
        seen_types: set[EntityType] = set()
        ent = self._entities.get(entity_id)
        if ent:
            seen_types.add(ent.type)
        results: list[tuple[Entity, float]] = []
        for eid, sc in sorted(scores.items(), key=lambda x: -x[1])[:top_k]:
            e = self._entities.get(eid)
            if e is None:
                continue
            if e.type not in seen_types:
                sc *= 1.2
                seen_types.add(e.type)
            results.append((e, sc))
        return results

    def stats(self) -> dict[str, int]:
        """图谱统计信息。"""
        return {
            "entities": len(self._entities),
            "relations": len(self._relations),
            "types": len(self._by_type),
            "orphan_entities": sum(
                1 for eid in self._entities
                if not self._out_edges.get(eid) and not self._in_edges.get(eid)
            ),
        }

    def clear(self) -> None:
        with self._lock:
            self._entities.clear()
            self._relations.clear()
            self._out_edges.clear()
            self._in_edges.clear()
            self._by_type.clear()
            self._name_index.clear()


# 全局图谱实例(可被业务覆盖)
_global_graph: KnowledgeGraph | None = None


def get_global_graph() -> KnowledgeGraph:
    """获取全局知识图谱(单例)。"""
    global _global_graph
    if _global_graph is None:
        _global_graph = KnowledgeGraph()
    return _global_graph


def reset_global_graph() -> None:
    """重置全局图谱(测试用)。"""
    global _global_graph
    _global_graph = None
