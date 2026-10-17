"""R151: 知识图谱核心数据结构。

定义:
  - Entity: 实体(法规、项目、案例等)
  - Relation: 实体间关系
  - KnowledgeGraph: 图谱主类
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum


class EntityType(StrEnum):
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
    SUBJECT = "主体"
    BEHAVIOR = "行为类型"


class RelationType(StrEnum):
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
    AUDITS = "审计"              # 审计主体 -> 被审计对象
    AUDITED_BY = "被审计"        # 被审计对象 -> 审计主体
    PUNISHES = "处理处罚"        # 法规/主体 -> 违规行为
    BASED_ON = "依据"            # 结论/处理 -> 法规
    EVIDENCES = "取证于"         # 证据来源于
    CAUSES = "导致"              # 因果关系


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

    def get_relations_batch(
        self,
        entity_ids: Iterable[str],
        *,
        direction: str = "out",
        rel_type: RelationType | None = None,
    ) -> dict[str, list[Relation]]:
        """R15: 批量获取多个实体的关系,单次遍历避免 N+1 调用。

        与多次调用 get_relations 不同,本方法一次性返回所有请求实体的
        关系映射,调用方无需在循环中逐个查询。
        """
        id_set = set(entity_ids)
        result: dict[str, list[Relation]] = {eid: [] for eid in id_set}
        if direction == "out":
            for eid in id_set:
                rels = self._out_edges.get(eid, [])
                result[eid] = [r for r in rels if rel_type is None or r.type == rel_type]
        elif direction == "in":
            for eid in id_set:
                rels = self._in_edges.get(eid, [])
                result[eid] = [r for r in rels if rel_type is None or r.type == rel_type]
        else:  # both
            for eid in id_set:
                rels = self._out_edges.get(eid, []) + self._in_edges.get(eid, [])
                result[eid] = [r for r in rels if rel_type is None or r.type == rel_type]
        return result

    def neighbors(
        self,
        entity_id: str,
        *,
        rel_type: RelationType | None = None,
        max_hops: int = 1,
    ) -> dict[str, list[Relation]]:
        """BFS 获取 N 跳邻居。

        R15: 使用 get_relations_batch 批量加载每跳 frontier 的关系,
        避免 N+1 调用。
        """
        if max_hops < 1:
            return {}
        visited: dict[str, list[Relation]] = {entity_id: []}
        frontier = [entity_id]
        for _ in range(max_hops):
            if not frontier:
                break
            # R15: 批量获取当前 frontier 所有节点的关系
            batch = self.get_relations_batch(
                frontier, direction="both", rel_type=rel_type,
            )
            next_frontier: list[str] = []
            for node in frontier:
                rels = batch.get(node, [])
                for r in rels:
                    nb = r.dst if r.src == node else r.src
                    if nb not in visited:
                        visited[nb] = visited.get(nb, []) + [r]
                        next_frontier.append(nb)
            frontier = next_frontier
        return visited

    # ────────────────── 图查询 ──────────────────

    def shortest_path(self, src: str, dst: str, *, max_depth: int = 4) -> list[str]:
        """BFS 最短路径。返回节点 ID 列表。

        R15: 使用 get_relations_batch 批量加载每跳 frontier 的关系。
        """
        if src not in self._entities or dst not in self._entities:
            return []
        if src == dst:
            return [src]
        visited = {src}
        frontier = [(src, [src])]
        for _ in range(max_depth):
            if not frontier:
                break
            # R15: 批量获取当前 frontier 所有节点的关系
            frontier_ids = [node for node, _ in frontier]
            batch = self.get_relations_batch(frontier_ids, direction="both")
            next_frontier: list[tuple[str, list[str]]] = []
            for node, path in frontier:
                for r in batch.get(node, []):
                    nb = r.dst if r.src == node else r.src
                    if nb in visited:
                        continue
                    new_path = path + [nb]
                    if nb == dst:
                        return new_path
                    visited.add(nb)
                    next_frontier.append((nb, new_path))
            frontier = next_frontier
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

    def get_all_relations(self, *, limit: int = 500) -> list[Relation]:
        """获取全部关系列表（供前端可视化使用）。"""
        return list(self._relations[:limit])

    def to_dict(self) -> dict:
        """序列化图谱为字典。"""
        return {
            "entities": [
                {
                    "id": e.id, "name": e.name, "type": e.type.value,
                    "description": e.description,
                    "aliases": list(e.aliases),
                    "attributes": e.attributes,
                    "source": e.source,
                }
                for e in self._entities.values()
            ],
            "relations": [
                {
                    "src": r.src, "dst": r.dst, "type": r.type.value,
                    "weight": r.weight, "evidence": r.evidence,
                }
                for r in self._relations
            ],
        }

    def load_from_dict(self, data: dict) -> None:
        """从字典加载图谱（覆盖现有数据）。"""
        with self._lock:
            self.clear()
            for ed in data.get("entities", []):
                etype = EntityType(ed["type"]) if ed.get("type") in [t.value for t in EntityType] else EntityType.TERM
                ent = Entity(
                    id=ed["id"], name=ed["name"], type=etype,
                    description=ed.get("description", ""),
                    aliases=set(ed.get("aliases", [])),
                    attributes=ed.get("attributes", {}),
                    source=ed.get("source", ""),
                )
                self.add_entity(ent)
            for rd in data.get("relations", []):
                try:
                    rtype = RelationType(rd["type"])
                except ValueError:
                    continue
                self.add_relation(
                    rd["src"], rd["dst"], rtype,
                    weight=rd.get("weight", 1.0),
                    evidence=rd.get("evidence", ""),
                )

    def save(self, path: str) -> None:
        """保存图谱到JSON文件。"""
        import json
        import os
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)

    def load(self, path: str) -> bool:
        """从JSON文件加载图谱。返回是否成功。"""
        import json
        import os
        if not os.path.exists(path):
            return False
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self.load_from_dict(data)
            return True
        except Exception:
            return False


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
