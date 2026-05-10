from abc import ABC, abstractmethod
from app.services.alerting.models import AlertContext


class Condition(ABC):
    @abstractmethod
    async def evaluate(self, context: AlertContext) -> bool:
        ...


class ThresholdCondition(Condition):
    def __init__(self, metric: str, operator: str, value: float):
        self.metric = metric
        self.operator = operator
        self.value = value

    async def evaluate(self, context: AlertContext) -> bool:
        current = getattr(context, self.metric, 0)
        if self.operator == ">":
            return current > self.value
        elif self.operator == ">=":
            return current >= self.value
        elif self.operator == "<":
            return current < self.value
        elif self.operator == "<=":
            return current <= self.value
        return False


class PatternCondition(Condition):
    def __init__(self, patterns: list):
        import re
        self._patterns = [re.compile(p) for p in patterns]

    async def evaluate(self, context: AlertContext) -> bool:
        for error in context.recent_errors:
            for pattern in self._patterns:
                if pattern.search(error):
                    return True
        return False


class RateCondition(Condition):
    def __init__(self, metric: str, threshold: float):
        self.metric = metric
        self.threshold = threshold

    async def evaluate(self, context: AlertContext) -> bool:
        current = getattr(context, self.metric, 0)
        return current > self.threshold


class AndCondition(Condition):
    def __init__(self, *conditions: Condition):
        self.conditions = conditions

    async def evaluate(self, context: AlertContext) -> bool:
        for c in self.conditions:
            if not await c.evaluate(context):
                return False
        return True


class OrCondition(Condition):
    def __init__(self, *conditions: Condition):
        self.conditions = conditions

    async def evaluate(self, context: AlertContext) -> bool:
        for c in self.conditions:
            if await c.evaluate(context):
                return True
        return False


class NotCondition(Condition):
    def __init__(self, condition: Condition):
        self.condition = condition

    async def evaluate(self, context: AlertContext) -> bool:
        return not await self.condition.evaluate(context)