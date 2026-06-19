"""循环依赖扫描 - R11 用 importlib + AST 静态分析。

用法: python scripts/scan_dependencies.py

输出: docs/dependency_graph.md (含循环路径、深度、模块数)
"""
from __future__ import annotations

import ast
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Dict, List, Set, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APP_DIR = PROJECT_ROOT / "app"
OUTPUT = PROJECT_ROOT / "docs" / "dependency_graph.md"


def collect_python_files(root: Path) -> List[Path]:
    """收集所有 .py 文件(排除 __pycache__)。"""
    return sorted(
        p for p in root.rglob("*.py")
        if "__pycache__" not in p.parts and p.name != "__init__.py"
        or p.name == "__init__.py"
    )


def module_name_from_path(path: Path, root: Path) -> str:
    """从文件路径推导模块名。"""
    rel = path.relative_to(root)
    parts = list(rel.parts)
    if parts[-1] == "__init__.py":
        parts = parts[:-1]
    else:
        parts[-1] = parts[-1][:-3]  # 去掉 .py
    return ".".join(parts)


def extract_imports(path: Path) -> Set[str]:
    """AST 解析文件,提取所有 import 目标模块名(只关注 app.*)。"""
    imports: Set[str] = set()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return imports
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top == "app":
                    imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.module.split(".")[0] == "app":
                imports.add(node.module)
    return imports


def build_graph(files: List[Path], root: Path) -> Tuple[Dict[str, Set[str]], Set[str]]:
    """构建 import 图: {module: set(imported_modules)}

    所有节点和边都使用相对模块名(如 `api.audit`),
    以保证 `topological_levels` 中的查找一致。
    """
    graph: Dict[str, Set[str]] = defaultdict(set)
    for f in files:
        mod = module_name_from_path(f, root)
        graph[mod]  # ensure key exists
        for imp in extract_imports(f):
            # 把绝对名 `app.api.audit` 归一化为相对名 `api.audit`
            if imp.startswith("app."):
                imp = imp[len("app."):]
            graph[mod].add(imp)
    nodes = set(graph.keys())
    return graph, nodes


def find_cycles(graph: Dict[str, Set[str]]) -> List[List[str]]:
    """Tarjan 简化版 - 找出所有循环路径。"""
    cycles: List[List[str]] = []
    seen: Set[Tuple[str, ...]] = set()

    def dfs(start: str, current: str, path: List[str], visiting: Set[str]) -> None:
        for nxt in graph.get(current, ()):
            if nxt == start and len(path) >= 1:
                cycle = tuple(path + [start])
                if cycle not in seen:
                    seen.add(cycle)
                    cycles.append(list(cycle))
            elif nxt not in visiting and nxt in graph:
                visiting.add(nxt)
                dfs(start, nxt, path + [nxt], visiting)
                visiting.discard(nxt)

    for node in graph:
        dfs(node, node, [node], {node})

    return cycles


def tarjan_scc(graph: Dict[str, Set[str]]) -> List[Set[str]]:
    """Tarjan 强连通分量算法。

    返回按"完成发现"逆序排列的 SCC 列表,每个 SCC 是节点集合。
    单节点且自环的也算独立 SCC。
    """
    index_counter = [0]
    stack: List[str] = []
    on_stack: Set[str] = set()
    index: Dict[str, int] = {}
    lowlink: Dict[str, int] = {}
    sccs: List[Set[str]] = []

    def strongconnect(v: str) -> None:
        # iterative implementation to avoid recursion limit on large graphs
        work: List[Tuple[str, Iterator[str]]] = [(v, iter(sorted(graph.get(v, ()))))]
        index[v] = index_counter[0]
        lowlink[v] = index_counter[0]
        index_counter[0] += 1
        stack.append(v)
        on_stack.add(v)

        while work:
            node, it = work[-1]
            try:
                w = next(it)
            except StopIteration:
                if lowlink[node] == index[node]:
                    component: Set[str] = set()
                    while True:
                        w2 = stack.pop()
                        on_stack.discard(w2)
                        component.add(w2)
                        if w2 == node:
                            break
                    sccs.append(component)
                work.pop()
                if work:
                    parent = work[-1][0]
                    lowlink[parent] = min(lowlink[parent], lowlink[node])
                continue
            if w not in index:
                index[w] = index_counter[0]
                lowlink[w] = index_counter[0]
                index_counter[0] += 1
                stack.append(w)
                on_stack.add(w)
                work.append((w, iter(sorted(graph.get(w, ())))))
            elif w in on_stack:
                lowlink[node] = min(lowlink[node], index[w])

    for node in sorted(graph):
        if node not in index:
            strongconnect(node)

    return sccs


