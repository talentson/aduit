"""R152: 知识图谱自动构建器（重构版）。

从结构化知识库文档中精确抽取实体和关系，构建高质量审计知识图谱。
知识库条目采用结构化格式:
  - 法规: 【分类】名称\\n发布机关:...\\n第三条: ...\\n标签: ...
  - 案例: 【领域】名称\\n被审计单位:...\\n主要问题:\\n  1. [重要] 问题描述\\n采用的审计方法:...\\n涉及法规:...
  - 方法: 【分类】名称\\n简介:...\\n实施步骤:...\\n适用场景:...
  - 问题: 【领域】名称\\n问题描述:...\\n发现方法:...\\n影响:...\\n审计建议:...\\n相关法规:...
"""
from __future__ import annotations

import re
import threading

from app.core.knowledge_graph import (
    Entity,
    EntityType,
    KnowledgeGraph,
    RelationType,
    get_global_graph,
)

# 中文停用词
_STOPWORDS = {
    "的", "了", "在", "是", "和", "与", "或", "以及", "等",
    "本", "该", "此", "其", "这", "那", "为", "于", "以", "对",
    "可以", "应当", "必须", "需", "应", "可", "也", "都", "还",
}

# 法规后缀关键词
_REG_SUFFIXES = ("法", "条例", "规定", "办法", "通知", "意见", "细则", "准则", "规范", "制度")

# 法规引用正则：《名称》或"XXX法/条例/办法"
_LAW_BOOK_RE = re.compile(r"[\u300A\u300C\u300E](.{2,40}?)[\u300B\u300D\u300F]")
_LAW_NAME_RE = re.compile(r"([\u4e00-\u9fa5A-Za-z0-9]{2,30}?(?:" + "|".join(_REG_SUFFIXES) + r"))")


