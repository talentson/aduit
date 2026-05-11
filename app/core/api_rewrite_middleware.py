"""
API路径重写中间件
用于修复前端请求路径与后端实际路径不一致的问题
"""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from app.core.logger import logger
# logger migrated to app.core.logger
class APIRouterRewriteMiddleware(BaseHTTPMiddleware):
    """
    API路径重写中间件

    解决的问题：
    1. 前端请求 /api/self-learning/* 但后端注册的是 /*
    2. 前端请求 /api/auditwen/* 但后端注册的是 /*

    示例：
    - /api/self-learning/evolution/statistics -> /evolution/statistics
    - /api/knowledge/categories -> /categories
    - /api/auditwen/models -> /models
    """

    PATH_MAPPINGS = {
        "/api/self-learning": "",
        "/api/auditwen": "",
        "/api/knowledge": "",
        "/api/bank-flow": "",
        "/api/chat": "",
        "/api/models": "",
        "/api/regulations": "",
        "/api/document": "",
        "/api/financial-query": "",
        "/api/monetization": "",
        "/api/web-search": "",
        "/api/data-collection": "",
        "/api/backup": "",
        "/api/dl": "",
    }

    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        for old_prefix, new_prefix in self.PATH_MAPPINGS.items():
            if path.startswith(old_prefix):
                new_path = path.replace(old_prefix, new_prefix, 1)
                if new_path != path:
                    logger.info(f"API路径重写: {path} -> {new_path}")

                    scope = request.scope.copy()
                    scope["path"] = new_path
                    scope["root_path"] = ""

                    new_request = Request(scope, request.receive)
                    response = await call_next(new_request)
                    return response

        response = await call_next(request)
        return response
