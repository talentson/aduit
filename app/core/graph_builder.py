"""R152: 知识图谱自动构建器。

从知识库文档中自动抽取实体和关系,填充到图谱。
"""
from __future__ import annotations

import re
import threading
from collections import Counter
from typing import Iterable

from app.core.knowledge_graph import (
    Entity,
    EntityType,
    KnowledgeGraph,
    RelationType,
    get_global_graph,
)


# ────────────── 实体抽取规则 ──────────────

# 中文停用词(扩展)
_STOPWORDS = {
    "的", "了", "在", "是", "和", "与", "或", "以及", "等", "等。",
    "本", "该", "此", "其", "这", "那", "为", "于", "以", "对", "至",
    "上", "下", "中", "内", "外", "前", "后", "由", "从", "向", "把",
    "可以", "应当", "必须", "需", "应", "可", "也", "都", "还", "并",
    "如果", "则", "但", "而", "且", "所以", "因此", "因为", "由于",
    "一", "二", "三", "四", "五", "六", "七", "八", "九", "十",
}

# 法规类型关键词
_REGULATION_KEYWORDS = {
    "法", "条例", "规定", "办法", "通知", "意见", "细则", "准则", "规范",
    "标准", "制度", "法规", "法律", "规章", "规则", "解释",
}

# 案例类型关键词
_CASE_KEYWORDS = {
    "案例", "案件", "事例", "实例", "案", "判决", "审计案例", "违纪",
}

# 方法类型关键词
_METHOD_KEYWORDS = {
    "方法", "程序", "步骤", "流程", "技术", "技巧", "做法", "审计方法",
    "实施方案", "操作",
}

# 问题类型关键词
_ISSUE_KEYWORDS = {
    "问题", "违规", "违法", "缺陷", "不足", "风险", "隐患", "错误",
    "损失", "浪费", "漏洞", "问题表现", "常见问题",
}

# 风险类型关键词
_RISK_KEYWORDS = {
    "风险", "隐患", "威胁", "危险", "可能", "导致", "造成",
}

# 控制点关键词
_CONTROL_KEYWORDS = {
    "控制", "对策", "措施", "建议", "加强", "完善", "规范", "健全",
    "建立", "制定", "落实", "整改",
}

# 法规引用正则(简化)
_LAW_REF_RE = re.compile(
    r"(?:[\u300A\u201C])(.{2,40}?)(?:[\u300B\u201D])(?:第[一二三四五六七八九十百千0-9]+条)?",
)
_CODE_REF_RE = re.compile(
    r"([\u4e00-\u9fa5]{2,30}?(?:法|条例|规定|办法|细则|准则))",
)


