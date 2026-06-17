"""安全审计日志 - Round 89。

记录安全相关事件(登录、权限变更、敏感操作、安全告警等),
支持结构化字段、哈希链校验、导出与查询。
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator


class AuditEventType(str, Enum):
    """安全审计事件类型。"""
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    PASSWORD_CHANGED = "password_changed"
    PERMISSION_GRANTED = "permission_granted"
    PERMISSION_REVOKED = "permission_revoked"
    ROLE_CHANGED = "role_changed"
    SENSITIVE_DATA_ACCESS = "sensitive_data_access"
    DATA_EXPORT = "data_export"
    DATA_DELETED = "data_deleted"
    FILE_UPLOADED = "file_uploaded"
    FILE_DOWNLOADED = "file_downloaded"
    CONFIG_CHANGED = "config_changed"
    API_KEY_CREATED = "api_key_created"
    API_KEY_REVOKED = "api_key_revoked"
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    AUTHZ_FAILED = "authz_failed"
    SECRET_DETECTED = "secret_detected"
    INJECTION_ATTEMPT = "injection_attempt"
    SYSTEM_EVENT = "system_event"


class AuditSeverity(str, Enum):
    """事件严重级别。"""
    DEBUG = "debug"
    INFO = "info"
    NOTICE = "notice"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"
    ALERT = "alert"
    EMERGENCY = "emergency"


_SEVERITY_RANK: dict[AuditSeverity, int] = {
    AuditSeverity.DEBUG: 0,
    AuditSeverity.INFO: 1,
    AuditSeverity.NOTICE: 2,
    AuditSeverity.WARNING: 3,
    AuditSeverity.ERROR: 4,
    AuditSeverity.CRITICAL: 5,
    AuditSeverity.ALERT: 6,
    AuditSeverity.EMERGENCY: 7,
}


@dataclass(slots=True)
class AuditEvent:
    """单条审计事件。"""
    event_type: AuditEventType
    severity: AuditSeverity = AuditSeverity.INFO
    actor_id: str | None = None
    actor_name: str | None = None
    target_type: str | None = None
    target_id: str | None = None
    action: str | None = None
    outcome: str = "success"
    ip_address: str | None = None
    user_agent: str | None = None
    request_id: str | None = None
    session_id: str | None = None
    timestamp: float = field(default_factory=time.time)
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    metadata: dict[str, Any] = field(default_factory=dict)
    prev_hash: str = ""
    hash: str = ""

    def __post_init__(self) -> None:
        if not self.action:
            self.action = self.event_type.value
        # ISO 8601 UTC
        if not self.metadata.get("iso_time"):
            self.metadata["iso_time"] = datetime.fromtimestamp(
                self.timestamp, tz=timezone.utc
            ).isoformat()

    def compute_hash(self, secret: str = "") -> str:
        """计算事件哈希(用于防篡改链)。"""
        payload = {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "severity": self.severity.value,
            "actor_id": self.actor_id,
            "target_id": self.target_id,
            "action": self.action,
            "outcome": self.outcome,
            "timestamp": self.timestamp,
            "metadata": self.metadata,
            "prev_hash": self.prev_hash,
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
        h = hashlib.sha256()
        h.update(secret.encode("utf-8"))
        h.update(b"|")
        h.update(raw.encode("utf-8"))
        return h.hexdigest()

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["event_type"] = self.event_type.value
        d["severity"] = self.severity.value
        return d


# ─── 同步器接口 ───
class AuditSink:
    """事件输出接口。"""

    def write(self, event: AuditEvent) -> None:  # pragma: no cover
        raise NotImplementedError

    def flush(self) -> None:  # pragma: no cover
        pass

    def close(self) -> None:  # pragma: no cover
        pass


class InMemorySink(AuditSink):
    """内存输出,用于测试与轻量场景。"""

    def __init__(self, max_size: int = 10000) -> None:
        self._buffer: deque[AuditEvent] = deque(maxlen=max_size)
        self._lock = threading.Lock()

    def write(self, event: AuditEvent) -> None:
        with self._lock:
            self._buffer.append(event)

    def __iter__(self) -> Iterator[AuditEvent]:
        with self._lock:
            return iter(list(self._buffer))

    def __len__(self) -> int:
        return len(self._buffer)

    def clear(self) -> None:
        with self._lock:
            self._buffer.clear()


class JsonFileSink(AuditSink):
    """JSON Lines 文件输出。"""

    def __init__(self, path: str | Path, rotate_bytes: int = 10 * 1024 * 1024) -> None:
        self._path = Path(path)
        self._rotate_bytes = rotate_bytes
        self._lock = threading.Lock()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self._path.open("a", encoding="utf-8")

    def _maybe_rotate(self) -> None:
        if self._path.exists() and self._path.stat().st_size >= self._rotate_bytes:
            ts = datetime.now(tz=timezone.utc).strftime("%Y%m%d%H%M%S")
            rotated = self._path.with_suffix(f".{ts}.jsonl")
            try:
                self._fh.close()
            except Exception:
                pass
            self._path.rename(rotated)
            self._fh = self._path.open("a", encoding="utf-8")

    def write(self, event: AuditEvent) -> None:
        with self._lock:
            self._maybe_rotate()
            self._fh.write(json.dumps(event.to_dict(), ensure_ascii=False))
            self._fh.write("\n")
            self._fh.flush()

    def flush(self) -> None:
        with self._lock:
            self._fh.flush()

    def close(self) -> None:
        with self._lock:
            try:
                self._fh.close()
            except Exception:
                pass


class CallbackSink(AuditSink):
    """回调输出,转发给外部系统(告警/监控)。"""

    def __init__(self, callback: Callable[[AuditEvent], None]) -> None:
        self._cb = callback

    def write(self, event: AuditEvent) -> None:
        try:
            self._cb(event)
        except Exception:
            # 回调失败不应阻塞审计
            pass


# ─── 主入口 ───
class AuditLogger:
    """审计日志器:负责事件构造、哈希链维护与多路分发。

    用法:
        logger = AuditLogger()
        logger.add_sink(InMemorySink())
        logger.log(AuditEventType.LOGIN_SUCCESS, actor_id="u1", outcome="success")
    """

    _DEFAULT_INSTANCE: "AuditLogger | None" = None
    _DEFAULT_LOCK = threading.Lock()

    def __init__(
        self,
        sinks: Iterable[AuditSink] | None = None,
        min_severity: AuditSeverity = AuditSeverity.INFO,
        secret: str = "",
        enable_hash_chain: bool = True,
    ) -> None:
        self._sinks: list[AuditSink] = list(sinks) if sinks else []
        self._min_severity = min_severity
        self._secret = secret
        self._enable_hash_chain = enable_hash_chain
        self._lock = threading.Lock()
        self._last_hash: str = ""
        self._total = 0

    @classmethod
    def default(cls) -> "AuditLogger":
        if cls._DEFAULT_INSTANCE is None:
            with cls._DEFAULT_LOCK:
                if cls._DEFAULT_INSTANCE is None:
                    cls._DEFAULT_INSTANCE = cls(sinks=[InMemorySink()])
        return cls._DEFAULT_INSTANCE

    def add_sink(self, sink: AuditSink) -> None:
        with self._lock:
            self._sinks.append(sink)

    def set_min_severity(self, severity: AuditSeverity) -> None:
        with self._lock:
            self._min_severity = severity

    @property
    def total(self) -> int:
        return self._total

    def log(
        self,
        event_type: AuditEventType | str,
        severity: AuditSeverity = AuditSeverity.INFO,
        actor_id: str | None = None,
        actor_name: str | None = None,
        target_type: str | None = None,
        target_id: str | None = None,
        outcome: str = "success",
        ip_address: str | None = None,
        user_agent: str | None = None,
        request_id: str | None = None,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditEvent:
        """记录一条审计事件。"""
        et = AuditEventType(event_type) if isinstance(event_type, str) else event_type
        sev = severity
        if _SEVERITY_RANK[sev] < _SEVERITY_RANK[self._min_severity]:
            # 低于阈值,直接丢弃
            return AuditEvent(event_type=et, severity=sev)
        with self._lock:
            ev = AuditEvent(
                event_type=et,
                severity=sev,
                actor_id=actor_id,
                actor_name=actor_name,
                target_type=target_type,
                target_id=target_id,
                outcome=outcome,
                ip_address=ip_address,
                user_agent=user_agent,
                request_id=request_id,
                session_id=session_id,
                metadata=metadata or {},
                prev_hash=self._last_hash if self._enable_hash_chain else "",
            )
            ev.hash = ev.compute_hash(self._secret) if self._enable_hash_chain else ""
            self._last_hash = ev.hash
            self._total += 1
            for sink in self._sinks:
                try:
                    sink.write(ev)
                except Exception:
                    # 单个 sink 失败不影响其他
                    pass
        return ev

    # 便捷方法
    def login_success(self, **kw: Any) -> AuditEvent:
        return self.log(AuditEventType.LOGIN_SUCCESS, severity=AuditSeverity.NOTICE, **kw)

    def login_failed(self, **kw: Any) -> AuditEvent:
        return self.log(AuditEventType.LOGIN_FAILED, severity=AuditSeverity.WARNING, outcome="failure", **kw)

    def authz_failed(self, **kw: Any) -> AuditEvent:
        return self.log(AuditEventType.AUTHZ_FAILED, severity=AuditSeverity.WARNING, outcome="denied", **kw)

    def sensitive_access(self, **kw: Any) -> AuditEvent:
        return self.log(AuditEventType.SENSITIVE_DATA_ACCESS, severity=AuditSeverity.NOTICE, **kw)

    def injection_attempt(self, **kw: Any) -> AuditEvent:
        return self.log(AuditEventType.INJECTION_ATTEMPT, severity=AuditSeverity.ALERT, outcome="blocked", **kw)

    def rate_limited(self, **kw: Any) -> AuditEvent:
        return self.log(AuditEventType.RATE_LIMIT_EXCEEDED, severity=AuditSeverity.WARNING, outcome="throttled", **kw)

    def secret_detected(self, **kw: Any) -> AuditEvent:
        return self.log(AuditEventType.SECRET_DETECTED, severity=AuditSeverity.ALERT, **kw)


# ─── 查询工具 ───
def filter_events(
    events: Iterable[AuditEvent],
    *,
    min_severity: AuditSeverity | None = None,
    event_type: AuditEventType | None = None,
    actor_id: str | None = None,
    since_ts: float | None = None,
    until_ts: float | None = None,
) -> list[AuditEvent]:
    """按条件过滤事件。"""
    out: list[AuditEvent] = []
    for ev in events:
        if event_type and ev.event_type != event_type:
            continue
        if actor_id and ev.actor_id != actor_id:
            continue
        if min_severity and _SEVERITY_RANK[ev.severity] < _SEVERITY_RANK[min_severity]:
            continue
        if since_ts and ev.timestamp < since_ts:
            continue
        if until_ts and ev.timestamp > until_ts:
            continue
        out.append(ev)
    return out


def verify_hash_chain(
    events: Iterable[AuditEvent], secret: str = ""
) -> tuple[bool, list[str]]:
    """校验事件哈希链。返回(全部合法, 非法事件ID列表)。"""
    bad: list[str] = []
    expected = ""
    for ev in events:
        if ev.prev_hash != expected:
            bad.append(ev.event_id)
        computed = ev.compute_hash(secret)
        if ev.hash != computed:
            bad.append(ev.event_id)
        expected = ev.hash
    return (len(bad) == 0, bad)


__all__ = [
    "AuditEventType",
    "AuditSeverity",
    "AuditEvent",
    "AuditSink",
    "InMemorySink",
    "JsonFileSink",
    "CallbackSink",
    "AuditLogger",
    "filter_events",
    "verify_hash_chain",
]
