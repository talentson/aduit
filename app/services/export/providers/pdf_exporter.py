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

    async def export(self, data: ExportData, options=None) -> ExportResult:
        opts = options or ExportOptions()
        try:
            ctx = ExportContext(
                template=data.metadata.get("template", "audit_report"),
                variables={"data": data, "title": data.title, "findings": data.findings},
                style_config=StyleConfig(),
                page_config=PageConfig(size=opts.page_size, orientation="landscape" if opts.landscape else "portrait"),
                watermark=opts.watermark_text if opts.include_watermark else None,
            )
            html = await self._html_exporter.render(ctx)
            pdf_bytes = await self._render_pdf(html)
            return ExportResult(success=True, data=pdf_bytes, format="pdf")
        except Exception as e:
            logger.error(f"PDF export failed: {e}")
            return ExportResult(success=False, error=str(e), format="pdf")

    async def _render_pdf(self, html: str) -> bytes:
        try:
            from weasyprint import HTML
            return HTML(string=html).write_pdf()
        except ImportError:
            pass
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
            raise RuntimeError("No PDF renderer available")