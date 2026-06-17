"""结果排序 - BM25 + 向量相似度混合 - Round 35 增强 / R7 RRF 融合。

特性:
  - 纯 BM25(关键词打分)
  - 纯向量余弦相似度
  - 加权融合(可调权重) - 旧版 linear_combination
  - RRF 融合 (R7 新增) - 倒数排名融合,无需归一化
  - 倒排索引构建与查询
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Literal

from app.knowledge.embedder import cosine_similarity
from app.knowledge.tokenizer import default_tokenizer


# ─── BM25 ───
class BM25:
    """经典 BM25 排序算法。"""

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self._doc_count = 0
        self._avg_dl = 0.0
        self._df: dict[str, int] = defaultdict(int)
        self._tf: list[Counter] = []
        self._doc_lens: list[int] = []
        self._tokenizer = default_tokenizer

    def fit(self, documents: list[str]) -> "BM25":
        """建立索引。"""
        self._doc_count = len(documents)
        self._tf = []
        self._doc_lens = []
        self._df = defaultdict(int)
        total_len = 0
        for doc in documents:
            tokens = self._tokenizer(doc)
            tf = Counter(tokens)
            self._tf.append(tf)
            self._doc_lens.append(len(tokens))
            total_len += len(tokens)
            for term in set(tokens):
                self._df[term] += 1
        self._avg_dl = total_len / max(1, self._doc_count)
        return self

    def score(self, query: str, doc_index: int) -> float:
        """单文档打分。"""
        if doc_index >= self._doc_count:
            return 0.0
        query_tokens = self._tokenizer(query)
        if not query_tokens:
            return 0.0
        doc_tf = self._tf[doc_index]
        dl = self._doc_lens[doc_index]
        score = 0.0
        for term in query_tokens:
            if term not in doc_tf:
                continue
            f = doc_tf[term]
            df = self._df[term]
            idf = math.log((self._doc_count - df + 0.5) / (df + 0.5) + 1.0)
            numerator = f * (self.k1 + 1)
            denominator = f + self.k1 * (1 - self.b + self.b * dl / max(1e-9, self._avg_dl))
            score += idf * (numerator / denominator)
        return score

    def score_all(self, query: str) -> list[float]:
        """对所有文档打分。"""
        return [self.score(query, i) for i in range(self._doc_count)]


# ─── 混合排序 ───
@dataclass
class RankedResult:
    """排序结果。"""

    index: int
    score: float
    bm25_score: float = 0.0
    vector_score: float = 0.0
    payload: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "score": self.score,
            "bm25_score": self.bm25_score,
            "vector_score": self.vector_score,
            "payload": self.payload,
        }


FusionMode = Literal["linear", "rrf"]


def _rrf_score(rank: int, k: int = 60) -> float:
    """R7: Reciprocal Rank Fusion 单分。

    score = 1 / (k + rank),其中 rank 从 1 开始。
    经典 Cormack et al. 2009 论文推荐 k=60。
    """
    return 1.0 / (k + rank)


class HybridRanker:
    """BM25 + 向量混合排序器。

    用法:
        ranker = HybridRanker(weight_bm25=0.4, weight_vector=0.6, mode="rrf")
        ranker.fit(documents, vectors)  # vectors 可选
        results = ranker.rank(query, query_vector, top_k=10)

    R7 融合模式:
      - linear: 加权求和(归一化后);0.4*bm25 + 0.6*vec
      - rrf:    倒数排名融合,无需归一化,对 scale 鲁棒
    """

    def __init__(
        self,
        weight_bm25: float = 0.4,
        weight_vector: float = 0.6,
        mode: FusionMode = "rrf",
        rrf_k: int = 60,
    ):
        self.w_bm25 = weight_bm25
        self.w_vector = weight_vector
        self.mode: FusionMode = mode
        self.rrf_k = rrf_k
        self._bm25 = BM25()
        self._vectors: list[list[float]] = []
        self._doc_count = 0

    def fit(self, documents: list[str], vectors: list[list[float]] | None = None) -> "HybridRanker":
        self._bm25.fit(documents)
        self._doc_count = len(documents)
        if vectors is not None:
            assert len(vectors) == self._doc_count, "文档数与向量数不一致"
            self._vectors = vectors
        return self

    def _rrf_fuse(
        self,
        bm25_scores: list[float],
        vector_scores: list[float],
        payloads: list[dict] | None,
        top_k: int,
    ) -> list[RankedResult]:
        """R7: 倒数排名融合。

        1. 各自排序取 rank
        2. rrf_score = w_bm25 * 1/(k+rank_bm25) + w_vector * 1/(k+rank_vec)
        3. 取 top_k
        """
        n = len(bm25_scores)
        if n == 0:
            return []

        # BM25 排名(降序)
        bm25_order = sorted(range(n), key=lambda i: bm25_scores[i], reverse=True)
        bm25_rank = {idx: rank + 1 for rank, idx in enumerate(bm25_order)}

        # 向量排名
        if any(v != 0 for v in vector_scores):
            vec_order = sorted(range(n), key=lambda i: vector_scores[i], reverse=True)
            vec_rank = {idx: rank + 1 for rank, idx in enumerate(vec_order)}
        else:
            vec_rank = {}

        # 融合
        results: list[RankedResult] = []
        for i in range(n):
            r_bm = bm25_rank.get(i, n + 1)  # 排名之外给最大 rank
            r_v = vec_rank.get(i, n + 1)
            score = self.w_bm25 * _rrf_score(r_bm, self.rrf_k) + \
                    self.w_vector * _rrf_score(r_v, self.rrf_k)
            payload = payloads[i] if payloads and i < len(payloads) else {}
            results.append(RankedResult(
                index=i,
                score=score,
                bm25_score=bm25_scores[i],
                vector_score=vector_scores[i],
                payload=payload,
            ))
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]

    def rank(
        self,
        query: str,
        query_vector: list[float] | None = None,
        top_k: int = 10,
        payloads: list[dict] | None = None,
    ) -> list[RankedResult]:
        bm25_scores = self._bm25.score_all(query)

        # 向量打分
        if query_vector is not None and self._vectors:
            vec_scores = [cosine_similarity(query_vector, v) for v in self._vectors]
        else:
            vec_scores = [0.0] * self._doc_count

        if self.mode == "rrf":
            return self._rrf_fuse(bm25_scores, vec_scores, payloads, top_k)

        # 旧版 linear 融合
        max_bm = max(bm25_scores) if bm25_scores else 1.0
        if max_bm == 0:
            max_bm = 1.0
        norm_bm = [s / max_bm for s in bm25_scores]

        if query_vector is not None and self._vectors:
            max_v = max(vec_scores) if vec_scores else 1.0
            min_v = min(vec_scores) if vec_scores else 0.0
            if max_v - min_v > 1e-9:
                norm_v = [(s - min_v) / (max_v - min_v) for s in vec_scores]
            else:
                norm_v = [0.5] * len(vec_scores)
        else:
            norm_v = [0.0] * self._doc_count

        results: list[RankedResult] = []
        for i in range(self._doc_count):
            final = self.w_bm25 * norm_bm[i] + self.w_vector * norm_v[i]
            payload = payloads[i] if payloads and i < len(payloads) else {}
            results.append(RankedResult(
                index=i,
                score=final,
                bm25_score=bm25_scores[i],
                vector_score=norm_v[i],
                payload=payload,
            ))
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]


__all__ = ["BM25", "HybridRanker", "RankedResult", "FusionMode"]
