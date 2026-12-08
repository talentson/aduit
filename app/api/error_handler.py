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
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import AppError
from app.core.logging import get_logger

# 安全导入 request_id_var:中间件未初始化时提供 fallback
try:
    from app.middleware import request_id_var
except ImportError:
    from contextvars import ContextVar
    request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

logger = get_logger("audit.error")


# R71-R80: error classification — group exceptions into stable categories so
# logs/metrics can aggregate by class rather than by raw exception message.
def _classify_error(exc: BaseException) -> str:
    """Map an exception to a stable category string for grouping.

    Categories: validation, auth, not_found, rate_limited, timeout,
    connection, internal. Falls back to the exception type name.
    """
    exc_type = type(exc).__name__
    name_lower = exc_type.lower()
    if "validation" in name_lower or "valueerror" in name_lower:
        return "validation"
    if "auth" in name_lower or "permission" in name_lower or "forbidden" in name_lower:
        return "auth"
    if "notfound" in name_lower or "notfounderror" in name_lower:
        return "not_found"
    if "ratelimit" in name_lower or "throttle" in name_lower:
        return "rate_limited"
    if "timeout" in name_lower or "cancelled" in name_lower:
        return "timeout"
    if "connection" in name_lower or "operational" in name_lower:
        return "connection"
    return "internal"


def _get_request_id() -> str:
    """安全获取 request_id,中间件不可用时返回 '-'。"""
    try:
        return request_id_var.get("-")
    except Exception:
        return "-"


def _get_user_id(request: Request) -> str:
    """R71-R80: best-effort extraction of user_id from request state.

    Reads request.state.current_user if it was populated by auth middleware.
    Never raises and never performs auth (the original error must not be
    masked by an auth failure).
    """
    try:
        user = getattr(request.state, "current_user", None)
        if user and isinstance(user, dict):
            return str(user.get("id", "") or "")
    except Exception:  # noqa: BLE001
        pass
    return ""


def _format_response(
    code: int | str,
    message: str,
    request: Request,
    data=None,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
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
        # N114：`HTTPException(headers=...)` 的响应头以前在这里被丢掉。
        # 受影响的不只是本轮加的 `X-Audit-Warning`：登录锁定用的 `Retry-After`
        # 也是走同一条路——客户端拿不到它，只能盲重试。异常自带的头是协议的一部分，
        # 统一放行比让每个端点自己拼 JSONResponse 更不容易漏。
        headers=headers or None,
    )


async def http_exception_handler(
    request: Request, exc: FastAPIHTTPException
) -> JSONResponse:
    """FastAPI HTTPException 专用 handler(替代死代码)。"""
    rid = _get_request_id()
    uid = _get_user_id(request)
    detail = exc.detail
    if isinstance(detail, dict):
        message = detail.get("message", str(detail))
        data = detail.get("data")
    else:
        message = str(detail)
        data = None
    if exc.status_code >= 500:
        logger.error(
            "request_id=%s | HTTP %s | method=%s | path=%s | user_id=%s | category=%s | message=%s",
            rid, exc.status_code, request.method, request.url.path, uid,
            _classify_error(exc), message,
        )
    elif exc.status_code >= 400:
        logger.warning(
            "request_id=%s | HTTP %s | method=%s | path=%s | user_id=%s | category=%s | message=%s",
            rid, exc.status_code, request.method, request.url.path, uid,
            _classify_error(exc), message,
        )
    return _format_response(
        code=exc.status_code, message=message, request=request,
        data=data, status_code=exc.status_code,
        headers=dict(exc.headers) if exc.headers else None,
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """AppError 业务异常专用 handler(替代原来在 Exception handler 里的 isinstance 分支)。

    R15 增强:
      - 包含 exc.details 字段(若有),便于前端获取业务级上下文
      - status_code >= 500 时升级到 error 级别
    R71-R80 增强:
      - 日志包含 method / user_id / category 上下文
    """
    rid = _get_request_id()
    uid = _get_user_id(request)
    category = _classify_error(exc)
    if exc.status_code >= 500:
        logger.error(
            "request_id=%s | AppError code=%s status=%s method=%s path=%s user_id=%s category=%s | %s | details=%s",
            rid, exc.code, exc.status_code, request.method, request.url.path,
            uid, category, exc.message, exc.details,
        )
    else:
        logger.warning(
            "request_id=%s | AppError code=%s status=%s method=%s path=%s user_id=%s category=%s | %s | details=%s",
            rid, exc.code, exc.status_code, request.method, request.url.path,
            uid, category, exc.message, exc.details,
        )
    return _format_response(
        code=exc.code, message=exc.message, request=request,
        data=exc.details if exc.details else None,
        status_code=exc.status_code,
    )


async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """真正未匹配的异常 — 500 兜底。

    R71-R80: logs include method, user_id, and error category for grouping.
    Stack trace is logged (exc_info=True) but never returned to the client.
    """
    rid = _get_request_id()
    uid = _get_user_id(request)
    category = _classify_error(exc)
    if isinstance(exc, SQLAlchemyError):
        # SQLAlchemy 异常文本和 traceback 会携带 SQL 绑定参数；业务备注等敏感值不得进日志。
        logger.error(
            "request_id=%s | unhandled database exception method=%s path=%s user_id=%s "
            "category=%s type=%s | sql_statement_and_parameters_omitted",
            rid, request.method, request.url.path, uid, category, type(exc).__name__,
        )
    else:
        logger.error(
            "request_id=%s | unhandled exception method=%s path=%s user_id=%s category=%s type=%s | %s",
            rid, request.method, request.url.path, uid, category,
            type(exc).__name__, exc, exc_info=True,
        )
    return _format_response(
        code="internal_error", message="服务器内部错误",
        request=request, status_code=500,
    )


async def rate_limit_exception_handler(request: Request, exc) -> JSONResponse:
    """slowapi 限流异常。"""
    rid = _get_request_id()
    uid = _get_user_id(request)
    client_host = request.client.host if request.client else "unknown"
    logger.warning(
        "request_id=%s | rate limit exceeded: method=%s path=%s user_id=%s from %s category=rate_limited",
        rid, request.method, request.url.path, uid, client_host,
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
    uid = _get_user_id(request)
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
        "request_id=%s | validation error: %d field(s) | method=%s path=%s user_id=%s category=validation",
        rid, len(friendly), request.method, request.url.path, uid,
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
