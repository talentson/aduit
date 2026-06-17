"""R158-R160: 图谱导出 + 服务集成验证。"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RESULTS: list[tuple[str, bool, str, float]] = []


def step(name: str, ok: bool, detail: str = "", ms: float = 0.0) -> None:
    sym = "[OK]" if ok else "[FAIL]"
    print(f"  {sym} {name} ({ms:.1f}ms): {detail}")
    RESULTS.append((name, ok, detail, ms))


def main() -> int:
    print("=" * 70)
    print("R158-R160: 图谱导出 + 集成验证")
    print("=" * 70)

    # 准备数据
    from app.core.knowledge_graph import (
        Entity, EntityType, KnowledgeGraph, RelationType,
    )
    g = KnowledgeGraph()
    g.add_entity(Entity(id="law-1", name="审计法", type=EntityType.REGULATION))
    g.add_entity(Entity(id="law-2", name="招标投标法", type=EntityType.REGULATION))
    g.add_entity(Entity(id="case-1", name="工程审计案例", type=EntityType.CASE))
    g.add_entity(Entity(id="case-2", name="采购审计案例", type=EntityType.CASE))
    g.add_entity(Entity(id="method-1", name="抽查法", type=EntityType.METHOD))
    g.add_relation("case-1", "law-1", RelationType.REFERENCES)
    g.add_relation("case-1", "law-2", RelationType.REFERENCES)
    g.add_relation("case-2", "law-2", RelationType.REFERENCES)
    g.add_relation("method-1", "law-1", RelationType.APPLIES)

    # R158 导出
    print("\n[R158] 图谱多格式导出")
    t0 = time.perf_counter()
    try:
        from app.core.graph_exporter import (
            export_dot, export_graphml, export_html, export_json,
            export_to_file,
        )
        j = export_json(g)
        ok_json = "entities" in j and "relations" in j
        gl = export_graphml(g)
        ok_gl = "graphml" in gl and "audit-graph" in gl
        dot = export_dot(g)
        ok_dot = "digraph" in dot
        html = export_html(g)
        ok_html = "d3.v7" in html and "forceSimulation" in html
        # 导出到文件
        paths = export_to_file(g, ROOT / "data" / "graph_exports")
        ok_files = all(p.exists() for p in paths.values())
        ok = ok_json and ok_gl and ok_dot and ok_html and ok_files
        step("R158 多格式导出", ok,
             f"JSON={ok_json} GraphML={ok_gl} DOT={ok_dot} HTML={ok_html} Files={ok_files}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R158 多格式导出", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R159 路由导入
    print("\n[R159] 图谱 API 路由")
    t0 = time.perf_counter()
    try:
        from app.api.graph import router as graph_router
        routes = [r.path for r in graph_router.routes]
        expected = [
            "/api/v1/graph/entities",
            "/api/v1/graph/qa",
            "/api/v1/graph/stats",
            "/api/v1/graph/export/{fmt}",
            "/api/v1/graph/export-to-file",
        ]
        ok = all(any(e in r for r in routes) for e in expected)
        step("R159 路由注册", ok,
             f"路由数={len(routes)} 样本={routes[:3]}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R159 路由注册", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R160 应用集成
    print("\n[R160] 主应用集成")
    t0 = time.perf_counter()
    try:
        from app.main import app
        all_routes = [getattr(r, "path", "") for r in app.routes]
        graph_routes = [r for r in all_routes if "/graph" in r]
        ok = len(graph_routes) >= 8
        step("R160 应用集成", ok,
             f"图谱路由={len(graph_routes)} 全部路由={len(all_routes)}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R160 应用集成", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # 总结
    print("\n" + "=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"R158-R160 总结: {passed}/{total} 通过")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
