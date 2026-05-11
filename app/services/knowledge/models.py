import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Set


# 索引状态常量
INDEX_STATUS_PENDING = "pending"
INDEX_STATUS_INDEXED = "indexed"


class ComponentStatus:
    def __init__(self, name: str):
        self.name = name
        self.healthy = False
        self.last_check = None
        self.error_count = 0
        self.error_message = ""
        self.request_count = 0
        self.success_count = 0
        self.total_latency_ms = 0.0
        self.last_latency_ms = 0.0
        self.last_success = None

    @property
    def success_rate(self) -> float:
        if self.request_count == 0:
            return 1.0
        return self.success_count / self.request_count

    @property
    def avg_latency_ms(self) -> float:
        if self.success_count == 0:
            return 0.0
        return self.total_latency_ms / self.success_count

    def record_success(self, latency_ms: float) -> None:
        self.success_count += 1
        self.request_count += 1
        self.last_latency_ms = latency_ms
        self.total_latency_ms += latency_ms
        self.last_success = datetime.now()
        if not self.healthy:
            self.healthy = True

    def record_error(self, error: Exception) -> None:
        self.error_count += 1
        self.request_count += 1
        self.error_message = str(error)
        self.last_check = datetime.now()
        if self.error_count >= 3:
            self.healthy = False


class KnowledgeItem:
    """知识条目模型"""

    def __init__(
        self,
        knowledge_id: str,
        title: str,
        content: str,
        category: str,
        sub_category: str,
        tags: List[str],
        version: int,
        is_sensitive: bool,
        access_level: str,
        status: str,
        source: str,
        language: str,
        metadata: Dict[str, Any],
        created_at: datetime,
        updated_at: datetime,
        created_by: str,
        updated_by: str,
        embedding: Optional[List[float]] = None,
        parent_id: Optional[str] = None,
        related_ids: Optional[List[str]] = None,
    ):
        self.knowledge_id = knowledge_id
        self.title = title
        self.content = content
        self.category = category
        self.sub_category = sub_category
        self.tags = tags
        self.version = version
        self.is_sensitive = is_sensitive
        self.access_level = access_level
        self.status = status
        self.source = source
        self.language = language
        self.metadata = metadata
        self.created_at = created_at
        self.updated_at = updated_at
        self.created_by = created_by
        self.updated_by = updated_by
        self.embedding = embedding
        self.parent_id = parent_id
        self.related_ids = related_ids or []

    def to_dict(self) -> Dict[str, Any]:
        return {
            "knowledge_id": self.knowledge_id,
            "title": self.title,
            "content": self.content,
            "category": self.category,
            "sub_category": self.sub_category,
            "tags": self.tags,
            "version": self.version,
            "is_sensitive": self.is_sensitive,
            "access_level": self.access_level,
            "status": self.status,
            "source": self.source,
            "language": self.language,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "created_by": self.created_by,
            "updated_by": self.updated_by,
            "embedding": self.embedding,
            "parent_id": self.parent_id,
            "related_ids": self.related_ids,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "KnowledgeItem":
        return cls(
            knowledge_id=data["knowledge_id"],
            title=data["title"],
            content=data["content"],
            category=data["category"],
            sub_category=data.get("sub_category", ""),
            tags=data.get("tags", []),
            version=data.get("version", 1),
            is_sensitive=data.get("is_sensitive", False),
            access_level=data.get("access_level", "内部"),
            status=data.get("status", "active"),
            source=data.get("source", "manual"),
            language=data.get("language", "zh-CN"),
            metadata=data.get("metadata", {}),
            created_at=datetime.fromisoformat(data["created_at"]) if isinstance(data.get("created_at"), str) else data.get("created_at"),
            updated_at=datetime.fromisoformat(data["updated_at"]) if isinstance(data.get("updated_at"), str) else data.get("updated_at"),
            created_by=data["created_by"],
            updated_by=data.get("updated_by", data.get("created_by")),
            embedding=data.get("embedding"),
            parent_id=data.get("parent_id"),
            related_ids=data.get("related_ids"),
        )
