"""R141: 智能知识推荐。

基于用户查询历史,推荐相关知识条目。
- 简单同现关系:同一用户多次查询的关键词视为相关
- 频率加权:出现次数越多,推荐权重越高
- 时间衰减:近期查询权重更高

用法:
    rec = SmartRecommender()
    rec.record_query("user-1", "工程审计")
    recs = rec.recommend("user-1", top_k=5)
"""
from __future__ import annotations

import math
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class QueryRecord:
    user_id: str
    query: str
    timestamp: float
    count: int = 1


@dataclass
class Recommendation:
    query: str
    score: float
    co_occurrence: int


class SmartRecommender:
    """基于查询历史的智能推荐器。"""

    def __init__(self, *, max_history: int = 1000, decay_hours: float = 24.0):
        self.max_history = max_history
        self.decay_seconds = decay_hours * 3600
        self._lock = threading.Lock()
        # user_id -> [(query, ts)]
        self._history: dict[str, list[tuple[str, float]]] = defaultdict(list)
        # 全局查询频次
        self._global_freq: dict[str, int] = defaultdict(int)
        # 关键词同现:(q1, q2) -> count
        self._co_occurrence: dict[tuple[str, str], int] = defaultdict(int)

    def record_query(self, user_id: str, query: str) -> None:
        """记录一次用户查询。"""
        if not query or not user_id:
            return
        now = time.time()
        with self._lock:
            self._history[user_id].append((query, now))
            self._global_freq[query] += 1
            # 限制历史
            if len(self._history[user_id]) > self.max_history:
                self._history[user_id] = self._history[user_id][-self.max_history:]
            # 跟同用户最近的查询建立同现关系
            user_history = self._history[user_id]
            for prev_q, _ in user_history[-5:-1]:  # 最多看前 4 条
                if prev_q != query:
                    key = tuple(sorted([prev_q, query]))
                    self._co_occurrence[key] += 1

    def recommend(self, user_id: str, *, top_k: int = 5) -> list[str]:
        """为用户推荐查询关键词。"""
        with self._lock:
            history = list(self._history.get(user_id, []))
            if not history:
                # 无历史 → 推荐全局热门
                return [
                    q for q, _ in
                    sorted(self._global_freq.items(), key=lambda x: -x[1])[:top_k]
                ]
            now = time.time()
            # 收集用户所有查询
            all_user_queries: dict[str, int] = defaultdict(int)
            for q, _ in history:
                all_user_queries[q] += 1
            # 用户最近一次查询
            latest = history[-1][0]
            # 找与 latest 同现的查询
            scores: dict[str, float] = defaultdict(float)
            for (q1, q2), cnt in self._co_occurrence.items():
                if q1 == latest:
                    scores[q2] += cnt
                elif q2 == latest:
                    scores[q1] += cnt
            # 时间衰减
            for q in list(scores.keys()):
                # 找最近一次同现时间
                for hist_q, ts in history:
                    if hist_q == q:
                        age = now - ts
                        decay = math.exp(-age / self.decay_seconds)
                        scores[q] *= decay
                        break
            # 如果 scores 为空,回退到用户自己的频繁查询
            if not scores:
                return [
                    q for q, _ in sorted(
                        all_user_queries.items(), key=lambda x: -x[1],
                    )[:top_k]
                ]
            # 否则合并:相关查询优先,加上自己的其他查询
            top = sorted(scores.items(), key=lambda x: -x[1])
            recommended = [q for q, _ in top[:top_k]]
            # 补充用户其他查询
            for q in all_user_queries:
                if q not in recommended and len(recommended) < top_k:
                    recommended.append(q)
            return recommended[:top_k]


__all__ = ["SmartRecommender", "QueryRecord", "Recommendation"]
