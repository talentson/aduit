import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logger import logger
from app.engine.config import EngineConfig
from app.engine.knowledge_store import KnowledgeStore
from app.engine.knowledge_search import KnowledgeSearch


class KnowledgeImporter:
    def __init__(self, store: KnowledgeStore, search: KnowledgeSearch, config: EngineConfig):
        self._store = store
        self._search = search
        self._config = config
        self._quality_gate = None
        self._imported_count = 0

    def validate_content(self, content: str) -> Dict[str, Any]:
        warnings = []
        errors = []
        if not content or not content.strip():
            errors.append("内容为空")
        elif len(content.strip()) < self._config.MIN_CONTENT_LENGTH:
            warnings.append(f"内容过短（{len(content.strip())} 字），建议至少 {self._config.MIN_CONTENT_LENGTH} 字")
        if len(content) > self._config.MAX_CONTENT_LENGTH:
            warnings.append(f"内容过长（{len(content)} 字），将截断至 {self._config.MAX_CONTENT_LENGTH} 字")
        try:
            content.encode("utf-8")
        except UnicodeEncodeError:
            errors.append("编码异常：无法以 UTF-8 编码")
        return {
            "valid": len(errors) == 0,
            "warnings": warnings,
            "errors": errors,
        }

    def _compute_hash(self, content: str) -> str:
        return hashlib.md5(content.encode("utf-8")).hexdigest()[:12]

    def dedup_check(self, content: str) -> bool:
        content_hash = self._compute_hash(content)
        entries = self._store.get_active_entries()
        for e in entries:
            if e.get("content_hash") == content_hash:
                return True
        return False

    def _extract_keywords(self, content: str, max_keywords: int = 10) -> List[str]:
        stop_words = {
            "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一",
            "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着",
            "没有", "看", "好", "自己", "这",
        }
        words = re.findall(r"[\u4e00-\u9fa5]{2,}", content)
        freq: Dict[str, int] = {}
        for w in words:
            if w not in stop_words:
                freq[w] = freq.get(w, 0) + 1
        sorted_words = sorted(freq.items(), key=lambda x: x[1], reverse=True)
        return [w[0] for w in sorted_words[:max_keywords]]

    def import_content(
        self,
        title: str,
        content: str,
        category: str = "通用",
        metadata: Optional[Dict[str, Any]] = None,
        tags: Optional[List[str]] = None,
        source: str = "",
    ) -> Dict[str, Any]:
        validation = self.validate_content(content)
        if not validation["valid"]:
            return {"success": False, "error": "; ".join(validation["errors"]),
                    "warnings": validation["warnings"]}

        if self.dedup_check(content):
            return {"success": False, "error": "内容重复，已存在相同条目",
                    "warnings": validation["warnings"]}

        entry_data = {
            "title": title,
            "content": content[:self._config.MAX_CONTENT_LENGTH],
            "category": category,
            "keywords": self._extract_keywords(content),
            "tags": tags or [],
            "metadata": metadata or {"source": source},
            "created_by": "importer",
        }

        if self._quality_gate:
            gate_result = self._quality_gate.check_import(entry_data)
            if gate_result["status"] == "reject":
                return {"success": False, "error": f"质量门禁拒绝: {gate_result['reason']}"}
            if gate_result["status"] == "warn":
                logger.warning(f"质量门禁警告: {gate_result['reason']}")

        entry_id = self._store.add_entry(entry_data)
        if not entry_id:
            return {"success": False, "error": "添加条目失败"}

        if self._search.is_loaded:
            self._search.add_to_index(entry_id, entry_data["content"])

        self._imported_count += 1
        logger.info(f"导入成功: {title} (id={entry_id})")
        return {"success": True, "item_id": entry_id, "warnings": validation["warnings"]}

    def batch_import(self, items: List[Dict[str, Any]]) -> Dict[str, Any]:
        success_count = 0
        errors = []
        for i, item in enumerate(items):
            result = self.import_content(
                title=item.get("title", f"导入条目_{i+1}"),
                content=item.get("content", ""),
                category=item.get("category", "通用"),
                metadata=item.get("metadata"),
                tags=item.get("tags"),
                source=item.get("source", ""),
            )
            if result["success"]:
                success_count += 1
            else:
                errors.append({"index": i, "error": result.get("error", ""),
                               "title": item.get("title", "")})
        return {"total": len(items), "success": success_count,
                "errors": len(errors), "error_details": errors}

    @property
    def imported_count(self) -> int:
        return self._imported_count
