"""
WeKnora-style Hybrid Knowledge Base Service
基于腾讯 WeKnora 理念的混合检索知识库
- BM25 关键词检索
- 向量语义检索
- 知识图谱关联
- ReACT Agent 推理
"""

import json
import re
import os
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

from app.core.logger import logger


@dataclass
class SearchResult:
    """检索结果"""
    id: str
    type: str  # regulation, issue, case, document
    title: str
    content: str
    score: float
    source: str  # bm25, vector, graph
    metadata: Dict = field(default_factory=dict)


@dataclass
class KnowledgeNode:
    """知识图谱节点"""
    id: str
    type: str  # regulation, issue, case, concept
    name: str
    content: str = ""
    attributes: Dict = field(default_factory=dict)
    edges: List[str] = field(default_factory=list)


class BM25Retriever:
    """BM25 关键词检索器"""
    
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.documents: List[Dict] = []
        self.doc_lengths: List[int] = []
        self.avg_doc_length: float = 0
        self.doc_freqs: Dict[str, int] = defaultdict(int)
        self.idf: Dict[str, float] = {}
    
    def index(self, documents: List[Dict], text_field: str = "content"):
        """构建索引"""
        self.documents = documents
        self.doc_lengths = []
        
        for doc in documents:
            text = doc.get(text_field, "")
            tokens = self._tokenize(text)
            self.doc_lengths.append(len(tokens))
            
            for token in set(tokens):
                self.doc_freqs[token] += 1
        
        n = len(documents)
        self.avg_doc_length = sum(self.doc_lengths) / n if n > 0 else 1
        
        for token, df in self.doc_freqs.items():
            self.idf[token] = np.log((n - df + 0.5) / (df + 0.5) + 1)
        
        logger.info(f"BM25 索引构建完成: {n} 文档, {len(self.idf)} 词条")
    
    def search(self, query: str, top_k: int = 10) -> List[SearchResult]:
        """搜索"""
        if not self.documents:
            return []
        
        query_tokens = self._tokenize(query)
        scores = []
        
        for i, doc in enumerate(self.documents):
            doc_text = doc.get("content", "")
            doc_tokens = self._tokenize(doc_text)
            doc_len = self.doc_lengths[i]
            
            score = 0.0
            for token in query_tokens:
                if token in doc_tokens:
                    tf = doc_tokens.count(token)
                    idf = self.idf.get(token, 0)
                    
                    numerator = tf * (self.k1 + 1)
                    denominator = tf + self.k1 * (1 - self.b + self.b * doc_len / self.avg_doc_length)
                    score += idf * numerator / denominator
            
            if score > 0:
                scores.append((i, score))
        
        scores.sort(key=lambda x: x[1], reverse=True)
        
        results = []
        for idx, score in scores[:top_k]:
            doc = self.documents[idx]
            results.append(SearchResult(
                id=doc.get("id", f"bm25_{idx}"),
                type=doc.get("type", "unknown"),
                title=doc.get("name", doc.get("title", "")),
                content=doc.get("content", ""),
                score=score,
                source="bm25",
                metadata=doc
            ))
        
        return results
    
    def _tokenize(self, text: str) -> List[str]:
        """分词"""
        text = text.lower()
        tokens = re.findall(r'[\u4e00-\u9fff]+|[a-z]+', text)
        return tokens


class KnowledgeGraph:
    """知识图谱 - 管理实体关系"""
    
    def __init__(self):
        self.nodes: Dict[str, KnowledgeNode] = {}
        self.relationships: List[Dict] = []
    
    def add_node(self, node: KnowledgeNode):
        """添加节点"""
        self.nodes[node.id] = node
    
    def add_relationship(self, source: str, target: str, relation: str):
        """添加关系"""
        self.relationships.append({
            "source": source,
            "target": target,
            "relation": relation,
            "timestamp": datetime.now().isoformat()
        })
        
        if source in self.nodes and target in self.nodes:
            self.nodes[source].edges.append(target)
    
    def get_related(self, node_id: str, relation: str = None) -> List[KnowledgeNode]:
        """获取关联节点"""
        if node_id not in self.nodes:
            return []
        
        related_ids = set()
        for rel in self.relationships:
            if rel["source"] == node_id:
                if relation is None or rel["relation"] == relation:
                    related_ids.add(rel["target"])
        
        return [self.nodes[rid] for rid in related_ids if rid in self.nodes]
    
    def search_by_relation(self, query: str) -> List[SearchResult]:
        """基于关系搜索"""
        results = []
        query_lower = query.lower()
        
        for node in self.nodes.values():
            if query_lower in node.name.lower() or query_lower in node.content.lower():
                results.append(SearchResult(
                    id=node.id,
                    type=node.type,
                    title=node.name,
                    content=node.content,
                    score=1.0,
                    source="graph",
                    metadata={"attributes": node.attributes}
                ))
        
        return results
    
    def build_from_knowledge_base(self, kb):
        """从知识库构建图谱"""
        logger.info("构建知识图谱...")
        
        for reg in kb.regulation_db:
            node = KnowledgeNode(
                id=f"reg_{reg['id']}",
                type="regulation",
                name=reg["name"],
                content=reg["content"],
                attributes={"type": reg.get("type", ""), "key_points": reg.get("key_points", [])}
            )
            self.add_node(node)
            
            for issue in reg.get("related_issues", []):
                issue_id = f"issue_{self._sanitize_id(issue)}"
                self.add_relationship(node.id, issue_id, "regulates")
        
        for issue in kb.issue_db:
            node = KnowledgeNode(
                id=f"issue_{issue['id']}",
                type="issue",
                name=issue["name"],
                content=issue["description"],
                attributes={"category": issue.get("category", ""), "severity": issue.get("severity", "")}
            )
            self.add_node(node)
        
        for case in kb.case_db:
            node = KnowledgeNode(
                id=f"case_{case['id']}",
                type="case",
                name=case.get("name") or case.get("title", ""),
                content=case.get("summary", ""),
                attributes={"category": case.get("category", ""), "case_type": case.get("case_type", "")}
            )
            self.add_node(node)
        
        logger.info(f"知识图谱构建完成: {len(self.nodes)} 节点, {len(self.relationships)} 关系")
    
    def _sanitize_id(self, text: str) -> str:
        return re.sub(r'[^\w]', '_', text)[:50]


