from dataclasses import dataclass, field
from typing import List


@dataclass
class ExtractionConfig:
    enabled_extractors: List[str] = field(default_factory=lambda: ["llm", "regex", "ner", "keyword"])
    llm_model: str = "qwen3:8b"
    regex_patterns_file: str = ""
    ner_model: str = ""
    merge_overlap_threshold: float = 0.5
    fallback_on_llm_failure: bool = True