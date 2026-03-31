"""
审计日志中间件
记录所有API请求的详细信息，用于审计追踪
"""

import time
from typing import Callable
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.logger import logger


class AuditLoggerMiddleware(BaseHTTPMiddleware):
    """审计日志中间件
    
    记录请求路径、方法、状态码、响应时间等信息
    排除静态文件和健康检查等路径
    """
    
    # 不记录审计日志的路径前缀
    EXCLUDED_PATHS = [
        "/static",
        "/health",
        "/metrics",
        "/favicon.ico",
        "/_next",
    ]
    
    # 不记录审计日志的路径后缀
    EXCLUDED_SUFFIXES = [
        ".js",
        ".css",
        ".png",
        ".jpg",
        ".ico",
        ".woff",
        ".woff2",
    ]
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # 检查是否需要跳过日志记录
        if self._should_skip(request):
            return await call_next(request)
        
        # 记录请求开始时间
        start_time = time.time()
        
        # 获取请求信息
        request_id = getattr(request.state, "request_id", "unknown")
        method = request.method
        path = request.url.path
        query = str(request.query_params) if request.query_params else ""
        client_ip = self._get_client_ip(request)
        
        # 记录请求开始
        logger.info(
            f"[{request_id}] Request started: {method} {path}",
            extra={
                "audit": True,
                "request_id": request_id,
                "method": method,
                "path": path,
                "query": query,
                "client_ip": client_ip,
                "user_agent": request.headers.get("user-agent", ""),
            }
        )
        
        try:
            response = await call_next(request)
            
            # 计算响应时间
            duration_ms = (time.time() - start_time) * 1000
            
            # 记录请求完成
            logger.info(
                f"[{request_id}] Request completed: {method} {path} -> {response.status_code} ({duration_ms:.2f}ms)",
                extra={
                    "audit": True,
                    "request_id": request_id,
                    "method": method,
                    "path": path,
                    "status_code": response.status_code,
                    "duration_ms": round(duration_ms, 2),
                    "client_ip": client_ip,
                }
            )
            
            return response
            
        except Exception as exc:
            # 计算响应时间
            duration_ms = (time.time() - start_time) * 1000
            
            # 记录请求失败
            logger.error(
                f"[{request_id}] Request failed: {method} {path} -> {str(exc)} ({duration_ms:.2f}ms)",
                extra={
                    "audit": True,
                    "request_id": request_id,
                    "method": method,
                    "path": path,
                    "error": str(exc),
                    "duration_ms": round(duration_ms, 2),
                    "client_ip": client_ip,
                }
            )
            raise
    
    def _should_skip(self, request: Request) -> bool:
        """检查是否应该跳过日志记录"""
        path = request.url.path
        
        # 检查排除的前缀
        for excluded in self.EXCLUDED_PATHS:
            if path.startswith(excluded):
                return True
        
        # 检查排除的后缀
        for suffix in self.EXCLUDED_SUFFIXES:
            if path.endswith(suffix):
                return True
        
        return False
    
    def _get_client_ip(self, request: Request) -> str:
        """获取客户端真实IP地址"""
        # 优先从代理头获取
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip
        
        # 回退到直接连接的客户端IP
        if request.client:
            return request.client.host
        
        return "unknown"