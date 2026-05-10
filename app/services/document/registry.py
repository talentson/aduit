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