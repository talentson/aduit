"""通知系统 - Round 54。

内存版通知中心,支持按用户/事件订阅,带过期清理。
"""
from __future__ import annotations

import threading
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any


class NotificationLevel(StrEnum):
    """通知级别。"""

    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class Notification:
    """单条通知。"""

    notification_id: str
    title: str
    body: str = ""
    level: NotificationLevel = NotificationLevel.INFO
    target_user: str = ""     # 接收用户
    event: str = ""           # 关联事件
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    read: bool = False
    read_at: str = ""
    metadata: dict = field(default_factory=dict)
    ttl_seconds: int = 7 * 24 * 3600  # 7 天

    def is_expired(self) -> bool:
        try:
            ts = datetime.fromisoformat(self.created_at.replace("Z", "+00:00"))
        except Exception:
            return False
        return datetime.now(UTC) > ts + timedelta(seconds=self.ttl_seconds)

    def mark_read(self) -> None:
        self.read = True
        self.read_at = datetime.now(UTC).isoformat()

    def to_dict(self) -> dict[str, Any]:
        return {
            "notification_id": self.notification_id,
            "title": self.title,
            "body": self.body,
            "level": self.level.value,
            "target_user": self.target_user,
            "event": self.event,
            "created_at": self.created_at,
            "read": self.read,
            "read_at": self.read_at,
            "expired": self.is_expired(),
        }


@dataclass
class NotificationCenter:
    """通知中心 - 单进程内全局可见。

    支持:
      - 发送 / 拉取 / 标记已读
      - 订阅事件(event → 回调)
      - 自动清理过期通知
    """

    _items: list[Notification] = field(default_factory=list)
    _user_index: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))
    _subscribers: dict[str, list[Callable[[Notification], None]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    _lock: threading.RLock = field(default_factory=threading.RLock)
    _next_id: int = 1

    def _gen_id(self) -> str:
        with self._lock:
            i = self._next_id
            self._next_id += 1
        return f"N{i:08d}"

    def send(
        self,
        title: str,
        body: str = "",
        level: NotificationLevel = NotificationLevel.INFO,
        target_user: str = "",
        event: str = "",
        metadata: dict | None = None,
        ttl_seconds: int | None = None,
    ) -> Notification:
        """发送一条通知。"""
        n = Notification(
            notification_id=self._gen_id(),
            title=title,
            body=body,
            level=level,
            target_user=target_user,
            event=event,
            metadata=metadata or {},
            ttl_seconds=ttl_seconds if ttl_seconds is not None else 7 * 24 * 3600,
        )
        with self._lock:
            self._items.append(n)
            if target_user:
                self._user_index[target_user].append(len(self._items) - 1)
        # 触发订阅
        for cb in list(self._subscribers.get(event or "*", [])):
            try:
                cb(n)
            except Exception:
                pass
        return n

    def subscribe(self, event: str, callback: Callable[[Notification], None]) -> None:
        """订阅事件(event 留空表示订阅所有)。"""
        self._subscribers[event or "*"].append(callback)

    def for_user(
        self,
        user_id: str,
        only_unread: bool = False,
        limit: int = 50,
    ) -> list[Notification]:
        """拉取某用户的通知。"""
        with self._lock:
            idxs = self._user_index.get(user_id, [])
            result: list[Notification] = []
            for i in idxs:
                if i >= len(self._items):
                    continue
                n = self._items[i]
                if n.is_expired():
                    continue
                if only_unread and n.read:
                    continue
                result.append(n)
                if len(result) >= limit:
                    break
        return result

    def mark_read(self, notification_id: str, user_id: str = "") -> bool:
        """标记已读。"""
        with self._lock:
            for n in self._items:
                if n.notification_id == notification_id:
                    if user_id and n.target_user and n.target_user != user_id:
                        return False
                    n.mark_read()
                    return True
        return False

    def unread_count(self, user_id: str) -> int:
        return sum(
            1
            for n in self.for_user(user_id, only_unread=True, limit=10_000)
        )

    def cleanup_expired(self) -> int:
        """清理过期通知,返回清理数量。"""
        with self._lock:
            before = len(self._items)
            self._items = [n for n in self._items if not n.is_expired()]
            removed = before - len(self._items)
            # 重建用户索引
            self._user_index.clear()
            for i, n in enumerate(self._items):
                if n.target_user:
                    self._user_index[n.target_user].append(i)
        return removed

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "total": len(self._items),
                "unread": sum(1 for n in self._items if not n.read),
                "users": len(self._user_index),
                "subscribers": sum(len(v) for v in self._subscribers.values()),
            }


# 全局单例
_global_center: NotificationCenter | None = None
_global_lock = threading.Lock()


def get_notification_center() -> NotificationCenter:
    """获取全局通知中心。"""
    global _global_center
    with _global_lock:
        if _global_center is None:
            _global_center = NotificationCenter()
        return _global_center


__all__ = [
    "NotificationLevel",
    "Notification",
    "NotificationCenter",
    "get_notification_center",
]
