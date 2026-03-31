import os
import re
from typing import List, Callable, Optional, Tuple
from pathlib import Path
from ..models import Document, PageContent
from .batch_importer import BatchImporter


class DocumentParser:
    def __init__(self):
        self.supported_extensions = ['.pdf', '.docx', '.doc', '.txt']
        self.batch_importer = BatchImporter()

    def parse(
        self,
        file_path: str,
        progress_callback: Optional[Callable[[str, int, int], None]] = None
    ) -> Document:
        ext = Path(file_path).suffix.lower()

        if ext in ['.pdf', '.docx', '.doc', '.txt']:
            results = self.batch_importer.import_batch([file_path])
            if results and len(results) > 0 and results[0].success:
                import_result = results[0]
                
                page_content = PageContent(
                    page_num=1,
                    text=import_result.content or "",
                    images=[]
                )
                
                return Document(
                    file_path=file_path,
                    file_name=import_result.file_name,
                    total_pages=import_result.page_count or 1,
                    content=[page_content],
                    metadata=import_result.metadata or {}
                )
            else:
                error_msg = results[0].error_message if results else "Unknown error"
                raise ValueError(f"Failed to parse {ext} file: {error_msg}")
        else:
            raise ValueError(f"Unsupported file format: {ext}")

    def _parse_pdf(
        self,
        file_path: str,
        progress_callback: Optional[Callable[[str, int, int], None]] = None
    ) -> Document:
        try:
            from PyPDF2 import PdfReader
        except ImportError:
            try:
                import pypdf as PdfReader
            except ImportError:
                raise ImportError("PyPDF2 or pypdf is required for PDF parsing")

        content: List[PageContent] = []
        reader = PdfReader(file_path)
        total_pages = len(reader.pages)

        for page_num, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            page_content = PageContent(
                page_num=page_num,
                text=text,
                images=[]
            )
            content.append(page_content)

            if progress_callback:
                progress_callback("PDF解析中", page_num, total_pages)

        metadata = {
            "title": reader.metadata.title if reader.metadata else None,
            "author": reader.metadata.author if reader.metadata else None,
        }

        return Document(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            total_pages=total_pages,
            content=content,
            metadata=metadata
        )

    def _parse_docx(
        self,
        file_path: str,
        progress_callback: Optional[Callable[[str, int, int], None]] = None
    ) -> Document:
        try:
            from docx import Document as DocxReader
        except ImportError:
            raise ImportError("python-docx is required for DOCX parsing")

        doc = DocxReader(file_path)
        full_text = []
        for para in doc.paragraphs:
            full_text.append(para.text)

        text = "\n".join(full_text)
        page_content = PageContent(
            page_num=1,
            text=text,
            images=[]
        )

        if progress_callback:
            progress_callback("DOCX解析中", 1, 1)

        return Document(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            total_pages=1,
            content=[page_content],
            metadata={}
        )

    def _parse_txt(
        self,
        file_path: str,
        progress_callback: Optional[Callable[[str, int, int], None]] = None
    ) -> Document:
        with open(file_path, 'r', encoding='utf-8') as f:
            text = f.read()

        page_content = PageContent(
            page_num=1,
            text=text,
            images=[]
        )

        if progress_callback:
            progress_callback("TXT解析中", 1, 1)

        return Document(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            total_pages=1,
            content=[page_content],
            metadata={}
        )

    def extract_text_chunks(
        self,
        document: Document,
        chunk_size: int = 500,
        overlap: int = 50
    ) -> List[Tuple[int, str]]:
        chunks = []
        for page in document.content:
            text = page.text
            start = 0
            while start < len(text):
                end = start + chunk_size
                chunk = text[start:end]
                chunks.append((page.page_num, chunk))
                start += chunk_size - overlap
        return chunks

    def ocr_image(self, image_path: str) -> str:
        try:
            import pytesseract
            from PIL import Image
            img = Image.open(image_path)
            return pytesseract.image_to_string(img, lang='chi_sim')
        except ImportError:
            return "[OCR需要安装pytesseract和PIL]"
        except Exception as e:
            return f"[OCR失败: {str(e)}]"