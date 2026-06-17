"""R161: 通知系统 — 站内通知 + 多渠道分发。

支持渠道:
  - inapp(站内)
  - email(邮件)
  - webhook(外部系统)
  - sse(实时推送)

特性:
  - 通知中心(用户收件箱)
  - 已读/未读状态
  - 过期自动清理
  - 批量广播
"""
from __future__ import annotations

import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

Channel = Literal["inapp", "email", "webhook", "sse"]
Severity = Literal["info", "success", "warning", "error"]


@dataclass
class Notification:
    """R162: 单条通知。"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str = ""  # 目标用户(空则广播)
    title: str = ""
    body: str = ""
    severity: Severity = "info"
    channel: Channel = "inapp"
    category: str = "system"  # 分类: audit / security / system / etc
    link: str = ""  # 关联链接
    read: bool = False
    created_at: float = field(default_factory=time.time)
    expires_at: float | None = None  # 默认 30 天过期
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "body": self.body,
            "severity": self.severity,
            "channel": self.channel,
            "category": self.category,
            "link": self.link,
            "read": self.read,
            "created_at": datetime.fromtimestamp(self.created_at, tz=UTC).isoformat(),
            "meta": self.meta,
        }


class NotificationCenter:
    """R163: 通知中心(进程内,生产环境应入 DB + Redis Pub/Sub)。"""

    def __init__(self, default_ttl: int = 30 * 86400, max_per_user: int = 500):
        self.default_ttl = default_ttl
        self.max_per_user = max_per_user
        # user_id -> [Notification]
        self._inbox: dict[str, list[Notification]] = defaultdict(list)
        # 订阅者(用于 SSE 实时推送): user_id -> set[asyncio.Queue]
        self._subscribers: dict[str, set] = defaultdict(set)
        self._all_metrics = {
            "total_sent": 0,
            "total_read": 0,
            "total_broadcast": 0,
        }

    def push(self, notif: Notification) -> str:
        """R164: 推送通知(单用户或广播)。"""
        if notif.expires_at is None:
            notif.expires_at = notif.created_at + self.default_ttl
        if notif.user_id:
            self._deliver_to_user(notif)
        else:
            # 广播 — 推送到所有当前有收件箱的用户
            for uid in list(self._inbox.keys()):
                cloned = Notification(**{**notif.__dict__, "id": str(uuid.uuid4())})
                self._deliver_to_user(cloned)
            self._all_metrics["total_broadcast"] += 1
        self._all_metrics["total_sent"] += 1
        return notif.id

    def _deliver_to_user(self, notif: Notification) -> None:
        """R165: 投递到用户收件箱 + 通知订阅者。"""
        user_id = notif.user_id
        self._inbox[user_id].append(notif)
        # 限制最大保留数(LRU 淘汰)
        if len(self._inbox[user_id]) > self.max_per_user:
            self._inbox[user_id] = self._inbox[user_id][-self.max_per_user:]
        # 通知 SSE 订阅者
        for queue in self._subscribers.get(user_id, set()):
            try:
                queue.put_nowait(notif)
            except Exception:
                pass

    def subscribe(self, user_id: str) -> "asyncio.Queue":
        """R166: 订阅实时通知(返回 asyncio.Queue,消费者从 queue 接收)。"""
        import asyncio
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers[user_id].add(queue)
        return queue

    def unsubscribe(self, user_id: str, queue) -> None:
        """R167: 取消订阅。"""
        if queue in self._subscribers.get(user_id, set()):
            self._subscribers[user_id].discard(queue)

    def list_for_user(
        self,
        user_id: str,
        only_unread: bool = False,
        limit: int = 50,
    ) -> list[Notification]:
        """R168: 列出用户通知(最新优先)。"""
        items = self._inbox.get(user_id, [])
        items = [n for n in items if not self._is_expired(n)]
        if only_unread:
            items = [n for n in items if not n.read]
        return sorted(items, key=lambda n: n.created_at, reverse=True)[:limit]

    def count_unread(self, user_id: str) -> int:
        """R169: 未读数。"""
        items = self._inbox.get(user_id, [])
        return sum(1 for n in items if not n.read and not self._is_expired(n))

    def mark_read(self, user_id: str, notif_id: str) -> bool:
        """R170: 标记已读。"""
        for n in self._inbox.get(user_id, []):
            if n.id == notif_id:
                if not n.read:
                    n.read = True
                    self._all_metrics["total_read"] += 1
                return True
        return False

    def mark_all_read(self, user_id: str) -> int:
        """R171: 全部已读。"""
        count = 0
        for n in self._inbox.get(user_id, []):
            if not n.read:
                n.read = True
                count += 1
                self._all_metrics["total_read"] += 1
        return count

    def cleanup_expired(self) -> int:
        """R172: 清理过期通知。"""
        removed = 0
        for uid in list(self._inbox.keys()):
            before = len(self._inbox[uid])
            self._inbox[uid] = [n for n in self._inbox[uid] if not self._is_expired(n)]
            removed += before - len(self._inbox[uid])
            if not self._inbox[uid]:
                del self._inbox[uid]
        return removed

    def _is_expired(self, n: Notification) -> bool:
        return n.expires_at is not None and time.time() >= n.expires_at

    def stats(self) -> dict:
        return {
            **self._all_metrics,
            "users_with_inbox": len(self._inbox),
            "total_stored": sum(len(v) for v in self._inbox.values()),
            "active_subscribers": sum(len(q) for q in self._subscribers.values()),
        }


# ─── 便捷函数 ───
_center: NotificationCenter | None = None


def get_notification_center() -> NotificationCenter:
    global _center
    if _center is None:
        _center = NotificationCenter()
    return _center


def notify(
    user_id: str,
    title: str,
    body: str = "",
    severity: Severity = "info",
    category: str = "system",
    link: str = "",
    **meta,
) -> str:
    """R173: 便捷推送通知。"""
    return get_notification_center().push(Notification(
        user_id=user_id,
        title=title,
        body=body,
        severity=severity,
        category=category,
        link=link,
        meta=meta,
    ))


__all__ = [
    "Notification",
    "NotificationCenter",
    "get_notification_center",
    "notify",
]
