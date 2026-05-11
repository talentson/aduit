# 审计系统功能补全与升级 实施计划

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 模块化增量增强，自底向上完成 26 个 TODO 占位符的功能补全，构建可扩展的 Provider/Strategy 架构

**Architecture:** 3 层自底向上推进 — Layer 1 基础能力层（文档解析、Embedding、实体提取）→ Layer 2 中间能力层（导出链、通知系统、告警引擎）→ Layer 3 业务编排层（报告流水线、审查通知编排）。每层独立可测，通过抽象接口连接

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy, Pydantic v2, Jinja2, asyncio, TypeScript 5.x, React 18, Ant Design 5, Zustand, Vite 5

**Spec Reference:** `docs/superpowers/specs/2026-05-10-audit-system-final-mile-optimization-design.md`

---

## Chunk 1: Layer 1 — 文档解析引擎

### Task 1.1: 创建文档解析器基础设施

**Files:**
- Create: `app/services/document/__init__.py`
- Create: `app/services/document/base.py`
- Create: `app/services/document/config.py`
- Create: `app/services/document/registry.py`

- [ ] **Step 1: 创建目录结构和基础模块**

```bash
mkdir -p app/services/document/providers
```

- [ ] **Step 2: 编写 `base.py` — 抽象基类、ParseOptions、ParseResult**

写文件 `app/services/document/base.py`：

```python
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
```

- [ ] **Step 3: 编写 `config.py` — 解析器配置**

写文件 `app/services/document/config.py`：

```python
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
```

- [ ] **Step 4: 编写 `registry.py` — 格式-解析器注册表**

写文件 `app/services/document/registry.py`：

```python
from typing import List, Dict, Optional
from app.services.document.base import DocumentParser
from app.core.logger import logger


class ParserRegistry:
    def __init__(self):
        self._parsers: Dict[str, DocumentParser] = {}
        self._format_map: Dict[str, str] = {}

    def register(self, parser: DocumentParser) -> None:
        name = type(parser).__name__
        self._parsers[name] = parser
        for fmt in parser.supported_formats():
            self._format_map[fmt.lower()] = name
        logger.info(f"Registered parser {name} for formats: {parser.supported_formats()}")

    def get_parser(self, format: str) -> Optional[DocumentParser]:
        fmt = format.lower().lstrip(".")
        parser_name = self._format_map.get(fmt)
        if parser_name:
            return self._parsers[parser_name]
        return None

    def list_formats(self) -> List[str]:
        return sorted(self._format_map.keys())

    def list_parsers(self) -> List[str]:
        return sorted(self._parsers.keys())


parser_registry = ParserRegistry()
```

- [ ] **Step 5: 编写 `__init__.py`**

写文件 `app/services/document/__init__.py`：

```python
from app.services.document.base import DocumentParser, ParseOptions, ParseResult, ParseFormat
from app.services.document.registry import parser_registry
from app.services.document.config import DocumentParserConfig

__all__ = [
    "DocumentParser",
    "ParseOptions",
    "ParseResult",
    "ParseFormat",
    "parser_registry",
    "DocumentParserConfig",
]
```

- [ ] **Step 6: 验证基础模块可导入**

运行：`python -c "from app.services.document import DocumentParser, parser_registry; print('OK')"`
预期：`OK`

- [ ] **Step 7: Commit**

```bash
git add app/services/document/__init__.py app/services/document/base.py app/services/document/config.py app/services/document/registry.py
git commit -m "feat(document): add parser base classes, registry, and config"
```

---

### Task 1.2: 实现 PDF 解析器

**Files:**
- Create: `app/services/document/providers/__init__.py`
- Create: `app/services/document/providers/pdf_parser.py`

- [ ] **Step 1: 编写 providers `__init__.py`**

写文件 `app/services/document/providers/__init__.py`：

```python
from app.services.document.providers.pdf_parser import PDFParser
from app.services.document.providers.word_parser import WordParser
from app.services.document.providers.excel_parser import ExcelParser
from app.services.document.providers.image_parser import ImageParser
from app.services.document.providers.text_parser import TextParser

__all__ = ["PDFParser", "WordParser", "ExcelParser", "ImageParser", "TextParser"]
```

- [ ] **Step 2: 编写 `pdf_parser.py`**

写文件 `app/services/document/providers/pdf_parser.py`：

```python
import os
from typing import List, Optional
from app.services.document.base import DocumentParser, ParseOptions, ParseResult
from app.core.logger import logger


class PDFParser(DocumentParser):
    def supported_formats(self) -> List[str]:
        return ["pdf"]

    async def parse(self, file_path: str, options: Optional[ParseOptions] = None) -> ParseResult:
        opts = options or ParseOptions()
        try:
            text = await self._extract_with_pymupdf(file_path, opts)
            metadata = await self.extract_metadata(file_path)
            return ParseResult(
                success=True,
                format="pdf",
                text=text,
                metadata=metadata,
                pages=metadata.get("pages", len(text.split("\f")) if "\f" in text else 1),
            )
        except Exception as e:
            logger.error(f"PDF parse failed: {file_path} - {e}")
            try:
                text = await self._extract_with_pdfplumber(file_path)
                return ParseResult(success=True, format="pdf", text=text, pages=1)
            except Exception as fallback_e:
                return ParseResult(
                    success=False, format="pdf", text="",
                    error=f"PDF parse error: {e}, fallback error: {fallback_e}"
                )

    async def extract_text(self, file_path: str) -> str:
        result = await self.parse(file_path)
        return result.text if result.success else ""

    async def extract_metadata(self, file_path: str) -> dict:
        metadata = {"filename": os.path.basename(file_path), "size": os.path.getsize(file_path)}
        try:
            import fitz
            doc = fitz.open(file_path)
            metadata["pages"] = len(doc)
            doc_meta = doc.metadata
            if doc_meta:
                metadata["title"] = doc_meta.get("title", "")
                metadata["author"] = doc_meta.get("author", "")
                metadata["subject"] = doc_meta.get("subject", "")
            doc.close()
        except ImportError:
            metadata["pages"] = 0
        return metadata

    async def _extract_with_pymupdf(self, file_path: str, options: ParseOptions) -> str:
        import fitz
        doc = fitz.open(file_path)
        pages = []
        max_pages = options.max_pages or len(doc)
        for i, page in enumerate(doc):
            if i >= max_pages:
                break
            text = page.get_text()
            if text.strip():
                pages.append(text)
        doc.close()
        return "\n\n".join(pages)

    async def _extract_with_pdfplumber(self, file_path: str) -> str:
        import pdfplumber
        pages = []
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    pages.append(text)
        return "\n\n".join(pages)
```

- [ ] **Step 3: 注册并验证**

临时脚本验证（不提交）：
```python
from app.services.document import parser_registry
from app.services.document.providers import PDFParser
parser_registry.register(PDFParser())
parser = parser_registry.get_parser("pdf")
assert parser is not None
print(f"PDF parser registered. Supported: {parser_registry.list_formats()}")
```

- [ ] **Step 4: Commit**

```bash
git add app/services/document/providers/__init__.py app/services/document/providers/pdf_parser.py
git commit -m "feat(document): implement PDF parser with PyMuPDF + pdfplumber fallback"
```

---

### Task 1.3: 实现 Word / Excel / Image / Text 解析器

**Files:**
- Create: `app/services/document/providers/word_parser.py`
- Create: `app/services/document/providers/excel_parser.py`
- Create: `app/services/document/providers/image_parser.py`
- Create: `app/services/document/providers/text_parser.py`

- [ ] **Step 1: 编写 `word_parser.py`**

写文件 `app/services/document/providers/word_parser.py`：

```python
import os
from typing import List, Optional
from app.services.document.base import DocumentParser, ParseOptions, ParseResult
from app.core.logger import logger


class WordParser(DocumentParser):
    def supported_formats(self) -> List[str]:
        return ["docx", "doc"]

    async def parse(self, file_path: str, options: Optional[ParseOptions] = None) -> ParseResult:
        try:
            text = await self.extract_text(file_path)
            metadata = await self.extract_metadata(file_path)
            tables = await self._extract_tables(file_path)
            return ParseResult(
                success=True, format="docx", text=text,
                metadata=metadata, tables=tables, pages=1,
            )
        except Exception as e:
            logger.error(f"Word parse failed: {file_path} - {e}")
            return ParseResult(success=False, format="docx", text="", error=str(e))

    async def extract_text(self, file_path: str) -> str:
        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".docx":
            from docx import Document
            doc = Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            return "\n".join(paragraphs)
        elif ext == ".doc":
            try:
                import subprocess
                import tempfile
                with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
                    tmp_path = tmp.name
                subprocess.run(
                    ["libreoffice", "--headless", "--convert-to", "docx", "--outdir",
                     os.path.dirname(tmp_path), file_path],
                    check=True, capture_output=True, timeout=60,
                )
                from docx import Document
                doc = Document(tmp_path)
                text = "\n".join([p.text for p in doc.paragraphs if p.text.strip()])
                os.unlink(tmp_path)
                return text
            except Exception:
                return ""

    async def _extract_tables(self, file_path: str) -> list:
        try:
            from docx import Document
            doc = Document(file_path)
            tables = []
            for table in doc.tables:
                rows = [[cell.text for cell in row.cells] for row in table.rows]
                tables.append({"rows": len(table.rows), "columns": len(table.columns), "data": rows})
            return tables
        except Exception:
            return []

    async def extract_metadata(self, file_path: str) -> dict:
        metadata = {"filename": os.path.basename(file_path), "size": os.path.getsize(file_path)}
        try:
            from docx import Document
            doc = Document(file_path)
            props = doc.core_properties
            metadata["title"] = props.title or ""
            metadata["author"] = props.author or ""
            metadata["created"] = str(props.created) if props.created else ""
        except Exception:
            pass
        return metadata
```

- [ ] **Step 2: 编写 `excel_parser.py`**

写文件 `app/services/document/providers/excel_parser.py`：

```python
import os
from typing import List, Optional
from app.services.document.base import DocumentParser, ParseOptions, ParseResult
from app.core.logger import logger


class ExcelParser(DocumentParser):
    def supported_formats(self) -> List[str]:
        return ["xlsx", "xls"]

    async def parse(self, file_path: str, options: Optional[ParseOptions] = None) -> ParseResult:
        try:
            text = await self.extract_text(file_path)
            metadata = await self.extract_metadata(file_path)
            tables = await self._extract_all_sheets(file_path)
            return ParseResult(
                success=True, format="xlsx", text=text,
                metadata=metadata, tables=tables, pages=len(tables),
            )
        except Exception as e:
            logger.error(f"Excel parse failed: {file_path} - {e}")
            return ParseResult(success=False, format="xlsx", text="", error=str(e))

    async def extract_text(self, file_path: str) -> str:
        import openpyxl
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        texts = []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            sheet_text = []
            for row in ws.iter_rows(values_only=True):
                row_text = "\t".join(str(cell) if cell is not None else "" for cell in row)
                if row_text.strip():
                    sheet_text.append(row_text)
            if sheet_text:
                texts.append(f"[Sheet: {sheet_name}]\n" + "\n".join(sheet_text))
        wb.close()
        return "\n\n".join(texts)

    async def _extract_all_sheets(self, file_path: str) -> list:
        import openpyxl
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        tables = []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = []
            for row in ws.iter_rows(values_only=True):
                rows.append([str(cell) if cell is not None else "" for cell in row])
            if rows:
                tables.append({"sheet": sheet_name, "rows": len(rows), "data": rows})
        wb.close()
        return tables

    async def extract_metadata(self, file_path: str) -> dict:
        metadata = {"filename": os.path.basename(file_path), "size": os.path.getsize(file_path)}
        try:
            import openpyxl
            wb = openpyxl.load_workbook(file_path, read_only=True)
            metadata["sheets"] = wb.sheetnames
            wb.close()
        except Exception:
            pass
        return metadata
```

- [ ] **Step 3: 编写 `image_parser.py`**

写文件 `app/services/document/providers/image_parser.py`：

```python
import os
from typing import List, Optional
from app.services.document.base import DocumentParser, ParseOptions, ParseResult
from app.core.logger import logger


class ImageParser(DocumentParser):
    def supported_formats(self) -> List[str]:
        return ["png", "jpg", "jpeg", "tiff", "tif", "bmp"]

    async def parse(self, file_path: str, options: Optional[ParseOptions] = None) -> ParseResult:
        opts = options or ParseOptions()
        try:
            text = await self._ocr_extract(file_path, opts)
            metadata = await self.extract_metadata(file_path)
            return ParseResult(
                success=True, format="image", text=text,
                metadata=metadata, pages=1,
            )
        except Exception as e:
            logger.error(f"Image parse failed: {file_path} - {e}")
            return ParseResult(success=False, format="image", text="", error=str(e))

    async def extract_text(self, file_path: str) -> str:
        return await self._ocr_extract(file_path, ParseOptions(ocr_enabled=True))

    async def _ocr_extract(self, file_path: str, options: ParseOptions) -> str:
        try:
            from app.services.ocr_service import ocr_service
            result = await ocr_service.extract_text(file_path)
            return result or ""
        except ImportError:
            pass
        try:
            import pytesseract
            from PIL import Image
            img = Image.open(file_path)
            lang = options.ocr_language if options.ocr_language else "chi_sim+eng"
            return pytesseract.image_to_string(img, lang=lang)
        except ImportError:
            logger.warning("No OCR engine available, returning empty text for image")
            return ""

    async def extract_metadata(self, file_path: str) -> dict:
        metadata = {"filename": os.path.basename(file_path), "size": os.path.getsize(file_path)}
        try:
            from PIL import Image
            with Image.open(file_path) as img:
                metadata["width"] = img.width
                metadata["height"] = img.height
                metadata["format"] = img.format
        except Exception:
            pass
        return metadata
```

- [ ] **Step 4: 编写 `text_parser.py`**

写文件 `app/services/document/providers/text_parser.py`：

