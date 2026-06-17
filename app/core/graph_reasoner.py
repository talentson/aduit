"""R153: 知识图谱推理 + 智能问答。

基于图谱的:
  - 多跳推理
  - 实体链接
  - 关系补全
  - 智能问答
"""
from __future__ import annotations

import re
import threading
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

from app.core.knowledge_graph import (
    Entity,
    EntityType,
    KnowledgeGraph,
    Relation,
    RelationType,
    get_global_graph,
)


# 意图识别模式
_INTENT_PATTERNS: dict[str, list[re.Pattern]] = {
    "what_is": [
        re.compile(r"什么是(.+?)(?:[?？。]|$)"),
        re.compile(r"(.+?)是什么"),
        re.compile(r"(.+?)的定义"),
    ],
    "how_to": [
        re.compile(r"如何(.+?)(?:[?？。]|$)"),
        re.compile(r"怎么(.+?)(?:[?？。]|$)"),
        re.compile(r"怎样(.+?)(?:[?？。]|$)"),
    ],
    "what_law": [
        re.compile(r"(.+?)适用.{0,3}法规"),
        re.compile(r"(.+?)的.{0,3}法律依据"),
        re.compile(r"(.+?)违反.{0,3}规定"),
    ],
    "risks_of": [
        re.compile(r"(.+?)的.{0,3}风险"),
        re.compile(r"(.+?)存在.{0,3}问题"),
        re.compile(r"(.+?)有.{0,3}隐患"),
    ],
    "control_for": [
        re.compile(r"(.+?)如何.{0,3}控制"),
        re.compile(r"如何.{0,3}防范(.+?)"),
        re.compile(r"(.+?)的.{0,3}对策"),
    ],
    "cases_of": [
        re.compile(r"(.+?)的.{0,3}案例"),
        re.compile(r"(.+?)相关.{0,3}案例"),
    ],
}


@dataclass(slots=True)
class QAResult:
    """问答结果。"""

    question: str
    intent: str
    answer: str
    entities: list[Entity] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    confidence: float = 0.0
    elapsed_ms: float = 0.0


