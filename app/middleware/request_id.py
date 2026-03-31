"""
请求ID追踪中间件
为每个请求生成唯一ID，便于日志追踪和问题排查
"""

import uuid
from typing import Callable
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.logger import logger


class RequestIDMiddleware(BaseHTTPMiddleware):
    """请求ID追踪中间件
    
    为每个请求生成唯一ID，添加到:
    - request.state.request_id (内部使用)
    - 响应头 X-Request-ID (客户端追踪)
    
    如果请求头中已有 X-Request-ID，则复用该ID（支持分布式追踪）
    """
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # 尝试从请求头获取已有的请求ID（支持分布式追踪）
        request_id = request.headers.get("x-request-id")
        
        if not request_id:
            # 生成新的请求ID (短UUID，便于阅读)
            request_id = str(uuid.uuid4())[:8]
        
        # 存储到request.state供其他中间件和处理器使用
        request.state.request_id = request_id
        
        # 调用下一个处理器
        response = await call_next(request)
        
        # 添加请求ID到响应头
        response.headers["X-Request-ID"] = request_id
        
        return response