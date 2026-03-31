"""
增强版知识图谱服务
优化图谱构建、关系识别、可视化和查询性能
"""

import json
import time
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field
from collections import defaultdict, deque
from datetime import datetime
import re
import math

import numpy as np

from app.core.logger import logger


@dataclass
class Entity:
    """实体"""
    id: str
    name: str
    entity_type: str
    properties: Dict[str, Any] = field(default_factory=dict)
    aliases: List[str] = field(default_factory=list)
    confidence: float = 1.0
    source: str = ""
    frequency: int = 1


@dataclass
class Relation:
    """关系"""
    id: str
    source_id: str
    target_id: str
    relation_type: str
    properties: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0
    bidirectional: bool = False


@dataclass
class KnowledgeGraph:
    """知识图谱"""
    entities: Dict[str, Entity] = field(default_factory=dict)
    relations: Dict[str, Relation] = field(default_factory=dict)
    entity_index: Dict[str, List[str]] = field(default_factory=dict)
    relation_index: Dict[str, List[str]] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""
    statistics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entities": {k: {
                "id": v.id,
                "name": v.name,
                "entity_type": v.entity_type,
                "properties": v.properties,
                "aliases": v.aliases,
                "confidence": v.confidence,
                "source": v.source,
                "frequency": v.frequency
            } for k, v in self.entities.items()},
            "relations": {k: {
                "id": v.id,
                "source_id": v.source_id,
                "target_id": v.target_id,
                "relation_type": v.relation_type,
                "properties": v.properties,
                "confidence": v.confidence,
                "bidirectional": v.bidirectional
            } for k, v in self.relations.items()},
            "statistics": self.statistics,
            "created_at": self.created_at,
            "updated_at": self.updated_at
        }


class EntityRecognizer:
    """实体识别器"""

    AUDIT_ENTITY_TYPES = {
        "人员": ["局长", "处长", "科长", "主任", "会计", "出纳", "负责人", "主管", "领导", "员工"],
        "组织": ["财政局", "审计局", "银行", "公司", "单位", "部门", "科室", "事务所", "政府"],
        "金额": ["元", "万元", "亿元", "万", "亿"],
        "时间": ["年", "月", "日", "期间"],
        "地点": ["省", "市", "县", "区", "镇", "村"],
        "文件": ["通知", "规定", "办法", "条例", "决定", "报告", "合同", "协议"],
        "违规类型": ["虚列支出", "截留", "挪用", "套取", "骗取", "超标", "违规", "违法", "违纪"],
        "法规": ["审计法", "预算法", "会计法", "政府采购法", "招标投标法"]
    }

    ENTITY_PATTERNS = {
        r"(\d{4})\s*年": ("时间", "年份"),
        r"(\d{1,2})\s*月": ("时间", "月份"),
        r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:万|亿|元)": ("金额", "货币金额"),
        r"[^\u4e00-\u9fa5a-zA-Z0-9]([A-Z]{2,}[省市区县])": ("组织", "行政区划"),
        r"[^\u4e00-\u9fa5]([某\d][县省市镇区村])": ("地点", "地名"),
    }

    def __init__(self):
        self.stopwords = self._load_stopwords()

    def _load_stopwords(self) -> Set[str]:
        return {
            "的", "了", "在", "是", "和", "与", "或", "及", "为", "对", "以", "等",
            "于", "被", "向", "从", "由", "把", "给", "让", "往", "当", "而且", "但是"
        }

    def extract_entities(self, text: str, min_length: int = 2) -> List[Entity]:
        """提取实体"""
        entities = []
        entity_names = set()

        for entity_type, keywords in self.AUDIT_ENTITY_TYPES.items():
            for keyword in keywords:
                if keyword in text and len(keyword) >= min_length:
                    positions = [m.start() for m in re.finditer(re.escape(keyword), text)]
                    for pos in positions:
                        context = text[max(0, pos-20):min(len(text), pos+len(keyword)+20)]
                        entity = Entity(
                            id=self._generate_entity_id(keyword, entity_type),
                            name=keyword,
                            entity_type=entity_type,
                            properties={"context": context, "position": pos},
                            confidence=0.9,
                            source="keyword_match",
                            frequency=len(positions)
                        )
                        entities.append(entity)
                        entity_names.add((keyword, entity_type))

        for pattern, (entity_type, sub_type) in self.ENTITY_PATTERNS.items():
            for match in re.finditer(pattern, text):
                name = match.group(1) if match.groups() else match.group(0)
                if name and name not in self.stopwords and len(name) >= min_length:
                    entity = Entity(
                        id=self._generate_entity_id(name, entity_type),
                        name=name,
                        entity_type=entity_type,
                        properties={"pattern_type": sub_type, "position": match.start()},
                        confidence=0.8,
                        source="pattern_match"
                    )
                    entities.append(entity)
                    entity_names.add((name, entity_type))

        return self._deduplicate_entities(entities)

    def _generate_entity_id(self, name: str, entity_type: str) -> str:
        """生成实体ID"""
        import hashlib
        raw = f"{name}_{entity_type}"
        return hashlib.md5(raw.encode()).hexdigest()[:12]

    def _deduplicate_entities(self, entities: List[Entity]) -> List[Entity]:
        """实体去重"""
        seen = {}
        for entity in entities:
            key = (entity.name, entity.entity_type)
            if key not in seen:
                seen[key] = entity
            else:
                existing = seen[key]
                existing.frequency = max(existing.frequency, entity.frequency)
                existing.confidence = min(existing.confidence + 0.1, 1.0)

        return list(seen.values())


