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