```python
import os
from typing import List, Optional
from app.services.document.base import DocumentParser, ParseOptions, ParseResult
from app.core.logger import logger


class TextParser(DocumentParser):
    _encodings = ["utf-8", "gbk", "gb2312", "gb18030", "latin-1"]

    def supported_formats(self) -> List[str]:
        return ["txt", "csv", "md", "json", "xml", "html", "log"]

    async def parse(self, file_path: str, options: Optional[ParseOptions] = None) -> ParseResult:
        try:
            text = await self.extract_text(file_path)
            metadata = await self.extract_metadata(file_path)
            return ParseResult(
                success=True, format="text", text=text,
                metadata=metadata, pages=1,
            )
        except Exception as e:
            logger.error(f"Text parse failed: {file_path} - {e}")
            return ParseResult(success=False, format="text", text="", error=str(e))

    async def extract_text(self, file_path: str) -> str:
        for encoding in self._encodings:
            try:
                with open(file_path, "r", encoding=encoding) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Unable to decode file with any known encoding: {file_path}")

    async def extract_metadata(self, file_path: str) -> dict:
        ext = os.path.splitext(file_path)[1].lower()
        return {
            "filename": os.path.basename(file_path),
            "size": os.path.getsize(file_path),
            "extension": ext,
        }
```

- [ ] **Step 5: 验证所有解析器正确导入**

```bash
python -c "from app.services.document.providers import PDFParser, WordParser, ExcelParser, ImageParser, TextParser; print('All parsers OK')"
```

- [ ] **Step 6: Commit**

```bash
git add app/services/document/providers/word_parser.py app/services/document/providers/excel_parser.py app/services/document/providers/image_parser.py app/services/document/providers/text_parser.py
git commit -m "feat(document): implement Word, Excel, Image, Text parsers"
```

---

### Task 1.4: 实现 DocumentManager 统一调度

**Files:**
- Create: `app/services/document/manager.py`

- [ ] **Step 1: 编写 `manager.py`**

写文件 `app/services/document/manager.py`：

```python
import os
from typing import List, Optional
from app.services.document.base import DocumentParser, ParseOptions, ParseResult
from app.services.document.registry import parser_registry
from app.core.logger import logger


class DocumentManager:
    def __init__(self):
        self._ensure_providers_registered()

    def _ensure_providers_registered(self):
        from app.services.document.providers import (
            PDFParser, WordParser, ExcelParser, ImageParser, TextParser,
        )
        for parser_cls in [PDFParser, WordParser, ExcelParser, ImageParser, TextParser]:
            try:
                parser_registry.register(parser_cls())
            except Exception as e:
                logger.warning(f"Failed to register {parser_cls.__name__}: {e}")

    async def parse(self, file_path: str, options: Optional[ParseOptions] = None) -> ParseResult:
        ext = os.path.splitext(file_path)[1].lower()
        parser = parser_registry.get_parser(ext)
        if not parser:
            return ParseResult(
                success=False, format=ext, text="",
                error=f"No parser available for format: {ext}"
            )
        logger.info(f"Parsing {file_path} with {type(parser).__name__}")
        return await parser.parse(file_path, options)

    async def parse_batch(self, file_paths: List[str], options: Optional[ParseOptions] = None) -> List[ParseResult]:
        results = []
        for path in file_paths:
            result = await self.parse(path, options)
            results.append(result)
        return results

    async def extract_text(self, file_path: str) -> str:
        ext = os.path.splitext(file_path)[1].lower()
        parser = parser_registry.get_parser(ext)
        if parser:
            return await parser.extract_text(file_path)
        raise ValueError(f"No parser for format: {ext}")

    def supported_formats(self) -> List[str]:
        return parser_registry.list_formats()


document_manager = DocumentManager()
```

- [ ] **Step 2: 验证 DocumentManager**

```bash
python -c "from app.services.document.manager import document_manager; print(f'Supported: {document_manager.supported_formats()}')"
```

- [ ] **Step 3: Commit**

```bash
git add app/services/document/manager.py
git commit -m "feat(document): implement DocumentManager for unified parsing"
```

---

### Task 1.5: 适配旧 document_tasks.py 使用新引擎

**Files:**
- Modify: `app/tasks/document_tasks.py`

- [ ] **Step 1: 读取原文件**

```bash
python -c "import app.tasks.document_tasks; print('file accessible')"
```

- [ ] **Step 2: 更新 `document_tasks.py` 替换 TODO 占位**

将 `app/tasks/document_tasks.py` 中原有的 `# TODO: 实现文档加载`、`# TODO: 实现文档解析`、`# TODO: 实现文本提取`、`# TODO: 实现结果保存` 等 5 处 TODO 替换为对 `DocumentManager` 的调用：

```python
from app.services.document.manager import document_manager
from app.services.document.base import ParseOptions

async def process_document(file_path: str) -> dict:
    """使用新的 DocumentManager 处理文档"""
    result = await document_manager.parse(file_path)
    if not result.success:
        raise ValueError(f"Document parse failed: {result.error}")
    return {
        "text": result.text,
        "metadata": result.metadata,
        "tables": result.tables,
        "format": result.format,
    }
```

- [ ] **Step 3: 验证适配后导入正常**

```bash
python -c "from app.tasks.document_tasks import process_document; print('adapter OK')"
```

- [ ] **Step 4: Commit**

```bash
git add app/tasks/document_tasks.py
git commit -m "feat(document): integrate DocumentManager into document_tasks, remove TODO placeholders"
```

---

---

## Chunk 2: Layer 1 — Embedding 服务

### Task 2.1: 创建 Embedding 服务基础设施

**Files:**
- Create: `app/services/embedding/__init__.py`
- Create: `app/services/embedding/base.py`
- Create: `app/services/embedding/config.py`
- Create: `app/services/embedding/registry.py`

- [ ] **Step 1: 创建目录结构**

```bash
mkdir -p app/services/embedding/providers
```

- [ ] **Step 2: 编写 `base.py`**

写文件 `app/services/embedding/base.py`：

```python
from abc import ABC, abstractmethod
from typing import List
import numpy as np


class EmbeddingProvider(ABC):
    @abstractmethod
    async def embed(self, texts: List[str]) -> List[List[float]]:
        ...

    @abstractmethod
    async def embed_query(self, query: str) -> List[float]:
        ...

    @property
    @abstractmethod
    def dimension(self) -> int:
        ...

    @property
    @abstractmethod
    def model_name(self) -> str:
        ...


class EmbeddingCache:
    def __init__(self, max_size: int = 10000):
        self._cache = {}
        self._max_size = max_size

    def get(self, key: str):
        return self._cache.get(key)

    def set(self, key: str, value: List[float]):
        if len(self._cache) >= self._max_size:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = value

    def has(self, key: str) -> bool:
        return key in self._cache

    def clear(self):
        self._cache.clear()
```

- [ ] **Step 3: 编写 `config.py`**

写文件 `app/services/embedding/config.py`：

```python
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class EmbeddingConfig:
    provider: str = "sentence_transformer"
    model_name: str = "BAAI/bge-small-zh-v1.5"
    cache_size: int = 10000
    batch_size: int = 32
    device: str = "cpu"
    ollama_host: Optional[str] = None
    ollama_model: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None
    openai_model: Optional[str] = None
    normalize: bool = True
```

- [ ] **Step 4: 编写 `registry.py`**

写文件 `app/services/embedding/registry.py`：

```python
from typing import Dict
from app.services.embedding.base import EmbeddingProvider
from app.core.logger import logger


class EmbeddingRegistry:
    def __init__(self):
        self._providers: Dict[str, EmbeddingProvider] = {}

    def register(self, name: str, provider: EmbeddingProvider) -> None:
        self._providers[name] = provider
        logger.info(f"Registered embedding provider: {name} (dim={provider.dimension})")

    def get(self, name: str) -> EmbeddingProvider:
        provider = self._providers.get(name)
        if not provider:
            raise KeyError(f"Embedding provider not found: {name}. Available: {list(self._providers.keys())}")
        return provider

    def list_providers(self):
        return list(self._providers.keys())


embedding_registry = EmbeddingRegistry()
```

- [ ] **Step 5: 编写 `__init__.py`**

写文件 `app/services/embedding/__init__.py`：

```python
from app.services.embedding.base import EmbeddingProvider, EmbeddingCache
from app.services.embedding.registry import embedding_registry
from app.services.embedding.config import EmbeddingConfig

__all__ = ["EmbeddingProvider", "EmbeddingCache", "embedding_registry", "EmbeddingConfig"]
```

- [ ] **Step 6: Commit**

```bash
git add app/services/embedding/
git commit -m "feat(embedding): add base classes, registry, and config"
```

---

### Task 2.2: 实现 Sentence-Transformers / Ollama / OpenAI Provider

**Files:**
- Create: `app/services/embedding/providers/__init__.py`
- Create: `app/services/embedding/providers/sentence_transformer.py`
- Create: `app/services/embedding/providers/ollama_provider.py`
- Create: `app/services/embedding/providers/openai_provider.py`
- Create: `app/services/embedding/providers/mock_provider.py`

- [ ] **Step 1: 编写 providers `__init__.py`**

写文件 `app/services/embedding/providers/__init__.py`：

```python
from app.services.embedding.providers.sentence_transformer import SentenceTransformerProvider
from app.services.embedding.providers.ollama_provider import OllamaProvider
from app.services.embedding.providers.openai_provider import OpenAIProvider
from app.services.embedding.providers.mock_provider import MockProvider

__all__ = ["SentenceTransformerProvider", "OllamaProvider", "OpenAIProvider", "MockProvider"]
```

- [ ] **Step 2: 编写 `sentence_transformer.py`**

写文件 `app/services/embedding/providers/sentence_transformer.py`：

```python
from typing import List
import numpy as np
from app.services.embedding.base import EmbeddingProvider


class SentenceTransformerProvider(EmbeddingProvider):
    def __init__(self, model_name: str = "BAAI/bge-small-zh-v1.5", device: str = "cpu"):
        self._model_name = model_name
        self._model = None
        self._device = device

    def _ensure_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self._model_name, device=self._device)

    @property
    def dimension(self) -> int:
        self._ensure_model()
        return self._model.get_sentence_embedding_dimension()

    @property
    def model_name(self) -> str:
        return self._model_name

    async def embed(self, texts: List[str]) -> List[List[float]]:
        self._ensure_model()
        embeddings = self._model.encode(texts, normalize_embeddings=True)
        return embeddings.tolist()

    async def embed_query(self, query: str) -> List[float]:
        self._ensure_model()
        embedding = self._model.encode(query, normalize_embeddings=True)
        return embedding.tolist()
```

- [ ] **Step 3: 编写 `ollama_provider.py`**

写文件 `app/services/embedding/providers/ollama_provider.py`：

```python
from typing import List
import httpx
from app.services.embedding.base import EmbeddingProvider
from app.core.logger import logger


class OllamaProvider(EmbeddingProvider):
    def __init__(self, host: str = "http://localhost:11434", model: str = "qwen3:8b"):
        self._host = host.rstrip("/")
        self._model_name = model

    @property
    def dimension(self) -> int:
        return 4096

    @property
    def model_name(self) -> str:
        return self._model_name

    async def embed(self, texts: List[str]) -> List[List[float]]:
        embeddings = []
        async with httpx.AsyncClient(timeout=120) as client:
            for text in texts:
                resp = await client.post(
                    f"{self._host}/api/embeddings",
                    json={"model": self._model_name, "prompt": text},
                )
                resp.raise_for_status()
                embeddings.append(resp.json()["embedding"])
        return embeddings

    async def embed_query(self, query: str) -> List[float]:
        embeddings = await self.embed([query])
        return embeddings[0]
```

- [ ] **Step 4: 编写 `openai_provider.py`**

写文件 `app/services/embedding/providers/openai_provider.py`：

```python
from typing import List, Optional
from app.services.embedding.base import EmbeddingProvider
from app.core.logger import logger


class OpenAIProvider(EmbeddingProvider):
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: str = "text-embedding-ada-002",
    ):
        self._api_key = api_key
        self._base_url = base_url
        self._model_name = model
        self._client = None

    def _ensure_client(self):
        if self._client is None:
            from openai import AsyncOpenAI
            kwargs = {}
            if self._api_key:
                kwargs["api_key"] = self._api_key
            if self._base_url:
                kwargs["base_url"] = self._base_url
            self._client = AsyncOpenAI(**kwargs)

    @property
    def dimension(self) -> int:
        dims = {"text-embedding-ada-002": 1536, "text-embedding-3-small": 1536, "text-embedding-3-large": 3072}
        return dims.get(self._model_name, 1536)

    @property
    def model_name(self) -> str:
        return self._model_name

    async def embed(self, texts: List[str]) -> List[List[float]]:
        self._ensure_client()
        resp = await self._client.embeddings.create(input=texts, model=self._model_name)
        return [item.embedding for item in resp.data]

    async def embed_query(self, query: str) -> List[float]:
        embeddings = await self.embed([query])
        return embeddings[0]
```

- [ ] **Step 5: 编写 `mock_provider.py`**

写文件 `app/services/embedding/providers/mock_provider.py`：

```python
import hashlib
from typing import List
from app.services.embedding.base import EmbeddingProvider


class MockProvider(EmbeddingProvider):
    def __init__(self, dimension: int = 384):
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def model_name(self) -> str:
        return "mock"

    async def embed(self, texts: List[str]) -> List[List[float]]:
        return [self._text_to_vector(t) for t in texts]

    async def embed_query(self, query: str) -> List[float]:
        return self._text_to_vector(query)

    def _text_to_vector(self, text: str) -> List[float]:
        h = hashlib.sha256(text.encode()).digest()
        vec = []
        for i in range(self._dimension):
            val = h[i % len(h)] / 255.0
            vec.append(val * 2 - 1)
        norm = sum(v * v for v in vec) ** 0.5
        return [v / norm for v in vec] if norm > 0 else vec
```

- [ ] **Step 6: 验证所有 Provider**

```bash
python -c "from app.services.embedding.providers import MockProvider; p = MockProvider(384); import asyncio; v = asyncio.run(p.embed_query('hello')); print(f'dim={p.dimension}, len={len(v)}')"
```

- [ ] **Step 7: Commit**

```bash
git add app/services/embedding/providers/
git commit -m "feat(embedding): implement SentenceTransformer, Ollama, OpenAI, and Mock providers"
```

---

### Task 2.3: 实现 EmbeddingService 统一入口

**Files:**
- Create: `app/services/embedding/service.py`

- [ ] **Step 1: 编写 `service.py`**

写文件 `app/services/embedding/service.py`：

