from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
from enum import Enum


class ExportFormat(str, Enum):
    PDF = "pdf"
    EXCEL = "xlsx"
    WORD = "docx"
    HTML = "html"


@dataclass
class ExportData:
    title: str = ""
    content: str = ""
    findings: List[Dict[str, Any]] = field(default_factory=list)
    tables: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExportOptions:
    format: ExportFormat = ExportFormat.PDF
    landscape: bool = False
    page_size: str = "A4"
    font_size: int = 12
    include_page_numbers: bool = True
    include_header: bool = True
    include_watermark: bool = False
    watermark_text: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExportResult:
    success: bool
    data: Optional[bytes] = None
    format: str = ""
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExportContext:
    template: str = ""
    variables: Dict[str, Any] = field(default_factory=dict)
    style_config: Optional["StyleConfig"] = None
    watermark: Optional[str] = None
    page_config: Optional["PageConfig"] = None


@dataclass
class PageConfig:
    size: str = "A4"
    orientation: str = "portrait"
    margin_top: str = "2cm"
    margin_bottom: str = "2cm"
    margin_left: str = "2.5cm"
    margin_right: str = "2.5cm"


@dataclass
class StyleConfig:
    font_family: str = "SimSun, serif"
    font_size: int = 12
    title_size: int = 22
    heading_size: int = 16
    line_height: str = "1.8"
    primary_color: str = "#1a1a2e"


class BaseExporter(ABC):
    @abstractmethod
    def supported_formats(self) -> List[str]:
        ...

    @abstractmethod
    async def export(self, data: ExportData, options: Optional[ExportOptions] = None) -> ExportResult:
        ...