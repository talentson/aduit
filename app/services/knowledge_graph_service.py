"""
知识图谱服务 - RESTful API后端服务
提供图谱数据的内存存储和CRUD操作
"""

import threading
from typing import Any, Dict, List, Optional
from datetime import datetime
import uuid

from app.core.logger import logger


class GraphNode:
    """图谱节点"""
    def __init__(
        self,
        id: str,
        name: str,
        node_type: str,
        properties: Dict[str, Any] = None,
        labels: List[str] = None
    ):
        self.id = id
        self.name = name
        self.type = node_type
        self.properties = properties or {}
        self.labels = labels or []
        self.created_at = datetime.now().isoformat()
        self.updated_at = datetime.now().isoformat()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "properties": self.properties,
            "labels": self.labels,
            "created_at": self.created_at,
            "updated_at": self.updated_at
        }

    def update(self, data: Dict[str, Any]):
        if "name" in data:
            self.name = data["name"]
        if "type" in data:
            self.type = data["type"]
        if "properties" in data:
            self.properties.update(data["properties"])
        if "labels" in data:
            self.labels = data["labels"]
        self.updated_at = datetime.now().isoformat()


class GraphEdge:
    """图谱边"""
    def __init__(
        self,
        id: str,
        source_id: str,
        target_id: str,
        edge_type: str,
        properties: Dict[str, Any] = None
    ):
        self.id = id
        self.source_id = source_id
        self.target_id = target_id
        self.type = edge_type
        self.properties = properties or {}
        self.created_at = datetime.now().isoformat()
        self.updated_at = datetime.now().isoformat()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "type": self.type,
            "properties": self.properties,
            "created_at": self.created_at,
            "updated_at": self.updated_at
        }


class KnowledgeGraphService:
    """知识图谱服务"""

    def __init__(self):
        self._nodes: Dict[str, GraphNode] = {}
        self._edges: Dict[str, GraphEdge] = {}
        self._lock = threading.Lock()
        self._initialize_sample_data()

    def _initialize_sample_data(self):
        sample_nodes = [
            GraphNode("node_1", "审计局", "组织", {"location": "北京", "level": "省级"}, ["政府机构"]),
            GraphNode("node_2", "财政局", "组织", {"location": "北京", "level": "省级"}, ["政府机构"]),
            GraphNode("node_3", "虚列支出", "违规类型", {"description": "以虚假发票报销"}, ["违规"]),
            GraphNode("node_4", "截留专项资金", "违规类型", {"description": "截留应上缴的专项资金"}, ["违规"]),
            GraphNode("node_5", "张三", "人员", {"position": "局长", "age": 50}, ["领导"]),
            GraphNode("node_6", "李四", "人员", {"position": "会计", "age": 40}, ["财务人员"]),
        ]

        sample_edges = [
            GraphEdge("edge_1", "node_5", "node_1", "管理", {"description": "主持全面工作"}),
            GraphEdge("edge_2", "node_6", "node_2", "属于", {"description": "财务部门"}),
            GraphEdge("edge_3", "node_3", "node_1", "违反", {"description": "违反审计法规"}),
            GraphEdge("edge_4", "node_4", "node_2", "相关", {"description": "涉及财政资金"}),
        ]

        for node in sample_nodes:
            self._nodes[node.id] = node
        for edge in sample_edges:
            self._edges[edge.id] = edge

    def get_all_graph(self) -> Dict[str, Any]:
        with self._lock:
            nodes = [node.to_dict() for node in self._nodes.values()]
            edges = [edge.to_dict() for edge in self._edges.values()]
            return {
                "nodes": nodes,
                "edges": edges,
                "total_nodes": len(nodes),
                "total_edges": len(edges)
            }

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            node = self._nodes.get(node_id)
            if not node:
                return None

            node_data = node.to_dict()

            related_edges = []
            for edge in self._edges.values():
                if edge.source_id == node_id or edge.target_id == node_id:
                    related_edges.append(edge.to_dict())

            node_data["related_edges"] = related_edges

            related_nodes = []
            for edge in self._edges.values():
                if edge.source_id == node_id:
                    if edge.target_id in self._nodes:
                        related_nodes.append(self._nodes[edge.target_id].to_dict())
                elif edge.target_id == node_id:
                    if edge.source_id in self._nodes:
                        related_nodes.append(self._nodes[edge.source_id].to_dict())

            node_data["related_nodes"] = related_nodes

            return node_data

    def create_node(self, data: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            node_id = data.get("id") or f"node_{uuid.uuid4().hex[:12]}"

            if node_id in self._nodes:
                raise ValueError(f"节点ID {node_id} 已存在")

            node = GraphNode(
                id=node_id,
                name=data["name"],
                node_type=data.get("type", "未知"),
                properties=data.get("properties", {}),
                labels=data.get("labels", [])
            )

            self._nodes[node_id] = node

            logger.info(f"创建节点成功: {node_id}")

            return node.to_dict()

    def update_node(self, node_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            node = self._nodes.get(node_id)
            if not node:
                return None

            node.update(data)

            logger.info(f"更新节点成功: {node_id}")

            return node.to_dict()

    def delete_node(self, node_id: str) -> bool:
        with self._lock:
            if node_id not in self._nodes:
                return False

            del self._nodes[node_id]

            edges_to_delete = [
                edge_id for edge_id, edge in self._edges.items()
                if edge.source_id == node_id or edge.target_id == node_id
            ]
            for edge_id in edges_to_delete:
                del self._edges[edge_id]

            logger.info(f"删除节点成功: {node_id}, 同时删除了 {len(edges_to_delete)} 条关联边")

            return True

    def search_nodes(self, keyword: str) -> List[Dict[str, Any]]:
        with self._lock:
            keyword_lower = keyword.lower()
            results = []

            for node in self._nodes.values():
                if (keyword_lower in node.name.lower() or
                    keyword_lower in node.type.lower() or
                    keyword_lower in str(node.properties).lower()):
                    results.append(node.to_dict())

            return results

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            node_types = {}
            for node in self._nodes.values():
                node_types[node.type] = node_types.get(node.type, 0) + 1

            edge_types = {}
            for edge in self._edges.values():
                edge_types[edge.type] = edge_types.get(edge.type, 0) + 1

            return {
                "total_nodes": len(self._nodes),
                "total_edges": len(self._edges),
                "node_types": node_types,
                "edge_types": edge_types,
                "node_list": [node.to_dict() for node in self._nodes.values()],
                "edge_list": [edge.to_dict() for edge in self._edges.values()]
            }


_knowledge_graph_service: Optional[KnowledgeGraphService] = None


def get_knowledge_graph_service() -> KnowledgeGraphService:
    global _knowledge_graph_service
    if _knowledge_graph_service is None:
        _knowledge_graph_service = KnowledgeGraphService()
    return _knowledge_graph_service