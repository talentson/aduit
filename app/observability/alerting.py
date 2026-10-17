"""告警引擎 - Round 73。

支持:
  - 阈值规则
  - 变化率规则
  - 自定义评估函数
  - 去重与抑制
  - 多通道通知(回调)
"""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

logger = logging.getLogger("audit.alerting")


class AlertLevel(StrEnum):
    """告警级别。"""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class Alert:
    """告警事件。"""

    rule_id: str
    title: str
    message: str
    level: AlertLevel = AlertLevel.WARNING
    value: float = 0.0
    threshold: float = 0.0
    timestamp: float = field(default_factory=time.time)
    labels: dict[str, str] = field(default_factory=dict)
    resolved: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "message": self.message,
            "level": self.level.value,
            "value": self.value,
            "threshold": self.threshold,
            "timestamp": self.timestamp,
            "labels": self.labels,
            "resolved": self.resolved,
        }


@dataclass
class AlertRule:
    """告警规则。

    三种评估方式:
      - 阈值: value > threshold
      - 变化率: abs(value - prev) / prev > rate_threshold
      - 自定义:evaluate(value, history) -> bool
    """

    id: str
    name: str
    description: str = ""
    level: AlertLevel = AlertLevel.WARNING
    threshold: float | None = None
    rate_threshold: float | None = None
    evaluate: Callable[[float, list[float]], bool] | None = None
    cooldown_seconds: int = 300  # 5 分钟抑制
    callback: Callable[[Alert], None] | None = None
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "level": self.level.value,
            "threshold": self.threshold,
            "rate_threshold": self.rate_threshold,
            "cooldown_seconds": self.cooldown_seconds,
            "enabled": self.enabled,
        }


@dataclass
class AlertingEngine:
    """告警引擎。"""

    rules: dict[str, AlertRule] = field(default_factory=dict)
    _history: dict[str, list[tuple[float, float]]] = field(default_factory=dict)  # rule_id -> [(ts, value)]
    _last_fired: dict[str, float] = field(default_factory=dict)
    _active_alerts: dict[str, Alert] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _subscribers: list[Callable[[Alert], None]] = field(default_factory=list)
    _max_history: int = 100

    def add_rule(self, rule: AlertRule) -> None:
        with self._lock:
            self.rules[rule.id] = rule

    def remove_rule(self, rule_id: str) -> None:
        with self._lock:
            self.rules.pop(rule_id, None)

    def subscribe(self, callback: Callable[[Alert], None]) -> None:
        self._subscribers.append(callback)

    def feed(self, rule_id: str, value: float, labels: dict[str, str] | None = None) -> Alert | None:
        """喂入数据点;若触发规则,返回产生的 Alert。"""
        rule = self.rules.get(rule_id)
        if not rule or not rule.enabled:
            return None

        with self._lock:
            history = self._history.setdefault(rule_id, [])
            history.append((time.time(), value))
            if len(history) > self._max_history:
                excess = len(history) - self._max_history
                history[:excess] = []

            triggered = self._evaluate(rule, value, [v for _, v in history])
            if not triggered:
                # 检查是否需要解决告警
                if rule_id in self._active_alerts:
                    self._active_alerts[rule_id].resolved = True
                    del self._active_alerts[rule_id]
                return None

            # 抑制:冷却期内不重复触发
            now = time.time()
            last = self._last_fired.get(rule_id, 0)
            if now - last < rule.cooldown_seconds:
                return None
            self._last_fired[rule_id] = now

            alert = Alert(
                rule_id=rule_id,
                title=rule.name,
                message=self._format_message(rule, value, history),
                level=rule.level,
                value=value,
                threshold=rule.threshold or 0.0,
                labels=labels or {},
            )
            self._active_alerts[rule_id] = alert

        # 触发回调
        if rule.callback:
            try:
                rule.callback(alert)
            except Exception as e:  # noqa: BLE001
                logger.warning("alert callback failed: %s", e)
        for sub in self._subscribers:
            try:
                sub(alert)
            except Exception as e:  # noqa: BLE001
                logger.warning("alert subscriber failed: %s", e)

        return alert

    def _evaluate(
        self,
        rule: AlertRule,
        value: float,
        history: list[float],
    ) -> bool:
        if rule.evaluate:
            try:
                return bool(rule.evaluate(value, history))
            except Exception:  # noqa: BLE001
                return False
        if rule.threshold is not None and value > rule.threshold:
            return True
        if rule.rate_threshold is not None and len(history) >= 2:
            prev = history[-2]
            if prev != 0:
                rate = abs(value - prev) / abs(prev)
                if rate > rule.rate_threshold:
                    return True
        return False

    def _format_message(
        self,
        rule: AlertRule,
        value: float,
        history: list[tuple[float, float]],
    ) -> str:
        parts = [rule.description or rule.name]
        parts.append(f"当前值: {value:.2f}")
        if rule.threshold is not None:
            parts.append(f"阈值: {rule.threshold:.2f}")
        if rule.rate_threshold is not None and len(history) >= 2:
            prev = history[-2][1]
            rate = abs(value - prev) / abs(prev) if prev else 0
            parts.append(f"变化率: {rate:.2%}")
        return " | ".join(parts)

    def active(self) -> list[Alert]:
        with self._lock:
            return list(self._active_alerts.values())

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "rules": len(self.rules),
                "active_alerts": len(self._active_alerts),
                "history_points": sum(len(h) for h in self._history.values()),
                "subscribers": len(self._subscribers),
            }


# 全局单例
_engine: AlertingEngine | None = None
_engine_lock = threading.Lock()


def get_alerting_engine() -> AlertingEngine:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = AlertingEngine()
            # 内置规则
            from app.observability.alerting_rules import register_builtin_rules
            register_builtin_rules(_engine)
        return _engine


__all__ = [
    "Alert",
    "AlertLevel",
    "AlertRule",
    "AlertingEngine",
    "get_alerting_engine",
]