class RelationExtractor:
    """关系提取器"""

    AUDIT_RELATION_TYPES = {
        "属于": ["是", "属于", "为", "位于"],
        "相关": ["相关", "涉及", "关联", "涉及"],
        "违反": ["违反", "违背", "违犯", "不符合"],
        "依据": ["依据", "根据", "按照", "遵照"],
        "处理": ["处理", "处罚", "处分", "追究"],
        "资金流向": ["流入", "流出", "拨付", "支付", "转账"],
        "时间顺序": ["先", "后", "然后", "接着", "最后"],
        "因果": ["因为", "所以", "导致", "造成", "致使"],
        "并列": ["和", "与", "以及", "还包括"]
    }

    RELATION_PATTERNS = [
        (r"(\w+)[^\u4e00-\u9fa5]+违反[^\u4e00-\u9fa5]+(\w+)", "违反"),
        (r"(\w+)[^\u4e00-\u9fa5]+依据[^\u4e00-\u9fa5]+(\w+)", "依据"),
        (r"(\w+)[^\u4e00-\u9fa5]+处理[^\u4e00-\u9fa5]+(\w+)", "处理"),
        (r"(\w+)[^\u4e00-\u9fa5]+骗取[^\u4e00-\u9fa5]+(\w+)", "资金流向"),
        (r"(\w+)[^\u4e00-\u9fa5]+套取[^\u4e00-\u9fa5]+(\w+)", "资金流向"),
        (r"(\w+)[^\u4e00-\u9fa5]+挪用[^\u4e00-\u9fa5]+(\w+)", "资金流向"),
        (r"(\w+)[^\u4e00-\u9fa5]+截留[^\u4e00-\u9fa5]+(\w+)", "资金流向"),
        (r"(\w+)[^\u4e00-\u9fa5]+(超标|违规|违法)[^\u4e00-\u9fa5]+(\w+)", "违反"),
    ]

    def __init__(self):
        self.confidence_threshold = 0.6

    def extract_relations(self, text: str, entities: List[Entity]) -> List[Relation]:
        """提取关系"""
        relations = []
        entity_names = {e.name for e in entities}

        for pattern, rel_type in self.RELATION_PATTERNS:
            for match in re.finditer(pattern, text):
                groups = match.groups()
                if len(groups) >= 2:
                    source = groups[0]
                    target = groups[-1]

                    if source in entity_names and target in entity_names and source != target:
                        relation = Relation(
                            id=self._generate_relation_id(source, target, rel_type),
                            source_id=self._get_entity_id(entities, source),
                            target_id=self._get_entity_id(entities, target),
                            relation_type=rel_type,
                            confidence=self._calculate_confidence(match.group(0), text),
                            bidirectional=rel_type in ["相关", "属于"]
                        )
                        relations.append(relation)

        for entity_type1, keywords1 in EntityRecognizer.AUDIT_ENTITY_TYPES.items():
            for entity_type2, keywords2 in EntityRecognizer.AUDIT_ENTITY_TYPES.items():
                if entity_type1 != entity_type2:
                    for kw1 in keywords1:
                        for kw2 in keywords2:
                            if kw1 in text and kw2 in text:
                                pos1 = text.find(kw1)
                                pos2 = text.find(kw2)
                                if abs(pos1 - pos2) < 100:
                                    source_ent = self._find_entity(entities, kw1, entity_type1)
                                    target_ent = self._find_entity(entities, kw2, entity_type2)
                                    if source_ent and target_ent:
                                        relation = Relation(
                                            id=self._generate_relation_id(kw1, kw2, "共现"),
                                            source_id=source_ent.id,
                                            target_id=target_ent.id,
                                            relation_type="共现",
                                            confidence=0.7,
                                            bidirectional=True
                                        )
                                        relations.append(relation)

        return self._deduplicate_relations(relations)

    def _generate_relation_id(self, source: str, target: str, rel_type: str) -> str:
        import hashlib
        raw = f"{source}_{target}_{rel_type}"
        return hashlib.md5(raw.encode()).hexdigest()[:12]

    def _get_entity_id(self, entities: List[Entity], name: str) -> Optional[str]:
        for entity in entities:
            if entity.name == name:
                return entity.id
        return None

    def _find_entity(self, entities: List[Entity], name: str, entity_type: str) -> Optional[Entity]:
        for entity in entities:
            if entity.name == name and entity.entity_type == entity_type:
                return entity
        return None

    def _calculate_confidence(self, matched_text: str, full_text: str) -> float:
        """计算关系置信度"""
        base_confidence = 0.8

        context_window = 50
        match_pos = full_text.find(matched_text)
        if match_pos >= 0:
            context = full_text[max(0, match_pos-context_window):min(len(full_text), match_pos+len(matched_text)+context_window)]
            if any(connector in context for connector in ["因此", "所以", "导致", "根据"]):
                base_confidence += 0.1

        return min(base_confidence, 1.0)

    def _deduplicate_relations(self, relations: List[Relation]) -> List[Relation]:
        """关系去重"""
        seen = {}
        for relation in relations:
            key = (relation.source_id, relation.target_id, relation.relation_type)
            if key not in seen:
                seen[key] = relation
            else:
                existing = seen[key]
                existing.confidence = max(existing.confidence, relation.confidence)

        return list(seen.values())


