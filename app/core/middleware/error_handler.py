"""
全局错误处理中间件
统一处理所有异常并返回标准错误响应
"""

import uuid
import traceback
from typing import Callable
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.logger import logger
from app.core.exceptions import AuditSystemException


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    """全局错误处理中间件"""
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # 生成请求追踪ID
        request_id = str(uuid.uuid4())[:8]
        request.state.request_id = request_id
        
        try:
            response = await call_next(request)
            # 添加请求ID到响应头
            response.headers["X-Request-ID"] = request_id
            return response
            
        except AuditSystemException as exc:
            # 处理自定义业务异常
            logger.warning(
                f"[{request_id}] Business exception: {exc.code} - {exc.message}",
                extra={
                    "request_id": request_id,
                    "error_code": exc.code,
                    "path": request.url.path,
                    "method": request.method,
                }
            )
            return self._create_error_response(exc, request_id)
            
        except Exception as exc:
            # 处理未捕获的系统异常
            error_trace = traceback.format_exc()
            logger.error(
                f"[{request_id}] Unhandled exception: {str(exc)}",
                extra={
                    "request_id": request_id,
                    "error": str(exc),
                    "traceback": error_trace,
                    "path": request.url.path,
                    "method": request.method,
                }
            )
            
            # 返回通用错误信息，不暴露内部细节
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "data": None,
                    "message": "系统内部错误，请稍后重试",
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "details": {"request_id": request_id}
                    }
                },
                headers={"X-Request-ID": request_id}
            )
    
    def _create_error_response(self, exc: AuditSystemException, request_id: str) -> JSONResponse:
        """创建标准错误响应"""
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "data": None,
                "message": exc.message,
                "error": {
                    "code": exc.code,
                    "details": {**exc.details, "request_id": request_id}
                }
            },
            headers={"X-Request-ID": request_id}
        )
