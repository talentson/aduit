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
from collections import Counter
from dataclasses import dataclass, field

from app.core.knowledge_graph import (
    Entity,
    EntityType,
    KnowledgeGraph,
    RelationType,
    get_global_graph,
)

# 意图识别模式（顺序很重要：更具体的模式放前面）
_INTENT_PATTERNS: dict[str, list[re.Pattern]] = {
    "how_to": [
        re.compile(r"(.+?)如何处理(?:[?？。!！]|$)"),
        re.compile(r"(.+?)怎么处理(?:[?？。!！]|$)"),
        re.compile(r"(.+?)怎么办(?:[?？。!！]|$)"),
        re.compile(r"如何(.+?)(?:[?？。!！]|$)"),
        re.compile(r"怎么(.+?)(?:[?？。!！]|$)"),
        re.compile(r"怎样(.+?)(?:[?？。!！]|$)"),
    ],
    "what_law": [
        re.compile(r"(.+?)适用.{0,5}法规"),
        re.compile(r"(.+?)的.{0,5}法律依据"),
        re.compile(r"(.+?)违反.{0,5}(?:规定|法规|法律|条例)"),
        re.compile(r"(.+?)依据.{0,5}(?:什么|哪部|哪些)(?:法规|法律|规定)"),
        re.compile(r"(.+?)违反了?(?:什么|哪些)(?:法规|规定|法律)"),
    ],
    "risks_of": [
        re.compile(r"(.+?)的.{0,5}风险"),
        re.compile(r"(.+?)存在.{0,5}问题"),
        re.compile(r"(.+?)有.{0,5}隐患"),
        re.compile(r"(.+?)发现了?(?:什么|哪些)(?:问题|风险|隐患)?(?:[?？。!！]|$)"),
    ],
    "control_for": [
        re.compile(r"(.+?)如何.{0,5}控制"),
        re.compile(r"如何.{0,5}防范(.+?)(?:[?？。!！]|$)"),
        re.compile(r"(.+?)的.{0,5}对策"),
        re.compile(r"(.+?)的.{0,5}整改措施"),
    ],
    "cases_of": [
        re.compile(r"(.+?)的.{0,5}案例"),
        re.compile(r"(.+?)相关.{0,5}案例"),
        re.compile(r"(.+?)有哪些案例"),
    ],
    "what_is": [
        re.compile(r"什么是(.+?)(?:[?？。!！]|$)"),
        re.compile(r"(.+?)是什么(?:[?？。!！]|$)"),
        re.compile(r"(.+?)的定义(?:[?？。!！]|$)"),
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

    # 中文停用词/虚词/疑问词
    _STOP_WORDS = {
        "的", "了", "在", "是", "和", "与", "或", "以及", "等",
        "本", "该", "此", "其", "这", "那", "为", "于", "以", "对",
        "上", "下", "中", "内", "外", "前", "后", "由", "从", "向",
        "可以", "应当", "必须", "需", "应", "可", "也", "都", "还",
        "如果", "则", "但", "而", "且", "所以", "因此", "因为", "由于",
        "什么", "哪些", "怎么", "如何", "怎样", "为什么", "吗", "呢",
        "请问", "关于", "对于", "根据", "按照", "依据",
        "规定", "内容", "问题", "案例", "法规", "机构", "发现",
        "违反", "适用", "相关", "哪个", "几种", "多少",
    }

    def _process_suffix_matching(self, mention: str) -> tuple[Entity | None, str]:
        cleaned = re.sub(r"[?？。！!]$", "", mention)
        for suffix in ["是什么", "什么是", "有哪些", "有什么", "怎么", "如何", "怎样", "吗", "呢", "规定了哪些内容", "违反了什么", "发现了什么"]:
            if cleaned.endswith(suffix):
                cleaned = cleaned[:-len(suffix)].strip()
                if cleaned:
                    ent = self.graph.find_by_name(cleaned)
                    if ent:
                        return ent, cleaned
        if cleaned and cleaned != mention:
            ent = self.graph.find_by_name(cleaned)
            if ent:
                return ent, cleaned
        return None, cleaned

    def _extract_keywords(self, mention: str, cleaned: str) -> list[str]:
        split_pattern = r"[的\s,，。.;；:：、？?！!（）()【】\[\]\"\"''`怎么如何怎样什么哪些违反了处理处罚依据相关规定]"
        keywords: list[str] = []
        for w in re.split(split_pattern, mention):
            w = w.strip()
            if len(w) >= 2 and w not in self._STOP_WORDS:
                keywords.append(w)
        if cleaned:
            for w in re.split(split_pattern, cleaned):
                w = w.strip()
                if len(w) >= 2 and w not in self._STOP_WORDS and w not in keywords:
                    keywords.append(w)
        cn_chars = re.findall(r"[\u4e00-\u9fa5]{2,6}", mention)
        for phrase in cn_chars:
            if phrase not in self._STOP_WORDS and len(phrase) >= 3 and phrase not in keywords:
                keywords.append(phrase)
        return keywords

    def _score_entity(self, e: Entity, mention: str, cleaned: str, keywords: list[str]) -> float:
        score = 0.0
        name = e.name
        if name in mention or (cleaned and name in cleaned):
            score += len(name) * 5
        for alias in e.aliases:
            if alias in mention or (cleaned and alias in cleaned):
                score += len(alias) * 4
        name_lower = name.lower()
        for kw in keywords:
            kw_lower = kw.lower()
            if kw_lower == name_lower:
                score += 30
            elif kw_lower in name_lower and len(kw_lower) >= 2:
                score += len(kw_lower) * 3
            elif name_lower in kw_lower and len(name_lower) >= 2:
                score += len(name_lower) * 2
            for alias in e.aliases:
                if kw_lower == alias.lower():
                    score += 25
                elif kw_lower in alias.lower() and len(kw_lower) >= 2:
                    score += len(kw_lower) * 2
        if e.description:
            desc_lower = e.description.lower()
            for kw in keywords:
                if kw.lower() in desc_lower and len(kw) >= 2:
                    score += 1
        if score > 0:
            score -= len(name) * 0.2
        return score

    def _find_best_candidate(self, candidates: dict[str, float]) -> Entity | None:
        if not candidates:
            return None
        best_id = max(candidates, key=candidates.get)
        return self.graph.get_entity(best_id)

    def link_entity(self, mention: str) -> Entity | None:
        """从自然语言中链接到图谱实体。"""
        mention = mention.strip()
        if not mention:
            return None

        ent = self.graph.find_by_name(mention)
        if ent:
            return ent

        ent, cleaned = self._process_suffix_matching(mention)
        if ent:
            return ent

        keywords = self._extract_keywords(mention, cleaned)

        candidates: dict[str, float] = {}
        for e in self.graph._entities.values():
            score = self._score_entity(e, mention, cleaned, keywords)
            if score > 0:
                candidates[e.id] = score

        return self._find_best_candidate(candidates)

    # ────────────── 意图识别 ──────────────

    def detect_intent(self, question: str) -> tuple[str, str]:
        """识别问题意图并提取主实体。

        Returns:
            (intent, entity_mention)
        """
        q = question.strip()
        for intent, patterns in _INTENT_PATTERNS.items():
            for pat in patterns:
                m = pat.search(q)
                if m:
                    mention = m.group(1).strip()
                    # 清理提取出的实体名，去掉末尾的虚词/疑问词
                    mention = self._clean_mention(mention)
                    if mention:
                        return intent, mention
        # 默认:搜索，提取最可能的实体名（去掉停用词后取最长的有意义短语）
        cleaned = self._clean_mention(q)
        if cleaned:
            return "search", cleaned
        # 取最长名词短语（兜底）
        cn_phrases = re.findall(r"[\u4e00-\u9fa5]{2,10}", q)
        cn_phrases = [p for p in cn_phrases if p not in self._STOP_WORDS]
        if cn_phrases:
            cn_phrases.sort(key=len, reverse=True)
            return "search", cn_phrases[0]
        return "unknown", ""

    def _clean_mention(self, text: str) -> str:
        """清理文本，去掉停用词、疑问词、标点，提取核心实体名。"""
        if not text:
            return ""
        # 去掉标点
        text = re.sub(r"[?？。!！,，.；;:：、（）()【】\[\]\"\"''`]", "", text)
        # 去掉开头和结尾的停用词
        stop_at_start = {"请问", "关于", "对于", "那个", "这个", "请问一下"}
        stop_at_end = {"吗", "呢", "啊", "呀", "吧", "了", "的"}
        for s in stop_at_start:
            if text.startswith(s):
                text = text[len(s):]
        for s in stop_at_end:
            if text.endswith(s):
                text = text[:-len(s)]
        # 分词（简单按停用词分割），找最长的有意义片段
        # 优先找2-6字的短语
        candidates = []
        for length in range(min(10, len(text)), 1, -1):
            for i in range(len(text) - length + 1):
                phrase = text[i:i+length]
                if phrase not in self._STOP_WORDS and len(phrase) >= 2:
                    # 检查短语是否以停用词结尾
                    if not any(phrase.endswith(sw) for sw in ["什么", "哪些", "怎么", "如何", "了", "的", "是", "有"]):
                        candidates.append(phrase)
            if candidates:
                # 选最长的且不在停用词中的
                candidates.sort(key=lambda x: (-len(x), x))
                return candidates[0]
        return text.strip()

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
        law_types = {RelationType.PUNISHES, RelationType.BASED_ON, RelationType.APPLIES, RelationType.REFERENCES}
        for r in self.graph.get_relations(ent.id, direction="out"):
            if r.type in law_types:
                target = self.graph.get_entity(r.dst)
                if target and target.type == EntityType.REGULATION:
                    evidence.append(f"{target.name}({r.type.value})")
        for r in self.graph.get_relations(ent.id, direction="in"):
            if r.type in (RelationType.MITIGATED_BY, RelationType.APPLIES):
                target = self.graph.get_entity(r.src)
                if target:
                    evidence.append(f"{target.name}({r.type.value})")
        ans = f"针对「{ent.name}」的处理依据/方法:\n"
        if not evidence:
            ans += "  - 暂未收录相关处理依据,建议咨询专家或查阅最新法规。"
            return ans, evidence
        seen = set()
        unique = []
        for e in evidence:
            if e not in seen:
                seen.add(e)
                unique.append(e)
        for i, name in enumerate(unique[:5], 1):
            ans += f"  {i}. {name}\n"
        return ans, unique

    def _answer_law(self, ent: Entity) -> tuple[str, list[str]]:
        evidence = []
        law_relations = {RelationType.REFERENCES, RelationType.BASED_ON, RelationType.PUNISHES, RelationType.APPLIES}
        for r in self.graph.get_relations(ent.id, direction="out"):
            if r.type in law_relations:
                target = self.graph.get_entity(r.dst)
                if target and target.type == EntityType.REGULATION:
                    evidence.append(f"{target.name}({r.type.value})")
        for r in self.graph.get_relations(ent.id, direction="in"):
            if r.type == RelationType.REFERENCES:
                target = self.graph.get_entity(r.src)
                if target and target.type == EntityType.REGULATION:
                    evidence.append(f"{target.name}({r.type.value})")
        ans = f"「{ent.name}」涉及的相关法规:\n"
        if not evidence:
            ans += "  - 未找到直接引用,建议补充检索。"
            return ans, evidence
        seen = set()
        unique = []
        for e in evidence:
            if e not in seen:
                seen.add(e)
                unique.append(e)
        for _i, name in enumerate(unique[:5], 1):
            ans += f"  - {name}\n"
        return ans, unique

    def _answer_risks(self, ent: Entity) -> tuple[str, list[str]]:
        evidence = []
        risk_relations = {RelationType.HAS_RISK, RelationType.DETECTS}
        for r in self.graph.get_relations(ent.id, direction="out"):
            if r.type in risk_relations:
                target = self.graph.get_entity(r.dst)
                if target:
                    evidence.append(f"{target.name}({target.type.value})")
        for r in self.graph.get_relations(ent.id, direction="in"):
            if r.type == RelationType.INVOLVES:
                pass
        ans = f"「{ent.name}」的相关问题/风险:\n"
        if not evidence:
            ans += "  - 暂未识别到具体风险点。"
            return ans, evidence
        seen = set()
        unique = []
        for e in evidence:
            if e not in seen:
                seen.add(e)
                unique.append(e)
        for i, name in enumerate(unique[:5], 1):
            ans += f"  {i}. {name}\n"
        return ans, unique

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
        # R15: 批量获取所有案例的出边关系,避免 N+1 遍历
        case_ids = [c.id for c in cases]
        batch_rels = self.graph.get_relations_batch(case_ids, direction="out")
        # 找相关的案例
        for case in cases:
            for r in batch_rels.get(case.id, []):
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
            for r, _score in rels:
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

        R15: 使用 get_relations_batch 批量加载,避免 N+1 遍历。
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
        # R15: 批量获取同类型所有实体的关系(单次遍历,避免 N+1)
        same_type_ids = [
            e.id for e in self.graph.entities_by_type(ent.type)
            if e.id != entity_id
        ]
        batch_rels = self.graph.get_relations_batch(same_type_ids, direction="both")
        # 2. 统计:哪些实体被同类型实体大量关联(流行邻居)
        neighbor_popularity: Counter[str] = Counter()
        for eid, rels in batch_rels.items():
            for r in rels:
                nb = r.dst if r.src == eid else r.src
                neighbor_popularity[nb] += 1
        # R15: 批量获取所有候选邻居的关系(用于 Jaccard,避免 N+1)
        cand_ids = [cid for cid in neighbor_popularity if cid not in existing_relations]
        cand_batch_rels = self.graph.get_relations_batch(cand_ids, direction="both")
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
            for r in cand_batch_rels.get(cand_id, []):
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
