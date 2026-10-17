"""跨项目社团发现(算法④):共现网络 / 贪心模块度(Louvain 简化) / 中标轮换。

纯标准库实现。用于从多个历史项目中挖掘"围标团伙"紧密社团。
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.services.bid_algo.stats import mean, std


@dataclass
class CoGraph:
    """无向带权共现图。"""

    nodes: set[str] = field(default_factory=set)
    adj: dict[str, dict[str, float]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(float)))
    m: float = 0.0  # 边权总和(每条无向边计一次)

    def add_edge(self, a: str, b: str, w: float = 1.0):
        if a == b:
            return
        self.nodes.add(a)
        self.nodes.add(b)
        self.adj[a][b] += w
        self.adj[b][a] += w
        self.m += w

    def degree(self, node: str) -> float:
        return sum(self.adj[node].values())


def build_cooccurrence(projects: Sequence[Sequence[str]]) -> CoGraph:
    """从多个项目的投标人名单构建共现网络。

    projects: 每个元素是一个项目的投标人公司名列表。
    边权 = 两公司共同出现的项目数。
    """
    g = CoGraph()
    for names in projects:
        uniq = list(dict.fromkeys(names))  # 保序去重
        for i in range(len(uniq)):
            for j in range(i + 1, len(uniq)):
                g.add_edge(uniq[i], uniq[j], 1.0)
    return g


def _modularity(comm: dict[str, int], g: CoGraph) -> float:
    """计算给定社区划分的模块度 Q。"""
    if g.m == 0:
        return 0.0
    # 社区内部总边数(加权)
    inner = 0.0
    sigma_tot: dict[int, float] = defaultdict(float)
    for node in g.nodes:
        c = comm[node]
        sigma_tot[c] += g.degree(node)
        for nb, w in g.adj[node].items():
            if comm.get(nb) == c:
                inner += w
    # 无向图每条边被双向计入,inner 已含双向;用 2m 归一
    q = 0.0
    for node in g.nodes:
        c = comm[node]
        for nb, w in g.adj[node].items():
            if comm.get(nb) == c:
                q += w - (g.degree(node) * g.degree(nb)) / (2 * g.m)
    return q / (2 * g.m)


def louvain(g: CoGraph) -> dict[str, int]:
    """单级贪心模块度社团划分(每个节点初始独立社区,迭代局部移动至收敛)。

    返回 node -> community_id 映射。足够用于共现网络中挖掘紧密社团。
    """
    if not g.nodes:
        return {}
    comm: dict[str, int] = {n: i for i, n in enumerate(g.nodes)}
    # 每社区度数和(初始每个节点独立成社区)
    sigma_tot: dict[int, float] = defaultdict(float)
    for n in g.nodes:
        sigma_tot[comm[n]] += g.degree(n)

    improved = True
    while improved:
        improved = False
        for node in list(g.nodes):
            ci = comm[node]
            ki = g.degree(node)
            # 移除 node 当前贡献
            sigma_tot[ci] -= ki
            # 计算 node 与各邻居社区的 k_i_in
            neigh_comms: dict[int, float] = defaultdict(float)
            for nb, w in g.adj[node].items():
                neigh_comms[comm[nb]] += w
            # 各候选社区(含原社区 ci)的模块度增益 = k_i_in(c) - ki*sigma_tot[c]/(2m)
            # 必须以"留在原社区"的真实增益(含自身内部连边)为基准,否则会误判离群更优,
            # 导致节点在两个社区间来回横跳、算法不收敛(死循环)。
            best_c = ci
            best_gain = (neigh_comms.get(ci, 0.0) - ki * sigma_tot[ci] / (2 * g.m)) if g.m else 0.0
            for c, kin in neigh_comms.items():
                if c == ci:
                    continue
                gain = (kin - ki * sigma_tot[c] / (2 * g.m)) if g.m else 0.0
                if gain > best_gain:
                    best_gain = gain
                    best_c = c
            comm[node] = best_c
            sigma_tot[best_c] += ki
            if best_c != ci:
                improved = True
    return comm


def communities_to_groups(comm: dict[str, int]) -> list[set[str]]:
    """按 community_id 聚合为社团列表(仅返回 >=2 人的社团)。"""
    groups: dict[int, set[str]] = defaultdict(set)
    for node, c in comm.items():
        groups[c].add(node)
    return [m for m in groups.values() if len(m) >= 2]


def detect_winner_rotation(
    members: set[str],
    projects: Sequence[dict],
    margin_low: float = 0.01,
    margin_high: float = 0.12,
    margin_std: float = 0.10,
) -> bool:
    """检测社团内是否"中标轮换 + 落选者系统性小幅偏高"。

    projects: 每个为 {"bidders":[{company_name, bid_price, is_winner}], ...}
    返回 True 当且仅当: 社团成员在 >=2 个项目中轮流中标,且落选者相对中标者
    报价均值落在 [margin_low, margin_high] 且波动较小。
    """
    winners: list[str] = []
    margins: list[float] = []
    for p in projects:
        bidders = p.get("bidders", []) if isinstance(p, dict) else []
        part = [b for b in bidders if b.get("company_name") in members]
        if len(part) < 2:
            continue
        win = [b for b in part if b.get("is_winner")]
        w = win[0] if win else None
        if w is None:
            # 以最低报价者视为中标候选
            try:
                w = min(part, key=lambda b: float(b.get("bid_price", 0) or 0))
            except (TypeError, ValueError):
                continue
        try:
            wp = float(w.get("bid_price", 0) or 0)
        except (TypeError, ValueError):
            continue
        if wp <= 0:
            continue
        winners.append(w.get("company_name"))
        for b in part:
            if b.get("company_name") == w.get("company_name"):
                continue
            try:
                lp = float(b.get("bid_price", 0) or 0)
            except (TypeError, ValueError):
                continue
            if lp > 0:
                margins.append((lp - wp) / wp)
    distinct_winners = set(winners)
    if len(distinct_winners) < 2:
        return False
    if not margins:
        return False
    m_mean = mean(margins)
    m_std = std(margins)
    return margin_low <= m_mean <= margin_high and m_std <= margin_std