class GraphBuilder:
    """从文本构建知识图谱。"""

    def __init__(self, graph: KnowledgeGraph | None = None) -> None:
        self.graph = graph or get_global_graph()
        self._lock = threading.RLock()
        self._doc_counter = 0

    def build_from_document(
        self,
        doc_id: str,
        title: str,
        content: str,
        category: str = "",
    ) -> dict[str, int]:
        """从单篇文档构建图谱节点和边。"""
        with self._lock:
            self._doc_counter += 1
            stats = {
                "entities_added": 0,
                "relations_added": 0,
                "laws_referenced": 0,
            }
            text = f"{title}\n{content}"
            # 1. 抽取文档主实体
            doc_entity = self._extract_doc_entity(doc_id, title, category, content)
            if doc_entity:
                if self.graph.add_entity(doc_entity):
                    stats["entities_added"] += 1
            # 2. 抽取引用的法规
            laws = self._extract_law_references(text)
            for law_name in laws:
                law_entity = self._make_law_entity(law_name)
                if self.graph.add_entity(law_entity):
                    stats["entities_added"] += 1
                # 关联:文档引用法规
                if self.graph.add_relation(
                    doc_entity.id if doc_entity else doc_id,
                    law_entity.id,
                    self._infer_relation(category),
                ):
                    stats["relations_added"] += 1
                    stats["laws_referenced"] += 1
            # 3. 抽取问题
            issues = self._extract_issues(text)
            for issue_name in issues:
                issue_entity = Entity(
                    id=f"issue-{self._doc_counter}-{hash(issue_name) & 0xFFFF:04x}",
                    name=issue_name,
                    type=EntityType.ISSUE,
                    source=doc_id,
                )
                if self.graph.add_entity(issue_entity):
                    stats["entities_added"] += 1
                if doc_entity and self.graph.add_relation(
                    doc_entity.id, issue_entity.id, RelationType.DETECTS,
                ):
                    stats["relations_added"] += 1
            # 4. 抽取控制点
            controls = self._extract_controls(text)
            for ctrl_name in controls:
                ctrl_entity = Entity(
                    id=f"ctrl-{self._doc_counter}-{hash(ctrl_name) & 0xFFFF:04x}",
                    name=ctrl_name,
                    type=EntityType.CONTROL,
                    source=doc_id,
                )
                if self.graph.add_entity(ctrl_entity):
                    stats["entities_added"] += 1
                if doc_entity and self.graph.add_relation(
                    doc_entity.id, ctrl_entity.id, RelationType.MITIGATED_BY,
                ):
                    stats["relations_added"] += 1
            return stats

    def build_from_knowledge_base(
        self,
        items: Iterable[dict],
    ) -> dict[str, int]:
        """从知识库批量构建图谱。"""
        total = {
            "documents": 0,
            "entities_added": 0,
            "relations_added": 0,
            "laws_referenced": 0,
        }
        for item in items:
            doc_id = item.get("id") or f"doc-{total['documents']}"
            title = item.get("title", "")
            content = item.get("content", "")
            category = item.get("category", "")
            if not title or not content:
                continue
            stats = self.build_from_document(doc_id, title, content, category)
            total["documents"] += 1
            total["entities_added"] += stats["entities_added"]
            total["relations_added"] += stats["relations_added"]
            total["laws_referenced"] += stats["laws_referenced"]
        return total

    # ────────────── 抽取辅助 ──────────────

    def _extract_doc_entity(
        self,
        doc_id: str,
        title: str,
        category: str,
        content: str,
    ) -> Entity | None:
        if not title:
            return None
        etype = self._classify_doc_type(category, title, content)
        return Entity(
            id=doc_id,
            name=title,
            type=etype,
            description=content[:200],
            source=doc_id,
        )

    def _classify_doc_type(
        self,
        category: str,
        title: str,
        content: str,
    ) -> EntityType:
        text = f"{title} {category} {content[:500]}"
        scores: dict[EntityType, int] = {
            EntityType.REGULATION: sum(1 for kw in _REGULATION_KEYWORDS if kw in text),
            EntityType.CASE: sum(1 for kw in _CASE_KEYWORDS if kw in text),
            EntityType.METHOD: sum(1 for kw in _METHOD_KEYWORDS if kw in text),
        }
        best = max(scores, key=lambda k: scores[k])
        if scores[best] == 0:
            return EntityType.TERM
        return best

    def _make_law_entity(self, name: str) -> Entity:
        safe_id = re.sub(r"[^\w]+", "_", name)[:64]
        return Entity(
            id=f"law-{safe_id}",
            name=name,
            type=EntityType.REGULATION,
            source="extracted",
        )

    def _extract_law_references(self, text: str) -> list[str]:
        """抽取引用的法规名称。"""
        seen: set[str] = set()
        results: list[str] = []
        # 1. 《》包裹
        for m in _LAW_REF_RE.finditer(text):
            name = m.group(1).strip()
            if self._is_law_name(name) and name not in seen:
                seen.add(name)
                results.append(name)
        # 2. 法/条例等后缀
        for m in _CODE_REF_RE.finditer(text):
            name = m.group(1).strip()
            if self._is_law_name(name) and name not in seen:
                seen.add(name)
                results.append(name)
        return results[:20]  # 限制数量

    def _is_law_name(self, name: str) -> bool:
        if not name or len(name) < 3 or len(name) > 30:
            return False
        if name in _STOPWORDS:
            return False
        # 必须含法律后缀
        return any(name.endswith(suffix) for suffix in _REGULATION_KEYWORDS)

    def _extract_issues(self, text: str) -> list[str]:
        """从文本中提取问题短语。"""
        issues: list[str] = []
        # 模式1: "...存在/发现 X 问题"
        for m in re.finditer(r"(?:存在|发现|出现|发生)([^。,;]{2,30}?问题)", text):
            name = m.group(1).strip()
            if name and name not in _STOPWORDS:
                issues.append(f"{name}问题")
        # 模式2: "X违规/违法/违纪"
        for m in re.finditer(r"([^。,;]{2,20}?(?:违规|违法|违纪))", text):
            name = m.group(1).strip()
            if name and len(name) <= 20:
                issues.append(name)
        return list(dict.fromkeys(issues))[:10]  # 去重并限制

    def _extract_controls(self, text: str) -> list[str]:
        """提取控制点/建议。"""
        controls: list[str] = []
        for m in re.finditer(r"(?:应当|必须|需要|建议)([^。,;]{2,30}?)", text):
            name = m.group(1).strip()
            if name and len(name) <= 25 and not any(c in name for c in "()（）"):
                controls.append(name)
        return list(dict.fromkeys(controls))[:10]

    def _infer_relation(self, category: str) -> RelationType:
        """根据文档类别推断与法规的关系。"""
        c = category or ""
        if "案例" in c:
            return RelationType.REFERENCES
        if "方法" in c:
            return RelationType.APPLIES
        if "法规" in c:
            return RelationType.REFERENCES
        return RelationType.REFERENCES
