"""
HTTPS强制访问中间件
生产环境下将HTTP请求重定向到HTTPS
"""

import os
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import RedirectResponse


class HTTPSRedirectMiddleware(BaseHTTPMiddleware):
    """HTTPS重定向中间件"""

    async def dispatch(self, request: Request, call_next):
        # 仅在生产环境下启用
        if os.getenv("ENVIRONMENT", "development") != "production":
            return await call_next(request)

        # 检查是否为HTTPS请求
        if request.url.scheme != "https":
            # 构建HTTPS URL
            https_url = request.url.replace(scheme="https")

            # 对于CONNECT端口(443)，直接重定向
            if request.url.port and request.url.port != 443:
                https_url = https_url.replace(
                    port=443, netloc=f"{request.url.hostname}:443"
                )

            return RedirectResponse(url=str(https_url), status_code=301)

        return await call_next(request)
