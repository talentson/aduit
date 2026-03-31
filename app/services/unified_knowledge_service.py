"""统一知识服务，整合知识库、知识图谱和检索"""

import os
from typing import List, Dict, Any, Optional
from enum import Enum
from dataclasses import dataclass

from app.core.logger import logger
from app.services.knowledge_base import SimpleKnowledgeBase
from app.services.knowledge_graph import get_knowledge_graph_service


class SearchType(str, Enum):
    """检索类型"""
    VECTOR = "vector"
    GRAPH = "graph"
    HYBRID = "hybrid"
    KEYWORD = "keyword"


@dataclass
class SearchResult:
    """检索结果"""
    id: str
    content: str
    score: float
    source: str
    metadata: Dict[str, Any]
    relevance_reason: str = ""


class UnifiedKnowledgeService:
    """统一知识服务"""

    def __init__(self):
        self.knowledge_base = SimpleKnowledgeBase()
        self.knowledge_graph = get_knowledge_graph_service()

    def search(
        self,
        query: str,
        search_type: str = "hybrid",
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[SearchResult]:
        """统一检索接口"""
        if search_type == SearchType.KEYWORD:
            return self._keyword_search(query, top_k, filters)
        elif search_type == SearchType.GRAPH:
            return self._graph_search(query, top_k, filters)
        elif search_type == SearchType.HYBRID:
            return self._hybrid_search(query, top_k, filters)
        else:
            return self._keyword_search(query, top_k, filters)

    def _keyword_search(
        self,
        query: str,
        top_k: int,
        filters: Optional[Dict[str, Any]]
    ) -> List[SearchResult]:
        """关键词检索"""
        results = []
        query_lower = query.lower()

        for item in self.knowledge_base.knowledge_data:
            content = item.get("content", "")
            metadata = item.get("metadata", {})

            if filters:
                if filters.get("category") and metadata.get("category") != filters["category"]:
                    continue
                if filters.get("type") and metadata.get("type") != filters["type"]:
                    continue

            if query_lower in content.lower():
                score = self._calculate_keyword_score(query_lower, content.lower())
                results.append(SearchResult(
                    id=item.get("id", ""),
                    content=content,
                    score=score,
                    source="knowledge_base",
                    metadata=metadata,
                    relevance_reason="关键词匹配"
                ))

        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]

    def _graph_search(
        self,
        query: str,
        top_k: int,
        filters: Optional[Dict[str, Any]]
    ) -> List[SearchResult]:
        """知识图谱检索"""
        results = []
        graph = self.knowledge_graph

        entities = graph.search_entities(query)

        for entity in entities[:top_k]:
            related = graph.get_related_entities(entity.id)

            content = f"{entity.name}: {entity.properties.get('description', '')}"
            if related:
                related_names = [e.name for e in related[:3]]
                content += f"\n关联实体: {', '.join(related_names)}"

            results.append(SearchResult(
                id=entity.id,
                content=content,
                score=entity.confidence,
                source="knowledge_graph",
                metadata={
                    "entity_type": entity.entity_type,
                    "properties": entity.properties,
                },
                relevance_reason=f"图谱实体匹配: {entity.name}"
            ))

        return results

    def _hybrid_search(
        self,
        query: str,
        top_k: int,
        filters: Optional[Dict[str, Any]]
    ) -> List[SearchResult]:
        """混合检索：知识库 + 知识图谱"""
        keyword_results = self._keyword_search(query, top_k, filters)
        graph_results = self._graph_search(query, top_k, filters)

        merged = {}
        for result in keyword_results + graph_results:
            if result.id in merged:
                existing = merged[result.id]
                existing.score = max(existing.score, result.score)
                existing.relevance_reason += f"; {result.relevance_reason}"
            else:
                merged[result.id] = result

        final_results = list(merged.values())
        final_results.sort(key=lambda x: x.score, reverse=True)
        return final_results[:top_k]

    def _calculate_keyword_score(self, query: str, content: str) -> float:
        """计算关键词匹配分数"""
        query_words = query.split()
        matches = sum(1 for word in query_words if word in content)
        return matches / len(query_words) if query_words else 0.0

    def get_regulations_for_issue(self, issue_category: str) -> List[Dict[str, Any]]:
        """获取问题对应的法规"""
        results = self.search(
            issue_category,
            search_type="hybrid",
            filters={"type": "法规条文"}
        )
        return [
            {
                "id": r.id,
                "content": r.content,
                "metadata": r.metadata,
            }
            for r in results
        ]

    def get_similar_cases(self, case_description: str) -> List[Dict[str, Any]]:
        """获取相似案例"""
        results = self.search(
            case_description,
            search_type="hybrid",
            filters={"type": "审计案例"}
        )
        return [
            {
                "id": r.id,
                "content": r.content,
                "metadata": r.metadata,
                "similarity": r.score,
            }
            for r in results
        ]

    def health_check(self) -> Dict[str, bool]:
        """健康检查"""
        kb_ok = len(self.knowledge_base.knowledge_data) > 0
        graph_ok = self.knowledge_graph is not None

        return {
            "knowledge_base": kb_ok,
            "knowledge_graph": graph_ok,
            "overall": kb_ok and graph_ok,
        }


def create_unified_knowledge_service() -> UnifiedKnowledgeService:
    """创建统一知识服务实例"""
    return UnifiedKnowledgeService()


unified_knowledge_service = create_unified_knowledge_service()
