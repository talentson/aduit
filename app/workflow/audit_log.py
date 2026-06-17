"""审计日志 - Round 55。

不可变审计日志,用于合规与事后追责。
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class AuditLogEntry:
    """单条审计日志(不可变)。"""

    entry_id: str
    actor: str
    action: str
    target: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    ip: str = ""
    user_agent: str = ""
    metadata: dict = field(default_factory=dict)
    success: bool = True
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "actor": self.actor,
            "action": self.action,
            "target": self.target,
            "timestamp": self.timestamp,
            "ip": self.ip,
            "user_agent": self.user_agent,
            "metadata": self.metadata,
            "success": self.success,
            "error": self.error,
        }


@dataclass
class WorkflowAuditLog:
    """审计日志收集器。

    内存实现,生产环境应替换为文件/数据库落盘。
    提供按 actor / action / 时间 范围查询接口。
    """

    _entries: list[AuditLogEntry] = field(default_factory=list)
    _lock: threading.RLock = field(default_factory=threading.RLock)
    _next_id: int = 1
    max_keep: int = 50_000  # 内存中最多保留条目

    def _gen_id(self) -> str:
        with self._lock:
            i = self._next_id
            self._next_id += 1
        return f"AL{i:010d}"

    def record(
        self,
        actor: str,
        action: str,
        target: str = "",
        ip: str = "",
        user_agent: str = "",
        metadata: dict | None = None,
        success: bool = True,
        error: str = "",
    ) -> AuditLogEntry:
        """记录一条审计事件。"""
        e = AuditLogEntry(
            entry_id=self._gen_id(),
            actor=actor,
            action=action,
            target=target,
            ip=ip,
            user_agent=user_agent,
            metadata=metadata or {},
            success=success,
            error=error,
        )
        with self._lock:
            self._entries.append(e)
            if len(self._entries) > self.max_keep:
                # 丢弃最旧的
                excess = len(self._entries) - self.max_keep
                self._entries = self._entries[excess:]
        return e

    def query(
        self,
        actor: str = "",
        action: str = "",
        target: str = "",
        since: str = "",
        until: str = "",
        success: bool | None = None,
        limit: int = 100,
    ) -> list[AuditLogEntry]:
        """查询审计日志。"""
        with self._lock:
            items = list(self._entries)
        # 过滤
        if actor:
            items = [e for e in items if e.actor == actor]
        if action:
            items = [e for e in items if e.action == action]
        if target:
            items = [e for e in items if e.target == target]
        if success is not None:
            items = [e for e in items if e.success == success]
        if since:
            items = [e for e in items if e.timestamp >= since]
        if until:
            items = [e for e in items if e.timestamp <= until]
        return items[-limit:][::-1]  # 倒序

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = len(self._entries)
            success = sum(1 for e in self._entries if e.success)
            by_action: dict[str, int] = {}
            by_actor: dict[str, int] = {}
            for e in self._entries:
                by_action[e.action] = by_action.get(e.action, 0) + 1
                by_actor[e.actor] = by_actor.get(e.actor, 0) + 1
        return {
            "total": total,
            "success": success,
            "failure": total - success,
            "top_actions": sorted(by_action.items(), key=lambda x: -x[1])[:10],
            "top_actors": sorted(by_actor.items(), key=lambda x: -x[1])[:10],
        }


__all__ = ["AuditLogEntry", "WorkflowAuditLog"]
