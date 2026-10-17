"""统计工具(算法③/⑥):z-score / Pearson 相关系数 / 1D K-means / 成本红线。

纯标准库实现。
"""
from __future__ import annotations

import math
from collections.abc import Sequence


def mean(values: Sequence[float]) -> float:
    vals = [float(v) for v in values if v is not None]
    return sum(vals) / len(vals) if vals else 0.0


def std(values: Sequence[float]) -> float:
    vals = [float(v) for v in values if v is not None]
    n = len(vals)
    if n < 2:
        return 0.0
    m = sum(vals) / n
    return math.sqrt(sum((v - m) ** 2 for v in vals) / n)


def zscore(values: Sequence[float]) -> list[float]:
    """返回每个值的 z-score;常量序列返回全 0。"""
    vals = [float(v) for v in values]
    m, s = mean(vals), std(vals)
    if s == 0:
        return [0.0] * len(vals)
    return [(v - m) / s for v in vals]


def pearson(x: Sequence[float], y: Sequence[float]) -> float:
    """Pearson 相关系数;长度不足或方差为 0 返回 0.0。"""
    n = len(x)
    if n != len(y) or n < 2:
        return 0.0
    mx, my = mean(x), mean(y)
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b - my) ** 2 for b in y))
    if sx == 0 or sy == 0:
        return 0.0
    cov = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=False))
    return cov / (sx * sy)


def kmeans_lite(values: Sequence[float], k: int = 2, max_iter: int = 50) -> list[list[float]]:
    """极简 1D K-means:返回 k 个簇(每个簇为成员值列表)。

    质心初始化为 min/max 等距;迭代直至收敛或达 max_iter。
    """
    vals = [float(v) for v in values if v is not None]
    if len(vals) == 0:
        return [[] for _ in range(k)]
    if len(vals) <= k:
        # 样本不足,每点独立成簇
        return [[v] for v in vals] + [[] for _ in range(k - len(vals))]
    lo, hi = min(vals), max(vals)
    if hi == lo:
        return [vals[:], *[[] for _ in range(k - 1)]]
    centroids = [lo + (hi - lo) * i / (k - 1) for i in range(k)]
    clusters: list[list[float]] = [[] for _ in range(k)]
    for _ in range(max_iter):
        clusters = [[] for _ in range(k)]
        assign = []
        for v in vals:
            best = min(range(k), key=lambda ci: (v - centroids[ci]) ** 2)
            assign.append(best)
            clusters[best].append(v)
        new_centroids = []
        for ci in range(k):
            if clusters[ci]:
                new_centroids.append(sum(clusters[ci]) / len(clusters[ci]))
            else:
                new_centroids.append(centroids[ci])
        if all(abs(new_centroids[ci] - centroids[ci]) < 1e-9 for ci in range(k)):
            break
        centroids = new_centroids
    # 重新分区一次以返回最终簇
    clusters = [[] for _ in range(k)]
    for v in vals:
        best = min(range(k), key=lambda ci: (v - centroids[ci]) ** 2)
        clusters[best].append(v)
    return clusters


def redline(prices: Sequence[float]) -> float:
    """成本红线:样本>=3 返回 mean-2*std,否则返回最小值(最保守红线)。"""
    vals = [float(p) for p in prices if p is not None]
    if not vals:
        return 0.0
    if len(vals) < 3:
        return min(vals)
    m, s = mean(vals), std(vals)
    return m - 2 * s


def deviation(price: float, baseline_mean: float) -> float:
    """偏离度 = (price - baseline_mean)/baseline_mean。"""
    if baseline_mean == 0:
        return 0.0
    return (price - baseline_mean) / baseline_mean
