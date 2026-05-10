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