class GraphReasoner:
    """基于图谱的推理引擎。"""

    def __init__(self, graph: KnowledgeGraph | None = None) -> None:
        self.graph = graph or get_global_graph()
        self._lock = threading.RLock()

    # ────────────── 实体链接 ──────────────

    def link_entity(self, mention: str) -> Entity | None:
        """从自然语言中链接到图谱实体。"""
        mention = mention.strip()
        if not mention:
            return None
        # 1. 精确匹配
        ent = self.graph.find_by_name(mention)
        if ent:
            return ent
        # 2. 子串匹配
        for e in self.graph._entities.values():
            if mention in e.name or mention in (e.description or ""):
                return e
        # 3. 关键词匹配
        keywords = [w for w in re.split(r"[的\s,，。;;]", mention) if len(w) >= 2]
        if not keywords:
            return None
        candidates: list[tuple[Entity, int]] = []
        for e in self.graph._entities.values():
            score = 0
            for kw in keywords:
                if kw in e.name:
                    score += 3
                if any(kw in a for a in e.aliases):
                    score += 2
                if kw in e.description:
                    score += 1
            if score > 0:
                candidates.append((e, score))
        if not candidates:
            return None
        candidates.sort(key=lambda x: -x[1])
        return candidates[0][0]

    # ────────────── 意图识别 ──────────────

    def detect_intent(self, question: str) -> tuple[str, str]:
        """识别问题意图并提取主实体。

        Returns:
            (intent, entity_mention)
        """
        for intent, patterns in _INTENT_PATTERNS.items():
            for pat in patterns:
                m = pat.search(question)
                if m:
                    return intent, m.group(1).strip()
        # 默认:关键词搜索
        # 取最长名词短语
        m = re.search(r"([\u4e00-\u9fa5]{2,20})", question)
        if m:
            return "search", m.group(1)
        return "unknown", ""

    # ────────────── 智能问答 ──────────────

    def answer(self, question: str) -> QAResult:
        """回答自然语言问题。"""
        t0 = time.perf_counter()
        intent, mention = self.detect_intent(question)
        ent = self.link_entity(mention) if mention else None
        if ent is None:
            return QAResult(
                question=question,
                intent=intent,
                answer=f"未找到相关实体: {mention}",
                elapsed_ms=(time.perf_counter() - t0) * 1000,
            )
        # 根据意图生成答案
        if intent == "what_is":
            ans, ev = self._answer_definition(ent)
        elif intent == "how_to":
            ans, ev = self._answer_method(ent)
        elif intent == "what_law":
            ans, ev = self._answer_law(ent)
        elif intent == "risks_of":
            ans, ev = self._answer_risks(ent)
        elif intent == "control_for":
            ans, ev = self._answer_controls(ent)
        elif intent == "cases_of":
            ans, ev = self._answer_cases(ent)
        else:
            ans, ev = self._answer_search(ent)
        return QAResult(
            question=question,
            intent=intent,
            answer=ans,
            entities=[ent],
            evidence=ev,
            confidence=self._calc_confidence(ent, intent, ev),
            elapsed_ms=(time.perf_counter() - t0) * 1000,
        )

    def _answer_definition(self, ent: Entity) -> tuple[str, list[str]]:
        evidence = []
        if ent.description:
            evidence.append(ent.description)
        # 找相关法规/案例
        rels = self.graph.related_entities(ent.id, top_k=5)
        for r, _ in rels:
            evidence.append(f"{r.name}({r.type.value})")
        ans = f"{ent.name} 属于「{ent.type.value}」类别。"
        if ent.description:
            ans += f"\n\n描述: {ent.description[:200]}"
        if rels:
            ans += "\n\n相关实体:"
            for r, score in rels[:3]:
                ans += f"\n  - {r.name}({r.type.value}, 相关度={score:.2f})"
        return ans, evidence

    def _answer_method(self, ent: Entity) -> tuple[str, list[str]]:
        evidence = []
        # 找关联的方法/控制点
        for r in self.graph.get_relations(ent.id, direction="out"):
            if r.type in (RelationType.APPLIES, RelationType.MITIGATED_BY):
                target = self.graph.get_entity(r.dst)
                if target:
                    evidence.append(target.name)
        ans = f"针对「{ent.name}」的处理方法:\n"
        if not evidence:
            ans += "  - 暂未收录相关方法,建议咨询专家或查阅最新法规。"
            return ans, evidence
        for i, name in enumerate(evidence[:5], 1):
            ans += f"  {i}. {name}\n"
        return ans, evidence

    def _answer_law(self, ent: Entity) -> tuple[str, list[str]]:
        evidence = []
        for r in self.graph.get_relations(ent.id, direction="out"):
            if r.type == RelationType.REFERENCES:
                target = self.graph.get_entity(r.dst)
                if target:
                    evidence.append(f"{target.name}({r.evidence or '适用'})")
        ans = f"「{ent.name}」涉及的相关法规:\n"
        if not evidence:
            ans += "  - 未找到直接引用,建议补充检索。"
            return ans, evidence
        for i, name in enumerate(evidence[:5], 1):
            ans += f"  - {name}\n"
        return ans, evidence

    def _answer_risks(self, ent: Entity) -> tuple[str, list[str]]:
        evidence = []
        for r in self.graph.get_relations(ent.id, direction="out"):
            if r.type in (RelationType.HAS_RISK, RelationType.DETECTS):
                target = self.graph.get_entity(r.dst)
                if target:
                    evidence.append(target.name)
        ans = f"「{ent.name}」的潜在风险:\n"
        if not evidence:
            ans += "  - 暂未识别到具体风险点。"
            return ans, evidence
        for i, name in enumerate(evidence[:5], 1):
            ans += f"  {i}. {name}\n"
        return ans, evidence

    def _answer_controls(self, ent: Entity) -> tuple[str, list[str]]:
        evidence = []
        # 入边:实体作为风险,寻找控制点
        for r in self.graph.get_relations(ent.id, direction="in"):
            if r.type == RelationType.MITIGATED_BY:
                ctrl = self.graph.get_entity(r.src)
                if ctrl:
                    evidence.append(ctrl.name)
        ans = f"针对「{ent.name}」的控制措施:\n"
        if not evidence:
            ans += "  - 建议建立完善的内部控制制度。"
            return ans, evidence
        for i, name in enumerate(evidence[:5], 1):
            ans += f"  {i}. {name}\n"
        return ans, evidence

    def _answer_cases(self, ent: Entity) -> tuple[str, list[str]]:
        evidence = []
        cases = self.graph.entities_by_type(EntityType.CASE)
        # 找相关的案例
        for case in cases:
            for r in self.graph.get_relations(case.id, direction="out"):
                if r.dst == ent.id:
                    evidence.append(case.name)
                    break
        ans = f"「{ent.name}」相关案例:\n"
        if not evidence:
            ans += "  - 暂未收录相关案例。"
            return ans, evidence
        for i, name in enumerate(evidence[:5], 1):
            ans += f"  {i}. {name}\n"
        return ans, evidence

    def _answer_search(self, ent: Entity) -> tuple[str, list[str]]:
        rels = self.graph.related_entities(ent.id, top_k=5)
        ans = f"关于「{ent.name}」的信息:\n  类型: {ent.type.value}\n"
        if rels:
            ans += "  相关实体:\n"
            for r, score in rels:
                ans += f"    - {r.name}({r.type.value})\n"
        return ans, [r.name for r, _ in rels]

    def _calc_confidence(self, ent: Entity, intent: str, evidence: list[str]) -> float:
        base = 0.5
        if ent.description:
            base += 0.1
        if evidence:
            base += min(0.3, len(evidence) * 0.05)
        if intent != "unknown":
            base += 0.1
        return min(1.0, base)

    # ────────────── 关系补全 ──────────────

    def suggest_relations(self, entity_id: str, *, top_k: int = 5) -> list[tuple[Entity, float]]:
        """基于图结构推荐潜在关系。

        推荐"我应该和谁建立关系":
          1. 候选:与同类型实体频繁关联的实体(流行度)
          2. 排序:Jaccard 邻居相似度 + 共现流行度
        """
        if entity_id not in self.graph._entities:
            return []
        ent = self.graph.get_entity(entity_id)
        if not ent:
            return []
        existing_relations = {
            r.dst for r in self.graph.get_relations(entity_id, direction="out")
        } | {
            r.src for r in self.graph.get_relations(entity_id, direction="in")
        }
        # 1. 自身邻居
        my_neighbors: set[str] = set()
        for r in self.graph.get_relations(entity_id, direction="both"):
            nb = r.dst if r.src == entity_id else r.src
            my_neighbors.add(nb)
        # 2. 统计:哪些实体被同类型实体大量关联(流行邻居)
        neighbor_popularity: Counter[str] = Counter()
        for other in self.graph.entities_by_type(ent.type):
            if other.id == entity_id:
                continue
            for r in self.graph.get_relations(other.id, direction="both"):
                nb = r.dst if r.src == other.id else r.src
                neighbor_popularity[nb] += 1
        # 3. 计算每个候选邻居的得分
        max_pop = max(neighbor_popularity.values()) if neighbor_popularity else 1
        results: list[tuple[Entity, float]] = []
        for cand_id, pop in neighbor_popularity.items():
            if cand_id in existing_relations:
                continue
            cand = self.graph.get_entity(cand_id)
            if cand is None:
                continue
            # 流行度得分
            pop_score = pop / max_pop
            # Jaccard 得分(候选本身的邻居与我的邻居的相似度)
            cand_neighbors: set[str] = set()
            for r in self.graph.get_relations(cand_id, direction="both"):
                nb = r.dst if r.src == cand_id else r.src
                cand_neighbors.add(nb)
            if my_neighbors and cand_neighbors:
                jac = len(my_neighbors & cand_neighbors) / len(my_neighbors | cand_neighbors)
            else:
                jac = 0.0
            # 综合得分
            score = pop_score * 0.6 + jac * 0.4
            if score > 0:
                results.append((cand, score))
        results.sort(key=lambda x: -x[1])
        return results[:top_k]
