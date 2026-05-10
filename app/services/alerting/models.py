from dataclasses import dataclass, field
from typing import List, Dict, Any
from enum import Enum


class AlertSeverity(str, Enum):
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class AlertContext:
    cpu_percent: float = 0.0
    memory_percent: float = 0.0
    disk_percent: float = 0.0
    error_count: int = 0
    error_rate: float = 0.0
    qps: float = 0.0
    service_status: Dict[str, str] = field(default_factory=dict)
    recent_errors: List[str] = field(default_factory=list)
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Alert:
    rule_name: str
    severity: str
    message: str
    context_snapshot: Dict[str, Any] = field(default_factory=dict)
    triggered_at: float = 0.0