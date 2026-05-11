import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


def _uuid() -> str:
    return str(uuid.uuid4())[:8]


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class QualityIssue:
    dimension: str
    severity: str
    entry_id: str
    field: str
    description: str
    suggestion: str = ""
    auto_fixable: bool = False
    id: str = field(default_factory=_uuid)
    detected_at: str = field(default_factory=_now)


@dataclass
class QualityReport:
    report_id: str = field(default_factory=lambda: f"QR-{datetime.now().strftime('%Y%m%d')}-{_uuid()}")
    generated_at: str = field(default_factory=_now)
    scan_type: str = "full"
    total_entries: int = 0
    healthy_entries: int = 0
    problematic_entries: int = 0
    overall_score: float = 0.0
    dimension_scores: Dict[str, float] = field(default_factory=dict)
    issues: List[QualityIssue] = field(default_factory=list)
    fixes: Dict[str, int] = field(default_factory=lambda: {"auto_fixed": 0, "pending_review": 0, "unfixable": 0})


@dataclass
class FixReport:
    fixed_count: int = 0
    pending_count: int = 0
    unfixable_count: int = 0
    details: List[Dict[str, Any]] = field(default_factory=list)


class QualityChecker(ABC):
    dimension: str

    @abstractmethod
    def check(self, entries: List[Dict[str, Any]]) -> List[QualityIssue]:
        ...

    @abstractmethod
    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        ...


class Fixer(ABC):
    fixer_name: str

    @abstractmethod
    def can_fix(self, issue: QualityIssue) -> bool:
        ...

    @abstractmethod
    def fix(self, issue: QualityIssue) -> Dict[str, Any]:
        ...

    @abstractmethod
    def dry_run(self, issue: QualityIssue) -> Dict[str, Any]:
        ...