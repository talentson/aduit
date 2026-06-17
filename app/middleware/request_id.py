"""Request ID 中间件 - 统一请求追踪。

设计要点:
  - 优先使用客户端 X-Request-ID 头(跨服务追踪)
  - 客户端未传则生成 UUID
  - 验证格式:8-64 字符的合法标识,非法则降级用 UUID
  - 响应头回传 X-Request-ID
  - contextvar 贯穿,日志自动注入

R15 增强:
  - 提供 current_request_id() / bind_request_id() 辅助函数
  - 让 service / repository / 异步任务也能拿到当前请求 ID
"""
import logging
import re
import time
import uuid
from contextvars import ContextVar
from typing import Optional

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.logging import get_logger

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

logger = get_logger("audit.request")


# 允许的 request_id 字符:字母、数字、连字符、下划线
_RID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]{8,64}$")


def _sanitize_rid(candidate: str | None) -> str:
    """验证客户端传入的 request_id,非法则用 UUID 替代。"""
    if not candidate:
        return str(uuid.uuid4())
    candidate = candidate.strip()
    if _RID_PATTERN.match(candidate):
        return candidate
    return str(uuid.uuid4())


def current_request_id() -> str:
    """R15: 获取当前请求的 request_id(无则返回 '-')。

    适用于:
      - 业务 service / repository 日志
      - 后台异步任务(无上下文时为 '-')
      - 单元测试(mock 时可手动 set)
    """
    return request_id_var.get("-")


class RequestIDToken:
    """R15: bind_request_id() 返回的 token,用于在代码块结束时恢复原值。

    用法:
        with bind_request_id("test-123"):
            ...
    """

    def __init__(self, token):
        self._token = token

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        request_id_var.reset(self._token)


def bind_request_id(rid: Optional[str]) -> RequestIDToken:
    """R15: 在代码块内临时设置 request_id(用于后台任务 / 测试 / 跨服务调用)。"""
    token = request_id_var.set(rid or "-")
    return RequestIDToken(token)


def new_request_id() -> str:
    """R15: 生成一个新的 request_id(UUID)。"""
    return str(uuid.uuid4())


class RequestIDFilter(logging.Filter):
    """R15: 把 request_id 注入到 LogRecord。

    如果 record 已显式设置 request_id(通过 log_event(request_id=...)),
    则不覆盖,保留调用方传入的值。
    """

    def filter(self, record):
        if not hasattr(record, "request_id") or not record.request_id:
            record.request_id = request_id_var.get("-")
        return True


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # 优先客户端传入,否则生成
        client_rid = request.headers.get("X-Request-ID") or request.headers.get("x-request-id")
        request_id = _sanitize_rid(client_rid)
        token = request_id_var.set(request_id)
        request.state.request_id = request_id

        start = time.perf_counter()

        try:
            response = await call_next(request)

            elapsed_ms = (time.perf_counter() - start) * 1000
            response.headers["X-Request-ID"] = request_id
            # R36: 标准化两个时间头(兼容 X-Process-Time-Ms 和 X-Response-Time)
            response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
            response.headers["X-Response-Time"] = f"{elapsed_ms / 1000:.4f}"

            logger.info(
                "method=%s path=%s status=%s duration_ms=%.2f request_id=%s",
                request.method, request.url.path,
                response.status_code, elapsed_ms, request_id,
            )

            return response
        except Exception:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(
                "method=%s path=%s status=500 duration_ms=%.2f request_id=%s",
                request.method, request.url.path, elapsed_ms, request_id,
            )
            raise
        finally:
            request_id_var.reset(token)