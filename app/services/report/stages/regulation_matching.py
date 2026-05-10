from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext
from app.core.logger import logger


class RegulationMatchingStage(PipelineStage):
    @property
    def name(self) -> str:
        return "regulation_matching"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        try:
            from app.services.knowledge.knowledge_search import search_regulations
            for finding in ctx.findings:
                keywords = finding.get("description", "")[:100]
                result = await search_regulations(keywords)
                if result:
                    finding["regulation"] = finding.get("regulation") or result[0].get("title", "")
                    ctx.regulations.append({"finding": finding.get("description", ""), "regulation": result[0]})
        except ImportError:
            logger.debug("Knowledge search not available, using existing regulations")
            for f in ctx.findings:
                if f.get("regulation"):
                    ctx.regulations.append(f)
        return ctx