def topological_levels(graph: Dict[str, Set[str]]) -> Dict[str, int]:
    """计算每个模块的层级 (0=无依赖, 1=依赖 0, ...)。

    算法:
    1. Tarjan 求 SCC,把循环缩成单节点。
    2. 构建 SCC DAG。
    3. 在 DAG 上做 Kahn 拓扑排序,并按"最长前置链"赋层级。
    4. SCC 内所有节点共享同一层级(代表一个不可拆的循环组)。
    """
    if not graph:
        return {}

    sccs = tarjan_scc(graph)
    node_to_scc: Dict[str, int] = {}
    for i, comp in enumerate(sccs):
        for n in comp:
            node_to_scc[n] = i

    scc_count = len(sccs)
    scc_deps: List[Set[int]] = [set() for _ in range(scc_count)]
    for n, deps in graph.items():
        s = node_to_scc[n]
        for d in deps:
            if d in node_to_scc:
                t = node_to_scc[d]
                if t != s:
                    scc_deps[s].add(t)

    scc_in_degree = [0] * scc_count
    scc_adj: Dict[int, List[int]] = {i: [] for i in range(scc_count)}
    for s, targets in enumerate(scc_deps):
        for t in targets:
            scc_adj[t].append(s)  # reverse edge: t -> s (s depends on t)
            scc_in_degree[s] += 1

    # Kahn BFS: level[s] = max(level[t] for t in scc_deps[s]) + 1
    levels_scc = [0] * scc_count
    queue: deque = deque()
    for i in range(scc_count):
        if scc_in_degree[i] == 0:
            queue.append(i)
    visited = 0
    while queue:
        s = queue.popleft()
        visited += 1
        for t in scc_deps[s]:  # s's deps are t; t's level feeds s
            pass
        # levels_scc[s] already set when its deps were processed
        for predecessor in scc_adj[s]:
            # scc_deps[predecessor] includes s -> predecessor depends on s
            new_level = levels_scc[s] + 1
            if new_level > levels_scc[predecessor]:
                levels_scc[predecessor] = new_level
            scc_in_degree[predecessor] -= 1
            if scc_in_degree[predecessor] == 0:
                queue.append(predecessor)

    # Any remaining cycles (shouldn't happen after SCC collapse, but guard anyway)
    if visited < scc_count:
        for i in range(scc_count):
            if scc_in_degree[i] > 0:
                levels_scc[i] = max(levels_scc)

    levels: Dict[str, int] = {}
    for i, comp in enumerate(sccs):
        for n in comp:
            levels[n] = levels_scc[i]
    return levels


def render_markdown(graph: Dict[str, Set[str]], cycles: List[List[str]], levels: Dict[str, int]) -> str:
    """渲染 Markdown 报告。"""
    lines: List[str] = []
    lines.append("# 项目依赖图 (Dependency Graph)")
    lines.append("")
    lines.append(f"- 生成时间: 自动 (R11 审计)")
    lines.append(f"- 模块总数: {len(graph)}")
    lines.append(f"- 循环路径数: {len(cycles)}")
    lines.append(f"- 最大依赖深度: {max(levels.values()) if levels else 0}")
    lines.append("")
    lines.append("## 1. 模块层级 (按依赖深度)")
    lines.append("")
    lines.append("| 层级 | 模块 |")
    lines.append("|------|------|")
    by_level: Dict[int, List[str]] = defaultdict(list)
    for n, lv in levels.items():
        by_level[lv].append(n)
    for lv in sorted(by_level):
        for n in sorted(by_level[lv]):
            lines.append(f"| {lv} | `{n}` |")
    lines.append("")

    lines.append("## 2. 循环依赖 (Cycles)")
    lines.append("")
    if not cycles:
        lines.append("✅ **无循环依赖** — 架构干净")
    else:
        for i, cycle in enumerate(cycles, 1):
            path = " → ".join(f"`{m}`" for m in cycle)
            lines.append(f"### Cycle {i}")
            lines.append(path)
            lines.append("")
    lines.append("")

    lines.append("## 3. 各模块的依赖 (出度)")
    lines.append("")
    lines.append("| 模块 | 直接依赖数 | 依赖列表 |")
    lines.append("|------|----------|---------|")
    for n in sorted(graph):
        deps = sorted(graph[n])
        if deps:
            lines.append(f"| `{n}` | {len(deps)} | {', '.join(f'`{d}`' for d in deps)} |")
    lines.append("")

    lines.append("## 4. 优化建议")
    lines.append("")
    if cycles:
        lines.append("⚠️ 存在循环依赖,建议:")
        lines.append("- 将被循环引用的类/函数移到独立的 `app.core.types` 或 `app.core.protocols`")
        lines.append("- 使用 Protocol / TypeAlias 后向兼容")
        lines.append("- 在函数体内 import (lazy import) 打破模块级循环")
    else:
        lines.append("✅ 当前无循环依赖,继续保持模块边界清晰")
    return "\n".join(lines) + "\n"


def main() -> int:
    if not APP_DIR.exists():
        print(f"❌ app 目录不存在: {APP_DIR}")
        return 1
    files = collect_python_files(APP_DIR)
    graph, nodes = build_graph(files, APP_DIR)
    cycles = find_cycles(graph)
    levels = topological_levels(graph)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(render_markdown(graph, cycles, levels), encoding="utf-8")
    print(f"✅ 依赖图已生成: {OUTPUT}")
    print(f"  - 模块数: {len(graph)}")
    print(f"  - 循环路径: {len(cycles)}")
    print(f"  - 最大深度: {max(levels.values()) if levels else 0}")
    if cycles:
        print("⚠️ 发现循环:")
        for c in cycles:
            print(f"    {' -> '.join(c)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