class KnowledgeGraphBuilder:
    """知识图谱构建器"""

    def __init__(self):
        self.entity_recognizer = EntityRecognizer()
        self.relation_extractor = RelationExtractor()
        self._lock = threading.Lock()

    def build_graph(self, texts: List[str], batch_size: int = 10) -> KnowledgeGraph:
        """构建知识图谱"""
        start_time = time.time()

        graph = KnowledgeGraph(
            created_at=datetime.now().isoformat(),
            updated_at=datetime.now().isoformat()
        )

        total_texts = len(texts)
        for i in range(0, total_texts, batch_size):
            batch = texts[i:i+batch_size]
            for text in batch:
                entities = self.entity_recognizer.extract_entities(text)
                relations = self.relation_extractor.extract_relations(text, entities)

                with self._lock:
                    self._add_entities_to_graph(graph, entities)
                    self._add_relations_to_graph(graph, relations)

            logger.info(f"知识图谱构建进度: {min(i+batch_size, total_texts)}/{total_texts}")

        with self._lock:
            self._update_graph_statistics(graph)

        build_time = time.time() - start_time
        logger.info(f"知识图谱构建完成: {len(graph.entities)} 个实体, {len(graph.relations)} 个关系, 耗时 {build_time:.2f}秒")

        return graph

    def _add_entities_to_graph(self, graph: KnowledgeGraph, entities: List[Entity]):
        """添加实体到图谱"""
        for entity in entities:
            if entity.id not in graph.entities:
                graph.entities[entity.id] = entity

                if entity.entity_type not in graph.entity_index:
                    graph.entity_index[entity.entity_type] = []
                graph.entity_index[entity.entity_type].append(entity.id)

    def _add_relations_to_graph(self, graph: KnowledgeGraph, relations: List[Relation]):
        """添加关系到图谱"""
        for relation in relations:
            if relation.source_id in graph.entities and relation.target_id in graph.entities:
                if relation.id not in graph.relations:
                    graph.relations[relation.id] = relation

                    if relation.relation_type not in graph.relation_index:
                        graph.relation_index[relation.relation_type] = []
                    graph.relation_index[relation.relation_type].append(relation.id)

    def _update_graph_statistics(self, graph: KnowledgeGraph):
        """更新图谱统计信息"""
        entity_freq = []
        for entity in graph.entities.values():
            entity_freq.append({
                "id": entity.id,
                "name": entity.name,
                "type": entity.entity_type,
                "frequency": entity.frequency
            })

        entity_freq.sort(key=lambda x: x["frequency"], reverse=True)

        graph.statistics = {
            "total_entities": len(graph.entities),
            "total_relations": len(graph.relations),
            "entity_types": {k: len(v) for k, v in graph.entity_index.items()},
            "relation_types": {k: len(v) for k, v in graph.relation_index.items()},
            "most_frequent_entities": entity_freq[:10]
        }


