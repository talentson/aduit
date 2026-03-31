"""
知识图谱自演进模块
实现知识图谱的自动更新、关系推理和质量评估
"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple

from app.core.logger import logger


class NodeType(Enum):
    """节点类型"""
    ENTITY = "entity"           # 实体
    CONCEPT = "concept"         # 概念
    REGULATION = "regulation"   # 法规
    CASE = "case"               # 案例
    DOCUMENT = "document"       # 文档
    TOPIC = "topic"             # 主题


class RelationType(Enum):
    """关系类型"""
    IS_A = "is_a"               # 是一种
    PART_OF = "part_of"         # 部分
    RELATED_TO = "related_to"   # 相关
    REGULATES = "regulates"     # 规范
    REFERENCES = "references"   # 引用
    SIMILAR_TO = "similar_to"   # 相似
    CONTRADICTS = "contradicts" # 矛盾
    DERIVED_FROM = "derived_from"  # 衍生


@dataclass
class KnowledgeNode:
    """知识节点"""
    node_id: str
    node_type: NodeType
    name: str
    properties: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0
    source: str = "manual"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    access_count: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "type": self.node_type.value,
            "name": self.name,
            "properties": self.properties,
            "confidence": self.confidence,
            "source": self.source,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "access_count": self.access_count
        }


@dataclass
class KnowledgeRelation:
    """知识关系"""
    relation_id: str
    source_id: str
    target_id: str
    relation_type: RelationType
    properties: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0
    source: str = "manual"
    created_at: float = field(default_factory=time.time)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "relation_id": self.relation_id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "type": self.relation_type.value,
            "properties": self.properties,
            "confidence": self.confidence,
            "source": self.source,
            "created_at": self.created_at
        }


class KnowledgeGraph:
    """知识图谱"""
    
    def __init__(self):
        self.nodes: Dict[str, KnowledgeNode] = {}
        self.relations: Dict[str, KnowledgeRelation] = {}
        self._node_index: Dict[str, Set[str]] = {}  # 名称到节点ID的索引
        self._relation_index: Dict[str, Set[str]] = {}  # 节点ID到关系ID的索引
    
    def add_node(self, node: KnowledgeNode) -> bool:
        """添加节点"""
        if node.node_id in self.nodes:
            return False
        
        self.nodes[node.node_id] = node
        
        # 更新索引
        name_key = node.name.lower()
        if name_key not in self._node_index:
            self._node_index[name_key] = set()
        self._node_index[name_key].add(node.node_id)
        
        return True
    
    def update_node(self, node_id: str, properties: Dict[str, Any]) -> bool:
        """更新节点"""
        if node_id not in self.nodes:
            return False
        
        node = self.nodes[node_id]
        node.properties.update(properties)
        node.updated_at = time.time()
        
        return True
    
    def remove_node(self, node_id: str) -> bool:
        """移除节点"""
        if node_id not in self.nodes:
            return False
        
        node = self.nodes[node_id]
        
        # 移除相关关系
        relations_to_remove = self._relation_index.get(node_id, set())
        for rel_id in relations_to_remove:
            self.remove_relation(rel_id)
        
        # 移除节点
        del self.nodes[node_id]
        
        # 更新索引
        name_key = node.name.lower()
        if name_key in self._node_index:
            self._node_index[name_key].discard(node_id)
        
        return True
    
    def add_relation(self, relation: KnowledgeRelation) -> bool:
        """添加关系"""
        if relation.relation_id in self.relations:
            return False
        
        # 检查节点是否存在
        if relation.source_id not in self.nodes or relation.target_id not in self.nodes:
            return False
        
        self.relations[relation.relation_id] = relation
        
        # 更新索引
        for node_id in [relation.source_id, relation.target_id]:
            if node_id not in self._relation_index:
                self._relation_index[node_id] = set()
            self._relation_index[node_id].add(relation.relation_id)
        
        return True
    
    def remove_relation(self, relation_id: str) -> bool:
        """移除关系"""
        if relation_id not in self.relations:
            return False
        
        relation = self.relations[relation_id]
        
        # 更新索引
        for node_id in [relation.source_id, relation.target_id]:
            if node_id in self._relation_index:
                self._relation_index[node_id].discard(relation_id)
        
        del self.relations[relation_id]
        
        return True
    
    def get_node(self, node_id: str) -> Optional[KnowledgeNode]:
        """获取节点"""
        node = self.nodes.get(node_id)
        if node:
            node.access_count += 1
        return node
    
    def find_nodes_by_name(self, name: str) -> List[KnowledgeNode]:
        """按名称查找节点"""
        name_key = name.lower()
        node_ids = self._node_index.get(name_key, set())
        return [self.nodes[nid] for nid in node_ids if nid in self.nodes]
    
    def get_relations(self, node_id: str) -> List[KnowledgeRelation]:
        """获取节点的所有关系"""
        relation_ids = self._relation_index.get(node_id, set())
        return [self.relations[rid] for rid in relation_ids if rid in self.relations]
    
    def get_neighbors(self, node_id: str, relation_type: Optional[RelationType] = None) -> List[KnowledgeNode]:
        """获取邻居节点"""
        neighbors = []
        
        for relation in self.get_relations(node_id):
            if relation_type and relation.relation_type != relation_type:
                continue
            
            neighbor_id = relation.target_id if relation.source_id == node_id else relation.source_id
            if neighbor_id in self.nodes:
                neighbors.append(self.nodes[neighbor_id])
        
        return neighbors
    
    def find_path(self, source_id: str, target_id: str, max_depth: int = 5) -> List[List[str]]:
        """查找路径（BFS）"""
        if source_id not in self.nodes or target_id not in self.nodes:
            return []
        
        paths = []
        queue = [(source_id, [source_id])]
        visited = set()
        
        while queue:
            current, path = queue.pop(0)
            
            if len(path) > max_depth:
                continue
            
            if current == target_id:
                paths.append(path)
                continue
            
            if current in visited:
                continue
            
            visited.add(current)
            
            for neighbor in self.get_neighbors(current):
                if neighbor.node_id not in visited:
                    queue.append((neighbor.node_id, path + [neighbor.node_id]))
        
        return paths


class RelationInference:
    """关系推理器"""
    
    def __init__(self, graph: KnowledgeGraph):
        self.graph = graph
        self.inference_rules = self._setup_rules()
    
    def _setup_rules(self) -> List[Dict[str, Any]]:
        """设置推理规则"""
        return [
            # 传递性规则：A is_a B, B is_a C => A is_a C
            {
                "name": "transitivity_is_a",
                "pattern": [
                    (RelationType.IS_A, "A", "B"),
                    (RelationType.IS_A, "B", "C")
                ],
                "result": (RelationType.IS_A, "A", "C"),
                "confidence_factor": 0.9
            },
            # 对称性规则：A similar_to B => B similar_to A
            {
                "name": "symmetry_similar",
                "pattern": [
                    (RelationType.SIMILAR_TO, "A", "B")
                ],
                "result": (RelationType.SIMILAR_TO, "B", "A"),
                "confidence_factor": 1.0
            },
            # 组合规则：A part_of B, B regulates C => A related_to C
            {
                "name": "composition",
                "pattern": [
                    (RelationType.PART_OF, "A", "B"),
                    (RelationType.REGULATES, "B", "C")
                ],
                "result": (RelationType.RELATED_TO, "A", "C"),
                "confidence_factor": 0.8
            }
        ]
    
    def infer_relations(self) -> List[KnowledgeRelation]:
        """推理新关系"""
        new_relations = []
        
        for rule in self.inference_rules:
            inferred = self._apply_rule(rule)
            new_relations.extend(inferred)
        
        return new_relations
    
    def _apply_rule(self, rule: Dict[str, Any]) -> List[KnowledgeRelation]:
        """应用推理规则"""
        inferred = []
        
        # 简化实现：只处理对称性规则
        if rule["name"] == "symmetry_similar":
            for relation in list(self.graph.relations.values()):
                if relation.relation_type == RelationType.SIMILAR_TO:
                    # 检查反向关系是否已存在
                    reverse_exists = any(
                        r.source_id == relation.target_id and
                        r.target_id == relation.source_id and
                        r.relation_type == RelationType.SIMILAR_TO
                        for r in self.graph.relations.values()
                    )
                    
                    if not reverse_exists:
                        new_rel = KnowledgeRelation(
                            relation_id=f"inf_{int(time.time() * 1000)}_{relation.relation_id}",
                            source_id=relation.target_id,
                            target_id=relation.source_id,
                            relation_type=RelationType.SIMILAR_TO,
                            confidence=relation.confidence * rule["confidence_factor"],
                            source="inference"
                        )
                        inferred.append(new_rel)
        
        return inferred


class QualityAssessor:
    """质量评估器"""
    
    def __init__(self, graph: KnowledgeGraph):
        self.graph = graph
    
    def assess_node_quality(self, node_id: str) -> Dict[str, Any]:
        """评估节点质量"""
        node = self.graph.get_node(node_id)
        
        if not node:
            return {"quality": 0, "issues": ["节点不存在"]}
        
        issues = []
        scores = []
        
        # 1. 完整性检查
        required_props = self._get_required_properties(node.node_type)
        missing_props = [p for p in required_props if p not in node.properties]
        
        if missing_props:
            issues.append(f"缺少必要属性: {', '.join(missing_props)}")
            scores.append(0.5)
        else:
            scores.append(1.0)
        
        # 2. 关联度检查
        relations = self.graph.get_relations(node_id)
        if len(relations) == 0:
            issues.append("节点无关联关系")
            scores.append(0.3)
        else:
            scores.append(min(len(relations) / 5, 1.0))
        
        # 3. 置信度检查
        scores.append(node.confidence)
        
        # 4. 活跃度检查
        if node.access_count == 0:
            issues.append("节点从未被访问")
            scores.append(0.5)
        else:
            scores.append(min(node.access_count / 100, 1.0))
        
        quality = sum(scores) / len(scores)
        
        return {
            "quality": quality,
            "scores": scores,
            "issues": issues,
            "node": node.to_dict()
        }
    
    def assess_graph_quality(self) -> Dict[str, Any]:
        """评估图谱整体质量"""
        node_qualities = []
        issues_count = 0
        
        for node_id in self.graph.nodes:
            assessment = self.assess_node_quality(node_id)
            node_qualities.append(assessment["quality"])
            issues_count += len(assessment["issues"])
        
        # 连通性检查
        isolated_nodes = [
            nid for nid in self.graph.nodes
            if len(self.graph.get_relations(nid)) == 0
        ]
        
        return {
            "overall_quality": sum(node_qualities) / len(node_qualities) if node_qualities else 0,
            "node_count": len(self.graph.nodes),
            "relation_count": len(self.graph.relations),
            "isolated_nodes": len(isolated_nodes),
            "total_issues": issues_count,
            "avg_node_quality": sum(node_qualities) / len(node_qualities) if node_qualities else 0
        }
    
    def _get_required_properties(self, node_type: NodeType) -> List[str]:
        """获取必要属性"""
        required = {
            NodeType.ENTITY: ["name"],
            NodeType.CONCEPT: ["name", "definition"],
            NodeType.REGULATION: ["name", "content", "effective_date"],
            NodeType.CASE: ["name", "summary", "date"],
            NodeType.DOCUMENT: ["name", "content"],
            NodeType.TOPIC: ["name", "keywords"]
        }
        return required.get(node_type, ["name"])


class KnowledgeGraphEvolver:
    """知识图谱演进器"""
    
    def __init__(self):
        self.graph = KnowledgeGraph()
        self.inference = RelationInference(self.graph)
        self.assessor = QualityAssessor(self.graph)
        self._running = False
        self._task = None
        self.evolution_log: List[Dict[str, Any]] = []
    
    async def start(self, interval: float = 3600.0):
        """启动演进"""
        if self._running:
            return
        
        self._running = True
        self._task = asyncio.create_task(self._evolution_loop(interval))
        logger.info("知识图谱演进器已启动")
    
    async def stop(self):
        """停止演进"""
        self._running = False
        
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        
        logger.info("知识图谱演进器已停止")
    
    async def _evolution_loop(self, interval: float):
        """演进循环"""
        while self._running:
            try:
                await self._run_evolution()
            except Exception as e:
                logger.error(f"知识图谱演进错误: {e}")
            
            await asyncio.sleep(interval)
    
    async def _run_evolution(self):
        """执行演进"""
        logger.info("开始知识图谱演进...")
        
        # 1. 关系推理
        new_relations = self.inference.infer_relations()
        
        for relation in new_relations:
            if self.graph.add_relation(relation):
                self._log_evolution("relation_inferred", relation.to_dict())
        
        logger.info(f"推理出 {len(new_relations)} 条新关系")
        
        # 2. 质量评估
        quality = self.assessor.assess_graph_quality()
        self._log_evolution("quality_assessment", quality)
        
        logger.info(f"图谱质量: {quality['overall_quality']:.2f}")
        
        # 3. 清理孤立节点（可选）
        if quality["isolated_nodes"] > 10:
            logger.warning(f"存在 {quality['isolated_nodes']} 个孤立节点")
    
    def _log_evolution(self, action: str, data: Dict[str, Any]):
        """记录演进日志"""
        self.evolution_log.append({
            "action": action,
            "data": data,
            "timestamp": time.time()
        })
        
        # 限制日志大小
        if len(self.evolution_log) > 1000:
            self.evolution_log = self.evolution_log[-1000:]
    
    def add_knowledge(
        self,
        name: str,
        node_type: NodeType,
        properties: Optional[Dict[str, Any]] = None,
        source: str = "manual"
    ) -> KnowledgeNode:
        """添加知识"""
        node_id = f"node_{int(time.time() * 1000)}"
        
        node = KnowledgeNode(
            node_id=node_id,
            node_type=node_type,
            name=name,
            properties=properties or {},
            source=source
        )
        
        self.graph.add_node(node)
        self._log_evolution("node_added", node.to_dict())
        
        return node
    
    def add_relation(
        self,
        source_name: str,
        target_name: str,
        relation_type: RelationType,
        confidence: float = 1.0,
        source: str = "manual"
    ) -> Optional[KnowledgeRelation]:
        """添加关系"""
        # 查找节点
        source_nodes = self.graph.find_nodes_by_name(source_name)
        target_nodes = self.graph.find_nodes_by_name(target_name)
        
        if not source_nodes or not target_nodes:
            return None
        
        source_node = source_nodes[0]
        target_node = target_nodes[0]
        
        relation_id = f"rel_{int(time.time() * 1000)}"
        
        relation = KnowledgeRelation(
            relation_id=relation_id,
            source_id=source_node.node_id,
            target_id=target_node.node_id,
            relation_type=relation_type,
            confidence=confidence,
            source=source
        )
        
        self.graph.add_relation(relation)
        self._log_evolution("relation_added", relation.to_dict())
        
        return relation
    
    def query(self, name: str, depth: int = 1) -> Dict[str, Any]:
        """查询知识"""
        nodes = self.graph.find_nodes_by_name(name)
        
        if not nodes:
            return {"found": False, "query": name}
        
        node = nodes[0]
        result = {
            "found": True,
            "query": name,
            "node": node.to_dict(),
            "relations": [],
            "neighbors": []
        }
        
        # 获取关系和邻居
        for relation in self.graph.get_relations(node.node_id):
            result["relations"].append(relation.to_dict())
            
            neighbor_id = relation.target_id if relation.source_id == node.node_id else relation.source_id
            neighbor = self.graph.get_node(neighbor_id)
            
            if neighbor:
                result["neighbors"].append({
                    "node": neighbor.to_dict(),
                    "relation": relation.relation_type.value
                })
        
        return result
    
    def get_status(self) -> Dict[str, Any]:
        """获取状态"""
        quality = self.assessor.assess_graph_quality()
        
        return {
            "running": self._running,
            "node_count": len(self.graph.nodes),
            "relation_count": len(self.graph.relations),
            "quality": quality,
            "recent_evolution": self.evolution_log[-10:] if self.evolution_log else []
        }


# 全局知识图谱演进器实例
knowledge_graph_evolver = KnowledgeGraphEvolver()
