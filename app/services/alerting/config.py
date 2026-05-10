from dataclasses import dataclass


@dataclass
class AlertConfig:
    evaluator_interval: int = 60
    cpu_threshold: float = 90.0
    memory_threshold: float = 85.0
    disk_threshold: float = 90.0
    error_rate_threshold: float = 0.1