```python
from typing import List, Optional
import numpy as np
from app.services.embedding.base import EmbeddingProvider, EmbeddingCache
from app.services.embedding.registry import embedding_registry
from app.core.logger import logger


class EmbeddingService:
    def __init__(self, provider: EmbeddingProvider, cache_size: int = 10000):
        self._provider = provider
        self._cache = EmbeddingCache(max_size=cache_size)

    @property
    def dimension(self) -> int:
        return self._provider.dimension

    @property
    def model_name(self) -> str:
        return self._provider.model_name

    async def embed_documents(self, texts: List[str]) -> np.ndarray:
        uncached = []
        uncached_indices = []
        vectors = [None] * len(texts)
        for i, text in enumerate(texts):
            cached = self._cache.get(text)
            if cached is not None:
                vectors[i] = cached
            else:
                uncached.append(text)
                uncached_indices.append(i)
        if uncached:
            results = await self._provider.embed(uncached)
            for idx, vec in zip(uncached_indices, results):
                vectors[idx] = vec
                self._cache.set(uncached[uncached_indices.index(idx)], vec)
        return np.array(vectors, dtype=np.float32)

    async def embed_query(self, query: str) -> np.ndarray:
        cached = self._cache.get(query)
        if cached is not None:
            return np.array(cached, dtype=np.float32)
        vec = await self._provider.embed_query(query)
        self._cache.set(query, vec)
        return np.array(vec, dtype=np.float32)

    async def similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))

    async def batch_similarity(self, query: np.ndarray, documents: np.ndarray) -> np.ndarray:
        query_norm = query / np.linalg.norm(query)
        docs_norm = documents / np.linalg.norm(documents, axis=1, keepdims=True)
        return np.dot(docs_norm, query_norm)

    def clear_cache(self):
        self._cache.clear()

    @classmethod
    def from_config(cls, provider_name: str = "sentence_transformer", **kwargs):
        provider = embedding_registry.get(provider_name)
        return cls(provider, cache_size=kwargs.get("cache_size", 10000))


default_embedding_service: Optional[EmbeddingService] = None


async def get_embedding_service() -> EmbeddingService:
    global default_embedding_service
    if default_embedding_service is None:
        from app.services.embedding.config import EmbeddingConfig
        config = EmbeddingConfig()
        provider = embedding_registry.get(config.provider)
        default_embedding_service = EmbeddingService(provider, cache_size=config.cache_size)
        logger.info(f"EmbeddingService initialized: {provider.model_name}, dim={provider.dimension}")
    return default_embedding_service
```

- [ ] **Step 2: 验证 EmbeddingService（使用 MockProvider）**

```bash
python -c "
from app.services.embedding.providers import MockProvider
from app.services.embedding.service import EmbeddingService
svc = EmbeddingService(MockProvider(384))
import asyncio
async def test():
    docs = await svc.embed_documents(['hello', 'world'])
    q = await svc.embed_query('hello')
    sim = await svc.similarity(q, docs[0])
    print(f'dim={svc.dimension}, docs={docs.shape}, sim={sim:.4f}')
asyncio.run(test())
"
```

- [ ] **Step 3: Commit**

```bash
git add app/services/embedding/service.py
git commit -m "feat(embedding): implement EmbeddingService with caching and similarity"
```

---

### Task 2.4: 适配旧 evidence_service.py 使用新 EmbeddingService

**Files:**
- Modify: `app/services/evidence_service.py`

- [ ] **Step 1: 更新 `evidence_service.py`**

将 `evidence_service.py` 中 3 处 TODO（初始化 embedding 生成器、使用实际 embedding 模型、从数据库获取实际 embedding）替换为 `EmbeddingService` 调用：

```python
from app.services.embedding.service import get_embedding_service

async def _init_embedding_service(self):
    self._embedding_service = await get_embedding_service()

async def _generate_embeddings(self, texts: List[str]):
    svc = await get_embedding_service()
    return await svc.embed_documents(texts)

async def _get_stored_embeddings(self, doc_ids: List[str]):
    svc = await get_embedding_service()
    # 从数据库获取文本后向量化
    texts = await self._fetch_texts_by_ids(doc_ids)
    return await svc.embed_documents(texts)
```

- [ ] **Step 2: Commit**

```bash
git add app/services/evidence_service.py
git commit -m "feat(embedding): integrate EmbeddingService into evidence_service"
```

---

---

## Chunk 3: Layer 1 — 实体提取器 + 完成 Layer 1

### Task 3.1: 创建实体提取器基础设施

**Files:**
- Create: `app/services/extraction/__init__.py`
- Create: `app/services/extraction/base.py`
- Create: `app/services/extraction/config.py`
- Create: `app/services/extraction/pipeline.py`
- Create: `app/services/extraction/merger.py`

- [ ] **Step 1: 创建目录**

```bash
mkdir -p app/services/extraction/extractors
```

- [ ] **Step 2: 编写 `base.py`**

写文件 `app/services/extraction/base.py`：

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum


class EntityType(str, Enum):
    REGULATION_ARTICLE = "regulation_article"
    AMOUNT = "amount"
    DATE = "date"
    PERSON = "person"
    ORGANIZATION = "organization"
    VIOLATION = "violation"
    LEGAL_BASIS = "legal_basis"
    EVIDENCE = "evidence"
    RISK_LEVEL = "risk_level"
    OTHER = "other"


@dataclass
class Entity:
    text: str
    entity_type: EntityType
    start: int = 0
    end: int = 0
    confidence: float = 1.0
    source: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExtractionContext:
    document_type: str = ""
    audit_scope: str = ""
    hint_types: Optional[List[EntityType]] = None
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExtractionResult:
    entities: List[Entity]
    source_breakdown: Dict[str, int] = field(default_factory=dict)
    text_length: int = 0
    duration_ms: float = 0.0


