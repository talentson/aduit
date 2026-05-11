"""
Startup Performance API
Provides endpoints to check startup performance and lazy loading status
"""

from typing import Any, Dict

from fastapi import APIRouter

from app.core.logger import logger

router = APIRouter(prefix="/startup", tags=["startup"])


@router.get("/status")
async def get_startup_status() -> Dict[str, Any]:
    """Get overall startup status"""
    try:
        from app.core.optimized_bootstrap import get_startup_performance_report
        report = get_startup_performance_report()
        return {
            "status": "optimized",
            "report": report,
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


@router.get("/performance")
async def get_startup_performance() -> Dict[str, Any]:
    """Get detailed startup performance metrics"""
    try:
        from app.core.startup_optimizer import startup_optimizer
        return startup_optimizer.get_performance_report()
    except Exception as e:
        return {"error": str(e)}


@router.get("/lazy-status")
async def get_lazy_loading_status() -> Dict[str, Any]:
    """Get lazy loading status for all services"""
    status = {}

    try:
        from app.services.optimized_rule_engine import optimized_rule_engine
        status["rule_engine"] = optimized_rule_engine.get_status()
    except Exception as e:
        status["rule_engine"] = {"error": str(e)}

    try:
        from app.ai.optimized_service import lazy_ai_service
        status["ai_service"] = lazy_ai_service.get_status()
    except Exception as e:
        status["ai_service"] = {"error": str(e)}

    try:
        from app.core.optimized_service_manager import optimized_service_manager
        status["external_services"] = optimized_service_manager.get_status()
    except Exception as e:
        status["external_services"] = {"error": str(e)}

    return status
