"""
知识管理模块
"""

from app.knowledge.search_engine import (
    KnowledgeSearchEngine,
    OptimizedVectorIndex,
    SearchResultCache,
    QueryOptimizer,
    knowledge_search_engine
)
from app.knowledge.graph_evolution import (
    KnowledgeGraph,
    KnowledgeNode,
    KnowledgeRelation,
    NodeType,
    RelationType,
    KnowledgeGraphEvolver,
    knowledge_graph_evolver
)

__all__ = [
    # 检索引擎
    "KnowledgeSearchEngine",
    "OptimizedVectorIndex",
    "SearchResultCache",
    "QueryOptimizer",
    "knowledge_search_engine",
    # 知识图谱
    "KnowledgeGraph",
    "KnowledgeNode",
    "KnowledgeRelation",
    "NodeType",
    "RelationType",
    "KnowledgeGraphEvolver",
    "knowledge_graph_evolver"
]
