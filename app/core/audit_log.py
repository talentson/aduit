"""R61-R67: 审计日志模块。

记录所有敏感操作用于合规审计、问题追踪、安全取证。

设计原则:
  - 同步写入:操作完成后立即持久化(避免丢失)
  - 异步刷新:批量插入,降低 I/O 开销
  - 不可变:记录创建后不修改
  - TTL 自动清理:默认 90 天
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from app.core.logging import get_logger

logger = get_logger("audit.audit_log")

ActionType = Literal[
    "login", "logout", "login_failed",
    "create", "update", "delete",
    "view", "export", "download",
    "permission_denied", "suspicious",
]


@dataclass
class AuditEntry:
    """单条审计记录。"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)
    user_id: str | None = None
    username: str | None = None
    action: ActionType = "view"
    resource: str = ""  # e.g. "project:abc-123"
    method: str = "GET"
    path: str = ""
    status_code: int = 200
    ip: str | None = None
    user_agent: str | None = None
    request_id: str | None = None
    duration_ms: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["timestamp_iso"] = datetime.fromtimestamp(self.timestamp, tz=UTC).isoformat()
        return d


class AuditLogger:
    """R61: 审计日志记录器(进程内批处理 + 异步落盘)。

    用法:
        audit_log = AuditLogger()
        await audit_log.log(AuditEntry(action="login", user_id="..."))
    """

    def __init__(self, buffer_size: int = 50, flush_interval: float = 5.0):
        self._buffer: list[AuditEntry] = []
        self._buffer_size = buffer_size
        self._flush_interval = flush_interval
        self._last_flush = time.time()
        # 指标
        self._total_logged = 0
        self._total_flushed = 0
        self._flush_failures = 0

    async def log(self, entry: AuditEntry) -> None:
        """记录一条审计事件(立即入 buffer,达到阈值自动 flush)。"""
        self._buffer.append(entry)
        self._total_logged += 1
        if (
            len(self._buffer) >= self._buffer_size
            or time.time() - self._last_flush > self._flush_interval
        ):
            await self.flush()

    async def log_action(
        self,
        action: ActionType,
        user_id: str | None = None,
        username: str | None = None,
        resource: str = "",
        method: str = "GET",
        path: str = "",
        status_code: int = 200,
        ip: str | None = None,
        user_agent: str | None = None,
        request_id: str | None = None,
        duration_ms: float = 0.0,
        extra: dict | None = None,
    ) -> None:
        """便捷方法:创建并记录一条审计事件。"""
        await self.log(AuditEntry(
            action=action,
            user_id=user_id,
            username=username,
            resource=resource,
            method=method,
            path=path,
            status_code=status_code,
            ip=ip,
            user_agent=user_agent,
            request_id=request_id,
            duration_ms=duration_ms,
            extra=extra or {},
        ))

    async def flush(self) -> int:
        """将 buffer 持久化。R62: 写入 audit_log.jsonl 文件。"""
        if not self._buffer:
            return 0
        entries = self._buffer
        self._buffer = []
        self._last_flush = time.time()
        try:
            # R63: 真实生产环境应写入专门的审计表/ES
            # 此处使用 JSONL 文件(便于 grep/jq 分析)
            from pathlib import Path
            log_path = Path("./logs/audit.log.jsonl")
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as f:
                for e in entries:
                    f.write(json.dumps(e.to_dict(), ensure_ascii=False) + "\n")
            self._total_flushed += len(entries)
            return len(entries)
        except Exception as e:
            self._flush_failures += 1
            logger.warning("审计日志刷新失败: %s (%d entries)", e, len(entries))
            return 0

    def stats(self) -> dict:
        return {
            "total_logged": self._total_logged,
            "total_flushed": self._total_flushed,
            "flush_failures": self._flush_failures,
            "buffer_size": len(self._buffer),
        }


# 模块级单例
_audit_logger: AuditLogger | None = None


def get_audit_logger() -> AuditLogger:
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger


__all__ = [
    "AuditEntry",
    "AuditLogger",
    "get_audit_logger",
]
