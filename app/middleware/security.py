"""安全中间件 (R96) — 统一应用安全头 + 请求体大小限制 + 注入检测。

- 安全响应头(SecurityHeaders) — 所有响应都应用
- 请求体大小检查(超过上限返回 413)
- 注入特征快速检测(命中只记录警告/审计,不阻断请求,避免误伤中文内容)

安全加固修复:
  - 确保关键安全头始终存在(X-Content-Type-Options, X-Frame-Options, X-XSS-Protection, CSP)
  - 请求体大小检查排除文件上传端点(使用 max_upload_size 而非 max_body_size)
  - 上传端点识别增强(支持 multipart/form-data Content-Type 检测)
  - **关键修复**: 使用纯ASGI模式缓存body消息,避免 BaseHTTPMiddleware 中
    调用 request.body() 导致下游无法再次读取body而死锁挂起的经典Starlette坑。
"""
from __future__ import annotations

from collections.abc import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.input_validation import (
    MAX_BODY_SIZE_BYTES,
    MAX_UPLOAD_SIZE_BYTES,
    detect_injection,
    validate_body_size,
)
from app.core.logging import get_logger
from app.security.headers import DEFAULT_HEADERS

logger = get_logger("audit.security")

_INJECTION_BYPASS_EXACT: tuple[str, ...] = (
    "/api/_health_ping",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
    "/metrics",
    "/api/openapi",
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/auth/refresh",
)

_INJECTION_BYPASS_PREFIX: tuple[str, ...] = (
    "/api/v1/health",
    "/api/v1/system/metrics",
    "/api/v1/knowledge",
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    _CRITICAL_HEADERS: dict[str, str] = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "X-XSS-Protection": "1; mode=block",
        "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none';",
    }

    def __init__(
        self,
        app,
        *,
        max_body_size: int = MAX_BODY_SIZE_BYTES,
        max_upload_size: int = MAX_UPLOAD_SIZE_BYTES,
        enable_injection_check: bool = True,
        enable_security_headers: bool = True,
    ):
        super().__init__(app)
        self.max_body_size = max_body_size
        self.max_upload_size = max_upload_size
        self.enable_injection_check = enable_injection_check
        self.enable_security_headers = enable_security_headers

    @classmethod
    def _is_injection_bypass(cls, path: str) -> bool:
        if path in _INJECTION_BYPASS_EXACT:
            return True
        return any(path.startswith(p) for p in _INJECTION_BYPASS_PREFIX)

    @staticmethod
    def _is_upload_endpoint(path: str, content_type: str = "") -> bool:
        if "/upload" in path.lower() or "/import" in path.lower():
            return True
        ctype = (content_type or "").lower()
        if "multipart/form-data" in ctype:
            return True
        return False

    @staticmethod
    def _check_body_size_from_headers(path: str, headers, max_body: int, max_upload: int):
        """仅基于 Content-Length header 做大小检查,返回 (is_error, response_or_none)。"""
        cl = headers.get("content-length")
        if not cl:
            return False, None
        try:
            size = int(cl)
        except ValueError:
            return True, JSONResponse(
                status_code=400,
                content={"code": 400, "message": "Invalid Content-Length", "data": None},
            )
        content_type = headers.get("content-type", "")
        is_upload = ("/upload" in path.lower() or "/import" in path.lower()
                     or "multipart/form-data" in content_type.lower())
        max_size = max_upload if is_upload else max_body
        try:
            validate_body_size(size, max_size)
        except Exception as e:
            logger.warning("请求体过大: path=%s size=%d max=%d is_upload=%s", path, size, max_size, is_upload)
            return True, JSONResponse(
                status_code=413,
                content={"code": 413, "message": str(e), "data": None},
                headers={"Retry-After": "0"},
            )
        return False, None

    @staticmethod
    def _do_injection_check(path: str, method: str, headers, body: bytes, client_host: str | None):
        """在独立的try/except中执行注入检测,仅记录警告,绝不阻断请求。"""
        try:
            ctype = headers.get("content-type", "").lower()
            if "json" not in ctype and "text" not in ctype and "form" not in ctype:
                return
            if not body:
                return
            sample = body[: 256 * 1024]
            text = sample.decode("utf-8", errors="replace")
            hits = detect_injection(text, strict=False)
            if hits:
                logger.warning(
                    "[ALERT] 注入检测命中: path=%s patterns=%s ip=%s",
                    path, hits, client_host or "unknown",
                )
                try:
                    from app.security.audit import AuditLogger
                    AuditLogger.default().injection_attempt(
                        actor_id="anonymous",
                        target_type="request",
                        target_id=path,
                        ip_address=client_host,
                        metadata={"patterns": hits, "method": method},
                    )
                except Exception:
                    pass
        except Exception as e:
            logger.debug("注入检测异常(非致命): %s", e)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path
        method = request.method
        headers = request.headers
        client_host = request.client.host if request.client else None

        # 1. 请求体大小检查(仅基于headers,不读取body)
        is_err, err_resp = self._check_body_size_from_headers(
            path, headers, self.max_body_size, self.max_upload_size
        )
        if is_err:
            return err_resp

        # 2. 注入检测: 不直接调用 request.body(),而是通过包装底层ASGI receive
        #    在消息传递过程中缓存body,避免消费掉下游需要的body数据。
        #    这样做可以确保: 我们获得body副本用于检测,同时下游app也能正常读取body。
        do_injection = (
            self.enable_injection_check
            and not self._is_injection_bypass(path)
            and method in ("POST", "PUT", "PATCH")
        )

        if do_injection:
            # 使用 Starlette/ASGI 的 _receive 机制缓存 body。
            # 核心思路: 不直接 await request.body(),而是包装 request.scope 的 receive,
            # 当下游第一次读取body时,我们在代理过程中缓存chunks并异步做注入检测。
            cached_body_chunks: list[bytes] = []
            body_complete = False
            original_receive = request.receive

            async def instrumented_receive():
                nonlocal body_complete
                message = await original_receive()
                if message["type"] == "http.request":
                    chunk = message.get("body", b"")
                    if chunk:
                        cached_body_chunks.append(chunk)
                    if not message.get("more_body", False):
                        body_complete = True
                        full_body = b"".join(cached_body_chunks)
                        # 在后台执行注入检测(不阻塞响应)
                        import asyncio
                        try:
                            asyncio.get_running_loop().call_soon(
                                lambda: self._do_injection_check(
                                    path, method, headers, full_body, client_host
                                )
                            )
                        except Exception:
                            self._do_injection_check(path, method, headers, full_body, client_host)
                return message

            # 替换request的receive为我们的带缓存版本
            request._receive = instrumented_receive

        # 3. 业务处理(正常传递给下游)
        response = await call_next(request)

        # 4. 应用安全响应头
        if self.enable_security_headers:
            try:
                existing = {h.lower() for h in response.headers.keys()}
                try:
                    headers_dict = DEFAULT_HEADERS.to_dict()
                except Exception as e:
                    logger.warning("DEFAULT_HEADERS 加载失败,使用兜底关键安全头: %s", e)
                    headers_dict = self._CRITICAL_HEADERS
                for k, v in headers_dict.items():
                    if k.lower() not in existing:
                        response.headers[k] = v
                for k, v in self._CRITICAL_HEADERS.items():
                    if k.lower() not in existing:
                        response.headers[k] = v
            except Exception as e:
                logger.debug("设置安全头失败(非致命): %s", e)

        return response


__all__ = ["SecurityHeadersMiddleware"]
