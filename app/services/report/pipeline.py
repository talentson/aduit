import time
from abc import ABC, abstractmethod
from typing import List, Optional
from app.services.report.context import ReportContext
from app.services.report.checkpoint import CheckpointManager
from app.core.logger import logger


class PipelineStage(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    async def execute(self, ctx: ReportContext) -> ReportContext:
        ...

    async def rollback(self, ctx: ReportContext) -> ReportContext:
        return ctx


class ReportPipeline:
    def __init__(self, stages: Optional[List[PipelineStage]] = None):
        self._stages = stages or []
        self._checkpoint = CheckpointManager()

    def add_stage(self, stage: PipelineStage):
        self._stages.append(stage)

    async def generate(self, audit_id: str) -> ReportContext:
        ctx = ReportContext(audit_id=audit_id)
        start = time.time()
        for stage in self._stages:
            try:
                logger.info(f"Stage [{stage.name}] starting for audit {audit_id}")
                ctx = await stage.execute(ctx)
                ctx.stage_results[stage.name] = "completed"
                await self._checkpoint.save(ctx)
                logger.info(f"Stage [{stage.name}] completed")
            except Exception as e:
                logger.error(f"Stage [{stage.name}] failed: {e}")
                ctx.errors.append(f"{stage.name}: {e}")
                ctx.stage_results[stage.name] = "failed"
                try:
                    ctx = await stage.rollback(ctx)
                except Exception:
                    pass
                ctx.status = "failed"
                return ctx
        ctx.status = "completed"
        ctx.stage_results["total_duration_ms"] = (time.time() - start) * 1000
        return ctx

    async def resume(self, checkpoint_id: str) -> ReportContext:
        ctx = await self._checkpoint.load(checkpoint_id)
        if not ctx:
            raise ValueError(f"Checkpoint not found: {checkpoint_id}")
        remaining_stages = [s for s in self._stages if ctx.stage_results.get(s.name) != "completed"]
        for stage in remaining_stages:
            try:
                ctx = await stage.execute(ctx)
                ctx.stage_results[stage.name] = "completed"
            except Exception as e:
                ctx.errors.append(f"{stage.name}: {e}")
                ctx.status = "failed"
                return ctx
        ctx.status = "completed"
        return ctx