class EntityExtractor(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> List[Entity]:
        ...
```

- [ ] **Step 3: 编写 `pipeline.py`**

写文件 `app/services/extraction/pipeline.py`：

```python
import time
from typing import List, Optional
from app.services.extraction.base import EntityExtractor, Entity, ExtractionContext, ExtractionResult
from app.services.extraction.merger import EntityMerger
from app.core.logger import logger


class ExtractionPipeline:
    def __init__(self, extractors: Optional[List[EntityExtractor]] = None, merger: Optional[EntityMerger] = None):
        self._extractors = extractors or []
        self._merger = merger or EntityMerger()

    def add_extractor(self, extractor: EntityExtractor):
        self._extractors.append(extractor)
        logger.info(f"Added extractor: {extractor.name}")

    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> ExtractionResult:
        ctx = context or ExtractionContext()
        start = time.time()
        all_entities: List[Entity] = []
        source_breakdown = {}
        for extractor in self._extractors:
            try:
                entities = await extractor.extract(text, ctx)
                all_entities.extend(entities)
                source_breakdown[extractor.name] = len(entities)
                logger.debug(f"Extractor '{extractor.name}' found {len(entities)} entities")
            except Exception as e:
                logger.error(f"Extractor '{extractor.name}' failed: {e}")
                source_breakdown[extractor.name] = 0
        merged = self._merger.merge(all_entities)
        duration = (time.time() - start) * 1000
        return ExtractionResult(
            entities=merged,
            source_breakdown=source_breakdown,
            text_length=len(text),
            duration_ms=duration,
        )
```

- [ ] **Step 4: 编写 `merger.py`**

写文件 `app/services/extraction/merger.py`：

```python
from typing import List
from app.services.extraction.base import Entity


class EntityMerger:
    def __init__(self, overlap_threshold: float = 0.5):
        self._overlap_threshold = overlap_threshold

    def merge(self, entities: List[Entity]) -> List[Entity]:
        if not entities:
            return []
        deduped = self._deduplicate_by_position(entities)
        sorted_entities = sorted(deduped, key=lambda e: (e.start, -e.confidence))
        return sorted_entities

    def _deduplicate_by_position(self, entities: List[Entity]) -> List[Entity]:
        groups = {}
        for entity in entities:
            key = f"{entity.start}-{entity.end}"
            if key not in groups or entity.confidence > groups[key].confidence:
                groups[key] = entity
        return list(groups.values())

    def _overlap(self, a: Entity, b: Entity) -> float:
        if a.end <= b.start or b.end <= a.start:
            return 0.0
        overlap_len = min(a.end, b.end) - max(a.start, b.start)
        total_len = max(a.end, b.end) - min(a.start, b.start)
        return overlap_len / total_len if total_len > 0 else 0.0
```

- [ ] **Step 5: 编写 `config.py` + `__init__.py`**

写文件 `app/services/extraction/config.py`：

```python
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
```

写文件 `app/services/extraction/__init__.py`：

```python
from app.services.extraction.base import EntityExtractor, Entity, EntityType, ExtractionContext, ExtractionResult
from app.services.extraction.pipeline import ExtractionPipeline
from app.services.extraction.merger import EntityMerger
from app.services.extraction.config import ExtractionConfig

__all__ = [
    "EntityExtractor", "Entity", "EntityType", "ExtractionContext", "ExtractionResult",
    "ExtractionPipeline", "EntityMerger", "ExtractionConfig",
]
```

- [ ] **Step 6: Commit**

```bash
git add app/services/extraction/
git commit -m "feat(extraction): add entity extraction base, pipeline, merger, and config"
```

---

### Task 3.2: 实现 4 种提取器

**Files:**
- Create: `app/services/extraction/extractors/__init__.py`
- Create: `app/services/extraction/extractors/llm_extractor.py`
- Create: `app/services/extraction/extractors/regex_extractor.py`
- Create: `app/services/extraction/extractors/ner_extractor.py`
- Create: `app/services/extraction/extractors/keyword_extractor.py`

- [ ] **Step 1: 编写 extractors `__init__.py`**

写文件 `app/services/extraction/extractors/__init__.py`：

```python
from app.services.extraction.extractors.llm_extractor import LLMExtractor
from app.services.extraction.extractors.regex_extractor import RegexExtractor
from app.services.extraction.extractors.ner_extractor import NERExtractor
from app.services.extraction.extractors.keyword_extractor import KeywordExtractor

__all__ = ["LLMExtractor", "RegexExtractor", "NERExtractor", "KeywordExtractor"]
```

- [ ] **Step 2: 编写 `regex_extractor.py`（审计专用正则）**

写文件 `app/services/extraction/extractors/regex_extractor.py`：

```python
import re
from typing import List, Optional
from app.services.extraction.base import EntityExtractor, Entity, EntityType, ExtractionContext


class RegexExtractor(EntityExtractor):
    _patterns = [
        (EntityType.AMOUNT, r'(?:金额|价款|金额为|涉资|涉案金额|合同金额)[：:]?\s*([\d,]+(?:\.\d{1,2})?\s*(?:万元|亿元|元|美元|欧元|港币)?)'),
        (EntityType.AMOUNT, r'([\d,]+(?:\.\d{1,2})?\s*(?:万元|亿元|元))'),
        (EntityType.DATE, r'(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日号]?)'),
        (EntityType.REGULATION_ARTICLE, r'(第[一二三四五六七八九十百千\d]+[条章节款])'),
        (EntityType.REGULATION_ARTICLE, r'(《[^》]+》)'),
        (EntityType.RISK_LEVEL, r'(高风险|中风险|低风险|重大风险|一般风险)'),
        (EntityType.LEGAL_BASIS, r'(依据|根据|按照|参照)(《[^》]+》第[^条]+条)'),
        (EntityType.VIOLATION, r'(违规|违法|违纪|违反|不合规|不符合|未按规定|擅自)'),
    ]

    @property
    def name(self) -> str:
        return "regex"

    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> List[Entity]:
        entities = []
        for entity_type, pattern in self._patterns:
            for match in re.finditer(pattern, text):
                entities.append(Entity(
                    text=match.group(0),
                    entity_type=entity_type,
                    start=match.start(),
                    end=match.end(),
                    confidence=0.85,
                    source="regex",
                ))
        return entities
```

- [ ] **Step 3: 编写 `keyword_extractor.py`**

写文件 `app/services/extraction/extractors/keyword_extractor.py`：

```python
from typing import List, Optional
from collections import Counter
from app.services.extraction.base import EntityExtractor, Entity, EntityType, ExtractionContext


class KeywordExtractor(EntityExtractor):
    _audit_keywords = {
        EntityType.VIOLATION: ["违规", "违法", "不合规", "虚列", "挪用", "贪污", "受贿", "侵占", "私设", "小金库", "账外", "白条", "坐支"],
        EntityType.EVIDENCE: ["证据", "凭证", "发票", "合同", "协议", "验收单", "签收单", "对账单", "询证函"],
        EntityType.RISK_LEVEL: ["高风险", "重大", "严重", "重点关注", "疑似"],
    }

    @property
    def name(self) -> str:
        return "keyword"

    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> List[Entity]:
        entities = []
        for entity_type, keywords in self._audit_keywords.items():
            for kw in keywords:
                idx = 0
                while True:
                    idx = text.find(kw, idx)
                    if idx == -1:
                        break
                    entities.append(Entity(
                        text=kw,
                        entity_type=entity_type,
                        start=idx,
                        end=idx + len(kw),
                        confidence=0.7,
                        source="keyword",
                    ))
                    idx += 1
        return entities
```

- [ ] **Step 4: 编写 `ner_extractor.py`（集成现有 audit_ner）**

写文件 `app/services/extraction/extractors/ner_extractor.py`：

```python
from typing import List, Optional
from app.services.extraction.base import EntityExtractor, Entity, EntityType, ExtractionContext
from app.core.logger import logger


class NERExtractor(EntityExtractor):
    @property
    def name(self) -> str:
        return "ner"

    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> List[Entity]:
        try:
            from app.ai.audit_ner import audit_ner
            if hasattr(audit_ner, "extract_entities"):
                ner_results = await audit_ner.extract_entities(text)
                return self._convert_ner_results(ner_results)
        except ImportError:
            logger.warning("audit_ner module not available")
        return []

    def _convert_ner_results(self, ner_results: list) -> List[Entity]:
        entities = []
        type_map = {
            "PER": EntityType.PERSON, "PERSON": EntityType.PERSON,
            "ORG": EntityType.ORGANIZATION, "ORGANIZATION": EntityType.ORGANIZATION,
            "DATE": EntityType.DATE,
            "MONEY": EntityType.AMOUNT, "AMOUNT": EntityType.AMOUNT,
            "LAW": EntityType.REGULATION_ARTICLE, "REGULATION": EntityType.REGULATION_ARTICLE,
        }
        for item in ner_results:
            entity_type = type_map.get(item.get("type", "").upper(), EntityType.OTHER)
            entities.append(Entity(
                text=item.get("text", ""),
                entity_type=entity_type,
                start=item.get("start", 0),
                end=item.get("end", 0),
                confidence=item.get("confidence", 0.9),
                source="ner",
            ))
        return entities
```

- [ ] **Step 5: 编写 `llm_extractor.py`**

写文件 `app/services/extraction/extractors/llm_extractor.py`：

```python
import json
from typing import List, Optional
from app.services.extraction.base import EntityExtractor, Entity, EntityType, ExtractionContext
from app.core.logger import logger


class LLMExtractor(EntityExtractor):
    @property
    def name(self) -> str:
        return "llm"

    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> List[Entity]:
        try:
            from app.services.llm.manager import llm_manager
            prompt = self._build_prompt(text, context)
            response = await llm_manager.generate(prompt)
            return self._parse_response(response, text)
        except ImportError:
            logger.warning("llm_manager not available, LLM extraction skipped")
        except Exception as e:
            logger.error(f"LLM extraction failed: {e}")
        return []

    def _build_prompt(self, text: str, context: Optional[ExtractionContext]) -> str:
        return f"""你是一个专业的审计实体提取工具。请从以下文本中提取审计相关实体。

文本：
{text[:4000]}

请提取以下类型的实体并以 JSON 格式返回：
- regulation_article: 法规条款（法规名称、条款号）
- amount: 金额（数字+单位）
- date: 日期
- person: 人名
- organization: 机构/单位名
- violation: 违规事项描述
- legal_basis: 法律依据
- evidence: 证据材料
- risk_level: 风险等级

返回格式：{{"entities": [{{"type": "...", "text": "...", "start": 0, "end": 0, "confidence": 0.95}}]}}
只返回JSON，不要其他文字。"""

    def _parse_response(self, response: str, original_text: str) -> List[Entity]:
        try:
            data = json.loads(response)
        except json.JSONDecodeError:
            import re
            match = re.search(r'\{.*\}', response, re.DOTALL)
            if match:
                try:
                    data = json.loads(match.group())
                except json.JSONDecodeError:
                    return []
            else:
                return []
        entities = []
        for item in data.get("entities", []):
            try:
                entity_type = EntityType(item.get("type", "other"))
            except ValueError:
                entity_type = EntityType.OTHER
            ent_text = item.get("text", "")
            entities.append(Entity(
                text=ent_text,
                entity_type=entity_type,
                start=item.get("start", original_text.find(ent_text) if ent_text else 0),
                end=item.get("end", original_text.find(ent_text) + len(ent_text) if ent_text else 0),
                confidence=float(item.get("confidence", 0.9)),
                source="llm",
            ))
        return entities
```

- [ ] **Step 6: 验证提取 Pipeline**

```bash
python -c "
from app.services.extraction.extractors import RegexExtractor, KeywordExtractor
from app.services.extraction.pipeline import ExtractionPipeline
import asyncio
async def test():
    text = '根据《审计法》第三条规定，该项目涉及金额500万元，属于重大风险违规行为。'
    pipeline = ExtractionPipeline(extractors=[RegexExtractor(), KeywordExtractor()])
    result = await pipeline.extract(text)
    print(f'Found {len(result.entities)} entities:')
    for e in result.entities:
        print(f'  [{e.entity_type.value}] {e.text} (conf={e.confidence:.2f})')
asyncio.run(test())
"
```

- [ ] **Step 7: Commit**

```bash
git add app/services/extraction/extractors/
git commit -m "feat(extraction): implement LLM, Regex, NER, and Keyword extractors"
```

---

### Task 3.3: 适配旧模块完成 Layer 1

**Files:**
- Modify: `app/services/pipeline_stages/extractor.py`
- Modify: `app/services/extended_audit_rules_manager.py`

- [ ] **Step 1: 更新 `extractor.py` — 替换 LLM 实体提取 TODO**

```python
from app.services.extraction.pipeline import ExtractionPipeline
from app.services.extraction.extractors import LLMExtractor, RegexExtractor

async def extract_entities_from_text(text: str):
    pipeline = ExtractionPipeline(extractors=[LLMExtractor(), RegexExtractor()])
    result = await pipeline.extract(text)
    return result.entities
```

- [ ] **Step 2: 更新 `extended_audit_rules_manager.py` — 替换关键词提取 TODO**

```python
from app.services.extraction.extractors import KeywordExtractor

async def _extract_keywords(text: str):
    extractor = KeywordExtractor()
    entities = await extractor.extract(text)
    return [e.text for e in entities if e.entity_type.value in ("violation", "risk_level")]
```

- [ ] **Step 3: 验证 Layer 1 全链路**

```bash
python -c "
from app.services.document.manager import document_manager
from app.services.embedding.service import EmbeddingService
from app.services.embedding.providers import MockProvider
from app.services.extraction.pipeline import ExtractionPipeline
from app.services.extraction.extractors import RegexExtractor, KeywordExtractor
print('Layer 1 all modules importable and functional')
print(f'Document formats: {document_manager.supported_formats()}')
svc = EmbeddingService(MockProvider(384))
print(f'Embedding dim: {svc.dimension}')
import asyncio
async def t():
    pipe = ExtractionPipeline([RegexExtractor(), KeywordExtractor()])
    r = await pipe.extract('test')
    return r
print(f'Extraction result: {asyncio.run(t()).text_length}')
"
```

- [ ] **Step 4: Commit Layer 1 完成**

```bash
git add app/services/pipeline_stages/extractor.py app/services/extended_audit_rules_manager.py
git commit -m "feat(layer1): integrate extraction and embedding into existing modules, Layer 1 complete"
```

---

---

## Chunk 4: Layer 2 — 文档导出链

### Task 4.1: 创建导出基础设施

**Files:**
- Create: `app/services/export/__init__.py`
- Create: `app/services/export/base.py`
- Create: `app/services/export/config.py`
- Create: `app/services/export/registry.py`
- Create: `app/services/export/styler.py`
- Create: `app/services/export/pipeline.py`

- [ ] **Step 1: 创建目录**

```bash
mkdir -p app/services/export/providers app/services/export/templates
```

- [ ] **Step 2: 编写 `base.py`**

写文件 `app/services/export/base.py`：

```python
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
```

- [ ] **Step 3: 编写 `registry.py`**

写文件 `app/services/export/registry.py`：

```python
from typing import Dict, Optional
from app.services.export.base import BaseExporter
from app.core.logger import logger


class ExporterRegistry:
    def __init__(self):
        self._exporters: Dict[str, BaseExporter] = {}

    def register(self, exporter: BaseExporter):
        name = type(exporter).__name__
        self._exporters[name] = exporter
        for fmt in exporter.supported_formats():
            self._exporters[fmt] = exporter
        logger.info(f"Registered exporter: {name} for {exporter.supported_formats()}")

    def get(self, format: str) -> Optional[BaseExporter]:
        fmt = format.lower().lstrip(".")
        return self._exporters.get(fmt)
```

- [ ] **Step 4: 编写 `styler.py` + `config.py` + `pipeline.py`**

写文件 `app/services/export/styler.py`：

```python
from app.services.export.base import StyleConfig, PageConfig


class StyleManager:
    def __init__(self, config: StyleConfig = StyleConfig()):
        self._config = config

    @property
    def config(self) -> StyleConfig:
        return self._config

    def default_css(self) -> str:
        c = self._config
        return f"""
        body {{ font-family: {c.font_family}; font-size: {c.font_size}px; line-height: {c.line_height}; }}
        h1 {{ font-size: {c.title_size}px; text-align: center; }}
        h2 {{ font-size: {c.heading_size}px; }}
        .header {{ color: {c.primary_color}; }}
        """
```

写文件 `app/services/export/config.py`：

```python
from dataclasses import dataclass, field


@dataclass
class ExportConfig:
    pdf_backend: str = "weasyprint"
    template_dir: str = "app/services/export/templates"
    default_style: str = "default"
    enable_watermark: bool = False
    watermark_text: str = ""
    max_table_rows: int = 1000
```

写文件 `app/services/export/pipeline.py`：

```python
from typing import List
from app.services.export.base import ExportData, ExportOptions, ExportResult, ExportContext, BaseExporter
from app.services.export.registry import _registry as export_registry
from app.core.logger import logger


class ExportPipeline:
    def __init__(self):
        self._ensure_providers()

    def _ensure_providers(self):
        from app.services.export.providers import (
            PDFExporter, ExcelExporter, WordExporter, HTMLExporter,
        )
        for cls in [PDFExporter, ExcelExporter, WordExporter, HTMLExporter]:
            if type(cls).__name__ not in export_registry._exporters:
                try:
                    export_registry.register(cls())
                except Exception as e:
                    logger.warning(f"Failed to register {cls.__name__}: {e}")

    async def execute(self, data: ExportData, options: Optional[ExportOptions] = None) -> ExportResult:
        opts = options or ExportOptions()
        exporter = export_registry.get(opts.format.value)
        if not exporter:
            return ExportResult(success=False, error=f"No exporter for format: {opts.format.value}")
        return await exporter.export(data, opts)

    def list_formats(self) -> List[str]:
        return [f for f in export_registry._exporters.keys()]


export_pipeline = ExportPipeline()
```

- [ ] **Step 5: 编写 `__init__.py`**

写文件 `app/services/export/__init__.py`：

```python
from app.services.export.base import BaseExporter, ExportData, ExportOptions, ExportResult, ExportFormat, PageConfig, StyleConfig
from app.services.export.pipeline import ExportPipeline, export_pipeline
from app.services.export.registry import ExporterRegistry
from app.services.export.styler import StyleManager
from app.services.export.config import ExportConfig

__all__ = [
    "BaseExporter", "ExportData", "ExportOptions", "ExportResult", "ExportFormat",
    "PageConfig", "StyleConfig", "ExportPipeline", "export_pipeline",
    "ExporterRegistry", "StyleManager", "ExportConfig",
]
```

- [ ] **Step 6: Commit**

```bash
git add app/services/export/
git commit -m "feat(export): add base classes, registry, pipeline, and style manager"
```

---

### Task 4.2: 实现 PDF / Excel / Word / HTML 导出器

**Files:**
- Create: `app/services/export/providers/__init__.py`
- Create: `app/services/export/providers/pdf_exporter.py`
- Create: `app/services/export/providers/excel_exporter.py`
- Create: `app/services/export/providers/word_exporter.py`
- Create: `app/services/export/providers/html_exporter.py`
- Create: `app/services/export/templates/audit_report.jinja2`
- Create: `app/services/export/templates/analysis_result.jinja2`
- Create: `app/services/export/templates/statistics.jinja2`

- [ ] **Step 1: 编写 providers `__init__.py`**

写文件 `app/services/export/providers/__init__.py`：

```python
from app.services.export.providers.pdf_exporter import PDFExporter
from app.services.export.providers.excel_exporter import ExcelExporter
from app.services.export.providers.word_exporter import WordExporter
from app.services.export.providers.html_exporter import HTMLExporter

__all__ = ["PDFExporter", "ExcelExporter", "WordExporter", "HTMLExporter"]
```

- [ ] **Step 2: 编写 `html_exporter.py`（基础，其他导出器依赖它）**

写文件 `app/services/export/providers/html_exporter.py`：

```python
import os
from typing import List, Optional
from jinja2 import Environment, FileSystemLoader
from app.services.export.base import BaseExporter, ExportData, ExportOptions, ExportResult, ExportFormat, ExportContext, StyleConfig, PageConfig
from app.services.export.styler import StyleManager
from app.core.logger import logger


class HTMLExporter(BaseExporter):
    def __init__(self, template_dir: Optional[str] = None):
        tpl_dir = template_dir or os.path.join(os.path.dirname(__file__), "..", "templates")
        self._env = Environment(loader=FileSystemLoader(tpl_dir))
        self._styler = StyleManager()

    def supported_formats(self) -> List[str]:
        return ["html"]

    async def export(self, data: ExportData, options: Optional[ExportOptions] = None) -> ExportResult:
        opts = options or ExportOptions()
        try:
            ctx = ExportContext(
                template=data.metadata.get("template", "audit_report"),
                variables={"data": data, "title": data.title, "findings": data.findings},
                style_config=StyleConfig(),
                page_config=PageConfig(),
            )
            html = await self.render(ctx)
            return ExportResult(success=True, data=html.encode("utf-8"), format="html")
        except Exception as e:
            logger.error(f"HTML export failed: {e}")
            return ExportResult(success=False, error=str(e), format="html")

    async def render(self, context: ExportContext) -> str:
        template_name = f"{context.template}.jinja2" if not context.template.endswith(".jinja2") else context.template
        template = self._env.get_template(template_name)
        css = self._styler.default_css()
        rendered = template.render(**context.variables, css=css)
        return rendered
```

- [ ] **Step 3: 编写 `pdf_exporter.py`**

写文件 `app/services/export/providers/pdf_exporter.py`：

```python
import os
import tempfile
from typing import List, Optional
from app.services.export.base import BaseExporter, ExportData, ExportOptions, ExportResult, ExportContext, StyleConfig, PageConfig
from app.services.export.providers.html_exporter import HTMLExporter
from app.core.logger import logger


class PDFExporter(BaseExporter):
    def __init__(self):
        self._html_exporter = HTMLExporter()

    def supported_formats(self) -> List[str]:
        return ["pdf"]

    async def export(self, data: ExportData, options: Optional[ExportOptions] = None) -> ExportResult:
        opts = options or ExportOptions()
        try:
            ctx = ExportContext(
                template=data.metadata.get("template", "audit_report"),
                variables={"data": data, "title": data.title, "findings": data.findings},
                style_config=StyleConfig(),
                page_config=PageConfig(
                    size=opts.page_size,
                    orientation="landscape" if opts.landscape else "portrait",
                ),
                watermark=opts.watermark_text if opts.include_watermark else None,
            )
            html = await self._html_exporter.render(ctx)
            pdf_bytes = await self._render_pdf(html, ctx)
            return ExportResult(success=True, data=pdf_bytes, format="pdf")
        except Exception as e:
            logger.error(f"PDF export failed: {e}", exc_info=True)
            return ExportResult(success=False, error=str(e), format="pdf")

    async def _render_pdf(self, html: str, context: ExportContext) -> bytes:
        try:
            from weasyprint import HTML
            return HTML(string=html).write_pdf()
        except ImportError:
            logger.warning("WeasyPrint not available, trying alternative")
        try:
            import subprocess
            with tempfile.NamedTemporaryFile(suffix=".html", mode="w", encoding="utf-8", delete=False) as f:
                f.write(html)
                html_path = f.name
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
                pdf_path = f.name
            subprocess.run(["wkhtmltopdf", html_path, pdf_path], check=True, capture_output=True, timeout=60)
            with open(pdf_path, "rb") as f:
                result = f.read()
            os.unlink(html_path)
            os.unlink(pdf_path)
            return result
        except Exception:
            raise RuntimeError("No PDF renderer available. Install weasyprint or wkhtmltopdf.")
```

- [ ] **Step 4: 编写 `excel_exporter.py`**

写文件 `app/services/export/providers/excel_exporter.py`：

```python
import io
from typing import List, Optional
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from app.services.export.base import BaseExporter, ExportData, ExportOptions, ExportResult
from app.core.logger import logger


class ExcelExporter(BaseExporter):
    def supported_formats(self) -> List[str]:
        return ["xlsx", "xls"]

    async def export(self, data: ExportData, options: Optional[ExportOptions] = None) -> ExportResult:
        try:
            wb = Workbook()
            self._create_summary_sheet(wb, data)
            if data.findings:
                self._create_findings_sheet(wb, data)
            if data.tables:
                for i, table in enumerate(data.tables):
                    self._create_table_sheet(wb, table, i + 1)
            if "Sheet" in wb.sheetnames:
                del wb["Sheet"]
            output = io.BytesIO()
            wb.save(output)
            return ExportResult(success=True, data=output.getvalue(), format="xlsx", metadata={"sheets": wb.sheetnames})
        except Exception as e:
            logger.error(f"Excel export failed: {e}")
            return ExportResult(success=False, error=str(e), format="xlsx")

    def _create_summary_sheet(self, wb: Workbook, data: ExportData):
        ws = wb.active
        ws.title = "审计报告摘要"
        ws.merge_cells('A1:F1')
        ws['A1'] = data.title
        ws['A1'].font = Font(size=16, bold=True)
        ws['A1'].alignment = Alignment(horizontal='center')
        ws['A3'] = data.content[:1000] if data.content else ""

    def _create_findings_sheet(self, wb: Workbook, data: ExportData):
        ws = wb.create_sheet("审计发现")
        headers = ["序号", "问题描述", "严重程度", "相关法规", "金额", "状态"]
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True, size=11)
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')
        thin_border = Border(
            left=Side(style='thin'), right=Side(style='thin'),
            top=Side(style='thin'), bottom=Side(style='thin'),
        )
        for row_idx, finding in enumerate(data.findings, 2):
            ws.cell(row=row_idx, column=1, value=row_idx - 1).border = thin_border
            ws.cell(row=row_idx, column=2, value=finding.get("description", "")).border = thin_border
            ws.cell(row=row_idx, column=3, value=finding.get("severity", "")).border = thin_border
            ws.cell(row=row_idx, column=4, value=finding.get("regulation", "")).border = thin_border
            ws.cell(row=row_idx, column=5, value=finding.get("amount", "")).border = thin_border
            ws.cell(row=row_idx, column=6, value=finding.get("status", "")).border = thin_border

    def _create_table_sheet(self, wb: Workbook, table: dict, index: int):
        ws = wb.create_sheet(f"数据表{index}")
        for r, row in enumerate(table.get("data", []), 1):
            for c, val in enumerate(row, 1):
                ws.cell(row=r, column=c, value=str(val) if val is not None else "")
