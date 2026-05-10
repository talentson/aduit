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