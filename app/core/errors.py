"""R13: HTTP 异常快速抛出工具。

业务层在 service / repository 中应使用 AppError 子类。
在 API 层需要把异常快速翻成 HTTP 状态码时,使用本模块的 helper。

设计原则:
  - service 抛 AppError(语义明确)
  - API 层可选:捕获后 raise HTTP 兼容,或直接 raise AppError 由全局 handler 兜底
  - 简单辅助函数减少样板代码
"""
from __future__ import annotations

from typing import Any

from app.core.exceptions import (
    AuthError,
    ConflictError,
    DatabaseError,
    ForbiddenError,
    NotFoundError,
    ServiceError,
    ServiceUnavailableError,
    ValidationError,
)


def not_found(resource: str = "资源", resource_id: Any = None, message: str | None = None) -> NotFoundError:
    return NotFoundError(message=message or f"{resource}不存在", resource=resource, resource_id=resource_id)


def bad_request(message: str = "参数错误", details: dict | None = None) -> ValidationError:
    return ValidationError(message=message, details=details)


def unauthorized(message: str = "未认证") -> AuthError:
    return AuthError(message=message)


def forbidden(message: str = "权限不足", details: dict | None = None) -> ForbiddenError:
    """`details` 与 `conflict()` 同形（`ForbiddenError` 本来就支持它，只是这个 helper 一直没透传）。

    403 也需要能自证：被拒的人要知道"这次拒绝有没有被记进防篡改链"
    （D5 复审 N-R1-1 —— 留痕写不上时不许静默）。
    """
    return ForbiddenError(message=message, details=details)


def conflict(message: str = "资源冲突", details: dict | None = None) -> ConflictError:
    return ConflictError(message=message, details=details)


def db_error(op: str, message: str = "数据库错误", details: dict | None = None) -> DatabaseError:
    return DatabaseError(message=message, op=op, details=details)


def service_error(service: str, message: str = "服务错误", details: dict | None = None) -> ServiceError:
    return ServiceError(message=message, service=service, details=details)


def unavailable(service: str, message: str = "依赖服务不可用", details: dict | None = None) -> ServiceUnavailableError:
    """依赖服务暂时不可用（HTTP 503，code="service_unavailable"）。

    超时、解析失败、OCR 后端不可用这类"稍后可能恢复"的场景用它；
    真正的代码 bug 仍用 `service_error(...)`（500）。
    """
    return ServiceUnavailableError(message=message, service=service, details=details)


__all__ = [
    "not_found",
    "bad_request",
    "unauthorized",
    "forbidden",
    "conflict",
    "db_error",
    "service_error",
    "unavailable",
]
