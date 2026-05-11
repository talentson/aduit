import os
from fastapi import APIRouter
from ..logging.logging_config import setup_logging

# Initialize a logger for health endpoints
try:
    _log = setup_logging(__name__, os.environ.get("LOG_DIR", "logs"))
except Exception:
    import logging
    _log = logging.getLogger(__name__)

router = APIRouter()

@router.get("/health")
async def health():
    # Lazy import to avoid import-time heavy dependencies in startup if FastAPI not used yet
    from .health_check import collect_health
    _log.info("Health check endpoint invoked")
    return collect_health()
