from dataclasses import dataclass, field
from typing import List


@dataclass
class ReportConfig:
    enabled_stages: List[str] = field(default_factory=lambda: [
        "data_collection", "content_generation", "regulation_matching",
        "evidence_attachment", "format_render", "final_export",
    ])
    llm_model: str = "qwen3:8b"
    default_template: str = "audit_report"
    export_formats: List[str] = field(default_factory=lambda: ["pdf", "docx", "xlsx"])
    max_content_length: int = 50000