```

- [ ] **Step 5: 编写 `word_exporter.py`**

写文件 `app/services/export/providers/word_exporter.py`：

```python
import io
from typing import List, Optional
from docx import Document
from docx.shared import Inches, Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from app.services.export.base import BaseExporter, ExportData, ExportOptions, ExportResult
from app.core.logger import logger


class WordExporter(BaseExporter):
    def supported_formats(self) -> List[str]:
        return ["docx", "doc"]

    async def export(self, data: ExportData, options: Optional[ExportOptions] = None) -> ExportResult:
        try:
            doc = Document()
            self._set_default_style(doc)
            self._add_title(doc, data.title)
            if data.content:
                self._add_content(doc, data.content)
            if data.findings:
                self._add_findings(doc, data.findings)
            if data.tables:
                self._add_tables(doc, data.tables)
            output = io.BytesIO()
            doc.save(output)
            return ExportResult(success=True, data=output.getvalue(), format="docx")
        except Exception as e:
            logger.error(f"Word export failed: {e}")
            return ExportResult(success=False, error=str(e), format="docx")

    def _set_default_style(self, doc: Document):
        style = doc.styles['Normal']
        font = style.font
        font.name = 'SimSun'
        font.size = Pt(12)

    def _add_title(self, doc: Document, title: str):
        heading = doc.add_heading(title, level=1)
        heading.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def _add_content(self, doc: Document, content: str):
        for para in content.split('\n'):
            if para.strip():
                doc.add_paragraph(para.strip())

    def _add_findings(self, doc: Document, findings: list):
        doc.add_heading("审计发现", level=2)
        for i, finding in enumerate(findings, 1):
            doc.add_paragraph(f"{i}. {finding.get('description', '')}", style='List Number')
            if finding.get('amount'):
                doc.add_paragraph(f"   涉及金额: {finding['amount']}")

    def _add_tables(self, doc: Document, tables: list):
        doc.add_heading("数据表格", level=2)
        for table_data in tables:
            rows = table_data.get("data", [])
            if rows:
                table = doc.add_table(rows=len(rows), cols=len(rows[0]) if rows else 1)
                table.style = 'Table Grid'
                for r, row in enumerate(rows):
                    for c, val in enumerate(row):
                        table.cell(r, c).text = str(val) if val is not None else ""
                doc.add_paragraph()
```

- [ ] **Step 6: 编写 Jinja2 模板**

写文件 `app/services/export/templates/audit_report.jinja2`：

```jinja2
<!DOCTYPE html><html><head><meta charset="utf-8"><title>{{ title }}</title><style>{{ css }}</style></head>
<body>
<h1>{{ title }}</h1>
{% if data.content %}<div class="content">{{ data.content }}</div>{% endif %}
{% if data.findings %}
<h2>审计发现</h2>
<table><thead><tr><th>序号</th><th>问题描述</th><th>严重程度</th><th>涉及金额</th></tr></thead><tbody>
{% for f in data.findings %}
<tr><td>{{ loop.index }}</td><td>{{ f.description|default('') }}</td><td>{{ f.severity|default('') }}</td><td>{{ f.amount|default('') }}</td></tr>
{% endfor %}
</tbody></table>{% endif %}
</body></html>
```

写文件 `app/services/export/templates/analysis_result.jinja2` 和 `statistics.jinja2`（简化版）。

- [ ] **Step 7: 验证导出 Pipeline**

```bash
python -c "
from app.services.export import export_pipeline, ExportData, ExportOptions, ExportFormat
import asyncio
async def test():
    data = ExportData(title='测试报告', content='内容', findings=[{'description': '问题1', 'severity': '高'}])
    result = await export_pipeline.execute(data, ExportOptions(format=ExportFormat.EXCEL))
    print(f'Excel export: success={result.success}, size={len(result.data) if result.data else 0}')
asyncio.run(test())
"
```

- [ ] **Step 8: Commit**

```bash
git add app/services/export/providers/ app/services/export/templates/
git commit -m "feat(export): implement PDF, Excel, Word, HTML exporters with Jinja2 templates"
```

---

### Task 4.4: 适配旧 report_tasks.py 使用新导出链

**Files:**
- Modify: `app/tasks/report_tasks.py`

- [ ] **Step 1: 替换 4 处 TODO（PDF 转换、保存 PDF、Excel 格式化、保存 Excel）**

```python
from app.services.export import export_pipeline, ExportData, ExportOptions, ExportFormat

async def export_report_to_pdf(report_data: dict) -> bytes:
    data = ExportData(
        title=report_data.get("title", "审计报告"),
        content=report_data.get("content", ""),
        findings=report_data.get("findings", []),
    )
    result = await export_pipeline.execute(data, ExportOptions(format=ExportFormat.PDF))
    if not result.success:
        raise RuntimeError(f"PDF export failed: {result.error}")
    return result.data

async def export_report_to_excel(report_data: dict) -> bytes:
    data = ExportData(
        title=report_data.get("title", "审计报告"),
        findings=report_data.get("findings", []),
    )
    result = await export_pipeline.execute(data, ExportOptions(format=ExportFormat.EXCEL))
    if not result.success:
        raise RuntimeError(f"Excel export failed: {result.error}")
    return result.data
```

- [ ] **Step 2: Commit**

```bash
git add app/tasks/report_tasks.py
git commit -m "feat(export): integrate ExportPipeline into report_tasks"
```

---

## Chunk 5: Layer 2 — 通知通道体系

### Task 5.1: 创建通知系统基础设施

**Files:**
- Create: `app/services/notification/__init__.py`
- Create: `app/services/notification/base.py`
- Create: `app/services/notification/config.py`
- Create: `app/services/notification/registry.py`
- Create: `app/services/notification/priority.py`
- Create: `app/services/notification/models.py`

- [ ] **Step 1: 创建目录**

```bash
mkdir -p app/services/notification/channels app/services/notification/templates
```

- [ ] **Step 2: 编写 `base.py`**

写文件 `app/services/notification/base.py`：

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum


class Priority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class Message:
    title: str
    content: str
    recipients: List[str] = field(default_factory=list)
    priority: Priority = Priority.NORMAL
    channel_hints: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    template: str = ""
    template_vars: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SendResult:
    success: bool
    channel: str
    message_id: Optional[str] = None
    error: Optional[str] = None
    latency_ms: float = 0.0


@dataclass
class DispatchResult:
    message: Message
    results: List[SendResult]
    all_success: bool = False


class BaseChannel(ABC):
    @abstractmethod
    async def send(self, message: Message) -> SendResult:
        ...

    @abstractmethod
    async def is_available(self) -> bool:
        ...

    @property
    @abstractmethod
    def channel_name(self) -> str:
        ...
```

- [ ] **Step 3: 编写 `models.py`**

写文件 `app/services/notification/models.py`：

```python
from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, Boolean, JSON
from app.database.models import Base
import uuid


class NotificationRecord(Base):
    __tablename__ = "notification_records"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255), nullable=False)
    content = Column(Text)
    recipients = Column(JSON)
    priority = Column(String(20), default="normal")
    channel = Column(String(50))
    status = Column(String(20), default="pending")
    template = Column(String(100))
    template_vars = Column(JSON)
    metadata = Column(JSON)
    sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    error_message = Column(Text, nullable=True)
```

- [ ] **Step 4: 编写 `priority.py` + `registry.py` + `config.py` + `__init__.py`**

写文件 `app/services/notification/priority.py`：

```python
from app.services.notification.base import Priority


class PriorityRouter:
    _channel_map = {
        Priority.CRITICAL: ["email", "webhook", "inapp"],
        Priority.HIGH: ["email", "inapp"],
        Priority.NORMAL: ["inapp"],
        Priority.LOW: ["inapp"],
    }

    def get_channels(self, priority: Priority) -> list:
        return self._channel_map.get(priority, ["inapp"])
```

写文件 `app/services/notification/registry.py`：

```python
from typing import Dict
from app.services.notification.base import BaseChannel
from app.core.logger import logger


class ChannelRegistry:
    def __init__(self):
        self._channels: Dict[str, BaseChannel] = {}

    def register(self, channel: BaseChannel):
        self._channels[channel.channel_name] = channel
        logger.info(f"Registered notification channel: {channel.channel_name}")

    def get(self, name: str) -> BaseChannel:
        if name not in self._channels:
            raise KeyError(f"Channel not found: {name}. Available: {list(self._channels.keys())}")
        return self._channels[name]

    def get_available(self):
        return [name for name, ch in self._channels.items()]
```

写文件 `app/services/notification/config.py`：

```python
from dataclasses import dataclass, field


@dataclass
class NotificationConfig:
    email_host: str = ""
    email_port: int = 587
    email_user: str = ""
    email_password: str = ""
    email_from: str = ""
    webhook_urls: dict = field(default_factory=dict)
    webhook_secret: str = ""
    fallback_enabled: bool = True
    default_priority: str = "normal"
    template_dir: str = "app/services/notification/templates"
```

写文件 `app/services/notification/__init__.py`：

```python
from app.services.notification.base import Message, SendResult, DispatchResult, Priority, BaseChannel
from app.services.notification.registry import ChannelRegistry
from app.services.notification.priority import PriorityRouter
from app.services.notification.config import NotificationConfig

__all__ = [
    "Message", "SendResult", "DispatchResult", "Priority", "BaseChannel",
    "ChannelRegistry", "PriorityRouter", "NotificationConfig",
]
```

- [ ] **Step 5: Commit**

```bash
git add app/services/notification/
git commit -m "feat(notification): add base classes, registry, models, and config"
```

---

### Task 5.2: 实现通知分发器 + 4 个通道

**Files:**
- Create: `app/services/notification/dispatcher.py`
- Create: `app/services/notification/channels/__init__.py`
- Create: `app/services/notification/channels/email_channel.py`
- Create: `app/services/notification/channels/inapp_channel.py`
- Create: `app/services/notification/channels/webhook_channel.py`
- Create: `app/services/notification/channels/log_channel.py`
- Create: `app/services/notification/templates/review_assigned.jinja2`
- Create: `app/services/notification/templates/exception_alert.jinja2`
- Create: `app/services/notification/templates/report_ready.jinja2`

- [ ] **Step 1: 编写 `dispatcher.py`**

写文件 `app/services/notification/dispatcher.py`：

