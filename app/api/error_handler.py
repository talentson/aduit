"""Global exception handlers — 单一权威实现 (Round 32 重构)。

设计要点:
  - 每个异常类型有独立 handler,无 isinstance 分支,无死代码
  - 统一 {code, message, data, request_id} 响应格式
  - HTTPException 用 status_code 作 code(int)
  - AppError 用 exc.code(字符串业务码)
  - 未捕获异常用 "internal_error" 字符串
  - slowapi 限流单独处理
  - Pydantic 验证错误单独处理(返回字段级错误)
"""
from __future__ import annotations

from fastapi import Request
from fastapi.exceptions import HTTPException as FastAPIHTTPException, RequestValidationError
from fastapi.responses import JSONResponse

from app.core.exceptions import AppError
from app.core.logging import get_logger

# 安全导入 request_id_var:中间件未初始化时提供 fallback
try:
    from app.middleware import request_id_var
except ImportError:
    from contextvars import ContextVar
    request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

logger = get_logger("audit.error")


def _get_request_id() -> str:
    """安全获取 request_id,中间件不可用时返回 '-'。"""
    try:
        return request_id_var.get("-")
    except Exception:
        return "-"


def _format_response(
    code: int | str,
    message: str,
    request: Request,
    data=None,
    status_code: int = 200,
) -> JSONResponse:
    rid = _get_request_id()
    return JSONResponse(
        status_code=status_code,
        content={
            "code": code,
            "message": message,
            "data": data,
            "request_id": rid,
        },
    )


async def http_exception_handler(
    request: Request, exc: FastAPIHTTPException
) -> JSONResponse:
    """FastAPI HTTPException 专用 handler(替代死代码)。"""
    rid = _get_request_id()
    detail = exc.detail
    if isinstance(detail, dict):
        message = detail.get("message", str(detail))
        data = detail.get("data")
    else:
        message = str(detail)
        data = None
    if exc.status_code >= 500:
        logger.error(
            "request_id=%s | HTTP %s | path=%s | message=%s",
            rid, exc.status_code, request.url.path, message,
        )
    elif exc.status_code >= 400:
        logger.warning(
            "request_id=%s | HTTP %s | path=%s | message=%s",
            rid, exc.status_code, request.url.path, message,
        )
    return _format_response(
        code=exc.status_code, message=message, request=request,
        data=data, status_code=exc.status_code,
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """AppError 业务异常专用 handler(替代原来在 Exception handler 里的 isinstance 分支)。

    R15 增强:
      - 包含 exc.details 字段(若有),便于前端获取业务级上下文
      - status_code >= 500 时升级到 error 级别
    """
    rid = _get_request_id()
    if exc.status_code >= 500:
        logger.error(
            "request_id=%s | AppError code=%s status=%s path=%s | %s | details=%s",
            rid, exc.code, exc.status_code, request.url.path, exc.message, exc.details,
        )
    else:
        logger.warning(
            "request_id=%s | AppError code=%s status=%s path=%s | %s | details=%s",
            rid, exc.code, exc.status_code, request.url.path, exc.message, exc.details,
        )
    return _format_response(
        code=exc.code, message=exc.message, request=request,
        data=exc.details if exc.details else None,
        status_code=exc.status_code,
    )


async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """真正未匹配的异常 — 500 兜底。"""
    rid = _get_request_id()
    logger.error(
        "request_id=%s | unhandled exception path=%s | %s",
        rid, request.url.path, exc, exc_info=True,
    )
    return _format_response(
        code="internal_error", message="服务器内部错误",
        request=request, status_code=500,
    )


async def rate_limit_exception_handler(request: Request, exc) -> JSONResponse:
    """slowapi 限流异常。"""
    rid = _get_request_id()
    client_host = request.client.host if request.client else "unknown"
    logger.warning(
        "request_id=%s | rate limit exceeded: %s %s from %s",
        rid, request.method, request.url.path, client_host,
    )
    response = _format_response(
        code=429, message="请求过于频繁,请稍后再试",
        request=request, status_code=429,
    )
    response.headers["Retry-After"] = "60"
    return response


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Pydantic 422 验证错误 — 友好格式化。"""
    rid = _get_request_id()
    errors = exc.errors()
    # 简化错误格式:每个错误只保留 field + msg
    friendly = [
        {
            "field": ".".join(str(p) for p in e.get("loc", [])),
            "message": e.get("msg", ""),
            "type": e.get("type", ""),
        }
        for e in errors
    ]
    logger.warning(
        "request_id=%s | validation error: %d field(s) | path=%s",
        rid, len(friendly), request.url.path,
    )
    return _format_response(
        code=422, message="请求参数验证失败",
        request=request, data=friendly, status_code=422,
    )


__all__ = [
    "http_exception_handler",
    "app_error_handler",
    "unhandled_exception_handler",
    "rate_limit_exception_handler",
    "validation_exception_handler",
]
