"""保证金资金图谱(算法②):并查集(union-find)/连通分量/操盘账户发现。

纯标准库实现。把"投标人—保证金账户—经办人—控制人—IP"作为图节点,
用并查集求同资金团伙,并统计账户节点连接度定位职业围标操盘账户。
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass


class UnionFind:
    """轻量并查集,支持路径压缩与按秩合并。"""

    def __init__(self):
        self.parent: dict[str, str] = {}
        self.rank: dict[str, int] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        self.rank.setdefault(x, 0)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        # 路径压缩
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1

    def connected(self, a: str, b: str) -> bool:
        return self.find(a) == self.find(b)

    def components(self) -> dict[str, list[str]]:
        comp: dict[str, list[str]] = defaultdict(list)
        for node in self.parent:
            comp[self.find(node)].append(node)
        return comp


@dataclass
class FundEdge:
    """资金图谱边。"""

    node_a: str
    node_b: str
    kind: str  # bidder/acct/ctrl/handler/ip


def build_fund_edges(bidders: list[dict]) -> list[FundEdge]:
    """从投标人列表构造资金图谱边。

    节点类型前缀: B=投标人, A=保证金账户, C=控制人账户, H=经办人, I=IP
    边: B-(acct)->A, B-(ctrl)->C, B-(handler)->H, B-(ip)->I
    """
    edges: list[FundEdge] = []
    for b in bidders:
        name = b.get("company_name") or b.get("name") or ""
        if not name:
            continue
        bn = "B:" + name
        acct = b.get("deposit_account") or b.get("guarantee_account") or ""
        ctrl = b.get("controller_account") or b.get("controller") or b.get("refund_account") or ""
        handler = b.get("deposit_handler") or b.get("handler") or ""
        ip = b.get("ip_address") or b.get("ip") or ""
        if acct:
            edges.append(FundEdge(bn, "A:" + acct, "acct"))
        if ctrl:
            edges.append(FundEdge(bn, "C:" + ctrl, "ctrl"))
        if handler:
            edges.append(FundEdge(bn, "H:" + handler, "handler"))
        if ip:
            edges.append(FundEdge(bn, "I:" + ip, "ip"))
    return edges


def fund_components(bidders: list[dict]) -> tuple[dict[str, list[str]], dict[str, int]]:
    """返回 (投标人连通分量, 账户类节点连接度)。

    连通分量按根聚合,只保留含 >=2 个投标人的团伙。
    连接度:每个 A/C/H/I 节点连接的投标人数量。
    """
    uf = UnionFind()
    edges = build_fund_edges(bidders)
    for e in edges:
        uf.union(e.node_a, e.node_b)

    bidder_comp: dict[str, list[str]] = defaultdict(list)
    degree: dict[str, int] = defaultdict(int)
    for e in edges:
        if e.node_a.startswith("B:"):
            degree[e.node_b] += 1
        if e.node_b.startswith("B:"):
            degree[e.node_a] += 1

    for b in bidders:
        name = b.get("company_name") or b.get("name") or ""
        if not name:
            continue
        root = uf.find("B:" + name)
        bidder_comp[root].append(name)

    # 仅返回含 >=2 投标人的团伙
    groups = {r: names for r, names in bidder_comp.items() if len(names) >= 2}
    return groups, dict(degree)


def find_hubs(degree: dict[str, int], hub_degree: int = 3) -> list[str]:
    """连接度 >= hub_degree 的账户类节点 => 疑似操盘账户。"""
    return [node for node, d in degree.items() if d >= hub_degree]