class KnowledgeGraphQueryEngine:
    """知识图谱查询引擎"""

    def __init__(self, graph: KnowledgeGraph):
        self.graph = graph

    def find_entity_by_name(self, name: str) -> List[Entity]:
        """根据名称查找实体"""
        results = []
        name_lower = name.lower()
        for entity in self.graph.entities.values():
            if name_lower in entity.name.lower():
                results.append(entity)
            elif any(name_lower in alias.lower() for alias in entity.aliases):
                results.append(entity)
        return results

    def find_entities_by_type(self, entity_type: str) -> List[Entity]:
        """根据类型查找实体"""
        entity_ids = self.graph.entity_index.get(entity_type, [])
        return [self.graph.entities[eid] for eid in entity_ids if eid in self.graph.entities]

    def find_relations(self, entity_id: str, direction: str = "both") -> List[Relation]:
        """查找实体关系"""
        relations = []
        for relation in self.graph.relations.values():
            if direction == "both":
                if relation.source_id == entity_id or relation.target_id == entity_id:
                    relations.append(relation)
            elif direction == "outgoing":
                if relation.source_id == entity_id:
                    relations.append(relation)
            elif direction == "incoming":
                if relation.target_id == entity_id:
                    relations.append(relation)
        return relations

    def find_path(self, source_id: str, target_id: str, max_depth: int = 3) -> List[List[str]]:
        """查找两个实体间的路径"""
        if source_id not in self.graph.entities or target_id not in self.graph.entities:
            return []

        if max_depth <= 0:
            return []

        paths = []
        queue = deque([(source_id, [source_id])])
        visited = {source_id}

        while queue:
            current, path = queue.popleft()

            if len(path) > max_depth + 1:
                continue

            if current == target_id:
                paths.append(path)
                continue

            for relation in self.graph.relations.values():
                next_entity_id = None
                if relation.source_id == current and relation.target_id not in visited:
                    next_entity_id = relation.target_id
                elif relation.bidirectional and relation.target_id == current and relation.source_id not in visited:
                    next_entity_id = relation.source_id

                if next_entity_id:
                    visited.add(next_entity_id)
                    queue.append((next_entity_id, path + [next_entity_id]))

        return paths

    def find_related_entities(self, entity_id: str, max_hops: int = 2) -> List[Tuple[Entity, int]]:
        """查找相关实体"""
        if entity_id not in self.graph.entities:
            return []

        related = []
        visited = {entity_id}
        queue = deque([(entity_id, 0)])

        while queue:
            current, depth = queue.popleft()

            if depth > max_hops:
                continue

            for relation in self.graph.relations.values():
                next_entity_id = None
                if relation.source_id == current and relation.target_id not in visited:
                    next_entity_id = relation.target_id
                elif relation.target_id == current and relation.source_id not in visited:
                    next_entity_id = relation.source_id

                if next_entity_id:
                    visited.add(next_entity_id)
                    if self.graph.entities[next_entity_id]:
                        related.append((self.graph.entities[next_entity_id], depth + 1))
                    queue.append((next_entity_id, depth + 1))

        return related

    def get_subgraph(self, entity_ids: List[str], depth: int = 1) -> KnowledgeGraph:
        """获取子图"""
        subgraph = KnowledgeGraph(
            created_at=datetime.now().isoformat(),
            updated_at=datetime.now().isoformat()
        )

        entity_ids_set = set(entity_ids)

        for eid in entity_ids:
            if eid in self.graph.entities:
                subgraph.entities[eid] = self.graph.entities[eid]

        visited = set(entity_ids)
        for _ in range(depth):
            for relation in self.graph.relations.values():
                if relation.source_id in visited and relation.target_id not in visited:
                    if relation.target_id in self.graph.entities:
                        subgraph.entities[relation.target_id] = self.graph.entities[relation.target_id]
                        visited.add(relation.target_id)
                if relation.target_id in visited and relation.source_id not in visited:
                    if relation.source_id in self.graph.entities:
                        subgraph.entities[relation.source_id] = self.graph.entities[relation.source_id]
                        visited.add(relation.source_id)

        for relation in self.graph.relations.values():
            if relation.source_id in subgraph.entities and relation.target_id in subgraph.entities:
                subgraph.relations[relation.id] = relation

        self._update_subgraph_statistics(subgraph)

        return subgraph

    def _update_subgraph_statistics(self, subgraph: KnowledgeGraph):
        """更新子图统计"""
        subgraph.entity_index.clear()
        for entity in subgraph.entities.values():
            if entity.entity_type not in subgraph.entity_index:
                subgraph.entity_index[entity.entity_type] = []
            subgraph.entity_index[entity.entity_type].append(entity.id)

        subgraph.relation_index.clear()
        for relation in subgraph.relations.values():
            if relation.relation_type not in subgraph.relation_index:
                subgraph.relation_index[relation.relation_type] = []
            subgraph.relation_index[relation.relation_type].append(relation.id)

        subgraph.statistics = {
            "total_entities": len(subgraph.entities),
            "total_relations": len(subgraph.relations)
        }

    def _get_most_frequent_entities(self, graph: KnowledgeGraph, top_k: int = 10) -> List[Dict]:
        """获取最频繁的实体"""
        entities = list(graph.entities.values())
        entities.sort(key=lambda e: e.frequency, reverse=True)
        return [
            {
                "id": e.id,
                "name": e.name,
                "type": e.entity_type,
                "frequency": e.frequency
            }
            for e in entities[:top_k]
        ]

    def query_with_conditions(self, entity_type: Optional[str] = None,
                            relation_type: Optional[str] = None,
                            min_confidence: float = 0.0) -> Dict[str, Any]:
        """带条件查询"""
        results = {
            "entities": [],
            "relations": []
        }

        if entity_type:
            results["entities"] = [
                asdict(e) for e in self.find_entities_by_type(entity_type)
                if e.confidence >= min_confidence
            ]
        else:
            results["entities"] = [
                asdict(e) for e in self.graph.entities.values()
                if e.confidence >= min_confidence
            ]

        if relation_type:
            relation_ids = self.graph.relation_index.get(relation_type, [])
            for rid in relation_ids:
                relation = self.graph.relations.get(rid)
                if relation and relation.confidence >= min_confidence:
                    results["relations"].append(asdict(relation))
        else:
            results["relations"] = [
                asdict(r) for r in self.graph.relations.values()
                if r.confidence >= min_confidence
            ]

        return results


