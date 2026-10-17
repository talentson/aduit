"""R191: 特性开关 (Feature Flags) + 灰度发布。

支持的策略:
  - boolean: 全量开关
  - percentage: 灰度百分比(基于 hash(user_id))
  - user_list: 白名单 / 黑名单
  - env: 仅在某环境下启用
  - time_window: 仅在指定时间窗口内启用
"""
from __future__ import annotations

import hashlib
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from app.core.logging import get_logger

logger = get_logger("audit.feature_flag")


class FlagStatus(StrEnum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    PERCENTAGE = "percentage"
    USER_LIST = "user_list"
    TIME_WINDOW = "time_window"
    DISABLED_HARD = "disabled_hard"  # 紧急停用


@dataclass
class FeatureFlag:
    """特性开关定义。"""

    name: str
    status: FlagStatus = FlagStatus.DISABLED
    description: str = ""
    # percentage 模式下: 0-100, 启用百分比
    percentage: float = 0.0
    # user_list 模式下: 白名单 / 黑名单(allow=True 白名单, allow=False 黑名单)
    allow: bool = True
    user_list: set[str] = field(default_factory=set)
    # time_window 模式: 起始/结束时间(Unix ts)
    start_ts: float = 0.0
    end_ts: float = 0.0
    # 灰度元数据
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    # 标签(用于 A/B 测试分组)
    tags: list[str] = field(default_factory=list)
    # 灰度版本
    rollout_version: str = "v1"

    def is_enabled(self, user_id: str = "") -> bool:
        """判断对指定用户是否启用。"""
        if self.status == FlagStatus.DISABLED_HARD:
            return False
        if self.status == FlagStatus.DISABLED:
            return False
        if self.status == FlagStatus.ENABLED:
            return True
        if self.status == FlagStatus.PERCENTAGE:
            if not user_id:
                return False
            return self._in_percentage(user_id, self.percentage)
        if self.status == FlagStatus.USER_LIST:
            in_list = user_id in self.user_list
            return in_list if self.allow else not in_list
        if self.status == FlagStatus.TIME_WINDOW:
            now = time.time()
            if self.start_ts > 0 and now < self.start_ts:
                return False
            if self.end_ts > 0 and now > self.end_ts:
                return False
            return True
        return False

    def _in_percentage(self, user_id: str, percentage: float) -> bool:
        """基于用户 ID 哈希的稳定百分比。"""
        if percentage <= 0:
            return False
        if percentage >= 100:
            return True
        # 使用 SHA-256 哈希的前 8 位,转为 0-99
        h = hashlib.sha256(f"{self.name}:{user_id}".encode()).hexdigest()[:8]
        v = int(h, 16) % 100
        return v < percentage

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "description": self.description,
            "percentage": self.percentage,
            "allow": self.allow,
            "user_list_count": len(self.user_list),
            "start_ts": self.start_ts,
            "end_ts": self.end_ts,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "tags": self.tags,
            "rollout_version": self.rollout_version,
        }


