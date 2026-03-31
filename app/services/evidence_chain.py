"""
审计证据链追溯机制
"""

from typing import Dict, List, Optional, Any
from datetime import datetime
from app.core.logger import logger


class EvidenceChain:
    """
    审计证据链管理
    """
    
    def __init__(self):
        self.evidence_chain = {}
    
    def create_evidence_chain(self, audit_item_id: str) -> str:
        """
        创建证据链
        
        Args:
            audit_item_id: 审计事项ID
        
        Returns:
            证据链ID
        """
        chain_id = f"chain_{audit_item_id}_{datetime.now().timestamp()}"
        self.evidence_chain[chain_id] = {
            "chain_id": chain_id,
            "audit_item_id": audit_item_id,
            "created_at": datetime.now().isoformat(),
            "evidence_nodes": [],
            "links": []
        }
        return chain_id
    
    def add_evidence_node(self, chain_id: str, evidence_id: str, evidence_type: str, content: str, source: str) -> str:
        """
        添加证据节点
        
        Args:
            chain_id: 证据链ID
            evidence_id: 证据ID
            evidence_type: 证据类型
            content: 证据内容
            source: 证据来源
        
        Returns:
            节点ID
        """
        if chain_id not in self.evidence_chain:
            raise ValueError(f"Evidence chain {chain_id} not found")
        
        node_id = f"node_{evidence_id}_{datetime.now().timestamp()}"
        node = {
            "node_id": node_id,
            "evidence_id": evidence_id,
            "evidence_type": evidence_type,
            "content": content,
            "source": source,
            "created_at": datetime.now().isoformat(),
            "status": "active"
        }
        
        self.evidence_chain[chain_id]["evidence_nodes"].append(node)
        return node_id
    
    def link_evidence_nodes(self, chain_id: str, from_node_id: str, to_node_id: str, relationship: str) -> None:
        """
        关联证据节点
        
        Args:
            chain_id: 证据链ID
            from_node_id: 源节点ID
            to_node_id: 目标节点ID
            relationship: 关系类型
        """
        if chain_id not in self.evidence_chain:
            raise ValueError(f"Evidence chain {chain_id} not found")
        
        link = {
            "link_id": f"link_{from_node_id}_{to_node_id}",
            "from_node_id": from_node_id,
            "to_node_id": to_node_id,
            "relationship": relationship,
            "created_at": datetime.now().isoformat()
        }
        
        self.evidence_chain[chain_id]["links"].append(link)
    
    def get_evidence_chain(self, chain_id: str) -> Optional[Dict[str, Any]]:
        """
        获取证据链
        
        Args:
            chain_id: 证据链ID
        
        Returns:
            证据链信息
        """
        return self.evidence_chain.get(chain_id)
    
    def trace_evidence_chain(self, chain_id: str) -> List[Dict[str, Any]]:
        """
        追溯证据链
        
        Args:
            chain_id: 证据链ID
        
        Returns:
            证据链节点列表
        """
        if chain_id not in self.evidence_chain:
            return []
        
        chain = self.evidence_chain[chain_id]
        nodes = chain["evidence_nodes"]
        links = chain["links"]
        
        # 构建节点映射
        node_map = {node["node_id"]: node for node in nodes}
        
        # 构建证据链顺序
        traced_nodes = []
        visited = set()
        
        # 找到起始节点（没有入边的节点）
        start_nodes = set(node_map.keys())
        for link in links:
            if link["to_node_id"] in start_nodes:
                start_nodes.remove(link["to_node_id"])
        
        # 从起始节点开始追溯
        for start_node_id in start_nodes:
            self._trace_node(chain_id, start_node_id, node_map, links, traced_nodes, visited)
        
        return traced_nodes
    
    def _trace_node(self, chain_id: str, node_id: str, node_map: Dict[str, Dict], links: List[Dict], 
                   traced_nodes: List[Dict], visited: set) -> None:
        """
        递归追溯节点
        
        Args:
            chain_id: 证据链ID
            node_id: 当前节点ID
            node_map: 节点映射
            links: 链接列表
            traced_nodes: 追溯结果
            visited: 已访问节点
        """
        if node_id in visited:
            return
        
        visited.add(node_id)
        if node_id in node_map:
            traced_nodes.append(node_map[node_id])
        
        # 找到当前节点的所有出边
        for link in links:
            if link["from_node_id"] == node_id:
                self._trace_node(chain_id, link["to_node_id"], node_map, links, traced_nodes, visited)
    
    def validate_evidence_chain(self, chain_id: str) -> bool:
        """
        验证证据链完整性
        
        Args:
            chain_id: 证据链ID
        
        Returns:
            是否完整
        """
        if chain_id not in self.evidence_chain:
            return False
        
        chain = self.evidence_chain[chain_id]
        nodes = chain["evidence_nodes"]
        links = chain["links"]
        
        # 检查是否有节点
        if not nodes:
            return False
        
        # 检查是否有链接
        if not links and len(nodes) > 1:
            return False
        
        # 检查所有节点是否都被链接
        node_ids = {node["node_id"] for node in nodes}
        linked_nodes = set()
        for link in links:
            linked_nodes.add(link["from_node_id"])
            linked_nodes.add(link["to_node_id"])
        
        # 允许有一个起始节点没有入边
        if len(node_ids - linked_nodes) > 1:
            return False
        
        return True


# 创建全局证据链管理器实例
evidence_chain_manager = EvidenceChain()