from dataclasses import asdict


class KnowledgeGraphService:
    """知识图谱服务"""

    def __init__(self):
        self.graph: Optional[KnowledgeGraph] = None
        self.query_engine: Optional[KnowledgeGraphQueryEngine] = None
        self.builder = KnowledgeGraphBuilder()
        self._lock = threading.Lock()

    def build_graph_from_texts(self, texts: List[str], batch_size: int = 10) -> Dict[str, Any]:
        """从文本构建图谱"""
        with self._lock:
            self.graph = self.builder.build_graph(texts, batch_size)
            self.query_engine = KnowledgeGraphQueryEngine(self.graph)

        return {
            "success": True,
            "statistics": self.graph.statistics,
            "graph": self.graph.to_dict()
        }

    def build_graph_from_documents(self, documents: List[Dict[str, Any]]) -> Dict[str, Any]:
        """从文档构建图谱"""
        texts = []
        for doc in documents:
            content = doc.get("content", "")
            if content:
                texts.append(content)
            if doc.get("chunks"):
                texts.extend(doc["chunks"])

        return self.build_graph_from_texts(texts)

    def query_entity(self, name: str) -> Dict[str, Any]:
        """查询实体"""
        if not self.query_engine:
            return {"success": False, "error": "图谱未构建"}

        entities = self.query_engine.find_entity_by_name(name)
        results = []
        for entity in entities:
            relations = self.query_engine.find_relations(entity.id)
            results.append({
                "entity": asdict(entity),
                "relations": [asdict(r) for r in relations]
            })

        return {"success": True, "results": results}

    def query_path(self, source_name: str, target_name: str, max_depth: int = 3) -> Dict[str, Any]:
        """查询路径"""
        if not self.query_engine:
            return {"success": False, "error": "图谱未构建"}

        source_entities = self.query_engine.find_entity_by_name(source_name)
        target_entities = self.query_engine.find_entity_by_name(target_name)

        if not source_entities or not target_entities:
            return {"success": False, "error": "未找到实体"}

        paths = []
        for source in source_entities:
            for target in target_entities:
                found_paths = self.query_engine.find_path(source.id, target.id, max_depth)
                for path in found_paths:
                    path_details = []
                    for entity_id in path:
                        entity = self.graph.entities.get(entity_id)
                        if entity:
                            path_details.append({
                                "id": entity.id,
                                "name": entity.name,
                                "type": entity.entity_type
                            })
                    paths.append(path_details)

        return {"success": True, "paths": paths}

    def query_subgraph(self, entity_name: str, depth: int = 1) -> Dict[str, Any]:
        """查询子图"""
        if not self.query_engine:
            return {"success": False, "error": "图谱未构建"}

        entities = self.query_engine.find_entity_by_name(entity_name)
        if not entities:
            return {"success": False, "error": "未找到实体"}

        entity_ids = [e.id for e in entities]
        subgraph = self.query_engine.get_subgraph(entity_ids, depth)

        return {
            "success": True,
            "graph": subgraph.to_dict()
        }

    def export_graph(self, format: str = "json") -> Dict[str, Any]:
        """导出图谱"""
        if not self.graph:
            return {"success": False, "error": "图谱未构建"}

        if format == "json":
            return {
                "success": True,
                "data": self.graph.to_dict()
            }
        elif format == "cytoscape":
            return {
                "success": True,
                "data": self._export_cytoscape_format()
            }
        else:
            return {"success": False, "error": f"不支持的格式: {format}"}

    def _export_cytoscape_format(self) -> Dict[str, Any]:
        """导出为Cytoscape格式"""
        nodes = []
        for entity in self.graph.entities.values():
            nodes.append({
                "data": {
                    "id": entity.id,
                    "label": entity.name,
                    "type": entity.entity_type,
                    "frequency": entity.frequency
                }
            })

        edges = []
        for relation in self.graph.relations.values():
            edges.append({
                "data": {
                    "id": relation.id,
                    "source": relation.source_id,
                    "target": relation.target_id,
                    "label": relation.relation_type,
                    "weight": relation.confidence
                }
            })

        return {"nodes": nodes, "edges": edges}


_knowledge_graph_service: Optional[KnowledgeGraphService] = None


def get_knowledge_graph_service() -> KnowledgeGraphService:
    """获取知识图谱服务单例"""
    global _knowledge_graph_service
    if _knowledge_graph_service is None:
        _knowledge_graph_service = KnowledgeGraphService()
    return _knowledge_graph_service
