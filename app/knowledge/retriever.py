"""混合检索器 - Round 36 增强。

整合:
  - 向量检索
  - 关键词检索
  - BM25 排序
  - 元数据过滤
  - 去重与合并
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from app.knowledge.chunker import Chunk
from app.knowledge.embedder import CachedEmbedder, cosine_similarity
from app.knowledge.ranker import HybridRanker, RankedResult
from app.knowledge.tokenizer import default_tokenizer


@dataclass
class RetrievalResult:
    """检索结果。"""

    chunk: Chunk
    score: float
    bm25_score: float = 0.0
    vector_score: float = 0.0
    source: str = "hybrid"  # vector / keyword / hybrid
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "text": self.chunk.text,
            "score": self.score,
            "bm25_score": self.bm25_score,
            "vector_score": self.vector_score,
            "source": self.source,
            "metadata": {**self.chunk.metadata, **self.metadata},
            "index": self.chunk.index,
            "start": self.chunk.start,
            "end": self.chunk.end,
        }


@dataclass
class Corpus:
    """文档语料 - 检索器的输入。"""

    chunks: list[Chunk] = field(default_factory=list)
    vectors: list[list[float]] = field(default_factory=list)
    metadata_filter: dict = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.chunks)

    def add(self, chunk: Chunk, vector: list[float] | None = None) -> None:
        self.chunks.append(chunk)
        if vector is not None:
            self.vectors.append(vector)
        else:
            self.vectors.append([])

    def filter(self, **kwargs: Any) -> "Corpus":
        """按元数据过滤 - 返回新 Corpus。"""
        if not kwargs:
            return self
        filtered = Corpus()
        for c, v in zip(self.chunks, self.vectors):
            if all(c.metadata.get(k) == v_ for k, v_ in kwargs.items()):
                filtered.add(c, v)
        return filtered

    def documents(self) -> list[str]:
        return [c.text for c in self.chunks]


class HybridRetriever:
    """混合检索器(BM25 + 向量)。

    用法:
        retriever = HybridRetriever(embedder)
        corpus = Corpus()
        # ... add chunks
        results = await retriever.search(corpus, query, top_k=10)
    """

    def __init__(
        self,
        embedder: CachedEmbedder | None = None,
        weight_bm25: float = 0.4,
        weight_vector: float = 0.6,
    ):
        self.embedder = embedder
        self.w_bm25 = weight_bm25
        self.w_vector = weight_vector
        self._tokenizer = default_tokenizer

    async def search(
        self,
        corpus: Corpus,
        query: str,
        top_k: int = 10,
        min_score: float = 0.0,
        use_vector: bool = True,
    ) -> list[RetrievalResult]:
        """检索。"""
        start = time.time()
        if not corpus.chunks or not query.strip():
            return []

        # 1. BM25 打分
        ranker = HybridRanker(weight_bm25=self.w_bm25, weight_vector=self.w_vector)
        ranker.fit(corpus.documents(), corpus.vectors if use_vector else None)

        # 2. 计算 query 向量
        query_vector: list[float] | None = None
        if use_vector and self.embedder and corpus.vectors and any(corpus.vectors):
            try:
                query_vector = await self.embedder.embed(query)
            except Exception:
                query_vector = None

        # 3. 排序
        ranked = ranker.rank(
            query=query,
            query_vector=query_vector,
            top_k=top_k,
        )

        # 4. 转换为 RetrievalResult
        results: list[RetrievalResult] = []
        for r in ranked:
            if r.score < min_score:
                continue
            chunk = corpus.chunks[r.index]
            source = "hybrid" if (r.bm25_score > 0 and r.vector_score > 0) else (
                "vector" if r.vector_score > 0 else "keyword"
            )
            results.append(RetrievalResult(
                chunk=chunk,
                score=r.score,
                bm25_score=r.bm25_score,
                vector_score=r.vector_score,
                source=source,
            ))

        duration = (time.time() - start) * 1000
        for r in results:
            r.metadata["retrieval_duration_ms"] = round(duration, 2)
        return results


__all__ = ["HybridRetriever", "RetrievalResult", "Corpus"]
