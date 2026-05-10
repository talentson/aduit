from typing import Optional
from app.services.report.context import ReportContext
from app.core.logger import logger


class CheckpointManager:
    def __init__(self):
        self._store = {}

    async def save(self, ctx: ReportContext):
        self._store[ctx.audit_id] = ctx
        logger.debug(f"Checkpoint saved for audit {ctx.audit_id}")

    async def load(self, audit_id: str) -> Optional[ReportContext]:
        return self._store.get(audit_id)

    async def clear(self, audit_id: str):
        self._store.pop(audit_id, None)