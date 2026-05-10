from app.services.alerting.conditions import ThresholdCondition, PatternCondition, OrCondition


class AlertRule:
    def __init__(self, name: str, condition, severity: str = "warning", message: str = "", cooldown_seconds: int = 300, enabled: bool = True):
        self.name = name
        self.condition = condition
        self.severity = severity
        self.message = message
        self.cooldown_seconds = cooldown_seconds
        self.enabled = enabled