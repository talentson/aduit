import re
from typing import Any, Dict

from app.engine.quality.interfaces import Fixer, QualityIssue


class CompletenessFixer(Fixer):
    fixer_name = "completeness"

    def __init__(self, store):
        self._store = store

    def can_fix(self, issue: QualityIssue) -> bool:
        return issue.dimension == "completeness" and issue.field == "keywords" and issue.auto_fixable

    def fix(self, issue: QualityIssue) -> Dict[str, Any]:
        entry = self._store.get_entry(issue.entry_id)
        if not entry:
            return {"success": False, "error": "条目不存在"}
        content = entry.get("content", "")
        keywords = self._extract_keywords(content)
        self._store.update_entry(issue.entry_id, {"keywords": keywords})
        return {"success": True, "entry_id": issue.entry_id, "keywords": keywords}

    def dry_run(self, issue: QualityIssue) -> Dict[str, Any]:
        entry = self._store.get_entry(issue.entry_id)
        if not entry:
            return {"success": False, "error": "条目不存在"}
        content = entry.get("content", "")
        keywords = self._extract_keywords(content)
        return {"success": True, "entry_id": issue.entry_id, "keywords": keywords}

    def _extract_keywords(self, content: str, max_keywords: int = 10) -> list:
        stop_words = {
            "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一",
            "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着",
            "没有", "看", "好", "自己", "这",
        }
        words = re.findall(r"[\u4e00-\u9fa5]{2,}", content)
        word_freq = {}
        for word in words:
            if word not in stop_words:
                word_freq[word] = word_freq.get(word, 0) + 1
        sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
        return [w[0] for w in sorted_words[:max_keywords]]