from typing import Dict, List, Any, Optional
import numpy as np
from dataclasses import asdict

from app.services.bm25_retrieval import get_bm25_service, BM25RetrievalService
from app.services.vector_retrieval import get_vector_service, VectorRetrievalService
from app.services.neo4j_knowledge_graph import get_neo4j_kg_service, Neo4jKnowledgeGraphService
from app.services.knowledge_base import SimpleKnowledgeBase
from app.services.interfaces.retrieval import IHybridRetrieval
from app.core.container import injectable


AUDI_REGULATION_STATUS = {
    "有效": "active",
    "废止": "abolished",
    "修订": "revised"
}

CENTRAL_LOCAL_TYPES = {
    "中央": "central",
    "地方": "local",
    "部委": "central",
    "省": "local",
    "市": "local",
    "县": "local"
}


@injectable()
class HybridRetrievalService(IHybridRetrieval):
    """混合检索服务 - 整合BM25、向量化、知识图谱检索"""

    def __init__(
        self,
        bm25_service: Optional[BM25RetrievalService] = None,
        vector_service: Optional[VectorRetrievalService] = None,
        kg_service: Optional[Neo4jKnowledgeGraphService] = None
    ):
        self.bm25_service = bm25_service or get_bm25_service()
        self.vector_service = vector_service or get_vector_service()
        self.kg_service = kg_service or get_neo4j_kg_service()
        
        self._knowledge_base = SimpleKnowledgeBase()
        self._index_documents()

    def _index_documents(self):
        docs = self._knowledge_base.get_all_knowledge()
        documents = []
        for doc in docs:
            text = doc.get("content", "")
            metadata = doc.get("metadata", {})
            
            documents.append({
                "id": doc.get("id", ""),
                "text": text,
                "content": text,
                "category": metadata.get("type", ""),
                "title": metadata.get("title", ""),
                "status": metadata.get("status", "有效"),
                "level": metadata.get("level", "中央"),
                "severity": metadata.get("severity", ""),
                "keywords": metadata.get("keywords", [])
            })

        self.bm25_service.index_documents(documents)
        self.vector_service.add_documents(documents)

    def search(
        self,
        query: str,
        top_k: int = 10,
        category: Optional[str] = None,
        use_bm25: bool = True,
        use_vector: bool = True,
        use_kg: bool = False,
        rerank: bool = True,
        status_filter: Optional[str] = None,
        level_filter: Optional[str] = None,
        severity_filter: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        results = []

        if use_bm25:
            bm25_results = self.bm25_service.search(query, top_k * 2, category)
            for r in bm25_results:
                r["source"] = "bm25"
            results.extend(bm25_results)

        if use_vector:
            vector_results = self.vector_service.search(query, top_k * 2, category)
            for r in vector_results:
                r["source"] = "vector"
            results.extend(vector_results)

        if use_kg:
            kg_entities = self.kg_service.query_entity(query)
            for entity in kg_entities:
                results.append({
                    "id": entity.get("id", ""),
                    "text": entity.get("name", ""),
                    "category": entity.get("entity_type", ""),
                    "score": entity.get("confidence", 0.5),
                    "source": "knowledge_graph"
                })

        if not results:
            return []

        results = self._apply_filters(
            results, 
            status_filter, 
            level_filter, 
            severity_filter
        )

        if rerank and results:
            results = self._rerank_results(query, results)

        unique_results = self._deduplicate_results(results)

        return unique_results[:top_k]

    def _apply_filters(
        self,
        results: List[Dict[str, Any]],
        status_filter: Optional[str] = None,
        level_filter: Optional[str] = None,
        severity_filter: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        if not status_filter and not level_filter and not severity_filter:
            return results

        filtered = []
        for result in results:
            metadata = result.get("metadata", {})
            doc_status = metadata.get("status", "有效")
            doc_level = metadata.get("level", "中央")
            doc_severity = metadata.get("severity", "")

            if status_filter and doc_status != status_filter:
                continue
            if level_filter and doc_level != level_filter:
                continue
            if severity_filter and doc_severity != severity_filter:
                continue

            filtered.append(result)

        return filtered

    def _rerank_results(self, query: str, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        type_weights = {
            "regulation": 1.3,
            "issue": 1.1,
            "case": 0.9,
            "industry": 1.0
        }

        source_weights = {
            "bm25": 0.4,
            "vector": 0.4,
            "knowledge_graph": 0.2
        }

        reranked = []
        for result in results:
            metadata = result.get("metadata", {})
            doc_type = metadata.get("type", metadata.get("category", ""))
            
            base_score = result.get("score", 0)
            type_weight = type_weights.get(doc_type, 1.0)
            source_weight = source_weights.get(result.get("source", "bm25"), 0.5)

            final_score = base_score * type_weight * source_weight
            result["final_score"] = final_score
            result["type_weight"] = type_weight
            result["source_weight"] = source_weight
            
            reranked.append(result)

        reranked.sort(key=lambda x: x.get("final_score", 0), reverse=True)
        return reranked

    def _deduplicate_results(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        seen_ids = set()
        unique = []
        
        for result in results:
            doc_id = result.get("id", result.get("metadata", {}).get("id", ""))
            if doc_id and doc_id not in seen_ids:
                seen_ids.add(doc_id)
                unique.append(result)
            elif not doc_id:
                unique.append(result)
        
        return unique

    def get_retrieval_sources(self) -> Dict[str, bool]:
        return {
            "bm25": True,
            "vector": True,
            "knowledge_graph": True
        }

    def search_regulations(
        self, 
        query: str, 
        status: Optional[str] = None,
        level: Optional[str] = None,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        return self.search(
            query,
            top_k=top_k,
            category="法规条文",
            status_filter=status,
            level_filter=level
        )

    def search_issues(
        self, 
        query: str, 
        severity: Optional[str] = None,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        return self.search(
            query,
            top_k=top_k,
            category="审计问题",
            severity_filter=severity
        )


_hybrid_retrieval_service: Optional[HybridRetrievalService] = None


def get_hybrid_retrieval_service() -> HybridRetrievalService:
    global _hybrid_retrieval_service
    if _hybrid_retrieval_service is None:
        _hybrid_retrieval_service = HybridRetrievalService()
    return _hybrid_retrieval_service