class FeatureFlagManager:
    """特性开关管理器。"""

    def __init__(self) -> None:
        self._flags: dict[str, FeatureFlag] = {}
        self._listeners: list[callable] = []
        self._history: list[dict] = []  # 操作历史

    def register(
        self,
        name: str,
        *,
        status: FlagStatus = FlagStatus.DISABLED,
        description: str = "",
        **kwargs,
    ) -> FeatureFlag:
        """注册特性开关(已存在则更新)。"""
        existing = self._flags.get(name)
        if existing:
            existing.status = status
            existing.description = description or existing.description
            for k, v in kwargs.items():
                setattr(existing, k, v)
            existing.updated_at = time.time()
            self._record(name, "update", status)
            return existing
        flag = FeatureFlag(
            name=name,
            status=status,
            description=description,
            **kwargs,
        )
        self._flags[name] = flag
        self._record(name, "register", status)
        return flag

    def enable(self, name: str) -> bool:
        flag = self._flags.get(name)
        if not flag:
            return False
        flag.status = FlagStatus.ENABLED
        flag.updated_at = time.time()
        self._record(name, "enable", FlagStatus.ENABLED)
        return True

    def disable(self, name: str, *, hard: bool = False) -> bool:
        flag = self._flags.get(name)
        if not flag:
            return False
        flag.status = FlagStatus.DISABLED_HARD if hard else FlagStatus.DISABLED
        flag.updated_at = time.time()
        self._record(name, "disable", flag.status)
        return True

    def rollout(
        self,
        name: str,
        percentage: float,
        *,
        rollout_version: str | None = None,
    ) -> bool:
        """灰度发布: 按百分比启用。"""
        flag = self._flags.get(name)
        if not flag:
            return False
        flag.status = FlagStatus.PERCENTAGE
        flag.percentage = max(0.0, min(100.0, percentage))
        if rollout_version:
            flag.rollout_version = rollout_version
        flag.updated_at = time.time()
        self._record(name, f"rollout_{percentage}%", flag.status)
        return True

    def set_user_list(
        self,
        name: str,
        user_list: Iterable[str],
        *,
        allow: bool = True,
    ) -> bool:
        """设置用户白/黑名单。"""
        flag = self._flags.get(name)
        if not flag:
            return False
        flag.status = FlagStatus.USER_LIST
        flag.allow = allow
        flag.user_list = set(user_list)
        flag.updated_at = time.time()
        self._record(name, f"user_list_{len(flag.user_list)}", flag.status)
        return True

    def add_users(self, name: str, user_ids: Iterable[str]) -> int:
        """向用户列表添加用户。"""
        flag = self._flags.get(name)
        if not flag:
            return 0
        added = 0
        for uid in user_ids:
            if uid not in flag.user_list:
                flag.user_list.add(uid)
                added += 1
        flag.updated_at = time.time()
        if added:
            self._record(name, f"add_users_{added}", flag.status)
        return added

    def remove_users(self, name: str, user_ids: Iterable[str]) -> int:
        flag = self._flags.get(name)
        if not flag:
            return 0
        removed = 0
        for uid in user_ids:
            if uid in flag.user_list:
                flag.user_list.discard(uid)
                removed += 1
        flag.updated_at = time.time()
        if removed:
            self._record(name, f"remove_users_{removed}", flag.status)
        return removed

    def is_enabled(self, name: str, user_id: str = "") -> bool:
        flag = self._flags.get(name)
        if not flag:
            return False
        return flag.is_enabled(user_id)

    def get(self, name: str) -> FeatureFlag | None:
        return self._flags.get(name)

    def list(self) -> list[FeatureFlag]:
        return list(self._flags.values())

    def list_by_tag(self, tag: str) -> list[FeatureFlag]:
        return [f for f in self._flags.values() if tag in f.tags]

    def evaluate_all(self, user_id: str = "") -> dict[str, bool]:
        """评估所有开关对指定用户的结果。"""
        return {name: flag.is_enabled(user_id) for name, flag in self._flags.items()}

    def stats(self) -> dict[str, Any]:
        status_counts: dict[str, int] = {}
        for flag in self._flags.values():
            s = flag.status.value
            status_counts[s] = status_counts.get(s, 0) + 1
        return {
            "total": len(self._flags),
            "by_status": status_counts,
            "history_size": len(self._history),
        }

    def on_change(self, listener: callable) -> None:
        """注册变更监听器。"""
        self._listeners.append(listener)

    def _record(self, name: str, action: str, status: FlagStatus) -> None:
        entry = {
            "name": name,
            "action": action,
            "status": status.value,
            "ts": time.time(),
        }
        self._history.append(entry)
        # 限制历史大小
        if len(self._history) > 1000:
            self._history = self._history[-1000:]
        # 通知监听器
        for listener in self._listeners:
            try:
                listener(entry)
            except Exception as e:
                logger.warning("监听器异常: %s", e)


# 全局管理器
_manager: FeatureFlagManager | None = None


def get_feature_flag_manager() -> FeatureFlagManager:
    global _manager
    if _manager is None:
        _manager = FeatureFlagManager()
    return _manager


# 装饰器 / 上下文
def feature_gate(
    name: str,
    *,
    fallback: Any = None,
    user_id_param: str = "user_id",
):
    """特性门控装饰器。"""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            user_id = kwargs.get(user_id_param, "")
            manager = get_feature_flag_manager()
            if not manager.is_enabled(name, user_id):
                return fallback
            return await func(*args, **kwargs)
        return wrapper
    return decorator


def feature_context(name: str, user_id: str = "") -> bool:
    """上下文内检查特性是否启用。"""
    return get_feature_flag_manager().is_enabled(name, user_id)


__all__ = [
    "FlagStatus",
    "FeatureFlag",
    "FeatureFlagManager",
    "get_feature_flag_manager",
    "feature_gate",
    "feature_context",
]
