"""Application exception hierarchy.

R4 扩充:
  - ConflictError    资源冲突 (409)
  - RateLimitError   限流触发 (429)
  - DatabaseError    DB 操作失败 (500)
  - ServiceError     内部服务错误 (500,可经 status_code 形参覆盖)
  - ServiceUnavailableError 依赖服务不可用 (503, ServiceError 子类)
  - TimeoutError     超时 (504)
  - 已支持 AppError -> AuthError/ForbiddenError/NotFoundError/ValidationError/LLMError
"""
from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base application exception."""

    def __init__(
        self,
        message: str = "应用错误",
        code: str = "app_error",
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ):
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        """序列化到 error_handler 用。"""
        out: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "status_code": self.status_code,
        }
        if self.details:
            out["details"] = self.details
        return out


# ─── 认证 / 授权 ───

class AuthError(AppError):
    def __init__(self, message: str = "认证失败", code: str = "auth_error", status_code: int = 401, details: dict | None = None):
        super().__init__(message=message, code=code, status_code=status_code, details=details)


class ForbiddenError(AppError):
    def __init__(self, message: str = "权限不足", details: dict | None = None):
        super().__init__(message=message, code="forbidden", status_code=403, details=details)


# ─── 资源 ───

class NotFoundError(AppError):
    def __init__(self, message: str = "资源不存在", resource: str | None = None, resource_id: Any = None):
        details: dict[str, Any] = {}
        if resource:
            details["resource"] = resource
        if resource_id is not None:
            details["id"] = str(resource_id)
        super().__init__(message=message, code="not_found", status_code=404, details=details)


class ConflictError(AppError):
    """资源冲突,如唯一键重复。"""

    def __init__(self, message: str = "资源已存在", details: dict | None = None):
        super().__init__(message=message, code="conflict", status_code=409, details=details)


# ─── 输入 ───

class ValidationError(AppError):
    def __init__(self, message: str = "数据验证失败", details: dict | None = None):
        super().__init__(message=message, code="validation_error", status_code=422, details=details)


# ─── 限流 ───

class RateLimitError(AppError):
    def __init__(self, message: str = "请求过于频繁", retry_after: int | None = None):
        details: dict[str, Any] = {}
        if retry_after is not None:
            details["retry_after"] = retry_after
        super().__init__(message=message, code="rate_limit", status_code=429, details=details)


# ─── LLM ───

class LLMError(AppError):
    def __init__(self, message: str = "LLM服务错误", provider: str = "unknown", details: dict | None = None):
        merged: dict[str, Any] = {"provider": provider}
        if details:
            merged.update(details)
        super().__init__(message=message, code="llm_error", status_code=502, details=merged)


class LLMTimeoutError(LLMError):
    def __init__(self, provider: str = "unknown", timeout: float | None = None):
        details: dict[str, Any] = {}
        if timeout is not None:
            details["timeout"] = timeout
        super().__init__(provider=provider, message="LLM请求超时", details=details)


class LLMConnectionError(LLMError):
    def __init__(self, provider: str = "unknown"):
        super().__init__(provider=provider, message="LLM连接失败")


# ─── 数据库 / 服务 / 超时 ───

class DatabaseError(AppError):
    """数据库操作失败。"""

    def __init__(self, message: str = "数据库操作失败", op: str | None = None, details: dict | None = None):
        merged: dict[str, Any] = {}
        if op:
            merged["op"] = op
        if details:
            merged.update(details)
        super().__init__(message=message, code="db_error", status_code=500, details=merged)


class ServiceError(AppError):
    """通用内部服务错误。

    `status_code` 默认 500 —— 既有 `service_error(...)` 调用方行为不变；
    "依赖暂时不可用"请改用 `ServiceUnavailableError`（503）。
    """

    def __init__(self, message: str = "服务内部错误", service: str | None = None, details: dict | None = None, status_code: int = 500):
        merged: dict[str, Any] = {}
        if service:
            merged["service"] = service
        if details:
            merged.update(details)
        super().__init__(message=message, code="service_error", status_code=status_code, details=merged)


class ServiceUnavailableError(ServiceError):
    """依赖服务暂时不可用 (503)。

    继承 `ServiceError`，所以 `except ServiceError` 的调用点语义不变；
    但 `code="service_unavailable"` 且 `status_code=503`，让日志/监控能把
    "依赖不可用（稍后重试）"与"我们自己的 500 bug"区分开。
    经 `app/api/error_handler.py` 的 `app_error_handler` 走统一 {code, message, data} 信封。
    """

    def __init__(self, message: str = "依赖服务不可用", service: str | None = None, details: dict | None = None):
        super().__init__(message=message, service=service, details=details, status_code=503)
        self.code = "service_unavailable"


class TimeoutError_(AppError):  # noqa: A001 — 重命名避免与 builtin 冲突
    """操作超时。"""

    def __init__(self, message: str = "操作超时", timeout: float | None = None):
        details: dict[str, Any] = {}
        if timeout is not None:
            details["timeout"] = timeout
        super().__init__(message=message, code="timeout", status_code=504, details=details)


# 重新暴露标准 TimeoutError 别名
TimeoutError = TimeoutError_  # type: ignore[misc,assignment]


__all__ = [
    "AppError",
    "AuthError",
    "ForbiddenError",
    "NotFoundError",
    "ConflictError",
    "ValidationError",
    "RateLimitError",
    "LLMError",
    "LLMTimeoutError",
    "LLMConnectionError",
    "DatabaseError",
    "ServiceError",
    "ServiceUnavailableError",
    "TimeoutError",
]