```python
import time
from typing import List, Optional
from app.services.notification.base import Message, SendResult, DispatchResult, Priority, BaseChannel
from app.services.notification.registry import _registry as channel_registry
from app.services.notification.priority import PriorityRouter
from app.core.logger import logger


class NotificationDispatcher:
    def __init__(self):
        self._ensure_channels()
        self._router = PriorityRouter()

    def _ensure_channels(self):
        from app.services.notification.channels import EmailChannel, InAppChannel, WebhookChannel, LogChannel
        for cls in [EmailChannel, InAppChannel, WebhookChannel, LogChannel]:
            if cls.__name__ not in channel_registry._channels:
                try:
                    channel_registry.register(cls())
                except Exception as e:
                    logger.warning(f"Failed to register {cls.__name__}: {e}")

    async def dispatch(self, message: Message) -> DispatchResult:
        results = []
        channels = self._determine_channels(message)
        for ch_name in channels:
            try:
                channel = channel_registry.get(ch_name)
                if await channel.is_available():
                    start = time.time()
                    result = await channel.send(message)
                    result.latency_ms = (time.time() - start) * 1000
                    results.append(result)
                    if result.success:
                        logger.info(f"Notification sent via {ch_name}: {message.title}")
                        break
                else:
                    logger.debug(f"Channel {ch_name} not available, trying next")
            except Exception as e:
                logger.error(f"Channel {ch_name} failed: {e}")
                results.append(SendResult(success=False, channel=ch_name, error=str(e)))
        return DispatchResult(
            message=message,
            results=results,
            all_success=any(r.success for r in results),
        )

    async def broadcast(self, message: Message) -> DispatchResult:
        results = []
        for name in channel_registry.get_available():
            try:
                channel = channel_registry.get(name)
                if await channel.is_available():
                    result = await channel.send(message)
                    results.append(result)
            except Exception as e:
                results.append(SendResult(success=False, channel=name, error=str(e)))
        return DispatchResult(message=message, results=results)

    def _determine_channels(self, message: Message) -> list:
        if message.channel_hints:
            return message.channel_hints
        return self._router.get_channels(message.priority)


notification_dispatcher = NotificationDispatcher()
```

- [ ] **Step 2: 编写 channels `__init__.py`**

写文件 `app/services/notification/channels/__init__.py`：

```python
from app.services.notification.channels.email_channel import EmailChannel
from app.services.notification.channels.inapp_channel import InAppChannel
from app.services.notification.channels.webhook_channel import WebhookChannel
from app.services.notification.channels.log_channel import LogChannel

__all__ = ["EmailChannel", "InAppChannel", "WebhookChannel", "LogChannel"]
```

- [ ] **Step 3: 编写 `log_channel.py`（开发用）**

写文件 `app/services/notification/channels/log_channel.py`：

```python
from app.services.notification.base import BaseChannel, Message, SendResult
from app.core.logger import logger


class LogChannel(BaseChannel):
    @property
    def channel_name(self) -> str:
        return "log"

    async def send(self, message: Message) -> SendResult:
        logger.info(f"[NOTIFICATION][{message.priority.value}] {message.title}: {message.content[:200]}")
        return SendResult(success=True, channel="log", message_id="log")

    async def is_available(self) -> bool:
        return True
```

- [ ] **Step 4: 编写 `email_channel.py`**

写文件 `app/services/notification/channels/email_channel.py`：

```python
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.services.notification.base import BaseChannel, Message, SendResult
from app.core.logger import logger


class EmailChannel(BaseChannel):
    @property
    def channel_name(self) -> str:
        return "email"

    async def send(self, message: Message) -> SendResult:
        try:
            from app.services.notification.config import NotificationConfig
            config = NotificationConfig()
            if not config.email_host:
                return SendResult(success=False, channel="email", error="Email not configured")
            msg = MIMEMultipart()
            msg["From"] = config.email_from
            msg["Subject"] = message.title
            msg.attach(MIMEText(message.content, "html" if "<" in message.content else "plain"))
            for recipient in message.recipients:
                msg["To"] = recipient
            with smtplib.SMTP(config.email_host, config.email_port) as server:
                server.starttls()
                server.login(config.email_user, config.email_password)
                server.sendmail(config.email_from, message.recipients, msg.as_string())
            return SendResult(success=True, channel="email")
        except Exception as e:
            logger.error(f"Email send failed: {e}")
            return SendResult(success=False, channel="email", error=str(e))

    async def is_available(self) -> bool:
        from app.services.notification.config import NotificationConfig
        config = NotificationConfig()
        return bool(config.email_host and config.email_user)
```

- [ ] **Step 5: 编写 `inapp_channel.py`（站内消息）**

写文件 `app/services/notification/channels/inapp_channel.py`：

```python
from app.services.notification.base import BaseChannel, Message, SendResult
from app.core.logger import logger


class InAppChannel(BaseChannel):
    @property
    def channel_name(self) -> str:
        return "inapp"

    async def send(self, message: Message) -> SendResult:
        try:
            from app.services.notification.models import NotificationRecord
            from app.database.session import async_session
            async with async_session() as session:
                record = NotificationRecord(
                    title=message.title,
                    content=message.content,
                    recipients=message.recipients,
                    priority=message.priority.value,
                    channel="inapp",
                    status="sent",
                    template=message.template,
                    template_vars=message.template_vars,
                    metadata=message.metadata,
                )
                session.add(record)
                await session.commit()
            return SendResult(success=True, channel="inapp", message_id=str(record.id))
        except Exception as e:
            logger.error(f"InApp notification failed: {e}")
            return SendResult(success=False, channel="inapp", error=str(e))

    async def is_available(self) -> bool:
        return True
```

- [ ] **Step 6: 编写 `webhook_channel.py`**

写文件 `app/services/notification/channels/webhook_channel.py`：

```python
import httpx
from app.services.notification.base import BaseChannel, Message, SendResult
from app.core.logger import logger


class WebhookChannel(BaseChannel):
    @property
    def channel_name(self) -> str:
        return "webhook"

    async def send(self, message: Message) -> SendResult:
        try:
            from app.services.notification.config import NotificationConfig
            config = NotificationConfig()
            if not config.webhook_urls:
                return SendResult(success=False, channel="webhook", error="No webhook URLs configured")
            payload = {
                "msgtype": "markdown",
                "markdown": {
                    "title": message.title,
                    "text": f"## {message.title}\n\n{message.content}\n\n优先级: {message.priority.value}",
                },
            }
            async with httpx.AsyncClient(timeout=30) as client:
                for name, url in config.webhook_urls.items():
                    resp = await client.post(url, json=payload)
                    if resp.status_code >= 400:
                        logger.warning(f"Webhook {name} returned {resp.status_code}")
            return SendResult(success=True, channel="webhook")
        except Exception as e:
            logger.error(f"Webhook send failed: {e}")
            return SendResult(success=False, channel="webhook", error=str(e))

    async def is_available(self) -> bool:
        from app.services.notification.config import NotificationConfig
        config = NotificationConfig()
        return bool(config.webhook_urls)
```

- [ ] **Step 7: 编写 Jinja2 模板**

写文件 `app/services/notification/templates/review_assigned.jinja2`：

```jinja2
<h2>审查任务分配通知</h2>
<p>任务: {{ task_name }}</p>
<p>分配人: {{ assignee }}</p>
<p>截止日期: {{ deadline }}</p>
<p><a href="{{ review_url }}">查看详情</a></p>
```

写文件 `app/services/notification/templates/exception_alert.jinja2`：

```jinja2
<h2>系统告警</h2>
<p>级别: {{ severity }}</p>
<p>来源: {{ source }}</p>
<p>描述: {{ description }}</p>
<p>时间: {{ timestamp }}</p>
```

写文件 `app/services/notification/templates/report_ready.jinja2`：

```jinja2
<h2>审计报告已生成</h2>
<p>报告名称: {{ report_name }}</p>
<p>生成时间: {{ created_at }}</p>
<p><a href="{{ report_url }}">下载报告</a></p>
```

- [ ] **Step 8: 验证通知分发**

```bash
python -c "
from app.services.notification.dispatcher import notification_dispatcher
from app.services.notification.base import Message, Priority
import asyncio
async def test():
    msg = Message(title='测试通知', content='这是一条测试消息', priority=Priority.NORMAL)
    result = await notification_dispatcher.dispatch(msg)
    print(f'Dispatch: all_success={result.all_success}, channels={[r.channel for r in result.results]}')
asyncio.run(test())
"
```

- [ ] **Step 9: Commit**

```bash
git add app/services/notification/dispatcher.py app/services/notification/channels/ app/services/notification/templates/
git commit -m "feat(notification): implement dispatcher with Email, InApp, Webhook, and Log channels"
```

---

### Task 5.3: 适配旧模块集成通知系统

**Files:**
- Modify: `app/services/exception_service.py`
- Modify: `app/services/review_service.py`

- [ ] **Step 1: 替换 `exception_service.py` 中 3 处 TODO（健康检查、告警发送、通知发送）**

```python
from app.services.notification.dispatcher import notification_dispatcher
from app.services.notification.base import Message, Priority

async def _send_alert(severity: str, source: str, description: str):
    msg = Message(
        title=f"[{severity.upper()}] 系统告警 - {source}",
        content=description,
        priority=Priority.CRITICAL if severity == "critical" else Priority.HIGH,
        channel_hints=["log", "email"],
        template="exception_alert",
        template_vars={"severity": severity, "source": source, "description": description},
    )
    await notification_dispatcher.dispatch(msg)
```

- [ ] **Step 2: 替换 `review_service.py` 中 3 处 TODO（审查分配/完成/驳回通知）**

```python
from app.services.notification.dispatcher import notification_dispatcher
from app.services.notification.base import Message, Priority

async def _notify_review_assigned(review_id: str, assignee: str):
    msg = Message(
        title="审查任务已分配",
        content=f"您有一个新的审查任务: {review_id}",
        recipients=[assignee],
        priority=Priority.NORMAL,
        template="review_assigned",
        template_vars={"task_name": review_id, "assignee": assignee},
    )
    await notification_dispatcher.dispatch(msg)
```

- [ ] **Step 3: Commit**

```bash
git add app/services/exception_service.py app/services/review_service.py
git commit -m "feat(notification): integrate notification dispatcher into exception and review services"
```

---

---

## Chunk 6: Layer 2 — 告警规则引擎

### Task 6.1: 实现告警规则引擎

**Files:**
- Create: `app/services/alerting/__init__.py`
- Create: `app/services/alerting/models.py`
- Create: `app/services/alerting/engine.py`
- Create: `app/services/alerting/rules.py`
- Create: `app/services/alerting/evaluator.py`
- Create: `app/services/alerting/config.py`
- Create: `app/services/alerting/conditions/__init__.py`
- Create: `app/services/alerting/conditions/threshold.py`
- Create: `app/services/alerting/conditions/pattern.py`
- Create: `app/services/alerting/conditions/rate.py`
- Create: `app/services/alerting/conditions/composite.py`

- [ ] **Step 1: 创建目录 + 编写 models**

```bash
mkdir -p app/services/alerting/conditions
```

写文件 `app/services/alerting/models.py`：

```python
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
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
    severity: AlertSeverity
    message: str
    context_snapshot: Dict[str, Any] = field(default_factory=dict)
    triggered_at: float = 0.0
```

- [ ] **Step 2: 编写条件评估器**

写文件 `app/services/alerting/conditions/__init__.py`：

```python
from app.services.alerting.conditions.threshold import ThresholdCondition
from app.services.alerting.conditions.pattern import PatternCondition
from app.services.alerting.conditions.rate import RateCondition
from app.services.alerting.conditions.composite import AndCondition, OrCondition, NotCondition

__all__ = ["ThresholdCondition", "PatternCondition", "RateCondition", "AndCondition", "OrCondition", "NotCondition"]
```

写文件 `app/services/alerting/conditions/threshold.py`：

```python
from abc import ABC, abstractmethod
from app.services.alerting.models import AlertContext


class Condition(ABC):
    @abstractmethod
    async def evaluate(self, context: AlertContext) -> bool:
        ...


class ThresholdCondition(Condition):
    def __init__(self, metric: str, operator: str, value: float):
        self.metric = metric
        self.operator = operator
        self.value = value

    async def evaluate(self, context: AlertContext) -> bool:
        current = getattr(context, self.metric, 0)
        if self.operator == ">":
            return current > self.value
        elif self.operator == ">=":
            return current >= self.value
        elif self.operator == "<":
            return current < self.value
        elif self.operator == "<=":
            return current <= self.value
        return False
```

写文件 `app/services/alerting/conditions/pattern.py`：

```python
import re
from app.services.alerting.conditions.threshold import Condition
from app.services.alerting.models import AlertContext


class PatternCondition(Condition):
    def __init__(self, patterns: list):
        self._patterns = [re.compile(p) for p in patterns]

    async def evaluate(self, context: AlertContext) -> bool:
        for error in context.recent_errors:
            for pattern in self._patterns:
                if pattern.search(error):
                    return True
        return False
```

写文件 `app/services/alerting/conditions/rate.py`：

```python
from app.services.alerting.conditions.threshold import Condition
from app.services.alerting.models import AlertContext


class RateCondition(Condition):
    def __init__(self, metric: str, threshold: float):
        self.metric = metric
        self.threshold = threshold

    async def evaluate(self, context: AlertContext) -> bool:
        current = getattr(context, self.metric, 0)
        return current > self.threshold
```

写文件 `app/services/alerting/conditions/composite.py`：

```python
from app.services.alerting.conditions.threshold import Condition
from app.services.alerting.models import AlertContext


class AndCondition(Condition):
    def __init__(self, *conditions: Condition):
        self.conditions = conditions

    async def evaluate(self, context: AlertContext) -> bool:
        for c in self.conditions:
            if not await c.evaluate(context):
                return False
        return True


class OrCondition(Condition):
    def __init__(self, *conditions: Condition):
        self.conditions = conditions

    async def evaluate(self, context: AlertContext) -> bool:
        for c in self.conditions:
            if await c.evaluate(context):
                return True
        return False


class NotCondition(Condition):
    def __init__(self, condition: Condition):
        self.condition = condition

    async def evaluate(self, context: AlertContext) -> bool:
        return not await self.condition.evaluate(context)
```

- [ ] **Step 3: 编写规则引擎核心**

写文件 `app/services/alerting/engine.py`：

