from typing import Any, Dict, List, Set

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


class UsabilityChecker(BaseChecker):
    dimension = "usability"

    def __init__(self, store, search=None, similarity_threshold: float = 0.85):
        self._store = store
        self._search = search
        self._similarity_threshold = similarity_threshold

    def check(self, entries: List[Dict[str, Any]]) -> List[QualityIssue]:
        issues = []
        store_count = self._store.get_entry_count()

        if self._search:
            stats = self._search.get_index_stats()
            vector_count = stats.get("total_vectors", 0)
            if vector_count > 0 and store_count > 0:
                coverage = vector_count / store_count
                if coverage < 0.9:
                    issues.append(QualityIssue(
                        dimension="usability", severity="critical",
                        entry_id="__index__", field="index_coverage",
                        description=f"索引覆盖率不足: {vector_count}/{store_count} = {coverage:.1%}",
                        suggestion="请重建向量索引",
                    ))

        entry_ids: Set[str] = {e.get("id", "") for e in entries if e.get("id")}
        relations = self._store.get_all_relations()
        connected_ids: Set[str] = set()
        for rel in relations:
            connected_ids.add(rel.get("source_id", ""))
            connected_ids.add(rel.get("target_id", ""))
        for eid in entry_ids:
            if eid and eid not in connected_ids:
                issues.append(self._issue(eid, "relation",
                    "知识图谱孤岛: 无任何关联关系", "low"))

        for i, e1 in enumerate(entries):
            for e2 in entries[i + 1:]:
                sim = self._simple_similarity(e1.get("content", ""), e2.get("content", ""))
                if sim >= self._similarity_threshold:
                    issues.append(QualityIssue(
                        dimension="usability", severity="high",
                        entry_id=e1.get("id", "unknown"),
                        field="content",
                        description=f"与条目 {e2.get('id')} 近似重复 (相似度={sim:.2f})",
                        suggestion="建议合并或标记去重",
                    ))

        return issues

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        return []

    def _simple_similarity(self, text1: str, text2: str) -> float:
        if not text1 or not text2:
            return 0.0
        if text1 == text2:
            return 1.0
        set1 = set(text1)
        set2 = set(text2)
        if not set1 or not set2:
            return 0.0
        intersection = set1 & set2
        union = set1 | set2
        return len(intersection) / len(union)