class GraphBuilder:
    """从结构化知识库文档构建高质量知识图谱。"""

    def __init__(self, graph: KnowledgeGraph | None = None) -> None:
        self.graph = graph or get_global_graph()
        self._lock = threading.RLock()
        self._added_laws: set[str] = set()  # 去重法规

    def build_from_document(
        self,
        doc_id: str,
        title: str,
        content: str,
        category: str = "",
    ) -> dict[str, int]:
        """从单篇文档构建图谱节点和边。"""
        with self._lock:
            stats = {"entities_added": 0, "relations_added": 0, "laws_referenced": 0}
            text = f"{title}\n{content}"

            # 1. 根据知识库分类确定主实体类型
            main_type = self._map_category_to_type(category)
            main_entity = Entity(
                id=doc_id,
                name=title.strip(),
                type=main_type,
                description=self._extract_description(content),
                source=doc_id,
                attributes=self._extract_attributes(content, category),
            )
            if self.graph.add_entity(main_entity):
                stats["entities_added"] += 1

            # 2. 提取引用的法规（从《》和文本中）
            laws = self._extract_laws(text)
            for law_name in laws:
                law_id = self._law_id(law_name)
                if law_id not in self._added_laws:
                    self._added_laws.add(law_id)
                    law_entity = Entity(
                        id=law_id, name=law_name, type=EntityType.REGULATION,
                        source="extracted",
                    )
                    if self.graph.add_entity(law_entity):
                        stats["entities_added"] += 1
                # 主实体 → 法规: 引用关系
                if self.graph.add_relation(doc_id, law_id, RelationType.REFERENCES):
                    stats["relations_added"] += 1
                    stats["laws_referenced"] += 1

            # 3. 提取引用的审计方法（从"采用的审计方法/发现方法/适用场景"字段）
            methods = self._extract_methods_refs(text)
            for method_name in methods:
                mid = f"method-ref-{self._safe_id(method_name)}"
                # 方法实体可能已由方法类文档创建，如未创建则添加为占位
                if not self.graph.get_entity(mid):
                    m_entity = Entity(
                        id=mid, name=method_name, type=EntityType.METHOD,
                        source="reference",
                    )
                    if self.graph.add_entity(m_entity):
                        stats["entities_added"] += 1
                # 主实体 → 方法: 适用/发现关系
                rel = RelationType.APPLIES if main_type == EntityType.METHOD else RelationType.DETECTS
                if self.graph.add_relation(doc_id, mid, rel):
                    stats["relations_added"] += 1

            # 4. 案例→问题: 从"主要问题:"中提取问题
            if main_type == EntityType.CASE:
                issues = self._extract_case_issues(content)
                for issue_name in issues:
                    iid = f"issue-case-{self._safe_id(issue_name)}"
                    if not self.graph.get_entity(iid):
                        i_entity = Entity(
                            id=iid, name=issue_name, type=EntityType.ISSUE,
                            source=doc_id,
                        )
                        if self.graph.add_entity(i_entity):
                            stats["entities_added"] += 1
                    if self.graph.add_relation(doc_id, iid, RelationType.INVOLVES):
                        stats["relations_added"] += 1

            # 5. 问题→风险/控制点: 从"审计建议"提取控制点
            if main_type == EntityType.ISSUE:
                controls = self._extract_controls(content)
                for ctrl_name in controls:
                    cid = f"ctrl-{self._safe_id(ctrl_name)}"
                    if not self.graph.get_entity(cid):
                        c_entity = Entity(
                            id=cid, name=ctrl_name, type=EntityType.CONTROL,
                            source=doc_id,
                        )
                        if self.graph.add_entity(c_entity):
                            stats["entities_added"] += 1
                    if self.graph.add_relation(doc_id, cid, RelationType.MITIGATED_BY):
                        stats["relations_added"] += 1

            # 6. 方法→问题: 从"发现方法"反向关联（方法能发现问题）
            if main_type == EntityType.ISSUE:
                detect_methods = self._extract_detect_methods(content)
                for dm in detect_methods:
                    dm_id = f"method-ref-{self._safe_id(dm)}"
                    if not self.graph.get_entity(dm_id):
                        dm_entity = Entity(
                            id=dm_id, name=dm, type=EntityType.METHOD, source="reference",
                        )
                        if self.graph.add_entity(dm_entity):
                            stats["entities_added"] += 1
                    if self.graph.add_relation(dm_id, doc_id, RelationType.DETECTS):
                        stats["relations_added"] += 1

            return stats

    def build_from_knowledge_base(self, items: list[dict]) -> dict[str, int]:
        """从知识库批量构建图谱。"""
        # 先清空旧图谱避免重复
        self.graph.clear()
        self._added_laws.clear()

        total = {"documents": 0, "entities_added": 0, "relations_added": 0, "laws_referenced": 0}

        # 第一遍: 先添加所有主实体（确保法规/方法/案例/问题都有实体）
        for item in items:
            doc_id = item.get("id", "")
            title = (item.get("title") or "").strip()
            content = item.get("content") or ""
            category = item.get("category") or ""
            if not title or not content:
                continue
            main_type = self._map_category_to_type(category)
            main_entity = Entity(
                id=doc_id,
                name=title,
                type=main_type,
                description=self._extract_description(content),
                source=doc_id,
                attributes=self._extract_attributes(content, category),
            )
            if self.graph.add_entity(main_entity):
                total["entities_added"] += 1

        # 第二遍: 建立关系和补充实体
        for item in items:
            doc_id = item.get("id", "")
            title = (item.get("title") or "").strip()
            content = item.get("content") or ""
            category = item.get("category") or ""
            if not title or not content:
                continue
            stats = self.build_from_document(doc_id, title, content, category)
            # build_from_document会重新添加主实体（但add_entity会去重），避免重复计数
            total["documents"] += 1
            # 调整计数: 不重复计算主实体
            total["relations_added"] += stats["relations_added"]
            total["laws_referenced"] += stats["laws_referenced"]

        # 第三遍: 建立方法→问题的DETECTS关系（从问题文档中反向）
        return total

    # ────────────── 辅助方法 ──────────────

    def _map_category_to_type(self, category: str) -> EntityType:
        mapping = {
            "法规": EntityType.REGULATION,
            "regulation": EntityType.REGULATION,
            "regulations": EntityType.REGULATION,
            "案例": EntityType.CASE,
            "case": EntityType.CASE,
            "cases": EntityType.CASE,
            "方法": EntityType.METHOD,
            "method": EntityType.METHOD,
            "methods": EntityType.METHOD,
            "问题": EntityType.ISSUE,
            "issue": EntityType.ISSUE,
            "issues": EntityType.ISSUE,
            "控制点": EntityType.CONTROL,
            "control": EntityType.CONTROL,
            "controls": EntityType.CONTROL,
            "风险": EntityType.RISK,
            "risk": EntityType.RISK,
            "risks": EntityType.RISK,
        }
        return mapping.get(category, EntityType.TERM)

    def _safe_id(self, name: str) -> str:
        return re.sub(r"[^\w\u4e00-\u9fa5]+", "_", name.strip())[:48]

    def _law_id(self, name: str) -> str:
        return f"law-{self._safe_id(name)}"

    def _extract_description(self, content: str) -> str:
        """提取描述：取第一段非标签非字段行。"""
        for line in content.split("\n"):
            line = line.strip()
            if not line:
                continue
            if line.startswith("【") or line.startswith("标签"):
                continue
            if ":" in line and len(line.split(":")[0]) < 10:
                continue
            return line[:200]
        return content[:200]

    def _extract_attributes(self, content: str, category: str) -> dict[str, str]:
        attrs: dict[str, str] = {}
        # 提取标签
        tag_m = re.search(r"标签:\s*(.+)", content)
        if tag_m:
            attrs["tags"] = tag_m.group(1).strip()
        # 提取领域
        cat_m = re.search(r"【(.+?)】", content)
        if cat_m:
            attrs["domain"] = cat_m.group(1).strip()
        if category:
            attrs["category"] = category
        return attrs

    def _extract_laws(self, text: str) -> list[str]:
        """提取法规名称。"""
        seen: set[str] = set()
        results: list[str] = []
        for m in _LAW_BOOK_RE.finditer(text):
            name = m.group(1).strip()
            if self._is_valid_law(name) and name not in seen:
                seen.add(name)
                results.append(name)
        for m in _LAW_NAME_RE.finditer(text):
            name = m.group(1).strip()
            if self._is_valid_law(name) and name not in seen:
                seen.add(name)
                results.append(name)
        for pattern in [r"【依据法规】\s*(.+)", r"【相关法规】\s*(.+)", r"相关法规[：:]\s*(.+)"]:
            m = re.search(pattern, text)
            if m:
                raw = m.group(1).strip()
                parts = re.split(r"[、,，;；\n]", raw)
                for p in parts:
                    p = p.strip()
                    if self._is_valid_law(p) and p not in seen:
                        seen.add(p)
                        results.append(p)
        return results

    def _is_valid_law(self, name: str) -> bool:
        if not name or len(name) < 3 or len(name) > 40:
            return False
        if name in _STOPWORDS:
            return False
        return any(name.endswith(s) for s in _REG_SUFFIXES)

    def _extract_methods_refs(self, text: str) -> list[str]:
        """从"采用的审计方法/发现方法/方法"字段提取方法名。"""
        methods: list[str] = []
        seen: set[str] = set()
        for pattern in [
            r"采用的审计方法[：:]\s*(.+)",
            r"发现方法[：:]\s*(.+)",
            r"审计方法[：:]\s*(.+)",
            r"【审计方法】\s*(.+)",
            r"【识别方法】\s*(.+)",
            r"识别方法[：:]\s*(.+)",
        ]:
            m = re.search(pattern, text)
            if m:
                raw = m.group(1).strip()
                parts = re.split(r"[、,，;；\n]", raw)
                for p in parts:
                    p = p.strip()
                    if 2 <= len(p) <= 20 and p not in seen and not p.startswith("标签"):
                        seen.add(p)
                        methods.append(p)
        return methods

    def _extract_detect_methods(self, content: str) -> list[str]:
        """问题文档中的"发现方法"字段。"""
        return self._extract_methods_refs(content)

    def _extract_case_issues(self, content: str) -> list[str]:
        """从案例文档中提取问题项。"""
        issues: list[str] = []
        seen: set[str] = set()
        for m in re.finditer(r"(?:-\s*)(?:\[[^\]]+\]\s*)?([^\n]+)", content):
            name = m.group(1).strip()
            if (2 < len(name) < 80 and name not in seen
                    and not name.startswith(("采用", "涉及", "经验", "标签", "审计", "依据", "方法", "法规"))):
                seen.add(name)
                issues.append(name)
        for m in re.finditer(r"(?:\d+\.\s*)(?:\[[^\]]+\]\s*)?([^\n]+)", content):
            name = m.group(1).strip()
            if (2 < len(name) < 80 and name not in seen
                    and not name.startswith(("采用", "涉及", "经验", "标签", "审计", "依据", "方法", "法规"))):
                seen.add(name)
                issues.append(name)
        return issues[:15]

    def _extract_controls(self, content: str) -> list[str]:
        """从"审计建议/整改建议"提取控制点。"""
        controls: list[str] = []
        seen: set[str] = set()
        for pattern in [
            r"审计建议[：:]\s*(.+)",
            r"建议[：:]\s*(.+)",
            r"【整改建议】\s*(.+)",
            r"整改建议[：:]\s*(.+)",
            r"【经验教训】\s*(.+)",
            r"经验教训[：:]\s*(.+)",
        ]:
            m = re.search(pattern, content)
            if m:
                raw = m.group(1).strip()
                parts = re.split(r"[。；;]", raw)
                for p in parts:
                    p = p.strip()
                    if 4 <= len(p) <= 60 and p not in seen:
                        seen.add(p)
                        controls.append(p)
        return controls[:8]
