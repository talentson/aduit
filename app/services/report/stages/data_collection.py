from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext
from app.core.logger import logger


class DataCollectionStage(PipelineStage):
    @property
    def name(self) -> str:
        return "data_collection"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        try:
            from app.services.legacy_audit import OptimizedAuditAnalyzer as audit_analyzer
            if hasattr(audit_analyzer, "get_findings"):
                ctx.findings = await audit_analyzer.get_findings(ctx.audit_id) or []
        except ImportError:
            logger.warning("audit_analyzer not available")
        ctx.title = f"审计报告 - {ctx.audit_id}"
        return ctx