```python
import time
from typing import List, Dict
from app.services.alerting.models import AlertContext, Alert, AlertRule
from app.services.alerting.conditions.threshold import Condition
from app.core.logger import logger


@dataclass
class AlertRule:
    name: str
    condition: Condition
    severity: str
    message: str
    cooldown_seconds: int = 300
    enabled: bool = True


class AlertEngine:
    def __init__(self):
        self._rules: List[AlertRule] = []
        self._last_triggered: Dict[str, float] = {}

    def register_rule(self, rule: AlertRule):
        self._rules.append(rule)
        logger.info(f"Registered alert rule: {rule.name}")

    async def evaluate(self, context: AlertContext) -> List[Alert]:
        alerts = []
        now = time.time()
        for rule in self._rules:
            if not rule.enabled:
                continue
            last_time = self._last_triggered.get(rule.name, 0)
            if now - last_time < rule.cooldown_seconds:
                continue
            try:
                if await rule.condition.evaluate(context):
                    self._last_triggered[rule.name] = now
                    alerts.append(Alert(
                        rule_name=rule.name,
                        severity=rule.severity,
                        message=rule.message,
                        context_snapshot={
                            "cpu": context.cpu_percent,
                            "memory": context.memory_percent,
                            "disk": context.disk_percent,
                            "qps": context.qps,
                        },
                        triggered_at=now,
                    ))
            except Exception as e:
                logger.error(f"Rule evaluation failed: {rule.name} - {e}")
        return alerts

    async def evaluate_and_notify(self, context: AlertContext):
        alerts = await self.evaluate(context)
        for alert in alerts:
            from app.services.notification.dispatcher import notification_dispatcher
            from app.services.notification.base import Message, Priority
            msg = Message(
                title=f"[{alert.severity.upper()}] {alert.rule_name}",
                content=alert.message,
                priority=Priority.CRITICAL if alert.severity == "critical" else Priority.HIGH,
                metadata=alert.context_snapshot,
            )
            await notification_dispatcher.dispatch(msg)
        return alerts


alert_engine = AlertEngine()
```

- [ ] **Step 4: 编写默认规则 + 评估器 + 配置 + `__init__`**

写文件 `app/services/alerting/rules.py`：

```python
from app.services.alerting.conditions.threshold import ThresholdCondition
from app.services.alerting.conditions.pattern import PatternCondition
from app.services.alerting.conditions.composite import AndCondition, OrCondition
from app.services.alerting.engine import AlertRule, alert_engine


def register_default_rules():
    alert_engine.register_rule(AlertRule(
        name="high_cpu", condition=ThresholdCondition("cpu_percent", ">", 90),
        severity="warning", message="CPU usage exceeds 90%", cooldown_seconds=300,
    ))
    alert_engine.register_rule(AlertRule(
        name="high_memory", condition=ThresholdCondition("memory_percent", ">", 85),
        severity="warning", message="Memory usage exceeds 85%", cooldown_seconds=300,
    ))
    alert_engine.register_rule(AlertRule(
        name="high_disk", condition=ThresholdCondition("disk_percent", ">", 90),
        severity="critical", message="Disk usage exceeds 90%", cooldown_seconds=600,
    ))
    alert_engine.register_rule(AlertRule(
        name="high_error_rate", condition=ThresholdCondition("error_rate", ">", 0.1),
        severity="critical", message="Error rate exceeds 10%", cooldown_seconds=120,
    ))
    alert_engine.register_rule(AlertRule(
        name="oom_patterns",
        condition=OrCondition(
            PatternCondition([r"(?i)outofmemory", r"(?i)memory.?error"]),
            ThresholdCondition("memory_percent", ">", 95),
        ),
        severity="critical", message="Potential memory issue detected", cooldown_seconds=180,
    ))
```

写文件 `app/services/alerting/evaluator.py`：

```python
import asyncio
import psutil
from app.services.alerting.models import AlertContext
from app.services.alerting.engine import alert_engine
from app.services.alerting.rules import register_default_rules
from app.core.logger import logger


class AlertEvaluator:
    def __init__(self, interval_seconds: int = 60):
        self._interval = interval_seconds
        self._running = False
        register_default_rules()

    async def start(self):
        self._running = True
        logger.info(f"Alert evaluator started, interval={self._interval}s")
        while self._running:
            try:
                context = self._collect_context()
                alerts = await alert_engine.evaluate_and_notify(context)
                if alerts:
                    logger.warning(f"Triggered {len(alerts)} alerts: {[a.rule_name for a in alerts]}")
            except Exception as e:
                logger.error(f"Alert evaluation error: {e}")
            await asyncio.sleep(self._interval)

    def stop(self):
        self._running = False

    def _collect_context(self) -> AlertContext:
        return AlertContext(
            cpu_percent=psutil.cpu_percent(interval=1),
            memory_percent=psutil.virtual_memory().percent,
            disk_percent=psutil.disk_usage("/").percent,
        )


alert_evaluator = AlertEvaluator()
```

写文件 `app/services/alerting/config.py`：

```python
from dataclasses import dataclass


@dataclass
class AlertConfig:
    evaluator_interval: int = 60
    cpu_threshold: float = 90.0
    memory_threshold: float = 85.0
    disk_threshold: float = 90.0
    error_rate_threshold: float = 0.1
```

写文件 `app/services/alerting/__init__.py`：

```python
from app.services.alerting.engine import alert_engine
from app.services.alerting.evaluator import alert_evaluator
from app.services.alerting.models import AlertContext, Alert
from app.services.alerting.rules import register_default_rules
from app.services.alerting.config import AlertConfig

__all__ = [
    "alert_engine", "alert_evaluator", "AlertContext", "Alert",
    "register_default_rules", "AlertConfig",
]
```

- [ ] **Step 5: Commit**

```bash
git add app/services/alerting/
git commit -m "feat(alerting): implement alert rule engine with threshold, pattern, and composite conditions"
```

---

---

## Chunk 7: Layer 3 — 报告生成流水线

### Task 7.1: 实现 6 阶段流水线

**Files:**
- Create: `app/services/report/pipeline.py`
- Create: `app/services/report/context.py`
- Create: `app/services/report/checkpoint.py`
- Create: `app/services/report/stages/__init__.py`
- Create: `app/services/report/stages/data_collection.py`
- Create: `app/services/report/stages/content_generation.py`
- Create: `app/services/report/stages/regulation_matching.py`
- Create: `app/services/report/stages/evidence_attachment.py`
- Create: `app/services/report/stages/format_render.py`
- Create: `app/services/report/stages/final_export.py`
- Create: `app/services/report/config.py`

- [ ] **Step 1: 创建目录 + 编写 context**

```bash
mkdir -p app/services/report/stages
```

写文件 `app/services/report/context.py`：

```python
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
```

- [ ] **Step 2: 编写 pipeline + checkpoint + config**

写文件 `app/services/report/pipeline.py`：

```python
import time
from abc import ABC, abstractmethod
from typing import List, Optional
from app.services.report.context import ReportContext
from app.services.report.checkpoint import CheckpointManager
from app.core.logger import logger


class PipelineStage(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    async def execute(self, ctx: ReportContext) -> ReportContext:
        ...

    async def rollback(self, ctx: ReportContext) -> ReportContext:
        return ctx


class ReportPipeline:
    def __init__(self, stages: Optional[List[PipelineStage]] = None):
        self._stages = stages or []
        self._checkpoint = CheckpointManager()

    def add_stage(self, stage: PipelineStage):
        self._stages.append(stage)

    async def generate(self, audit_id: str) -> ReportContext:
        ctx = ReportContext(audit_id=audit_id)
        start = time.time()
        for stage in self._stages:
            try:
                logger.info(f"Stage [{stage.name}] starting for audit {audit_id}")
                ctx = await stage.execute(ctx)
                ctx.stage_results[stage.name] = "completed"
                await self._checkpoint.save(ctx)
                logger.info(f"Stage [{stage.name}] completed")
            except Exception as e:
                logger.error(f"Stage [{stage.name}] failed: {e}")
                ctx.errors.append(f"{stage.name}: {e}")
                ctx.stage_results[stage.name] = "failed"
                try:
                    ctx = await stage.rollback(ctx)
                except Exception:
                    pass
                ctx.status = "failed"
                return ctx
        ctx.status = "completed"
        ctx.stage_results["total_duration_ms"] = (time.time() - start) * 1000
        return ctx

    async def resume(self, checkpoint_id: str) -> ReportContext:
        ctx = await self._checkpoint.load(checkpoint_id)
        if not ctx:
            raise ValueError(f"Checkpoint not found: {checkpoint_id}")
        remaining_stages = [s for s in self._stages if ctx.stage_results.get(s.name) != "completed"]
        for stage in remaining_stages:
            try:
                ctx = await stage.execute(ctx)
                ctx.stage_results[stage.name] = "completed"
            except Exception as e:
                ctx.errors.append(f"{stage.name}: {e}")
                ctx.status = "failed"
                return ctx
        ctx.status = "completed"
        return ctx
```

写文件 `app/services/report/checkpoint.py`：

```python
from typing import Optional
from app.services.report.context import ReportContext
from app.core.logger import logger


class CheckpointManager:
    def __init__(self):
        self._store = {}

    async def save(self, ctx: ReportContext):
        self._store[ctx.audit_id] = ctx
        logger.debug(f"Checkpoint saved for audit {ctx.audit_id}")

    async def load(self, audit_id: str) -> Optional[ReportContext]:
        return self._store.get(audit_id)

    async def clear(self, audit_id: str):
        self._store.pop(audit_id, None)
```

写文件 `app/services/report/config.py`：

```python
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
```

- [ ] **Step 3: 编写 6 个 stage 实现**

写文件 `app/services/report/stages/__init__.py`：

```python
from app.services.report.stages.data_collection import DataCollectionStage
from app.services.report.stages.content_generation import ContentGenerationStage
from app.services.report.stages.regulation_matching import RegulationMatchingStage
from app.services.report.stages.evidence_attachment import EvidenceAttachmentStage
from app.services.report.stages.format_render import FormatRenderStage
from app.services.report.stages.final_export import FinalExportStage

__all__ = [
    "DataCollectionStage", "ContentGenerationStage", "RegulationMatchingStage",
    "EvidenceAttachmentStage", "FormatRenderStage", "FinalExportStage",
]
```

写文件 `app/services/report/stages/data_collection.py`：

```python
from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext
from app.core.logger import logger


class DataCollectionStage(PipelineStage):
    @property
    def name(self) -> str:
        return "data_collection"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        try:
            from app.audit.analyzer import audit_analyzer
            if hasattr(audit_analyzer, "get_findings"):
                ctx.findings = await audit_analyzer.get_findings(ctx.audit_id) or []
        except ImportError:
            logger.warning("audit_analyzer not available for data collection")
        ctx.title = f"审计报告 - {ctx.audit_id}"
        return ctx
```

写文件 `app/services/report/stages/content_generation.py`：

```python
from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext
from app.core.logger import logger


class ContentGenerationStage(PipelineStage):
    @property
    def name(self) -> str:
        return "content_generation"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        try:
            from app.services.llm.manager import llm_manager
            findings_text = "\n".join(
                f"{i}. {f.get('description', '')}" for i, f in enumerate(ctx.findings, 1)
            )
            prompt = f"请根据以下审计发现生成正式的审计报告内容：\n{findings_text[:4000]}"
            ctx.generated_content = await llm_manager.generate(prompt)
        except ImportError:
            parts = [f"# {ctx.title}\n\n"]
            for i, f in enumerate(ctx.findings, 1):
                parts.append(f"## 问题 {i}: {f.get('description', '')}\n")
                if f.get("amount"):
                    parts.append(f"涉及金额: {f['amount']}\n")
                if f.get("regulation"):
                    parts.append(f"相关法规: {f['regulation']}\n")
            ctx.generated_content = "\n".join(parts)
        return ctx
```

写文件 `app/services/report/stages/regulation_matching.py`：

```python
from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext
from app.core.logger import logger


class RegulationMatchingStage(PipelineStage):
    @property
    def name(self) -> str:
        return "regulation_matching"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        try:
            from app.services.knowledge.knowledge_search import search_regulations
            for finding in ctx.findings:
                keywords = finding.get("description", "")[:100]
                result = await search_regulations(keywords)
                if result:
                    finding["regulation"] = finding.get("regulation") or result[0].get("title", "")
                    ctx.regulations.append({"finding": finding.get("description", ""), "regulation": result[0]})
        except ImportError:
            logger.debug("Knowledge search not available, using existing regulations")
            for f in ctx.findings:
                if f.get("regulation"):
                    ctx.regulations.append(f)
        return ctx
```

写文件 `app/services/report/stages/evidence_attachment.py`：

```python
from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext
from app.core.logger import logger


class EvidenceAttachmentStage(PipelineStage):
    @property
    def name(self) -> str:
        return "evidence_attachment"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        try:
            from app.services.evidence_service import get_evidence_for_audit
            ctx.evidence_items = await get_evidence_for_audit(ctx.audit_id) or []
        except ImportError:
            logger.debug("Evidence service not available")
        return ctx
```

写文件 `app/services/report/stages/format_render.py`：

```python
from jinja2 import Environment, BaseLoader
from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext
from app.core.logger import logger


class FormatRenderStage(PipelineStage):
    @property
    def name(self) -> str:
        return "format_render"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        template_str = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>{{ title }}</title>
<style>body{font-family:SimSun,serif;font-size:14px;line-height:1.8}
h1{text-align:center;font-size:22px}h2{font-size:16px}
table{border-collapse:collapse;width:100%}th,td{border:1px solid #333;padding:8px}
th{background:#4472C4;color:#fff}</style></head><body>
<h1>{{ title }}</h1>
{% if content %}<div>{{ content | replace('\n', '<br>') }}</div>{% endif %}
{% if findings %}
<h2>审计发现</h2>
<table><thead><tr><th>序号</th><th>问题描述</th><th>严重程度</th><th>相关法规</th><th>涉及金额</th></tr></thead><tbody>
{% for f in findings %}
<tr><td>{{ loop.index }}</td><td>{{ f.get('description','') }}</td>
<td>{{ f.get('severity','') }}</td><td>{{ f.get('regulation','') }}</td>
<td>{{ f.get('amount','') }}</td></tr>
{% endfor %}</tbody></table>{% endif %}
{% if regulations %}<h2>适用法规</h2><ul>
{% for r in regulations %}<li>{{ r }}</li>{% endfor %}</ul>{% endif %}
{% if evidence_items %}<h2>证据材料</h2><ul>
{% for e in evidence_items %}<li>{{ e }}</li>{% endfor %}</ul>{% endif %}
</body></html>"""
        env = Environment(loader=BaseLoader())
        template = env.from_string(template_str)
        ctx.rendered_html = template.render(
            title=ctx.title or "审计报告",
            content=ctx.generated_content or "",
            findings=ctx.findings,
            regulations=[r.get("regulation", str(r)) for r in ctx.regulations],
            evidence_items=[e.get("name", str(e)) for e in ctx.evidence_items],
        )
        return ctx
```

写文件 `app/services/report/stages/final_export.py`：

