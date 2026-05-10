from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext
from app.core.logger import logger


class FinalExportStage(PipelineStage):
    @property
    def name(self) -> str:
        return "final_export"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        if not ctx.rendered_html:
            ctx.rendered_html = "<html><body><h1>审计报告</h1></body></html>"
        try:
            from app.services.export import export_pipeline, ExportData, ExportOptions, ExportFormat
            data = ExportData(
                title=ctx.title or "审计报告",
                content=ctx.generated_content or "",
                findings=ctx.findings,
            )
            result = await export_pipeline.execute(data, ExportOptions(format=ExportFormat.PDF))
            if result.success:
                ctx.final_bytes = result.data
                logger.info(f"Final export: PDF generated, {len(result.data)} bytes")
            else:
                ctx.errors.append(f"Export failed: {result.error}")
        except ImportError:
            ctx.final_bytes = ctx.rendered_html.encode("utf-8")
        return ctx