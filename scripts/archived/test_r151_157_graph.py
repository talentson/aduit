"""R151-R157: 知识图谱 + 关系推理 + 智能问答 测试。"""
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
    print("R151-R157: 知识图谱 + 推理 + 问答 测试")
    print("=" * 70)

    # ────────────── R151 知识图谱数据结构 ──────────────
    print("\n[R151] 知识图谱核心数据结构")
    t0 = time.perf_counter()
    try:
        from app.core.knowledge_graph import (
            Entity, EntityType, KnowledgeGraph, RelationType,
        )
        g = KnowledgeGraph()
        e1 = Entity(id="law-1", name="中华人民共和国审计法", type=EntityType.REGULATION)
        e2 = Entity(id="case-1", name="某工程审计案例", type=EntityType.CASE)
        e3 = Entity(id="method-1", name="工程审计方法", type=EntityType.METHOD)
        g.add_entity(e1)
        g.add_entity(e2)
        g.add_entity(e3)
        g.add_relation("case-1", "law-1", RelationType.REFERENCES, weight=0.9)
        g.add_relation("method-1", "law-1", RelationType.APPLIES, weight=0.8)
        ok1 = g.entity_count == 3
        ok2 = g.relation_count == 2
        path = g.shortest_path("case-1", "law-1")
        ok3 = path == ["case-1", "law-1"]
        related = g.related_entities("case-1", top_k=2)
        ok4 = len(related) > 0
        step("R151 知识图谱", ok1 and ok2 and ok3 and ok4,
             f"实体={g.entity_count} 关系={g.relation_count} 路径={path}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R151 知识图谱", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)
        return 1

    # ────────────── R152 自动构建器 ──────────────
    print("\n[R152] 知识图谱自动构建")
    t0 = time.perf_counter()
    try:
        from app.core.graph_builder import GraphBuilder
        from app.core.knowledge_graph import get_global_graph
        g2 = get_global_graph()
        g2.clear()
        builder = GraphBuilder(g2)
        stats = builder.build_from_document(
            "doc-test-1",
            "工程审计案例",
            "本案例适用《中华人民共和国审计法》和《政府投资项目审计规定》,"
            "存在违反规定的问题,应当加强内部控制,完善审批流程,严格资金管理。",
            "案例",
        )
        ok1 = stats["entities_added"] >= 3
        ok2 = stats["laws_referenced"] >= 1
        step("R152 自动构建",
             ok1 and ok2,
             f"实体+{stats['entities_added']} 关系+{stats['relations_added']} 法规引用={stats['laws_referenced']}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R152 自动构建", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ────────────── R153 推理 + 问答 ──────────────
    print("\n[R153] 智能问答")
    t0 = time.perf_counter()
    try:
        from app.core.graph_reasoner import GraphReasoner
        reasoner = GraphReasoner(g2)
        # 测试意图识别
        intent, mention = reasoner.detect_intent("工程审计案例是什么?")
        ok1 = intent == "what_is" and mention == "工程审计案例"
        # 测试问答
        result = reasoner.answer("工程审计案例是什么?")
        ok2 = "工程审计案例" in result.answer
        # 测试实体链接
        ent = reasoner.link_entity("工程审计案例")
        ok3 = ent is not None
        step("R153 智能问答",
             ok1 and ok2 and ok3,
             f"意图={intent} 实体={ent.name if ent else None} 置信度={result.confidence:.2f}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R153 智能问答", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ────────────── R154 关系补全 ──────────────
    print("\n[R154] 关系补全推荐")
    t0 = time.perf_counter()
    try:
        from app.core.graph_reasoner import GraphReasoner
        from app.core.knowledge_graph import Entity, EntityType, RelationType
        # 独立图谱
        from app.core.knowledge_graph import KnowledgeGraph
        g4 = KnowledgeGraph()
        for i, name in enumerate(["案例A", "案例B", "案例C", "案例D"]):
            g4.add_entity(Entity(id=f"c-{i}", name=name, type=EntityType.CASE))
        g4.add_entity(Entity(id="law-x", name="测试法", type=EntityType.REGULATION))
        g4.add_entity(Entity(id="law-y", name="其他法", type=EntityType.REGULATION))
        # A, B, C 都引用 law-x 和 law-y
        for i in range(3):
            g4.add_relation(f"c-{i}", "law-x", RelationType.REFERENCES)
            g4.add_relation(f"c-{i}", "law-y", RelationType.REFERENCES)
        # D 不引用(冷启动实体)
        reasoner = GraphReasoner(g4)
        suggestions = reasoner.suggest_relations("c-3", top_k=3)
        ok = len(suggestions) > 0
        detail = f"推荐={len(suggestions)} " + (
            f"最高分={suggestions[0][1]:.2f}" if suggestions else "无推荐"
        )
        step("R154 关系补全", ok, detail, (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R154 关系补全", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ────────────── R155 多跳推理 ──────────────
    print("\n[R155] 多跳推理")
    t0 = time.perf_counter()
    try:
        # 用独立图谱: case → law → method
        from app.core.knowledge_graph import KnowledgeGraph
        g5 = KnowledgeGraph()
        g5.add_entity(Entity(id="a", name="A", type=EntityType.CASE))
        g5.add_entity(Entity(id="b", name="B", type=EntityType.REGULATION))
        g5.add_entity(Entity(id="c", name="C", type=EntityType.METHOD))
        g5.add_entity(Entity(id="d", name="D", type=EntityType.CONTROL))
        g5.add_relation("a", "b", RelationType.REFERENCES)
        g5.add_relation("b", "c", RelationType.APPLIES)
        g5.add_relation("c", "d", RelationType.MITIGATED_BY)
        neighbors_1hop = g5.neighbors("a", max_hops=1)
        neighbors_2hop = g5.neighbors("a", max_hops=2)
        neighbors_3hop = g5.neighbors("a", max_hops=3)
        ok = (
            len(neighbors_1hop) >= 2
            and len(neighbors_2hop) >= 3
            and len(neighbors_3hop) >= 4
        )
        step("R155 多跳推理", ok,
             f"1跳={len(neighbors_1hop)} 2跳={len(neighbors_2hop)} 3跳={len(neighbors_3hop)}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R155 多跳推理", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ────────────── R156 批量构建 ──────────────
    print("\n[R156] 批量构建")
    t0 = time.perf_counter()
    try:
        from app.core.graph_builder import GraphBuilder
        from app.core.knowledge_graph import get_global_graph
        g3 = get_global_graph()
        g3.clear()
        builder = GraphBuilder(g3)
        items = [
            {"id": f"d-{i}", "title": t, "content": c, "category": cat}
            for i, (t, c, cat) in enumerate([
                ("某公路工程审计案例", "适用《公路法》,存在违规转包问题,应加强招投标管理。", "案例"),
                ("财政财务审计方法", "依据《审计法》,通过抽查凭证发现小金库问题,应当规范账务处理。", "方法"),
                ("政府采购审计案例", "违反《招标投标法》,存在化整为零规避招标问题,建议严格执行招标规定。", "案例"),
            ])
        ]
        st = builder.build_from_knowledge_base(items)
        ok = st["documents"] == 3 and st["entities_added"] > 0
        step("R156 批量构建", ok,
             f"文档={st['documents']} 实体+{st['entities_added']} 关系+{st['relations_added']}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R156 批量构建", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ────────────── R157 统计与查询 ──────────────
    print("\n[R157] 图谱统计 + 查询")
    t0 = time.perf_counter()
    try:
        stats = g3.stats()
        ok = stats["entities"] > 0 and stats["relations"] > 0
        step("R157 图谱统计", ok, str(stats), (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R157 图谱统计", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ────────────── 总结 ──────────────
    print("\n" + "=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"R151-R157 总结: {passed}/{total} 通过")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
