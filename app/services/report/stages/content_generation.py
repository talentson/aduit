from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext
from app.core.logger import logger


class ContentGenerationStage(PipelineStage):
    @property
    def name(self) -> str:
        return "content_generation"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        try:
            from app.services.llm.manager import llm_manager
            findings_text = "\n".join(f"{i}. {f.get('description', '')}" for i, f in enumerate(ctx.findings, 1))
            prompt = f"请根据以下审计发现生成正式的审计报告内容：\n{findings_text[:4000]}"
            ctx.generated_content = await llm_manager.generate(prompt)
        except ImportError:
            parts = [f"# {ctx.title}\n\n"]
            for i, f in enumerate(ctx.findings, 1):
                parts.append(f"## 问题 {i}: {f.get('description', '')}\n")
                if f.get("amount"):
                    parts.append(f"涉及金额: {f['amount']}\n")
                if f.get("regulation"):
                    parts.append(f"相关法规: {f['regulation']}\n")
            ctx.generated_content = "\n".join(parts)
        return ctx