"""错误边界中间件 (R104) — 兜底异常,记录快照,防止级联失败。

对意外异常:
  - 统一返回 JSONResponse 500
  - 记录异常快照(不暴露堆栈给客户端)
  - request_id 自动绑定
  - 上报 metrics

安全加固修复:
  - 确保关键异常信息不被吞掉:错误响应中包含异常类型名称
  - 请求 ID 已在错误响应中
  - 区分已知业务异常和未知系统异常,日志级别不同
"""
from __future__ import annotations

import traceback
from datetime import datetime, timezone

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.logging import get_logger
from app.middleware.request_id import request_id_var


logger = get_logger("audit.error_boundary")


class ErrorBoundaryMiddleware(BaseHTTPMiddleware):
    """兜底异常处理 - 防止未捕获异常导致 5xx 但无上下文。

    安全加固修复:
      - 错误响应中包含异常类型名称(不暴露堆栈但暴露类型有助于调试)
      - 请求 ID 已在错误响应中
      - 区分已知业务异常(ValueError, KeyError 等)和未知系统异常,
        前者用 warning 级别,后者用 error 级别
    """

    # 已知的业务异常类型 — 这些通常不是系统 bug,用 warning 级别即可
    _KNOWN_EXCEPTION_TYPES: frozenset[str] = frozenset({
        "ValueError", "KeyError", "TypeError", "AttributeError",
        "NotImplementedError", "RuntimeError",
    })

    def __init__(
        self,
        app,
        *,
        expose_traceback: bool = False,
        max_traceback_chars: int = 2000,
    ):
        super().__init__(app)
        self.expose_traceback = expose_traceback
        self.max_traceback_chars = max_traceback_chars

    async def dispatch(self, request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as e:
            rid = request_id_var.get("-")
            tb = traceback.format_exc()
            # 截断过长堆栈
            if len(tb) > self.max_traceback_chars:
                tb = tb[: self.max_traceback_chars] + "\n... (truncated)"

            # 区分已知业务异常和未知系统异常,使用不同日志级别
            exc_type_name = type(e).__name__
            if exc_type_name in self._KNOWN_EXCEPTION_TYPES:
                logger.warning(
                    "⚠️ [ErrorBoundary] 已知异常: rid=%s path=%s type=%s err=%s\n%s",
                    rid, request.url.path, exc_type_name, e, tb,
                )
            else:
                logger.error(
                    "❌ [ErrorBoundary] 未捕获异常: rid=%s path=%s type=%s err=%s\n%s",
                    rid, request.url.path, exc_type_name, e, tb,
                )

            # 上报 metrics
            try:
                from app.core.metrics import metrics
                metrics.record_request(
                    method=request.method,
                    path=request.url.path,
                    status=500,
                    duration_ms=0.0,
                )
            except Exception:
                pass

            payload: dict = {
                "code": 500,
                "message": "服务暂时不可用,请稍后重试",
                "data": None,
                "request_id": rid,
                # 安全加固: 包含异常类型名称(不暴露堆栈但暴露类型有助于调试)
                "error_type": exc_type_name,
                "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            }
            if self.expose_traceback:
                payload["debug_traceback"] = tb

            return JSONResponse(status_code=500, content=payload)


__all__ = ["ErrorBoundaryMiddleware"]
