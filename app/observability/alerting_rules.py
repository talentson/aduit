"""内置告警规则 - Round 74。

启动时注册到全局告警引擎。
"""
from __future__ import annotations

from app.observability.alerting import AlertLevel, AlertRule, AlertingEngine


def register_builtin_rules(engine: AlertingEngine) -> None:
    """注册系统级告警规则。"""
    # 错误率告警
    engine.add_rule(
        AlertRule(
            id="error_rate_high",
            name="HTTP 错误率过高",
            description="5xx 错误率超过 10%",
            level=AlertLevel.ERROR,
            threshold=0.1,
            cooldown_seconds=300,
        )
    )
    # 慢请求告警
    engine.add_rule(
        AlertRule(
            id="slow_request_spike",
            name="慢请求激增",
            description="平均响应时间 > 2s",
            level=AlertLevel.WARNING,
            threshold=2000,
            cooldown_seconds=300,
        )
    )
    # 数据库连接告警
    engine.add_rule(
        AlertRule(
            id="db_connection_high",
            name="数据库连接池使用率高",
            description="连接池使用率 > 80%",
            level=AlertLevel.WARNING,
            threshold=0.8,
            cooldown_seconds=300,
        )
    )
    # LLM 调用失败告警
    engine.add_rule(
        AlertRule(
            id="llm_failure_rate",
            name="LLM 调用失败率过高",
            description="LLM 连续 3 次失败",
            level=AlertLevel.ERROR,
            evaluate=lambda v, hist: len(hist) >= 3 and all(h > 0.5 for h in hist[-3:]),
            cooldown_seconds=600,
        )
    )
    # 磁盘使用告警
    engine.add_rule(
        AlertRule(
            id="disk_usage_high",
            name="磁盘使用率高",
            description="磁盘使用率 > 90%",
            level=AlertLevel.CRITICAL,
            threshold=0.9,
            cooldown_seconds=900,
        )
    )
