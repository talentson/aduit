import os
from typing import List, Optional
from jinja2 import Environment, FileSystemLoader
from app.services.export.base import BaseExporter, ExportData, ExportOptions, ExportResult, ExportContext, StyleConfig, PageConfig
from app.services.export.styler import StyleManager
from app.core.logger import logger


class HTMLExporter(BaseExporter):
    def __init__(self, template_dir=None):
        tpl_dir = template_dir or os.path.join(os.path.dirname(__file__), "..", "templates")
        if not os.path.isdir(tpl_dir):
            os.makedirs(tpl_dir, exist_ok=True)
        self._env = Environment(loader=FileSystemLoader(tpl_dir))
        self._styler = StyleManager()

    def supported_formats(self) -> List[str]:
        return ["html"]

    async def export(self, data: ExportData, options=None) -> ExportResult:
        try:
            ctx = ExportContext(
                template=data.metadata.get("template", "audit_report"),
                variables={"data": data, "title": data.title, "findings": data.findings},
                style_config=StyleConfig(),
                page_config=PageConfig(),
            )
            html = await self.render(ctx)
            return ExportResult(success=True, data=html.encode("utf-8"), format="html")
        except Exception as e:
            logger.error(f"HTML export failed: {e}")
            return ExportResult(success=False, error=str(e), format="html")

    async def render(self, context: ExportContext) -> str:
        template_name = f"{context.template}.jinja2" if not context.template.endswith(".jinja2") else context.template
        try:
            template = self._env.get_template(template_name)
            css = self._styler.default_css()
            return template.render(**context.variables, css=css)
        except Exception:
            css = self._styler.default_css()
            title = context.variables.get("title", "")
            content = context.variables.get("data", ExportData()).content
            return f"<html><head><meta charset='utf-8'><style>{css}</style></head><body><h1>{title}</h1><p>{content}</p></body></html>"