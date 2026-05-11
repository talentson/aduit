import jieba
from typing import Dict, List, Any, Optional
from rank_bm25 import BM25Okapi
import numpy as np

from app.services.interfaces.retrieval import IBM25Retrieval
from app.core.container import injectable


@injectable()
class BM25RetrievalService(IBM25Retrieval):
    """BM25关键词检索服务"""

    def __init__(self):
        self._documents = []
        self._doc_metadata = []
        self._bm25 = None
        self._tokenized_corpus = []
        self._initialized = False

    def _initialize(self, documents: List[Dict[str, Any]]):
        if self._initialized and self._bm25 is not None:
            return

        self._documents = [doc.get("text", doc.get("content", "")) for doc in documents]
        self._doc_metadata = documents
        self._tokenized_corpus = [self._tokenize(doc) for doc in self._documents]

        if self._tokenized_corpus:
            self._bm25 = BM25Okapi(self._tokenized_corpus)
            self._initialized = True

    def _tokenize(self, text: str) -> List[str]:
        if not text:
            return []
        return list(jieba.cut_for_search(text))

    def index_documents(self, documents: List[Dict[str, Any]]) -> bool:
        try:
            self._initialize(documents)
            return True
        except Exception as e:
            logger.info(f"BM25索引文档失败: {e}")
            return False

    def search(
        self,
        query: str,
        top_k: int = 10,
        category: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        if not self._initialized or self._bm25 is None:
            return []

        query_tokens = self._tokenize(query)
        scores = self._bm25.get_scores(query_tokens)

        top_indices = np.argsort(scores)[::-1]

        results = []
        for idx in top_indices:
            if len(results) >= top_k:
                break

            score = scores[idx]
            if score <= 0:
                continue

            doc = self._doc_metadata[idx]
            doc_category = doc.get("category", doc.get("type", ""))

            if category and doc_category != category:
                continue

            results.append({
                "id": doc.get("id", str(idx)),
                "text": doc.get("text", doc.get("content", "")),
                "category": doc_category,
                "score": float(score),
                "rank": len(results) + 1,
                "metadata": doc
            })

        return results

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_documents": len(self._documents),
            "initialized": self._initialized
        }


_bm25_service: Optional[BM25RetrievalService] = None


def get_bm25_service() -> BM25RetrievalService:
    global _bm25_service
    if _bm25_service is None:
        _bm25_service = BM25RetrievalService()
    return _bm25_service