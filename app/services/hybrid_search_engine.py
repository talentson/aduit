"""
混合检索引擎
结合向量检索、关键词检索和重排序，提供高精度知识检索
"""

import re
import math
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from collections import Counter

from app.core.logger import logger


@dataclass
class SearchResult:
    """检索结果"""

    id: str
    content: str
    title: str
    category: str
    score: float
    vector_score: float = 0.0
    keyword_score: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class HybridSearchEngine:
    """混合检索引擎"""

    def __init__(self, vector_weight: float = 0.6, keyword_weight: float = 0.4):
        self.vector_weight = vector_weight
        self.keyword_weight = keyword_weight
        self.documents: List[Dict[str, Any]] = []
        self.inverted_index: Dict[str, List[int]] = {}
        self.idf_cache: Dict[str, float] = {}

    def index_documents(self, documents: List[Dict[str, Any]]) -> None:
        """索引文档"""
        self.documents = documents
        self._build_inverted_index()
        self._compute_idf()
        logger.info(f"索引完成: {len(documents)} 篇文档")

    def _build_inverted_index(self) -> None:
        """构建倒排索引"""
        self.inverted_index = {}

        for doc_idx, doc in enumerate(self.documents):
            text = f"{doc.get('title', '')} {doc.get('content', '')}"
            tokens = self._tokenize(text)

            for token in set(tokens):
                if token not in self.inverted_index:
                    self.inverted_index[token] = []
                self.inverted_index[token].append(doc_idx)

    def _compute_idf(self) -> None:
        """计算IDF值"""
        n = len(self.documents)
        self.idf_cache = {}

        for token, doc_indices in self.inverted_index.items():
            df = len(doc_indices)
            self.idf_cache[token] = math.log((n - df + 0.5) / (df + 0.5) + 1)

    def _tokenize(self, text: str) -> List[str]:
        """分词 - 支持中文和英文"""
        text = text.lower()

        chinese_words = re.findall(r"[\u4e00-\u9fff]{2,}", text)

        english_tokens = re.findall(r"[a-zA-Z0-9]+", text)

        chinese_chars = re.findall(r"[\u4e00-\u9fff]", text)

        tokens = []
        tokens.extend(chinese_words)
        tokens.extend(english_tokens)

        for i in range(len(chinese_chars) - 1):
            tokens.append(chinese_chars[i] + chinese_chars[i + 1])

        return list(set(tokens))

    def search(
        self,
        query: str,
        top_k: int = 10,
        category: Optional[str] = None,
        vector_results: Optional[List[Dict[str, Any]]] = None,
    ) -> List[SearchResult]:
        """混合检索"""
        keyword_results = self._keyword_search(query, top_k * 2, category)

        combined = self._combine_results(vector_results or [], keyword_results)

        reranked = self._rerank(query, combined)

        return reranked[:top_k]

    def _keyword_search(
        self, query: str, top_k: int, category: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """关键词检索"""
        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []

        scores = Counter()

        for token in query_tokens:
            if token in self.inverted_index:
                idf = self.idf_cache.get(token, 1.0)
                for doc_idx in self.inverted_index[token]:
                    doc = self.documents[doc_idx]

                    if category and doc.get("category") != category:
                        continue

                    content = f"{doc.get('title', '')} {doc.get('content', '')}".lower()
                    tf = content.count(token) / max(len(content), 1)
                    scores[doc_idx] += tf * idf

        results = []
        for doc_idx, score in scores.most_common(top_k):
            doc = self.documents[doc_idx]
            results.append(
                {
                    "id": doc.get("id", str(doc_idx)),
                    "content": doc.get("content", ""),
                    "title": doc.get("title", ""),
                    "category": doc.get("category", ""),
                    "keyword_score": score,
                    "metadata": doc,
                }
            )

        return results

    def _combine_results(
        self,
        vector_results: List[Dict[str, Any]],
        keyword_results: List[Dict[str, Any]],
    ) -> List[SearchResult]:
        """合并向量和关键词结果"""
        combined = {}

        max_vector_score = max((r.get("score", 0) for r in vector_results), default=1.0)
        max_keyword_score = max(
            (r.get("keyword_score", 0) for r in keyword_results), default=1.0
        )

        for result in vector_results:
            doc_id = result.get("id", "")
            normalized_score = result.get("score", 0) / max(max_vector_score, 0.001)

            combined[doc_id] = SearchResult(
                id=doc_id,
                content=result.get("content", ""),
                title=result.get("title", ""),
                category=result.get("category", ""),
                score=normalized_score * self.vector_weight,
                vector_score=normalized_score,
                keyword_score=0.0,
                metadata=result.get("metadata", {}),
            )

        for result in keyword_results:
            doc_id = result.get("id", "")
            normalized_score = result.get("keyword_score", 0) / max(
                max_keyword_score, 0.001
            )

            if doc_id in combined:
                combined[doc_id].keyword_score = normalized_score
                combined[doc_id].score += normalized_score * self.keyword_weight
            else:
                combined[doc_id] = SearchResult(
                    id=doc_id,
                    content=result.get("content", ""),
                    title=result.get("title", ""),
                    category=result.get("category", ""),
                    score=normalized_score * self.keyword_weight,
                    vector_score=0.0,
                    keyword_score=normalized_score,
                    metadata=result.get("metadata", {}),
                )

        return sorted(combined.values(), key=lambda x: x.score, reverse=True)

    def _rerank(self, query: str, results: List[SearchResult]) -> List[SearchResult]:
        """重排序 - 基于多种特征"""
        query_tokens = set(self._tokenize(query))

        for result in results:
            content_tokens = set(self._tokenize(result.content))
            title_tokens = set(self._tokenize(result.title))

            query_overlap = len(query_tokens & content_tokens) / max(
                len(query_tokens), 1
            )
            title_match = len(query_tokens & title_tokens) / max(len(query_tokens), 1)

            length_penalty = 1.0 / (1.0 + math.log(1 + len(result.content) / 1000))

            boost = 1.0
            if title_match > 0.5:
                boost = 1.3
            elif query_overlap > 0.3:
                boost = 1.1

            result.score *= (
                (1 + query_overlap) * (1 + title_match * 0.5) * length_penalty * boost
            )

        return sorted(results, key=lambda x: x.score, reverse=True)

    def get_stats(self) -> Dict[str, Any]:
        """获取索引统计"""
        return {
            "total_documents": len(self.documents),
            "total_tokens": len(self.inverted_index),
            "avg_doc_length": sum(len(d.get("content", "")) for d in self.documents)
            / max(len(self.documents), 1),
        }


hybrid_search_engine = HybridSearchEngine()
