"""R151: API Key 管理 — 第三方系统集成凭证。

设计:
  - 哈希存储(SHA-256),不存明文
  - 前缀识别(ak_live_xxx, ak_test_xxx)
  - 范围限制(scope: read:*, write:*, admin:*, 或具体资源)
  - 过期时间 + 撤销
  - 每次使用记录到审计日志
"""
from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

Scope = Literal["read", "write", "admin", "read:audit", "write:audit", "read:knowledge", "write:knowledge"]


@dataclass
class APIKey:
    """API Key 实体(纯内存,生产环境应入 DB)。"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    prefix: str = ""  # 公开前缀(ak_live_xxxx)
    key_hash: str = ""  # 完整 key 的 SHA-256
    scopes: list[str] = field(default_factory=list)
    user_id: str = ""
    created_at: float = field(default_factory=time.time)
    last_used_at: float | None = None
    expires_at: float | None = None
    revoked: bool = False
    rate_limit: int = 1000  # 每分钟

    def is_expired(self) -> bool:
        return self.expires_at is not None and time.time() >= self.expires_at

    def is_valid(self) -> bool:
        return not self.revoked and not self.is_expired()

    def to_dict(self, reveal: bool = False) -> dict:
        d = {
            "id": self.id,
            "name": self.name,
            "prefix": self.prefix,
            "scopes": self.scopes,
            "user_id": self.user_id,
            "created_at": datetime.fromtimestamp(self.created_at, tz=UTC).isoformat(),
            "last_used_at": (
                datetime.fromtimestamp(self.last_used_at, tz=UTC).isoformat()
                if self.last_used_at else None
            ),
            "expires_at": (
                datetime.fromtimestamp(self.expires_at, tz=UTC).isoformat()
                if self.expires_at else None
            ),
            "revoked": self.revoked,
            "rate_limit": self.rate_limit,
        }
        if reveal:
            d["secret_suffix"] = self.key_hash[:8]  # 仅显示前 8 字符
        return d


def generate_api_key(
    name: str,
    scopes: list[str],
    user_id: str,
    env: Literal["live", "test"] = "live",
    expires_in_days: int | None = None,
) -> tuple[APIKey, str]:
    """R151: 生成新 API Key。返回 (entity, plaintext_key)。

    plaintext_key 仅此一次返回,后续无法恢复。
    """
    raw = secrets.token_urlsafe(32)
    prefix = f"ak_{env}_{raw[:8]}"
    full_key = f"{prefix}_{raw[8:]}"
    key_hash = hashlib.sha256(full_key.encode("utf-8")).hexdigest()
    expires_at = None
    if expires_in_days is not None:
        expires_at = time.time() + expires_in_days * 86400
    ak = APIKey(
        name=name,
        prefix=prefix,
        key_hash=key_hash,
        scopes=scopes,
        user_id=user_id,
        expires_at=expires_at,
    )
    return ak, full_key


def verify_api_key(plaintext: str, ak: APIKey) -> bool:
    """R151: 验证 plaintext key 与存储的 key_hash 是否匹配。"""
    if not ak.is_valid():
        return False
    computed = hashlib.sha256(plaintext.encode("utf-8")).hexdigest()
    return secrets.compare_digest(computed, ak.key_hash)


# ─── 进程内注册表(生产环境应入 DB) ───
class APIKeyStore:
    """R152: 进程内 API Key 存储(支持 10K 级别)。"""

    def __init__(self):
        self._by_hash: dict[str, APIKey] = {}
        self._by_id: dict[str, APIKey] = {}

    def add(self, ak: APIKey) -> None:
        self._by_hash[ak.key_hash] = ak
        self._by_id[ak.id] = ak

    def remove(self, key_id: str) -> bool:
        ak = self._by_id.pop(key_id, None)
        if ak:
            self._by_hash.pop(ak.key_hash, None)
            return True
        return False

    def revoke(self, key_id: str) -> bool:
        ak = self._by_id.get(key_id)
        if ak:
            ak.revoked = True
            return True
        return False

    def get(self, key_id: str) -> APIKey | None:
        return self._by_id.get(key_id)

    def find_by_plaintext(self, plaintext: str) -> APIKey | None:
        h = hashlib.sha256(plaintext.encode("utf-8")).hexdigest()
        return self._by_hash.get(h)

    def list_for_user(self, user_id: str) -> list[APIKey]:
        return [ak for ak in self._by_id.values() if ak.user_id == user_id]

    def stats(self) -> dict:
        return {
            "total": len(self._by_id),
            "revoked": sum(1 for ak in self._by_id.values() if ak.revoked),
            "active": sum(1 for ak in self._by_id.values() if ak.is_valid()),
        }


_store: APIKeyStore | None = None


def get_api_key_store() -> APIKeyStore:
    global _store
    if _store is None:
        _store = APIKeyStore()
    return _store


__all__ = [
    "APIKey",
    "APIKeyStore",
    "generate_api_key",
    "verify_api_key",
    "get_api_key_store",
]
