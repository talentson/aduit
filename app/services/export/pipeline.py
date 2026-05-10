from typing import List, Optional
from app.services.export.base import ExportData, ExportOptions, ExportResult
from app.services.export.registry import _registry as export_registry
from app.core.logger import logger


class ExportPipeline:
    def __init__(self):
        self._ensure_providers()

    def _ensure_providers(self):
        from app.services.export.providers import PDFExporter, ExcelExporter, WordExporter, HTMLExporter
        registered = list(export_registry._exporters.keys())
        for cls in [PDFExporter, ExcelExporter, WordExporter, HTMLExporter]:
            if cls.__name__ not in registered:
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
        return [f for f in export_registry._exporters.keys() if not f.startswith("Export") and not f.endswith("Exporter")]


export_pipeline = ExportPipeline()