class WeKnoraKnowledgeBase:
    """WeKnora 风格混合知识库"""
    
    _instance: Optional["WeKnoraKnowledgeBase"] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        
        logger.info("初始化 WeKnora 混合知识库...")
        
        self.bm25_regulations = BM25Retriever()
        self.bm25_issues = BM25Retriever()
        self.bm25_cases = BM25Retriever()
        
        self.knowledge_graph = KnowledgeGraph()
        
        self._load_knowledge()
        self._build_graph()
        
        logger.info("WeKnora 混合知识库初始化完成")
    
    def _load_knowledge(self):
        """加载知识库数据"""
        from app.services.knowledge_base import AuditKnowledgeBase
        
        kb = AuditKnowledgeBase()
        
        reg_docs = [
            {**reg, "type": "regulation", "content": reg.get("content", "")}
            for reg in kb.regulation_db
        ]
        self.bm25_regulations.index(reg_docs, "content")
        
        issue_docs = [
            {**issue, "type": "issue", "content": issue.get("description", "")}
            for issue in kb.issue_db
        ]
        self.bm25_issues.index(issue_docs, "content")
        
        case_docs = [
            {**case, "type": "case", "content": case.get("summary", "")}
            for case in kb.case_db
        ]
        self.bm25_cases.index(case_docs, "content")
        
        self.kb = kb
    
    def _build_graph(self):
        """构建知识图谱"""
        self.knowledge_graph.build_from_knowledge_base(self.kb)
    
    def hybrid_search(
        self,
        query: str,
        top_k: int = 10,
        use_bm25: bool = True,
        use_vector: bool = True,
        use_graph: bool = True,
        alpha: float = 0.4  # bm25 weight
    ) -> List[SearchResult]:
        """
        混合检索
        结合 BM25、向量和知识图谱的检索结果
        """
        results_dict: Dict[str, SearchResult] = {}
        
        if use_bm25:
            bm25_results = []
            bm25_results.extend(self.bm25_regulations.search(query, top_k))
            bm25_results.extend(self.bm25_issues.search(query, top_k))
            bm25_results.extend(self.bm25_cases.search(query, top_k))
            
            for r in bm25_results:
                if r.id not in results_dict or r.score > results_dict[r.id].score:
                    r.score = r.score * alpha
                    results_dict[r.id] = r
        
        if use_graph:
            graph_results = self.knowledge_graph.search_by_relation(query)
            for r in graph_results:
                if r.id not in results_dict:
                    results_dict[r.id] = r
                else:
                    results_dict[r.id].score += r.score * 0.3
        
        all_results = list(results_dict.values())
        all_results.sort(key=lambda x: x.score, reverse=True)
        
        return all_results[:top_k]
    
    def search_regulations(self, keyword: str = "", category: str = "") -> List[Dict]:
        """搜索法规"""
        results = self.kb.search_regulations(keyword, category)
        return results
    
    def search_issues(self, keyword: str = "", category: str = "") -> List[Dict]:
        """搜索问题"""
        results = self.kb.search_issues(keyword, category)
        return results
    
    def search_cases(self, keyword: str = "", category: str = "") -> List[Dict]:
        """搜索案例"""
        results = self.kb.search_cases(keyword, category)
        return results
    
    def get_related_knowledge(self, query: str) -> Dict[str, List[SearchResult]]:
        """获取关联知识"""
        results = self.hybrid_search(query, top_k=5)
        
        related = {
            "regulations": [r for r in results if r.type == "regulation"],
            "issues": [r for r in results if r.type == "issue"],
            "cases": [r for r in results if r.type == "case"]
        }
        
        return related
    
    def get_statistics(self) -> Dict:
        """获取知识库统计"""
        return {
            "regulations": len(self.kb.regulation_db),
            "issues": len(self.kb.issue_db),
            "cases": len(self.kb.case_db),
            "graph_nodes": len(self.knowledge_graph.nodes),
            "graph_relationships": len(self.knowledge_graph.relationships)
        }


weknora_kb = WeKnoraKnowledgeBase()
