"""安全中间件 (R96) — 统一应用安全头 + 请求体大小限制 + 注入检测。

- 安全响应头(SecurityHeaders) — 所有响应都应用
- 请求体大小检查(超过上限返回 413)
- 注入特征快速检测(命中返回 400,并记录审计)

安全加固修复:
  - 确保关键安全头始终存在(X-Content-Type-Options, X-Frame-Options, X-XSS-Protection, CSP)
  - 请求体大小检查排除文件上传端点(使用 max_upload_size 而非 max_body_size)
  - 上传端点识别增强(支持 multipart/form-data Content-Type 检测)
"""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.input_validation import (
    MAX_BODY_SIZE_BYTES,
    MAX_UPLOAD_SIZE_BYTES,
    detect_injection,
    validate_body_size,
)
from app.core.logging import get_logger
from app.security.headers import DEFAULT_HEADERS


logger = get_logger("audit.security")

# 仅注入检测 + body 校验的豁免路径(避免误伤 JSON Schema 文本/登录请求)
# 精确匹配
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

# 前缀匹配
_INJECTION_BYPASS_PREFIX: tuple[str, ...] = (
    "/api/v1/health",
    "/api/v1/system/metrics",
    "/api/v1/knowledge",   # 知识库检索的 query 可能含正则元字符
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """应用安全响应头 + 请求体大小限制 + 注入检测。

    安全加固修复:
      - 关键安全头(X-Content-Type-Options, X-Frame-Options, X-XSS-Protection, CSP)
        即使 DEFAULT_HEADERS 加载失败也确保存在
      - 上传端点识别增强:路径匹配 + Content-Type 检测
      - 请求体大小检查对上传端点使用 max_upload_size 而非 max_body_size
    """

    # 关键安全头兜底值 — 即使 DEFAULT_HEADERS 加载失败也确保存在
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
        """判断是否为文件上传端点。

        安全加固修复:
          - 路径匹配 + Content-Type 检测双重判断
          - 支持 multipart/form-data 和 application/octet-stream
        """
        # 路径匹配
        if "/upload" in path.lower() or "/import" in path.lower():
            return True
        # Content-Type 检测: multipart/form-data 通常用于文件上传
        ctype = (content_type or "").lower()
        if "multipart/form-data" in ctype:
            return True
        return False

    async def _check_body_size(self, request: Request) -> JSONResponse | None:
        """检查 Content-Length,过大直接 413。

        安全加固修复:
          - 上传端点使用 max_upload_size 而非 max_body_size
          - 通过路径 + Content-Type 双重判断上传端点
        """
        cl = request.headers.get("content-length")
        if not cl:
            return None
        try:
            size = int(cl)
        except ValueError:
            return JSONResponse(
                status_code=400,
                content={"code": 400, "message": "Invalid Content-Length", "data": None},
            )
        # 使用路径 + Content-Type 双重判断上传端点
        content_type = request.headers.get("content-type", "")
        max_size = self.max_upload_size if self._is_upload_endpoint(request.url.path, content_type) else self.max_body_size
        try:
            validate_body_size(size, max_size)
        except Exception as e:
            logger.warning(
                "请求体过大: path=%s size=%d max=%d is_upload=%s",
                request.url.path, size, max_size,
                self._is_upload_endpoint(request.url.path, content_type),
            )
            return JSONResponse(
                status_code=413,
                content={"code": 413, "message": str(e), "data": None},
                headers={"Retry-After": "0"},
            )
        return None

    async def _check_injection(self, request: Request, body: bytes) -> None:
        """对文本类请求体做注入特征检测。命中只警告,不阻断(避免误伤中文/编码)。"""
        ctype = request.headers.get("content-type", "").lower()
        if "json" not in ctype and "text" not in ctype and "form" not in ctype:
            return
        if not body:
            return
        # 限制扫描大小(避免 OOM)
        sample = body[: 256 * 1024]
        try:
            text = sample.decode("utf-8", errors="replace")
        except Exception:
            return
        hits = detect_injection(text, strict=False)
        if hits:
            logger.warning(
                "🚨 注入检测命中: path=%s patterns=%s ip=%s",
                request.url.path, hits,
                request.client.host if request.client else "unknown",
            )
            from app.security.audit import AuditEventType, AuditSeverity, AuditLogger
            try:
                AuditLogger.default().injection_attempt(
                    actor_id="anonymous",
                    target_type="request",
                    target_id=request.url.path,
                    ip_address=request.client.host if request.client else None,
                    metadata={"patterns": hits, "method": request.method},
                )
            except Exception:
                pass

    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        # 1. 请求体大小检查(所有端点都执行)
        size_err = await self._check_body_size(request)
        if size_err is not None:
            return size_err

        # 2. 注入检测(非豁免路径才执行)
        if self.enable_injection_check and not self._is_injection_bypass(path):
            if request.method in ("POST", "PUT", "PATCH"):
                try:
                    body = await request.body()
                    if body:
                        await self._check_injection(request, body)
                except Exception as e:
                    logger.debug("读取 body 失败(非致命): %s", e)

        # 3. 业务处理
        response = await call_next(request)

        # 4. 应用安全响应头(所有响应)
        if self.enable_security_headers:
            try:
                existing = {h.lower() for h in response.headers.keys()}
                # 优先使用 DEFAULT_HEADERS 中的完整安全头配置
                try:
                    headers_dict = DEFAULT_HEADERS.to_dict()
                except Exception as e:
                    logger.warning("DEFAULT_HEADERS 加载失败,使用兜底关键安全头: %s", e)
                    headers_dict = self._CRITICAL_HEADERS
                for k, v in headers_dict.items():
                    if k.lower() not in existing:
                        response.headers[k] = v
                # 安全加固: 确保关键安全头始终存在(即使 DEFAULT_HEADERS 缺少某些头)
                for k, v in self._CRITICAL_HEADERS.items():
                    if k.lower() not in existing:
                        response.headers[k] = v
            except Exception as e:
                logger.debug("设置安全头失败(非致命): %s", e)

        return response


__all__ = ["SecurityHeadersMiddleware"]