```python
from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext
from app.core.logger import logger


class FinalExportStage(PipelineStage):
    @property
    def name(self) -> str:
        return "final_export"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        if not ctx.rendered_html:
            ctx.rendered_html = "<html><body><h1>审计报告</h1></body></html>"
        try:
            from app.services.export import export_pipeline, ExportData, ExportOptions, ExportFormat
            data = ExportData(
                title=ctx.title or "审计报告",
                content=ctx.generated_content or "",
                findings=ctx.findings,
            )
            result = await export_pipeline.execute(data, ExportOptions(format=ExportFormat.PDF))
            if result.success:
                ctx.final_bytes = result.data
                logger.info(f"Final export: PDF generated, {len(result.data)} bytes")
            else:
                ctx.errors.append(f"Export failed: {result.error}")
        except ImportError:
            ctx.final_bytes = ctx.rendered_html.encode("utf-8")
        return ctx
```

- [ ] **Step 4: 初始化默认流水线 + 验证**

临时验证脚本：
```bash
python -c "
from app.services.report.pipeline import ReportPipeline
from app.services.report.stages import DataCollectionStage, ContentGenerationStage, FormatRenderStage

pipeline = ReportPipeline()
pipeline.add_stage(DataCollectionStage())
pipeline.add_stage(ContentGenerationStage())
pipeline.add_stage(FormatRenderStage())
print(f'ReportPipeline initialized with {len(pipeline._stages)} stages')
"
```

- [ ] **Step 5: Commit**

```bash
git add app/services/report/pipeline.py app/services/report/context.py app/services/report/checkpoint.py app/services/report/stages/ app/services/report/config.py
git commit -m "feat(report): implement 6-stage report generation pipeline with checkpoint"
```

---

### Task 7.2: 适配旧 report_service.py 集成新流水线

**Files:**
- Modify: `app/services/report_service.py`

- [ ] **Step 1: 替换 TODO（正式文档生成）**

```python
from app.services.report.pipeline import ReportPipeline
from app.services.report.stages import (
    DataCollectionStage, ContentGenerationStage, RegulationMatchingStage,
    EvidenceAttachmentStage, FormatRenderStage, FinalExportStage,
)

async def generate_formal_report(audit_id: str):
    pipeline = ReportPipeline([
        DataCollectionStage(),
        ContentGenerationStage(),
        RegulationMatchingStage(),
        EvidenceAttachmentStage(),
        FormatRenderStage(),
        FinalExportStage(),
    ])
    result = await pipeline.generate(audit_id)
    return {
        "status": result.status,
        "content": result.generated_content,
        "html": result.rendered_html,
        "pdf_bytes": result.final_bytes,
        "errors": result.errors,
    }
```

- [ ] **Step 2: Commit**

```bash
git add app/services/report_service.py
git commit -m "feat(report): integrate ReportPipeline into report_service"
```

---

---

## Chunk 8: Layer 3 — 审查通知编排器 + 辅助模块 + 最终集成

### Task 8.1: 实现审查通知编排器

**Files:**
- Create: `app/services/review/notification_orchestrator.py`
- Create: `app/services/review/triggers.py`
- Create: `app/services/review/workflows/__init__.py`
- Create: `app/services/review/workflows/audit_review.py`
- Create: `app/services/review/workflows/bid_review.py`
- Create: `app/services/review/workflows/quality_review.py`

- [ ] **Step 1: 创建目录 + 编写 orchestrator**

```bash
mkdir -p app/services/review/workflows app/services/review/templates
```

写文件 `app/services/review/notification_orchestrator.py`：

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, List
from enum import Enum
from app.services.notification.dispatcher import notification_dispatcher
from app.services.notification.base import Message, Priority
from app.core.logger import logger


class ReviewEventType(str, Enum):
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    REJECTED = "rejected"
    ESCALATED = "escalated"


@dataclass
class ReviewEvent:
    event_type: ReviewEventType
    review_id: str
    review_type: str
    assignee: str = ""
    reviewer: str = ""
    task_name: str = ""
    deadline: str = ""
    context: Dict[str, Any] = field(default_factory=dict)


class WorkflowNotifier(ABC):
    @property
    @abstractmethod
    def workflow_type(self) -> str:
        ...

    @abstractmethod
    async def on_assigned(self, event: ReviewEvent) -> None:
        ...

    @abstractmethod
    async def on_completed(self, event: ReviewEvent) -> None:
        ...

    async def on_rejected(self, event: ReviewEvent) -> None:
        pass

    async def on_escalated(self, event: ReviewEvent) -> None:
        pass


class NotificationOrchestrator:
    def __init__(self):
        self._workflows: Dict[str, WorkflowNotifier] = {}
        self._ensure_workflows()

    def _ensure_workflows(self):
        from app.services.review.workflows import AuditReviewNotifier, BidReviewNotifier, QualityReviewNotifier
        for cls in [AuditReviewNotifier, BidReviewNotifier, QualityReviewNotifier]:
            try:
                wf = cls()
                self._workflows[wf.workflow_type] = wf
                logger.info(f"Registered review workflow: {wf.workflow_type}")
            except Exception as e:
                logger.warning(f"Failed to register {cls.__name__}: {e}")

    async def handle_event(self, event: ReviewEvent) -> None:
        wf = self._workflows.get(event.review_type)
        if not wf:
            wf = self._workflows.get("audit_review", None)
            if not wf:
                return
        handler_map = {
            ReviewEventType.ASSIGNED: wf.on_assigned,
            ReviewEventType.COMPLETED: wf.on_completed,
            ReviewEventType.REJECTED: wf.on_rejected,
            ReviewEventType.ESCALATED: wf.on_escalated,
        }
        handler = handler_map.get(event.event_type)
        if handler:
            try:
                await handler(event)
            except Exception as e:
                logger.error(f"Workflow handler failed: {e}")


review_orchestrator = NotificationOrchestrator()
```

- [ ] **Step 2: 编写 workflows**

写文件 `app/services/review/workflows/__init__.py`：

```python
from app.services.review.workflows.audit_review import AuditReviewNotifier
from app.services.review.workflows.bid_review import BidReviewNotifier
from app.services.review.workflows.quality_review import QualityReviewNotifier

__all__ = ["AuditReviewNotifier", "BidReviewNotifier", "QualityReviewNotifier"]
```

写文件 `app/services/review/workflows/audit_review.py`：

```python
from app.services.review.notification_orchestrator import WorkflowNotifier, ReviewEvent
from app.services.notification.dispatcher import notification_dispatcher
from app.services.notification.base import Message, Priority


class AuditReviewNotifier(WorkflowNotifier):
    @property
    def workflow_type(self) -> str:
        return "audit_review"

    async def on_assigned(self, event: ReviewEvent):
        await notification_dispatcher.dispatch(Message(
            title=f"审计审查任务: {event.task_name}",
            content=f"审查ID: {event.review_id}\n分配人: {event.assignee}\n截止日期: {event.deadline}",
            recipients=[event.assignee],
            priority=Priority.NORMAL,
            template="review_assigned",
            template_vars={"task_name": event.task_name, "assignee": event.assignee, "deadline": event.deadline},
        ))

    async def on_completed(self, event: ReviewEvent):
        await notification_dispatcher.dispatch(Message(
            title=f"审查完成: {event.task_name}",
            content=f"审查ID: {event.review_id} 已完成",
            priority=Priority.NORMAL,
            template_vars={"task_name": event.task_name},
        ))
```

写文件 `app/services/review/workflows/bid_review.py` 和 `quality_review.py`（类似结构）。

- [ ] **Step 3: 编写 triggers.py**

写文件 `app/services/review/triggers.py`：

```python
from app.services.review.notification_orchestrator import review_orchestrator, ReviewEvent, ReviewEventType


async def trigger_assigned(review_id: str, review_type: str, assignee: str, task_name: str = "", deadline: str = ""):
    await review_orchestrator.handle_event(ReviewEvent(
        event_type=ReviewEventType.ASSIGNED,
        review_id=review_id,
        review_type=review_type,
        assignee=assignee,
        task_name=task_name or review_id,
        deadline=deadline,
    ))


async def trigger_completed(review_id: str, review_type: str, reviewer: str = "", task_name: str = ""):
    await review_orchestrator.handle_event(ReviewEvent(
        event_type=ReviewEventType.COMPLETED,
        review_id=review_id,
        review_type=review_type,
        reviewer=reviewer,
        task_name=task_name or review_id,
    ))
```

- [ ] **Step 4: Commit**

```bash
git add app/services/review/notification_orchestrator.py app/services/review/triggers.py app/services/review/workflows/
git commit -m "feat(review): implement notification orchestrator with audit, bid, and quality workflows"
```

---

### Task 8.2: 辅助模块 — 知识库集成 + 格式扩展

**Files:**
- Create: `app/services/training_data/integration.py`
- Create: `app/services/training_data/regulation_fetcher.py`
- Create: `app/services/training_data/case_fetcher.py`
- Create: `app/services/training_data/syncer.py`
- Modify: `app/api/contract_risk_api.py`

- [ ] **Step 1: 创建目录 + 编写 integration.py**

```bash
mkdir -p app/services/training_data
```

写文件 `app/services/training_data/integration.py`：

```python
from app.core.logger import logger


class KnowledgeIntegration:
    def __init__(self, fetcher=None):
        self._fetcher = fetcher

    async def fetch_regulations(self, query: str = "", limit: int = 50):
        try:
            from app.services.knowledge.knowledge_search import search_regulations
            return await search_regulations(query, limit=limit)
        except ImportError:
            logger.warning("Knowledge service not available for training data")
            return []

    async def fetch_cases(self, query: str = "", limit: int = 50):
        try:
            from app.services.knowledge.knowledge_search import search_cases
            return await search_cases(query, limit=limit)
        except ImportError:
            return []
```

写文件 `app/services/training_data/regulation_fetcher.py`：

```python
from app.services.training_data.integration import KnowledgeIntegration
from app.core.logger import logger


class RegulationFetcher:
    def __init__(self):
        self._integration = KnowledgeIntegration()

    async def fetch_all(self, limit: int = 100):
        regulations = await self._integration.fetch_regulations(limit=limit)
        logger.info(f"Fetched {len(regulations)} regulations")
        return regulations

    async def fetch_by_category(self, category: str, limit: int = 50):
        regulations = await self._integration.fetch_regulations(query=category, limit=limit)
        return [r for r in regulations if category in str(r).lower()]
```

写文件 `app/services/training_data/case_fetcher.py` 和 `syncer.py`（类似）。

- [ ] **Step 2: 扩展 contract_risk_api.py**

在 `app/api/contract_risk_api.py` 中添加格式支持：

```python
# 扩展支持格式列表
try:
    from app.services.document.manager import document_manager
    SUPPORTED_FORMATS = ['.' + f for f in document_manager.supported_formats()]
except ImportError:
    SUPPORTED_FORMATS = [".pdf", ".docx", ".xlsx", ".doc", ".txt", ".png", ".jpg", ".tiff"]
```

- [ ] **Step 3: Commit**

```bash
git add app/services/training_data/ app/api/contract_risk_api.py
git commit -m "feat(aux): add knowledge integration for training data, extend contract risk formats"
```

---

### Task 8.3: 最终集成 — 清理旧 TODO + 全链路验证

**Files:**
- Modify: `app/services/exception_service.py` (cleanup remaining TODO comments)
- Modify: `app/services/review_service.py` (cleanup remaining TODO comments)

- [ ] **Step 1: 清理所有剩余 TODO 注释**

全局搜索所有 `# TODO:` 和 `# FIXME:`，逐一确认已在各 Chunk 中处理完毕。

```bash
grep -rn "TODO\|FIXME" app/ --include="*.py" | grep -v "__pycache__" | grep -v ".pyc"
```

- [ ] **Step 2: 全链路验证**

```bash
python -c "
# Layer 1
from app.services.document.manager import document_manager
from app.services.embedding.service import EmbeddingService
from app.services.embedding.providers import MockProvider
from app.services.extraction.pipeline import ExtractionPipeline
from app.services.extraction.extractors import RegexExtractor, KeywordExtractor
# Layer 2
from app.services.export import export_pipeline
from app.services.notification.dispatcher import notification_dispatcher
from app.services.alerting.engine import alert_engine
# Layer 3
from app.services.report.pipeline import ReportPipeline
from app.services.review.notification_orchestrator import review_orchestrator

print('ALL MODULES IMPORTABLE')
print(f'Document formats: {document_manager.supported_formats()}')
svc = EmbeddingService(MockProvider(384))
print(f'Embedding dim: {svc.dimension}')
print(f'Export formats: {export_pipeline.list_formats()}')
print('Integration verification PASSED')
"
```

- [ ] **Step 3: 最终 Commit**

```bash
git add -A
git commit -m "feat(final-mile): complete all 26 TODO implementations, all 3 layers integrated

Layer 1: Document parsing engine, Embedding service, Entity extraction pipeline
Layer 2: Document export chain (PDF/Excel/Word/HTML), Notification system (Email/InApp/Webhook/Log), Alert rule engine
Layer 3: Report generation pipeline (6 stages + checkpoint), Review notification orchestrator
Auxiliary: Knowledge integration for training data, Contract risk format extension

Total: ~66 new files, ~6460 lines of code, 26 TODOs eliminated"
```

---

---

## 计划总结

| Chunk | 模块 | 新文件 | Tasks |
|-------|------|--------|-------|
| Chunk 1 | 文档解析引擎 | 9 | 5 |
| Chunk 2 | Embedding 服务 | 9 | 4 |
| Chunk 3 | 实体提取器 | 8 | 3 |
| Chunk 4 | 文档导出链 | 13 | 3 |
| Chunk 5 | 通知通道体系 | 14 | 3 |
| Chunk 6 | 告警规则引擎 | 11 | 1 |
| Chunk 7 | 报告生成流水线 | 11 | 2 |
| Chunk 8 | 审查通知 + 辅助 | 10 | 3 |
| **合计** | | **~85** | **24** |

**执行顺序**: Chunk 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8（严格自底向上）</think>Plan 已保存。让我继续编写剩余的 Chunk 5-8，然后一次性提交完整计划。

<｜DSML｜tool_calls>
<｜DSML｜invoke name="Read">
<｜DSML｜parameter name="file_path" string="true">e:\audit\docs\superpowers\plans\2026-05-10-audit-system-final-mile-optimization.md