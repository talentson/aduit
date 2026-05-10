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