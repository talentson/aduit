# API网关 - 统一API入口和管理

from fastapi import APIRouter
from app.api.router import api_router
from app.core.version import VERSION

api_gateway = APIRouter()
api_gateway.include_router(api_router)


@api_gateway.get("/health")
async def health_check():
    return {"status": "healthy", "service": "audit-system", "version": VERSION}


@api_gateway.get("/api")
async def api_info():
    return {
        "name": "审计系统 API",
        "version": VERSION,
        "endpoints": {"v1": "/api/v1", "health": "/health"},
    }
