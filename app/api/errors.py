"""
API错误处理模块 (已合并)

错误处理已统一至 app.core.error_handling。
此文件保留 HTTP 层面的错误处理器注册。
"""

from typing import Optional
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
import traceback
from app.core.logger import logger
from app.core.logger import logger
from app.core.error_handling import AuditSystemException, ErrorCode


class APIError(AuditSystemException):
    """API错误基类 - 继承自 AuditSystemException 以统一异常处理"""

    def __init__(self, message: str, status_code: int = 400, code: str = "api_error"):
        error_code_map = {
            400: ErrorCode.VALIDATION_ERROR,
            401: ErrorCode.AUTHENTICATION_ERROR,
            403: ErrorCode.AUTHORIZATION_ERROR,
            404: ErrorCode.NOT_FOUND,
            409: ErrorCode.RESOURCE_CONFLICT,
            429: ErrorCode.RATE_LIMIT_EXCEEDED,
            500: ErrorCode.INTERNAL_SERVER_ERROR,
            503: ErrorCode.SERVICE_UNAVAILABLE,
        }
        error_code = error_code_map.get(status_code, ErrorCode.INTERNAL_SERVER_ERROR)
        super().__init__(message=message, code=error_code, details={"api_code": code})
        self.api_code = code
        self.status_code = status_code


class ValidationError(APIError):
    def __init__(self, message: str, field: Optional[str] = None):
        super().__init__(message, 400, "validation_error")
        self.field = field


class NotFoundError(APIError):
    def __init__(self, message: str = "资源不存在"):
        super().__init__(message, 404, "not_found")


class UnauthorizedError(APIError):
    def __init__(self, message: str = "未授权访问"):
        super().__init__(message, 401, "unauthorized")


class ForbiddenError(APIError):
    def __init__(self, message: str = "禁止访问"):
        super().__init__(message, 403, "forbidden")


class ServerError(APIError):
    def __init__(self, message: str = "服务器内部错误"):
        super().__init__(message, 500, "server_error")


async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    error_response = {
        "success": False,
        "error": {
            "code": exc.api_code,
            "message": exc.message,
            "status_code": exc.status_code
        },
        "data": None
    }
    logger.error(f"API错误: {exc.api_code} - {exc.message}")
    return JSONResponse(status_code=exc.status_code, content=error_response)


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    error_response = {
        "success": False,
        "error": {
            "code": f"http_{exc.status_code}",
            "message": exc.detail,
            "status_code": exc.status_code
        },
        "data": None
    }
    logger.error(f"HTTP异常: {exc.status_code} - {exc.detail}")
    return JSONResponse(status_code=exc.status_code, content=error_response)


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = []
    for error in exc.errors():
        errors.append({
            "field": ".".join(str(loc) for loc in error["loc"]),
            "message": error["msg"],
            "type": error["type"]
        })

    error_response = {
        "success": False,
        "error": {
            "code": "validation_error",
            "message": "请求参数验证失败",
            "status_code": 400,
            "details": errors
        },
        "data": None
    }
    logger.error(f"验证异常: {errors}")
    return JSONResponse(status_code=400, content=error_response)


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    error_response = {
        "success": False,
        "error": {
            "code": "server_error",
            "message": "服务器内部错误",
            "status_code": 500
        },
        "data": None
    }
    logger.error(f"通用异常: {exc}")
    logger.error(traceback.format_exc())
    return JSONResponse(status_code=500, content=error_response)


def register_error_handlers(app):
    """注册错误处理器"""
    app.add_exception_handler(APIError, api_error_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)
