# API网关 - 统一API入口和管理

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from app.core.logger import logger
from app.api.router import api_router
from app.core.version import VERSION


# 创建API网关
api_gateway = APIRouter()

# 注册所有API路由
api_gateway.include_router(api_router)


@api_gateway.get("/health")
async def health_check():
    """健康检查端点"""
    return {"status": "healthy", "service": "audit-system", "version": VERSION}


@api_gateway.get("/api")
async def api_info():
    """API信息端点"""
    return {
        "name": "审计系统 API",
        "version": VERSION,
        "endpoints": {"v1": "/api/v1", "health": "/health"},
    }


# 日志中间件（添加在main.py中）
async def log_requests_middleware(request: Request, call_next):
    """请求日志中间件"""
    logger.info(f"Request: {request.method} {request.url}")
    response = await call_next(request)
    logger.info(f"Response: {response.status_code}")
    return response


# 错误处理中间件（添加在main.py中）
async def error_handler_middleware(request: Request, call_next):
    """统一错误处理中间件"""
    try:
        response = await call_next(request)
        return response
    except Exception as e:
        logger.error(f"Error: {str(e)}")
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Internal Server Error",
                "error": str(e),
            },
        )
