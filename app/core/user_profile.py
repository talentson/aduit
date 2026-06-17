"""R145: 用户行为画像。

记录用户行为(搜索/查看/导出等),生成行为画像:
- 活跃度
- 频繁查询
- 行为类型分布
- 常用功能

用于:
  - 个性化推荐
  - 异常行为检测
  - 用户分层运营
"""
from __future__ import annotations

import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any


@dataclass
class UserProfile:
    user_id: str
    total_actions: int = 0
    action_types: Counter = field(default_factory=Counter)
    frequent_queries: list[str] = field(default_factory=list)
    last_active: float = 0.0
    first_seen: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


class UserProfileAnalyzer:
    """用户行为画像分析器。"""

    def __init__(self, *, max_actions_per_user: int = 1000):
        self.max_actions = max_actions_per_user
        self._lock = threading.Lock()
        self._actions: dict[str, list[tuple[str, str | None, float]]] = {}

    def record_action(
        self, user_id: str, action_type: str, target: str | None = None
    ) -> None:
        if not user_id or not action_type:
            return
        with self._lock:
            if user_id not in self._actions:
                self._actions[user_id] = []
            self._actions[user_id].append((action_type, target, time.time()))
            if len(self._actions[user_id]) > self.max_actions:
                self._actions[user_id] = self._actions[user_id][-self.max_actions:]

    def get_profile(self, user_id: str) -> UserProfile | None:
        with self._lock:
            actions = list(self._actions.get(user_id, []))
        if not actions:
            return None
        profile = UserProfile(user_id=user_id, total_actions=len(actions))
        # 类型分布
        queries: list[str] = []
        for action_type, target, ts in actions:
            profile.action_types[action_type] += 1
            if action_type == "search" and target:
                queries.append(target)
            if ts > profile.last_active:
                profile.last_active = ts
            if profile.first_seen == 0 or ts < profile.first_seen:
                profile.first_seen = ts
        # 频繁查询
        if queries:
            qc = Counter(queries)
            profile.frequent_queries = [q for q, _ in qc.most_common(5)]
        return profile

    def list_active_users(self, *, min_actions: int = 1) -> list[str]:
        with self._lock:
            return [uid for uid, acts in self._actions.items() if len(acts) >= min_actions]


__all__ = ["UserProfileAnalyzer", "UserProfile"]
