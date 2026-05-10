from dataclasses import dataclass, field
from typing import Dict, Any


@dataclass
class DocumentParserConfig:
    default_options: Dict[str, Any] = field(default_factory=lambda: {
        "extract_tables": True,
        "extract_images": False,
        "ocr_enabled": False,
        "ocr_language": "chi_sim+eng",
        "max_pages": None,
    })
    pdf_backend: str = "pymupdf"
    ocr_backend: str = "paddleocr"
    chunk_size: int = 2000
    chunk_overlap: int = 200