"""
缓存降级中间件
在响应头添加 X-Cache-Status: normal | degraded
降级时在响应体附加警告信息
"""

import json
from app.core.logger import logger
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import StreamingResponse

# logger migrated to app.core.logger
class CacheDegradationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)

        try:
            from app.core.resilient_cache import get_resilient_cache
            cache = get_resilient_cache()
            status_info = cache.get_degradation_status()
            is_degraded = status_info.get("degraded", False)
        except Exception:
            is_degraded = False

        cache_status = "degraded" if is_degraded else "normal"
        response.headers["X-Cache-Status"] = cache_status

        if is_degraded:
            try:
                if hasattr(response, "body") and response.body:
                    body = json.loads(response.body.decode("utf-8"))
                    if isinstance(body, dict):
                        body["warning"] = "缓存服务降级，会话数据可能丢失"
                        body["degraded_components"] = ["redis"]
                        new_body = json.dumps(body, ensure_ascii=False).encode("utf-8")
                        from starlette.responses import Response as StarletteResponse
                        new_response = StarletteResponse(
                            content=new_body,
                            status_code=response.status_code,
                            headers=dict(response.headers),
                            media_type="application/json",
                        )
                        return new_response
            except Exception:
                pass

        return response
