from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional


@dataclass
class ReportContext:
    audit_id: str = ""
    title: str = ""
    findings: List[Dict[str, Any]] = field(default_factory=list)
    regulations: List[Dict[str, Any]] = field(default_factory=list)
    evidence_items: List[Dict[str, Any]] = field(default_factory=list)
    generated_content: Optional[str] = None
    rendered_html: Optional[str] = None
    final_bytes: Optional[bytes] = None
    stage_results: Dict[str, Any] = field(default_factory=dict)
    status: str = "pending"
    errors: List[str] = field(default_factory=list)