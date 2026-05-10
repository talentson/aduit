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


_registry = ExporterRegistry()