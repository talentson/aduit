import time
from typing import List, Dict
from app.services.alerting.models import AlertContext, Alert
from app.services.alerting.rules import AlertRule
from app.core.logger import logger


class AlertEngine:
    def __init__(self):
        self._rules: List[AlertRule] = []
        self._last_triggered: Dict[str, float] = {}
        self._register_defaults()

    def _register_defaults(self):
        from app.services.alerting.conditions import ThresholdCondition, PatternCondition, OrCondition
        self.register_rule(AlertRule("high_cpu", ThresholdCondition("cpu_percent", ">", 90), severity="warning", message="CPU使用率超过90%", cooldown_seconds=300))
        self.register_rule(AlertRule("high_memory", ThresholdCondition("memory_percent", ">", 85), severity="warning", message="内存使用率超过85%", cooldown_seconds=300))
        self.register_rule(AlertRule("high_disk", ThresholdCondition("disk_percent", ">", 90), severity="critical", message="磁盘使用率超过90%", cooldown_seconds=600))
        self.register_rule(AlertRule("high_error_rate", ThresholdCondition("error_rate", ">", 0.1), severity="critical", message="错误率超过10%", cooldown_seconds=120))
        self.register_rule(AlertRule("oom_patterns", OrCondition(PatternCondition([r"(?i)outofmemory", r"(?i)memory.?error"]), ThresholdCondition("memory_percent", ">", 95)), severity="critical", message="潜在内存问题", cooldown_seconds=180))

    def register_rule(self, rule: AlertRule):
        self._rules.append(rule)
        logger.info(f"Registered alert rule: {rule.name}")

    async def evaluate(self, context: AlertContext) -> List[Alert]:
        alerts = []
        now = time.time()
        for rule in self._rules:
            if not rule.enabled:
                continue
            last_time = self._last_triggered.get(rule.name, 0)
            if now - last_time < rule.cooldown_seconds:
                continue
            try:
                if await rule.condition.evaluate(context):
                    self._last_triggered[rule.name] = now
                    alerts.append(Alert(rule_name=rule.name, severity=rule.severity, message=rule.message, context_snapshot={"cpu": context.cpu_percent, "memory": context.memory_percent}, triggered_at=now))
            except Exception as e:
                logger.error(f"Rule evaluation failed: {rule.name} - {e}")
        return alerts

    async def evaluate_and_notify(self, context: AlertContext):
        alerts = await self.evaluate(context)
        for alert in alerts:
            from app.services.notification.dispatcher import notification_dispatcher
            from app.services.notification.base import Message, Priority as NotifyPriority
            msg = Message(title=f"[{alert.severity.upper()}] {alert.rule_name}", content=alert.message, priority=NotifyPriority.CRITICAL if alert.severity == "critical" else NotifyPriority.HIGH, metadata=alert.context_snapshot)
            await notification_dispatcher.dispatch(msg)
        return alerts


alert_engine = AlertEngine()