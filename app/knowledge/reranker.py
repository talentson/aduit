"""Cross-Encoder 重排序 - Round 37 增强。

特性:
  - 基于关键词覆盖度的轻量级打分
  - 可注入 LLM-based 评分(无 LLM 时跳过)
  - 长度归一化
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Protocol

from app.knowledge.retriever import RetrievalResult
from app.knowledge.tokenizer import default_tokenizer


class Scorer(Protocol):
    """评分器协议。"""

    async def score(self, query: str, text: str) -> float: ...


class KeywordCoverageScorer:
    """基于关键词覆盖度的打分(query tokens 在 text 中出现的比例)。"""

    def __init__(self, tokenizer=None):
        self._tokenizer = tokenizer or default_tokenizer

    async def score(self, query: str, text: str) -> float:
        q_tokens = set(self._tokenizer(query))
        if not q_tokens:
            return 0.0
        t_tokens = set(self._tokenizer(text))
        if not t_tokens:
            return 0.0
        # 覆盖率 + 加权(命中位置权重)
        hit = len(q_tokens & t_tokens)
        coverage = hit / len(q_tokens)
        # 词频加成
        t_freq = Counter(self._tokenizer(text))
        freq_score = sum(t_freq.get(t, 0) for t in q_tokens) / max(1, len(t_tokens))
        return 0.7 * coverage + 0.3 * min(1.0, freq_score / 3.0)


class LLMScorer:
    """LLM-based 打分(用 LLM 评判 query-text 相关性)。"""

    def __init__(self, llm_provider: Any, batch_size: int = 5):
        self._llm = llm_provider
        self._batch_size = batch_size

    async def score(self, query: str, text: str) -> float:
        if self._llm is None:
            return 0.5
        try:
            messages = [
                {"role": "system", "content": "你是相关性评判助手。给定查询和文档片段,输出 0-1 之间的相关性分数,仅输出数字。"},
                {"role": "user", "content": f"查询: {query}\n\n文档: {text[:1000]}\n\n相关性分数(0-1):"},
            ]
            response = await self._llm.chat(messages, temperature=0.0)
            # 提取数字
            m = re.search(r"0?\.\d+|[01]", response)
            if m:
                return max(0.0, min(1.0, float(m.group(0))))
            return 0.5
        except Exception:
            return 0.5


@dataclass
class RerankedResult:
    """重排序结果。"""

    result: RetrievalResult
    rerank_score: float

    def to_dict(self) -> dict:
        d = self.result.to_dict()
        d["rerank_score"] = self.rerank_score
        return d


class CrossEncoderReranker:
    """Cross-encoder 重排序器。"""

    def __init__(self, scorer: Scorer | None = None, weight: float = 0.5):
        self._scorer = scorer or KeywordCoverageScorer()
        # 重排序分数权重 vs 原始分数
        self._weight = max(0.0, min(1.0, weight))

    async def rerank(
        self,
        query: str,
        results: list[RetrievalResult],
        top_k: int | None = None,
    ) -> list[RerankedResult]:
        if not results:
            return []
        # 计算 rerank score
        reranked: list[RerankedResult] = []
        for r in results:
            try:
                score = await self._scorer.score(query, r.chunk.text)
            except Exception:
                score = 0.5
            # 融合:重排序分数与原分数
            final = self._weight * score + (1.0 - self._weight) * r.score
            reranked.append(RerankedResult(result=r, rerank_score=final))
        reranked.sort(key=lambda x: x.rerank_score, reverse=True)
        if top_k:
            reranked = reranked[:top_k]
        return reranked


__all__ = [
    "Scorer",
    "KeywordCoverageScorer",
    "LLMScorer",
    "CrossEncoderReranker",
    "RerankedResult",
]
