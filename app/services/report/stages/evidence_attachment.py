from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext
from app.core.logger import logger


class EvidenceAttachmentStage(PipelineStage):
    @property
    def name(self) -> str:
        return "evidence_attachment"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        try:
            from app.services.evidence_service import get_evidence_for_audit
            ctx.evidence_items = await get_evidence_for_audit(ctx.audit_id) or []
        except ImportError:
            logger.debug("Evidence service not available")
        return ctx