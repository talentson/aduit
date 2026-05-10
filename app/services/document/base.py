from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from enum import Enum


class ParseFormat(str, Enum):
    PDF = "pdf"
    DOCX = "docx"
    XLSX = "xlsx"
    DOC = "doc"
    TXT = "txt"
    PNG = "png"
    JPG = "jpg"
    JPEG = "jpeg"
    TIFF = "tiff"


@dataclass
class ParseOptions:
    extract_images: bool = False
    extract_tables: bool = True
    ocr_enabled: bool = False
    ocr_language: str = "chi_sim+eng"
    max_pages: Optional[int] = None
    password: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ParseResult:
    success: bool
    format: str
    text: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    tables: List[Dict[str, Any]] = field(default_factory=list)
    images: List[bytes] = field(default_factory=list)
    pages: int = 0
    error: Optional[str] = None


class DocumentParser(ABC):
    @abstractmethod
    def supported_formats(self) -> List[str]:
        ...

    @abstractmethod
    async def parse(self, file_path: str, options: Optional[ParseOptions] = None) -> ParseResult:
        ...

    @abstractmethod
    async def extract_text(self, file_path: str) -> str:
        ...

    async def extract_metadata(self, file_path: str) -> Dict[str, Any]:
        return {}