"""
增强文档解析器
支持PDF表格/图片提取、OCR识别、多格式深度解析
"""

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass

from app.core.logger import logger


@dataclass
class ParsedDocument:
    """解析后的文档"""

    format: str
    title: str
    content: str
    chunks: List[str]
    tables: List[Dict[str, Any]]
    images: List[Dict[str, Any]]
    metadata: Dict[str, Any]
    error: Optional[str] = None


class EnhancedDocumentParser:
    """增强文档解析器"""

    SUPPORTED_FORMATS = [
        ".pdf",
        ".docx",
        ".doc",
        ".md",
        ".txt",
        ".html",
        ".xlsx",
        ".xls",
        ".jpg",
        ".jpeg",
        ".png",
        ".bmp",
        ".tiff",
    ]

    def __init__(self, enable_ocr: bool = True, ocr_language: str = "chi_sim+eng"):
        self.enable_ocr = enable_ocr
        self.ocr_language = ocr_language
        self._init_parsers()

    def _init_parsers(self):
        """初始化解析器依赖"""
        self.pdf_available = False
        self.ocr_available = False
        self.docx_available = False
        self.excel_available = False

        try:
            import fitz

            self.pdf_available = True
            logger.info("PyMuPDF可用，支持高级PDF解析")
        except ImportError:
            logger.warning("PyMuPDF未安装，PDF解析功能受限")

        try:
            import pytesseract
            from PIL import Image

            self.ocr_available = True
            logger.info("OCR引擎可用")
        except ImportError:
            logger.warning("OCR引擎未安装")

        try:
            from docx import Document

            self.docx_available = True
        except ImportError:
            pass

        try:
            import pandas as pd

            self.excel_available = True
        except ImportError:
            pass

    def parse(self, file_path: str) -> ParsedDocument:
        """解析文档"""
        ext = Path(file_path).suffix.lower()

        if ext not in self.SUPPORTED_FORMATS:
            return ParsedDocument(
                format=ext.lstrip("."),
                title=Path(file_path).stem,
                content="",
                chunks=[],
                tables=[],
                images=[],
                metadata={},
                error=f"不支持的格式: {ext}",
            )

        parsers = {
            ".pdf": self._parse_pdf,
            ".docx": self._parse_docx,
            ".doc": self._parse_doc,
            ".xlsx": self._parse_excel,
            ".xls": self._parse_excel,
            ".md": self._parse_markdown,
            ".txt": self._parse_text,
            ".html": self._parse_html,
            ".jpg": self._parse_image,
            ".jpeg": self._parse_image,
            ".png": self._parse_image,
            ".bmp": self._parse_image,
            ".tiff": self._parse_image,
        }

        try:
            return parsers[ext](file_path)
        except Exception as e:
            logger.error(f"文档解析失败: {file_path}, 错误: {e}")
            format_names = {
                ".pdf": "pdf",
                ".docx": "docx",
                ".doc": "doc",
                ".xlsx": "excel",
                ".xls": "excel",
                ".md": "markdown",
                ".txt": "text",
                ".html": "html",
                ".jpg": "image",
                ".jpeg": "image",
                ".png": "image",
                ".bmp": "image",
                ".tiff": "image",
            }
            return ParsedDocument(
                format=format_names.get(ext, ext.lstrip(".")),
                title=Path(file_path).stem,
                content="",
                chunks=[],
                tables=[],
                images=[],
                metadata={},
                error=str(e),
            )

    def _parse_pdf(self, file_path: str) -> ParsedDocument:
        """解析PDF - 支持表格、图片、OCR"""
        if not self.pdf_available:
            return self._parse_pdf_fallback(file_path)

        try:
            import fitz

            doc = fitz.open(file_path)
            text_parts = []
            tables = []
            images = []

            for page_num in range(len(doc)):
                page = doc[page_num]

                page_text = page.get_text()
                if page_text.strip():
                    text_parts.append(f"[页 {page_num + 1}]\n{page_text}")

                page_tables = self._extract_pdf_tables(page, page_num)
                tables.extend(page_tables)

                page_images = self._extract_pdf_images(page, page_num, file_path)
                images.extend(page_images)

            if self.enable_ocr and self.ocr_available:
                ocr_text = self._ocr_pdf_pages(doc)
                if ocr_text:
                    text_parts.append(f"[OCR识别内容]\n{ocr_text}")

            doc.close()

            full_text = "\n\n".join(text_parts)
            title = Path(file_path).stem

            return ParsedDocument(
                format="pdf",
                title=title,
                content=full_text,
                chunks=self._chunk_text(full_text),
                tables=tables,
                images=images,
                metadata={"pages": len(doc), "has_ocr": self.enable_ocr},
            )
        except Exception as e:
            logger.error(f"PDF解析失败: {e}")
            return self._parse_pdf_fallback(file_path)

    def _extract_pdf_tables(self, page, page_num: int) -> List[Dict[str, Any]]:
        """从PDF页面提取表格"""
        tables = []
        try:
            import fitz

            tabs = page.find_tables()
            for tab_num, tab in enumerate(tabs):
                table_data = []
                for row in tab.extract():
                    row_data = [str(cell).strip() if cell else "" for cell in row]
                    if any(row_data):
                        table_data.append(row_data)

                if table_data:
                    tables.append(
                        {
                            "page": page_num + 1,
                            "table_num": tab_num + 1,
                            "data": table_data,
                            "rows": len(table_data),
                            "cols": len(table_data[0]) if table_data else 0,
                        }
                    )
        except Exception as e:
            logger.debug(f"表格提取失败: {e}")

        return tables

    def _extract_pdf_images(
        self, page, page_num: int, file_path: str
    ) -> List[Dict[str, Any]]:
        """从PDF页面提取图片"""
        images = []
        try:
            import fitz

            image_list = page.get_images(full=True)
            for img_num, img_info in enumerate(image_list):
                xref = img_info[0]
                base_image = doc.extract_image(xref)

                if base_image:
                    image_data = base_image["image"]
                    image_ext = base_image["ext"]

                    img_dir = Path(file_path).parent / "extracted_images"
                    img_dir.mkdir(exist_ok=True)

                    img_filename = f"{Path(file_path).stem}_p{page_num + 1}_img{img_num + 1}.{image_ext}"
                    img_path = img_dir / img_filename

                    with open(img_path, "wb") as f:
                        f.write(image_data)

                    ocr_text = ""
                    if self.enable_ocr and self.ocr_available:
                        ocr_text = self._ocr_image(str(img_path))

                    images.append(
                        {
                            "page": page_num + 1,
                            "image_num": img_num + 1,
                            "path": str(img_path),
                            "format": image_ext,
                            "size": len(image_data),
                            "ocr_text": ocr_text,
                        }
                    )
        except Exception as e:
            logger.debug(f"图片提取失败: {e}")

        return images

    def _ocr_pdf_pages(self, doc) -> str:
        """对PDF页面进行OCR"""
        ocr_texts = []
        try:
            import fitz
            import pytesseract
            from PIL import Image
            import io

            for page_num in range(len(doc)):
                page = doc[page_num]
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
                img_data = pix.tobytes("png")
                img = Image.open(io.BytesIO(img_data))

                text = pytesseract.image_to_string(img, lang=self.ocr_language)
                if text.strip():
                    ocr_texts.append(f"[页 {page_num + 1} OCR]\n{text}")
        except Exception as e:
            logger.warning(f"OCR处理失败: {e}")

        return "\n\n".join(ocr_texts)

    def _ocr_image(self, image_path: str) -> str:
        """对图片进行OCR"""
        try:
            import pytesseract
            from PIL import Image

            img = Image.open(image_path)
            text = pytesseract.image_to_string(img, lang=self.ocr_language)
            return text.strip()
        except Exception as e:
            logger.debug(f"图片OCR失败: {e}")
            return ""

    def _parse_pdf_fallback(self, file_path: str) -> ParsedDocument:
        """PDF解析降级方案"""
        try:
            import PyPDF2

            text_parts = []
            with open(file_path, "rb") as f:
                reader = PyPDF2.PdfReader(f)
                for page_num, page in enumerate(reader.pages):
                    text = page.extract_text()
                    if text:
                        text_parts.append(f"[页 {page_num + 1}]\n{text}")

            full_text = "\n\n".join(text_parts)
            return ParsedDocument(
                format="pdf",
                title=Path(file_path).stem,
                content=full_text,
                chunks=self._chunk_text(full_text),
                tables=[],
                images=[],
                metadata={"pages": len(reader.pages), "fallback": True},
            )
        except Exception as e:
            return ParsedDocument(
                format="pdf",
                title=Path(file_path).stem,
                content="",
                chunks=[],
                tables=[],
                images=[],
                metadata={},
                error=f"PDF解析失败: {e}",
            )

    def _parse_docx(self, file_path: str) -> ParsedDocument:
        """解析Word文档"""
        if not self.docx_available:
            return ParsedDocument(
                format="docx",
                title=Path(file_path).stem,
                content="",
                chunks=[],
                tables=[],
                images=[],
                metadata={},
                error="python-docx未安装",
            )

        try:
            from docx import Document

            doc = Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            tables = []

            for tab_num, table in enumerate(doc.tables):
                table_data = []
                for row in table.rows:
                    row_data = [cell.text.strip() for cell in row.cells]
                    if any(row_data):
                        table_data.append(row_data)
                if table_data:
                    tables.append(
                        {
                            "table_num": tab_num + 1,
                            "data": table_data,
                            "rows": len(table_data),
                            "cols": len(table_data[0]) if table_data else 0,
                        }
                    )

            images = self._extract_docx_images(doc, file_path)

            full_text = "\n".join(paragraphs)
            return ParsedDocument(
                format="docx",
                title=Path(file_path).stem,
                content=full_text,
                chunks=self._chunk_text(full_text),
                tables=tables,
                images=images,
                metadata={"paragraphs": len(paragraphs)},
            )
        except Exception as e:
            return ParsedDocument(
                format="docx",
                title=Path(file_path).stem,
                content="",
                chunks=[],
                tables=[],
                images=[],
                metadata={},
                error=str(e),
            )

    def _extract_docx_images(self, doc, file_path: str) -> List[Dict[str, Any]]:
        """从Word文档提取图片"""
        images = []
        try:
            import zipfile
            import shutil

            img_dir = Path(file_path).parent / "extracted_images"
            img_dir.mkdir(exist_ok=True)

            with zipfile.ZipFile(file_path, "r") as z:
                for name in z.namelist():
                    if name.startswith("word/media/"):
                        img_data = z.read(name)
                        img_filename = f"{Path(file_path).stem}_{Path(name).name}"
                        img_path = img_dir / img_filename

                        with open(img_path, "wb") as f:
                            f.write(img_data)

                        ocr_text = ""
                        if self.enable_ocr and self.ocr_available:
                            ocr_text = self._ocr_image(str(img_path))

                        images.append(
                            {
                                "path": str(img_path),
                                "format": Path(name).suffix,
                                "size": len(img_data),
                                "ocr_text": ocr_text,
                            }
                        )
        except Exception as e:
            logger.debug(f"Word图片提取失败: {e}")

        return images

    def _parse_doc(self, file_path: str) -> ParsedDocument:
        return ParsedDocument(
            format="doc",
            title=Path(file_path).stem,
            content="",
            chunks=[],
            tables=[],
            images=[],
            metadata={},
            error="DOC格式需要转换为DOCX",
        )

    def _parse_excel(self, file_path: str) -> ParsedDocument:
        """解析Excel文件"""
        if not self.excel_available:
            return ParsedDocument(
                format="excel",
                title=Path(file_path).stem,
                content="",
                chunks=[],
                tables=[],
                images=[],
                metadata={},
                error="pandas未安装",
            )

        try:
            import pandas as pd

            tables = []
            content_parts = []

            xl_file = pd.ExcelFile(file_path)
            for sheet_name in xl_file.sheet_names:
                df = pd.read_excel(file_path, sheet_name=sheet_name)
                table_data = [list(df.columns)]
                for _, row in df.iterrows():
                    row_data = list(row.fillna("").astype(str))
                    if any(row_data):
                        table_data.append(row_data)

                if table_data:
                    tables.append(
                        {
                            "sheet_name": sheet_name,
                            "data": table_data,
                            "rows": len(table_data),
                            "cols": len(table_data[0]) if table_data else 0,
                        }
                    )

                sheet_text = f"工作表: {sheet_name}\n"
                for _, row in df.iterrows():
                    row_text = " | ".join(
                        [str(cell) for cell in row.fillna("") if str(cell).strip()]
                    )
                    if row_text:
                        sheet_text += row_text + "\n"
                content_parts.append(sheet_text)

            full_text = "\n".join(content_parts)
            return ParsedDocument(
                format="excel",
                title=Path(file_path).stem,
                content=full_text,
                chunks=self._chunk_text(full_text),
                tables=tables,
                images=[],
                metadata={"sheets": len(xl_file.sheet_names)},
            )
        except Exception as e:
            return ParsedDocument(
                format="excel",
                title=Path(file_path).stem,
                content="",
                chunks=[],
                tables=[],
                images=[],
                metadata={},
                error=str(e),
            )

    def _parse_image(self, file_path: str) -> ParsedDocument:
        """解析图片（OCR）"""
        if not self.ocr_available:
            return ParsedDocument(
                format="image",
                title=Path(file_path).stem,
                content="",
                chunks=[],
                tables=[],
                images=[{"path": file_path}],
                metadata={},
                error="OCR引擎未安装",
            )

        try:
            import pytesseract
            from PIL import Image

            img = Image.open(file_path)
            text = pytesseract.image_to_string(img, lang=self.ocr_language)

            return ParsedDocument(
                format="image",
                title=Path(file_path).stem,
                content=text,
                chunks=self._chunk_text(text),
                tables=[],
                images=[{"path": file_path, "ocr_applied": True}],
                metadata={"ocr_applied": True, "language": self.ocr_language},
            )
        except Exception as e:
            return ParsedDocument(
                format="image",
                title=Path(file_path).stem,
                content="",
                chunks=[],
                tables=[],
                images=[],
                metadata={},
                error=str(e),
            )

    def _parse_markdown(self, file_path: str) -> ParsedDocument:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        return ParsedDocument(
            format="markdown",
            title=self._extract_markdown_title(content) or Path(file_path).stem,
            content=content,
            chunks=self._chunk_text(content),
            tables=[],
            images=[],
            metadata={"headings": self._extract_headings(content)},
        )

    def _parse_text(self, file_path: str) -> ParsedDocument:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        return ParsedDocument(
            format="text",
            title=Path(file_path).stem,
            content=content,
            chunks=self._chunk_text(content),
            tables=[],
            images=[],
            metadata={},
        )

    def _parse_html(self, file_path: str) -> ParsedDocument:
        try:
            from bs4 import BeautifulSoup

            with open(file_path, "r", encoding="utf-8") as f:
                soup = BeautifulSoup(f.read(), "html.parser")
            for tag in soup(["script", "style"]):
                tag.decompose()
            content = soup.get_text(separator="\n")
            title = soup.title.string if soup.title else Path(file_path).stem
            return ParsedDocument(
                format="html",
                title=title,
                content=content,
                chunks=self._chunk_text(content),
                tables=[],
                images=[],
                metadata={},
            )
        except ImportError:
            return self._parse_text(file_path)

    def _chunk_text(
        self, text: str, chunk_size: int = 500, overlap: int = 50
    ) -> List[str]:
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) <= chunk_size:
            return [text] if text else []
        chunks = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            if end < len(text):
                newline_pos = text.rfind("\n", start, end)
                if newline_pos > start:
                    end = newline_pos
            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)
            start = end - overlap
        return chunks

    def _extract_markdown_title(self, content: str) -> Optional[str]:
        match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
        return match.group(1).strip() if match else None

    def _extract_headings(self, content: str) -> List[str]:
        headings = re.findall(r"^(#{1,6})\s+(.+)$", content, re.MULTILINE)
        return [h[1].strip() for h in headings]
