"""股权穿透图谱(算法⑤增强):多层实际控制人发现 + 循环持股检测。

对应文章场景三"关联关系图谱穿透":从工商数据抽取股东/法人/高管,构建有向图,
- 沿"向上"边(公司->股东/母公司/法人/高管)做 BFS 找最终控制人,判断多家投标人是否指向同一实际控制人;
- DFS 检测有向环,识别隐秘的循环持股。

全部纯标准库,无 networkx / neo4j 依赖。
"""
from __future__ import annotations


class DiGraph:
    """极简有向图(邻接表 + 边关系标注)。"""

    def __init__(self):
        self.adj: dict[str, dict[str, str]] = {}   # node -> {neighbor: relation}
        self.nodes: list[str] = []

    def add_node(self, n: str):
        if n not in self.adj:
            self.adj[n] = {}
            self.nodes.append(n)

    def add_edge(self, u: str, v: str, relation: str = ""):
        self.add_node(u)
        self.add_node(v)
        # 多重关系用","拼接,避免覆盖
        if v in self.adj[u] and relation not in self.adj[u][v]:
            self.adj[u][v] = (self.adj[u][v] + "," + relation) if self.adj[u][v] else relation
        else:
            self.adj[u][v] = relation


def build_ownership_graph(bidders: list[dict]) -> DiGraph:
    """从投标人工商结构构建股权/人员有向图。

    bidders 元素字段:
      company_name:   投标人名称(必填)
      shareholders:   [{"name":..., "ratio":...}, ...]  股权结构
      parent_company: str                                 母公司/集团
      legal_person:   str                                 法定代表人
      executives:     [str, ...]                          董监高/高管
    边方向: 公司 -> 股东/母公司/法人/高管(向上穿透)。
    """
    g = DiGraph()
    for b in bidders:
        comp = (b.get("company_name") or "").strip()
        if not comp:
            continue
        g.add_node(comp)
        # 股权(向上)
        for sh in (b.get("shareholders") or []):
            name = sh.get("name") if isinstance(sh, dict) else str(sh)
            if name:
                g.add_edge(comp, name.strip(), "持股")
        # 母公司/集团
        parent = (b.get("parent_company") or "").strip()
        if parent:
            g.add_edge(comp, parent, "母公司")
        # 法定代表人(人节点)
        lp = (b.get("legal_person") or "").strip()
        if lp:
            g.add_edge(comp, lp, "法人")
        # 高管/董监高(人节点)
        for ex in (b.get("executives") or []):
            if ex and str(ex).strip():
                g.add_edge(comp, str(ex).strip(), "高管")
    return g


def _ultimate_controllers(g: DiGraph, start: str, max_depth: int = 6) -> set[str]:
    """沿"向上"边 BFS 收集所有上游节点,返回其中无"向上"出边的末端节点(最终控制人)。

    末端节点 = 在图中不再持有任何其它节点者(通常为自然人或顶层控股主体)。
    """
    visited: set[str] = set()
    frontier: list[str] = [start]
    reachable: set[str] = set()
    depth = 0
    while frontier and depth <= max_depth:
        nxt: list[str] = []
        for node in frontier:
            if node in visited:
                continue
            visited.add(node)
            reachable.add(node)
            for nb in g.adj.get(node, {}):
                if nb not in visited:
                    nxt.append(nb)
        frontier = nxt
        depth += 1
    # 末端:可达节点中不再持有任何其它节点的
    return {n for n in reachable if not g.adj.get(n)}


def common_controllers(g: DiGraph, companies: list[str], max_depth: int = 6) -> dict[tuple[str, str], set[str]]:
    """返回每对公司的共同最终控制人(集合交集)。"""
    ctrl = {c: _ultimate_controllers(g, c, max_depth) for c in companies}
    out: dict[tuple[str, str], set[str]] = {}
    comps = list(companies)
    for i in range(len(comps)):
        for j in range(i + 1, len(comps)):
            shared = ctrl[comps[i]] & ctrl[comps[j]]
            if shared:
                out[(comps[i], comps[j])] = shared
    return out


def detect_cycles(g: DiGraph) -> list[list[str]]:
    """DFS 三色标记法检测有向图中的环(循环持股)。返回环节点列表(含闭合重复点)。"""
    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[str, int] = dict.fromkeys(g.nodes, WHITE)
    cycles: list[list[str]] = []
    stack: list[str] = []

    def dfs(u: str):
        color[u] = GRAY
        stack.append(u)
        for v in g.adj.get(u, {}):
            if color.get(v, WHITE) == WHITE:
                dfs(v)
            elif color.get(v) == GRAY and v in stack:
                # 找到回边 => 环:从 stack 中 v 的位置到末尾,再加 v 闭合
                idx = stack.index(v)
                cycles.append(stack[idx:] + [v])
        stack.pop()
        color[u] = BLACK

    for n in g.nodes:
        if color[n] == WHITE:
            dfs(n)
    return cycles
