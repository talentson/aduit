"""
统一知识图谱服务
整合CRUD操作、增强查询、图谱构建和演进能力
解决原API端点引用此模块不存在的问题
"""

import warnings
warnings.warn("app.services.unified_knowledge_graph is DEPRECATED, use app.knowledge_graph instead", DeprecationWarning, stacklevel=2)
import json
import os
import threading
import uuid
from typing import Any, Dict, List, Optional
from datetime import datetime

from app.core.logger import logger


class UnifiedKnowledgeGraphService:

    PERSISTENCE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "knowledge_graph.json")

    def __init__(self):
        self._nodes: Dict[str, Dict[str, Any]] = {}
        self._edges: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._dirty = False
        if os.path.exists(self.PERSISTENCE_PATH):
            self._load_from_disk()
        if not self._nodes:
            self._initialize_sample_data()
            self._dirty = True
            self._save_to_disk()
        # Enrich from import data if available
        try:
            self._enrich_from_imports_if_needed()
        except Exception as e:
            logger.debug(f"KG enrichment skipped: {e}")

    def _enrich_from_imports_if_needed(self):
        import_path = os.path.join(os.path.dirname(self.PERSISTENCE_PATH), "..", "data", "knowledge_graph_import.json")
        import_path = os.path.normpath(import_path)
        if not os.path.exists(import_path):
            return
        with open(import_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        nodes = data.get("nodes", [])
        edges = data.get("edges", [])
        # Skip enrichment only if we already have a comparable dataset (>= half the import size)
        if len(self._nodes) >= len(nodes) // 2:
            return
        now = datetime.now().isoformat()
        for n in nodes:
            nid = n.get("id")
            if not nid or nid in self._nodes:
                continue
            n["created_at"] = now
            n["updated_at"] = now
            self._nodes[nid] = n
        for e in edges:
            eid = e.get("id")
            if not eid or eid in self._edges:
                continue
            e["created_at"] = now
            e["updated_at"] = now
            self._edges[eid] = e
        if self._nodes or self._edges:
            self._dirty = True
            self._save_to_disk()
            logger.info(f"Knowledge graph enriched from import: {len(self._nodes)} nodes, {len(self._edges)} edges.")

    def _initialize_sample_data(self):
        """初始化示例数据"""
        sample_nodes = [
            {"id": "node_1", "name": "审计局", "type": "组织",
             "properties": {"location": "北京", "level": "省级"}, "labels": ["政府机构"]},
            {"id": "node_2", "name": "财政局", "type": "组织",
             "properties": {"location": "北京", "level": "省级"}, "labels": ["政府机构"]},
            {"id": "node_3", "name": "虚列支出", "type": "违规类型",
             "properties": {"description": "以虚假发票报销"}, "labels": ["违规"]},
            {"id": "node_4", "name": "截留专项资金", "type": "违规类型",
             "properties": {"description": "截留应上缴的专项资金"}, "labels": ["违规"]},
            {"id": "node_5", "name": "张三", "type": "人员",
             "properties": {"position": "局长", "age": 50}, "labels": ["领导"]},
            {"id": "node_6", "name": "李四", "type": "人员",
             "properties": {"position": "会计", "age": 40}, "labels": ["财务人员"]},
        ]

        sample_edges = [
            {"id": "edge_1", "source_id": "node_5", "target_id": "node_1",
             "type": "管理", "properties": {"description": "主持全面工作"}},
            {"id": "edge_2", "source_id": "node_6", "target_id": "node_2",
             "type": "属于", "properties": {"description": "财务部门"}},
            {"id": "edge_3", "source_id": "node_3", "target_id": "node_1",
             "type": "违反", "properties": {"description": "违反审计法规"}},
            {"id": "edge_4", "source_id": "node_4", "target_id": "node_2",
             "type": "相关", "properties": {"description": "涉及财政资金"}},
        ]

        now = datetime.now().isoformat()
        for node in sample_nodes:
            node["created_at"] = now
            node["updated_at"] = now
            self._nodes[node["id"]] = node
        for edge in sample_edges:
            edge["created_at"] = now
            edge["updated_at"] = now
            self._edges[edge["id"]] = edge

    def _load_from_disk(self):
        try:
            with open(self.PERSISTENCE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._nodes = data.get("nodes", {})
            self._edges = data.get("edges", {})
            logger.info("知识图谱从磁盘加载成功: %d 节点, %d 边", len(self._nodes), len(self._edges))
        except Exception as e:
            logger.warning("加载知识图谱失败: %s", e)
            self._nodes = {}
            self._edges = {}

    def _save_to_disk(self):
        if not self._dirty:
            return
        try:
            os.makedirs(os.path.dirname(self.PERSISTENCE_PATH), exist_ok=True)
            data = {"nodes": self._nodes, "edges": self._edges}
            with open(self.PERSISTENCE_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self._dirty = False
            logger.debug("知识图谱已持久化: %d 节点, %d 边", len(self._nodes), len(self._edges))
        except Exception as e:
            logger.error("持久化知识图谱失败: %s", e)

    def get_all_graph(self) -> Dict[str, Any]:
        """获取完整图谱数据"""
        with self._lock:
            nodes = list(self._nodes.values())
            edges = list(self._edges.values())
            return {
                "nodes": nodes,
                "edges": edges,
                "total_nodes": len(nodes),
                "total_edges": len(edges),
            }

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        """获取节点详情，包含关联边和邻居节点"""
        with self._lock:
            node = self._nodes.get(node_id)
            if not node:
                return None

            node_data = dict(node)
            related_edges = [
                dict(e) for e in self._edges.values()
                if e["source_id"] == node_id or e["target_id"] == node_id
            ]
            node_data["related_edges"] = related_edges

            related_nodes = []
            for edge in self._edges.values():
                if edge["source_id"] == node_id and edge["target_id"] in self._nodes:
                    related_nodes.append(dict(self._nodes[edge["target_id"]]))
                elif edge["target_id"] == node_id and edge["source_id"] in self._nodes:
                    related_nodes.append(dict(self._nodes[edge["source_id"]]))
            node_data["related_nodes"] = related_nodes

            return node_data

    def create_node(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """创建节点"""
        with self._lock:
            node_id = data.get("id") or f"node_{uuid.uuid4().hex[:12]}"
            if node_id in self._nodes:
                raise ValueError(f"节点ID {node_id} 已存在")

            now = datetime.now().isoformat()
            node = {
                "id": node_id,
                "name": data.get("name", ""),
                "type": data.get("type", "未知"),
                "properties": data.get("properties", {}),
                "labels": data.get("labels", []),
                "created_at": now,
                "updated_at": now,
            }
            self._nodes[node_id] = node
            logger.info(f"创建节点成功: {node_id}")
            self._dirty = True
            self._save_to_disk()
            return node

    def update_node(self, node_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """更新节点"""
        with self._lock:
            node = self._nodes.get(node_id)
            if not node:
                return None

            if "name" in data:
                node["name"] = data["name"]
            if "type" in data:
                node["type"] = data["type"]
            if "properties" in data:
                node["properties"].update(data["properties"])
            if "labels" in data:
                node["labels"] = data["labels"]
            node["updated_at"] = datetime.now().isoformat()

            logger.info(f"更新节点成功: {node_id}")
            self._dirty = True
            self._save_to_disk()
            return node

    def delete_node(self, node_id: str) -> bool:
        """删除节点及其关联边"""
        with self._lock:
            if node_id not in self._nodes:
                return False

            del self._nodes[node_id]
            edges_to_delete = [
                eid for eid, e in self._edges.items()
                if e["source_id"] == node_id or e["target_id"] == node_id
            ]
            for eid in edges_to_delete:
                del self._edges[eid]

            logger.info(f"删除节点成功: {node_id}, 同时删除了 {len(edges_to_delete)} 条关联边")
            self._dirty = True
            self._save_to_disk()
            return True

    def search_nodes(self, keyword: str) -> List[Dict[str, Any]]:
        """搜索节点"""
        with self._lock:
            keyword_lower = keyword.lower()
            results = []
            for node in self._nodes.values():
                if (keyword_lower in node.get("name", "").lower() or
                    keyword_lower in node.get("type", "").lower() or
                    keyword_lower in str(node.get("properties", "")).lower()):
                    results.append(dict(node))
            return results

    def get_stats(self) -> Dict[str, Any]:
        """获取图谱统计信息"""
        with self._lock:
            node_types: Dict[str, int] = {}
            for node in self._nodes.values():
                t = node.get("type", "未知")
                node_types[t] = node_types.get(t, 0) + 1

            edge_types: Dict[str, int] = {}
            for edge in self._edges.values():
                t = edge.get("type", "未知")
                edge_types[t] = edge_types.get(t, 0) + 1

            return {
                "total_nodes": len(self._nodes),
                "total_edges": len(self._edges),
                "node_types": node_types,
                "edge_types": edge_types,
                "node_list": list(self._nodes.values()),
                "edge_list": list(self._edges.values()),
            }

    # ==================== 图谱构建 ====================

    def build_graph_from_texts(self, texts: List[str], batch_size: int = 10) -> Dict[str, Any]:
        """从文本列表构建图谱"""
        try:
            from app.services.knowledge_graph import KnowledgeGraphBuilder
            builder = KnowledgeGraphBuilder()
            graph = builder.build_from_text("\n".join(texts), "批量文本")

            # 将构建结果写入节点和边
            with self._lock:
                for entity_id, entity in graph.entities.items():
                    self._nodes[entity.id] = {
                        "id": entity.id,
                        "name": entity.name,
                        "type": entity.entity_type,
                        "properties": entity.properties,
                        "labels": entity.aliases,
                        "confidence": entity.confidence,
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat(),
                    }
                for rel_id, relation in graph.relations.items():
                    self._edges[relation.id] = {
                        "id": relation.id,
                        "source_id": relation.source_id,
                        "target_id": relation.target_id,
                        "type": relation.relation_type,
                        "properties": relation.properties,
                        "confidence": relation.confidence,
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat(),
                    }

            return {
                "success": True,
                "data": {
                    "nodes_added": len(graph.entities),
                    "edges_added": len(graph.relations),
                },
                "message": f"从{texts.__len__()}条文本构建图谱成功",
            }
        except Exception as e:
            logger.error(f"从文本构建图谱失败: {e}")
            return {"success": False, "error": str(e)}

    def build_graph_from_documents(self, documents: List[Dict[str, Any]]) -> Dict[str, Any]:
        """从文档列表构建图谱"""
        texts = []
        for doc in documents:
            text = doc.get("content", "") or doc.get("text", "")
            if text:
                texts.append(text)
        if not texts:
            return {"success": False, "error": "没有有效的文档内容"}
        return self.build_graph_from_texts(texts)

    # ==================== 增强查询 ====================

    def query_entity(self, name: str) -> Dict[str, Any]:
        """查询实体及其关联关系"""
        with self._lock:
            matched_nodes = []
            for node in self._nodes.values():
                if name.lower() in node.get("name", "").lower():
                    matched_nodes.append(node)

            if not matched_nodes:
                return {"success": True, "data": {"entities": [], "relations": []}}

            # 收集关联边
            matched_ids = {n["id"] for n in matched_nodes}
            related_edges = []
            for edge in self._edges.values():
                if edge["source_id"] in matched_ids or edge["target_id"] in matched_ids:
                    related_edges.append(edge)

            return {
                "success": True,
                "data": {
                    "entities": matched_nodes,
                    "relations": related_edges,
                },
            }

    def query_path(self, source: str, target: str, max_depth: int = 3) -> Dict[str, Any]:
        """查询两个实体之间的路径（BFS）"""
        with self._lock:
            # 找到源和目标节点
            source_nodes = [n for n in self._nodes.values()
                          if source.lower() in n.get("name", "").lower()]
            target_nodes = [n for n in self._nodes.values()
                          if target.lower() in n.get("name", "").lower()]

            if not source_nodes or not target_nodes:
                return {"success": True, "data": {"path": [], "found": False}}

            source_id = source_nodes[0]["id"]
            target_id = target_nodes[0]["id"]

            # 构建邻接表
            adj: Dict[str, List[str]] = {}
            for edge in self._edges.values():
                adj.setdefault(edge["source_id"], []).append(edge["target_id"])
                adj.setdefault(edge["target_id"], []).append(edge["source_id"])

            # BFS
            from collections import deque
            visited = {source_id}
            queue = deque([(source_id, [source_id])])

            while queue:
                current, path = queue.popleft()
                if len(path) - 1 > max_depth:
                    continue
                if current == target_id:
                    path_nodes = [self._nodes[nid] for nid in path if nid in self._nodes]
                    return {"success": True, "data": {"path": path_nodes, "found": True}}

                for neighbor in adj.get(current, []):
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append((neighbor, path + [neighbor]))

            return {"success": True, "data": {"path": [], "found": False}}

    def query_subgraph(self, entity: str, depth: int = 1) -> Dict[str, Any]:
        """查询实体周围的子图"""
        with self._lock:
            # 找到匹配节点
            seed_nodes = [n for n in self._nodes.values()
                         if entity.lower() in n.get("name", "").lower()]
            if not seed_nodes:
                return {"success": True, "data": {"nodes": [], "edges": []}}

            # 扩展子图
            sub_node_ids = {n["id"] for n in seed_nodes}
            sub_edges = []

            for _ in range(depth):
                new_ids = set()
                for edge in self._edges.values():
                    if (edge["source_id"] in sub_node_ids or
                        edge["target_id"] in sub_node_ids):
                        sub_edges.append(edge)
                        new_ids.add(edge["source_id"])
                        new_ids.add(edge["target_id"])
                sub_node_ids.update(new_ids)

            sub_nodes = [self._nodes[nid] for nid in sub_node_ids if nid in self._nodes]

            return {
                "success": True,
                "data": {"nodes": sub_nodes, "edges": sub_edges},
            }

    # ==================== 导出 ====================

    def export_graph(self, format: str = "json") -> Dict[str, Any]:
        """导出图谱数据"""
        with self._lock:
            if format == "cytoscape":
                nodes = [{"data": {"id": n["id"], "label": n.get("name", ""),
                                   "type": n.get("type", "")}}
                        for n in self._nodes.values()]
                edges = [{"data": {"id": e["id"], "source": e["source_id"],
                                   "target": e["target_id"], "label": e.get("type", "")}}
                        for e in self._edges.values()]
                return {"success": True, "data": {"nodes": nodes, "edges": edges}}
            else:
                return {
                    "success": True,
                    "data": {
                        "nodes": list(self._nodes.values()),
                        "edges": list(self._edges.values()),
                    },
                }

    # ==================== 知识库集成 ====================

    def integrate_with_case_base(self) -> Dict[str, Any]:
        try:
            from app.services.knowledge_base import AuditKnowledgeBase
            kb = AuditKnowledgeBase()
            cases = kb.search_cases("", limit=50)
            if not cases:
                return {"success": True, "data": {"nodes_added": 0, "edges_added": 0}}

            nodes_added = 0
            edges_added = 0
            with self._lock:
                for case in cases:
                    node_id = f"case_{case.get('id', uuid.uuid4().hex[:8])}"
                    if node_id not in self._nodes:
                        self._nodes[node_id] = {
                            "id": node_id,
                            "name": case.get("title", case.get("name", "")),
                            "type": "案例",
                            "properties": {"category": case.get("category", "")},
                            "labels": ["案例"],
                            "created_at": datetime.now().isoformat(),
                            "updated_at": datetime.now().isoformat(),
                        }
                        nodes_added += 1
                        category = case.get("category", "")
                        if category:
                            for existing_id, existing_node in self._nodes.items():
                                if existing_id != node_id and existing_node.get("type") == "违规类型" and category in existing_node.get("name", ""):
                                    edge_id = f"edge_{uuid.uuid4().hex[:8]}"
                                    self._edges[edge_id] = {
                                        "id": edge_id,
                                        "source_id": node_id,
                                        "target_id": existing_id,
                                        "type": "涉及",
                                        "properties": {"description": f"案例涉及{category}类违规"},
                                        "created_at": datetime.now().isoformat(),
                                        "updated_at": datetime.now().isoformat(),
                                    }
                                    edges_added += 1
                                    break
            self._dirty = True
            self._save_to_disk()
            return {"success": True, "data": {"nodes_added": nodes_added, "edges_added": edges_added}}
        except Exception as e:
            logger.error(f"案例库集成失败: {e}")
            return {"success": False, "error": str(e)}

    def integrate_with_regulation_base(self) -> Dict[str, Any]:
        try:
            from app.services.knowledge_base import AuditKnowledgeBase
            kb = AuditKnowledgeBase()
            regulations = kb.search_regulations("", limit=50)
            if not regulations:
                return {"success": True, "data": {"nodes_added": 0, "edges_added": 0}}

            nodes_added = 0
            edges_added = 0
            with self._lock:
                for reg in regulations:
                    node_id = f"reg_{reg.get('id', uuid.uuid4().hex[:8])}"
                    if node_id not in self._nodes:
                        self._nodes[node_id] = {
                            "id": node_id,
                            "name": reg.get("name", ""),
                            "type": "法规",
                            "properties": {"category": reg.get("category", "")},
                            "labels": ["法规"],
                            "created_at": datetime.now().isoformat(),
                            "updated_at": datetime.now().isoformat(),
                        }
                        nodes_added += 1
                        category = reg.get("category", "")
                        if category:
                            for existing_id, existing_node in self._nodes.items():
                                if existing_id != node_id and existing_node.get("type") == "违规类型" and category in existing_node.get("name", ""):
                                    edge_id = f"edge_{uuid.uuid4().hex[:8]}"
                                    self._edges[edge_id] = {
                                        "id": edge_id,
                                        "source_id": node_id,
                                        "target_id": existing_id,
                                        "type": "约束",
                                        "properties": {"description": f"法规约束{category}类行为"},
                                        "created_at": datetime.now().isoformat(),
                                        "updated_at": datetime.now().isoformat(),
                                    }
                                    edges_added += 1
                                    break
            self._dirty = True
            self._save_to_disk()
            return {"success": True, "data": {"nodes_added": nodes_added, "edges_added": edges_added}}
        except Exception as e:
            logger.error(f"法规库集成失败: {e}")
            return {"success": False, "error": str(e)}

    def integrate_with_rule_base(self) -> Dict[str, Any]:
        try:
            from app.services.optimized_audit_rules_db import optimized_audit_rules_database
            rules = optimized_audit_rules_database.get_all_rules()
            if not rules:
                return {"success": True, "data": {"nodes_added": 0, "edges_added": 0}}

            nodes_added = 0
            edges_added = 0
            with self._lock:
                for rule in rules[:50]:
                    rule_id = rule.get("id", uuid.uuid4().hex[:8])
                    node_id = f"rule_{rule_id}"
                    if node_id not in self._nodes:
                        self._nodes[node_id] = {
                            "id": node_id,
                            "name": rule.get("name", rule.get("title", "")),
                            "type": "审计规则",
                            "properties": {"severity": rule.get("severity", ""), "category": rule.get("category", "")},
                            "labels": ["审计规则"],
                            "created_at": datetime.now().isoformat(),
                            "updated_at": datetime.now().isoformat(),
                        }
                        nodes_added += 1
                        category = rule.get("category", "")
                        if category:
                            for existing_id, existing_node in self._nodes.items():
                                if existing_id != node_id and existing_node.get("type") in ("违规类型", "案例") and category in existing_node.get("name", ""):
                                    edge_id = f"edge_{uuid.uuid4().hex[:8]}"
                                    self._edges[edge_id] = {
                                        "id": edge_id,
                                        "source_id": node_id,
                                        "target_id": existing_id,
                                        "type": "适用",
                                        "properties": {"description": f"规则适用于{category}类情况"},
                                        "created_at": datetime.now().isoformat(),
                                        "updated_at": datetime.now().isoformat(),
                                    }
                                    edges_added += 1
                                    break
            self._dirty = True
            self._save_to_disk()
            return {"success": True, "data": {"nodes_added": nodes_added, "edges_added": edges_added}}
        except Exception as e:
            logger.warning("规则库集成失败（规则库可能不可用）: %s", e)
            return {"success": True, "data": {"nodes_added": 0, "edges_added": 0}}

    def integrate_all(self, knowledge_base=None, limit: int = 100) -> Dict[str, Any]:
        """集成所有知识库"""
        results = {}
        results["case"] = self.integrate_with_case_base()
        results["regulation"] = self.integrate_with_regulation_base()
        results["rule"] = self.integrate_with_rule_base()

        total_nodes = sum(r.get("data", {}).get("nodes_added", 0) for r in results.values())
        total_edges = sum(r.get("data", {}).get("edges_added", 0) for r in results.values())

        return {
            "success": True,
            "data": {
                "total_nodes_added": total_nodes,
                "total_edges_added": total_edges,
                "details": results,
            },
        }


# ==================== 全局单例 ====================

_knowledge_graph_service: Optional[UnifiedKnowledgeGraphService] = None
_service_lock = threading.Lock()


def get_knowledge_graph_service() -> UnifiedKnowledgeGraphService:
    """获取统一知识图谱服务实例（单例模式）"""
    global _knowledge_graph_service
    if _knowledge_graph_service is None:
        with _service_lock:
            if _knowledge_graph_service is None:
                _knowledge_graph_service = UnifiedKnowledgeGraphService()
    return _knowledge_graph_service
