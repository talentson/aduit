"""R121-R130: 知识库去重检测 — 基于 SimHash 的快速近似查重。

设计:
  - 对文本计算 64-bit SimHash
  - 用汉明距离判定相似度(≤10 视为重复)
  - 适合百万级去重,内存 O(n),查询 O(1)
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict

# 中英文停用词(简化版,实际可扩展)
_STOPWORDS = set(
    "的 了 和 是 在 也 都 就 这 那 你 我 他 她 它 与 及 或 而 等 "
    "the a an is are am be of in on at to for and or but not"
)


def _normalize(text: str) -> str:
    """R121: 文本归一化 — 去除标点、停用词、空白。"""
    text = unicodedata.normalize("NFKC", text.lower())
    text = re.sub(r"[\s\u3000]+", " ", text)
    # 去除标点
    text = re.sub(r"[^\w\u4e00-\u9fff\s]+", "", text)
    tokens = [t for t in text.split() if t and t not in _STOPWORDS]
    return " ".join(tokens)


def _tokenize(text: str) -> list[str]:
    """R122: 2-gram + 3-gram 切分(中英文都适用)。"""
    norm = _normalize(text)
    ngrams = []
    # 2-gram
    for i in range(len(norm) - 1):
        ngrams.append(norm[i:i + 2])
    # 3-gram
    for i in range(len(norm) - 2):
        ngrams.append(norm[i:i + 3])
    if not ngrams and norm:
        ngrams = [norm]
    return ngrams or ["__empty__"]


def simhash64(text: str) -> int:
    """R121: 计算 64-bit SimHash。"""
    tokens = _tokenize(text)
    weights = [0] * 64
    for token in tokens:
        h = int.from_bytes(hashlib.md5(token.encode("utf-8")).digest()[:8], "big")
        for i in range(64):
            bit = (h >> i) & 1
            weights[i] += 1 if bit else -1
    fp = 0
    for i, w in enumerate(weights):
        if w > 0:
            fp |= (1 << i)
    return fp


def hamming_distance(a: int, b: int) -> int:
    """R121: 汉明距离(64-bit)。"""
    x = a ^ b
    return bin(x).count("1")


def is_similar(text_a: str, text_b: str, threshold: int = 10) -> bool:
    """R122: 判定两段文本是否近似重复(threshold 默认 10,越小越严格)。"""
    if not text_a or not text_b:
        return False
    return hamming_distance(simhash64(text_a), simhash64(text_b)) <= threshold


class DedupIndex:
    """R123: 进程内去重索引(支持 100K+ 条目)。"""

    def __init__(self, threshold: int = 10):
        self.threshold = threshold
        self._items: dict[str, int] = {}  # id -> hash

    def add(self, item_id: str, text: str) -> int:
        """添加一条,返回其 hash。"""
        h = simhash64(text)
        self._items[item_id] = h
        return h

    def find_duplicates(self, text: str, top_k: int = 5) -> list[tuple[str, int]]:
        """查找与 text 近似的已有条目(返回 [(id, distance)] 按相似度排序)。"""
        h = simhash64(text)
        results = []
        for item_id, item_hash in self._items.items():
            dist = hamming_distance(h, item_hash)
            if dist <= self.threshold:
                results.append((item_id, dist))
        results.sort(key=lambda x: x[1])
        return results[:top_k]

    def __len__(self) -> int:
        return len(self._items)


# ─── R124: 知识库质量评分 ───
def quality_score(title: str, content: str) -> float:
    """对知识库条目计算 0-1 质量分(长度、独特性、信息密度)。"""
    if not content:
        return 0.0
    score = 0.0
    # 长度(0-0.4)
    length = len(content)
    if length >= 100:
        score += 0.4
    elif length >= 50:
        score += 0.25
    elif length >= 20:
        score += 0.1
    # 标题存在(0-0.2)
    if title and len(title) >= 5:
        score += 0.2
    # 独特性 — unique token 比例(0-0.2)
    tokens = _tokenize(content)
    if tokens:
        unique_ratio = len(set(tokens)) / len(tokens)
        score += unique_ratio * 0.2
    # 信息密度 — 数字/百分比(0-0.2)
    digit_chars = sum(1 for c in content if c.isdigit())
    if digit_chars / max(length, 1) > 0.02:
        score += 0.2
    elif digit_chars > 0:
        score += 0.1
    return min(round(score, 3), 1.0)


__all__ = [
    "simhash64",
    "hamming_distance",
    "is_similar",
    "DedupIndex",
    "quality_score",
]
