from typing import Any, Dict

from app.core.logger import logger
from app.engine.quality.checkers.accuracy_checker import ENCODING_ANOMALY_PATTERNS


class QualityGate:
    PASS = "pass"
    WARN = "warn"
    REJECT = "reject"

    def __init__(self, store=None, min_content_length: int = 20, similarity_threshold: float = 0.85):
        self._store = store
        self._min_content_length = min_content_length
        self._similarity_threshold = similarity_threshold

    def check_import(self, item: Dict[str, Any]) -> Dict[str, Any]:
        title = item.get("title", "").strip()
        content = item.get("content", "").strip()

        if not title:
            return {"status": self.REJECT, "reason": "标题为空"}

        if not content or len(content) < self._min_content_length:
            return {"status": self.REJECT,
                    "reason": f"内容过短（{len(content)}字符 < {self._min_content_length}）"}

        for pattern, desc in ENCODING_ANOMALY_PATTERNS:
            if pattern.search(content):
                return {"status": self.WARN, "reason": desc}

        if self._store:
            content_hash = item.get("content_hash", "")
            if content_hash:
                conn = self._store._conn
                existing = conn.execute(
                    "SELECT id FROM knowledge_entries WHERE content_hash = ? AND is_active = 1",
                    (content_hash,),
                ).fetchone()
                if existing:
                    return {"status": self.REJECT,
                            "reason": f"内容重复: 与条目 {existing['id']} 相同"}

        return {"status": self.PASS}