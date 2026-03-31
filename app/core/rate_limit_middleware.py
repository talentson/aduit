"""
Rate Limit Middleware
Provides API request rate limiting and brute force attack prevention
"""

import os
import time
import json
from typing import Dict, Any, Optional

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.audit_log import audit_logger
from app.core.logger import logger


class RateLimitMiddleware(BaseHTTPMiddleware):
    """限流中间件，防止API请求过于频繁和暴力攻击

    支持两种存储模式:
    - 内存存储: 开发环境使用
    - Redis存储: 生产环境使用（支持分布式部署）
    """

    def __init__(self, app, **kwargs):
        super().__init__(app, **kwargs)

        # 检查是否配置了Redis
        redis_url = os.getenv("REDIS_URL")
        self.use_redis = bool(redis_url)
        self.redis_client = None

        if self.use_redis:
            # 使用Redis进行分布式限流
            try:
                import redis

                self.redis_client = redis.from_url(redis_url, decode_responses=True)
                # 测试Redis连接
                self.redis_client.ping()
                self._storage_type = "redis"
                logger.info("Rate limiter using Redis storage")
            except Exception as e:
                logger.warning(f"Redis connection failed, falling back to memory: {e}")
                self.use_redis = False
                self.redis_client = None
                self._storage_type = "memory"
        else:
            self._storage_type = "memory"

        # 始终初始化内存存储作为降级方案
        self.requests = {}
        if self._storage_type == "memory":
            logger.info("Rate limiter using memory storage")

        # 暴力攻击检测阈值
        self.brute_force_threshold = 10  # 10秒内的失败尝试次数
        self.brute_force_window = 10  # 10秒窗口
        # 暴力攻击黑名单
        self.blacklist = {}
        self.blacklist_duration = 3600  # 黑名单持续时间（秒）

    async def dispatch(self, request: Request, call_next):
        """处理请求"""
        # 获取客户端IP
        client_ip = request.client.host if request.client else "unknown"

        # 检查是否在黑名单中
        if self._is_blacklisted(client_ip):
            # 记录暴力攻击事件
            audit_logger.log_security_event(
                event_type="BRUTE_FORCE_ATTEMPT",
                severity="CRITICAL",
                message=f"Blocked request from blacklisted IP: {client_ip}",
                ip_address=client_ip,
                user_agent=request.headers.get("user-agent", "unknown"),
            )
            # 返回429错误
            return Response(
                content="Too many requests, please try again later", status_code=429
            )

        # 检查是否需要限流
        if not self._is_allowed(client_ip, request.url.path):
            # 记录限流事件
            audit_logger.log_security_event(
                event_type="RATE_LIMIT_EXCEEDED",
                severity="MEDIUM",
                message=f"Rate limit exceeded for IP: {client_ip}, path: {request.url.path}",
                ip_address=client_ip,
                user_agent=request.headers.get("user-agent", "unknown"),
                details={"path": request.url.path},
            )
            # 返回429错误
            return Response(
                content="Too many requests, please try again later", status_code=429
            )

        # 处理请求
        response = await call_next(request)

        # 检查是否是认证失败的响应
        if response.status_code == 401 and "/auth/login" in request.url.path:
            self._record_failed_attempt(client_ip)

        return response

    def _is_allowed(self, client_ip: str, path: str) -> bool:
        """检查请求是否允许"""
        current_time = time.time()
        key = f"rate_limit:{client_ip}:{path}"

        if self.use_redis:
            # 使用Redis进行限流检查
            try:
                # 使用Redis sorted set实现滑动窗口限流
                window_start = current_time - 60
                self.redis_client.zremrangebyscore(key, 0, window_start)
                request_count = self.redis_client.zcard(key)

                if request_count >= 60:
                    return False

                # 记录新请求
                self.redis_client.zadd(key, {str(current_time): current_time})
                self.redis_client.expire(key, 60)
                return True
            except Exception:
                # Redis失败时降级到内存存储
                return self._is_allowed_memory(client_ip, path)
        else:
            return self._is_allowed_memory(client_ip, path)

    def _is_allowed_memory(self, client_ip: str, path: str) -> bool:
        """内存存储方式的限流检查（降级方案）"""
        current_time = time.time()
        key = f"{client_ip}:{path}"

        # 清理过期的请求记录
        if key in self.requests:
            # 只保留最近60秒的请求
            self.requests[key] = [
                t for t in self.requests[key] if current_time - t < 60
            ]
            # 检查是否超过限制（60秒内最多60个请求）
            if len(self.requests[key]) >= 60:
                return False
        else:
            self.requests[key] = []

        # 记录新请求
        self.requests[key].append(current_time)
        return True

    def _record_failed_attempt(self, client_ip: str):
        """记录失败的认证尝试"""
        current_time = time.time()
        key = f"failed:{client_ip}"

        # 清理过期的失败尝试
        if key in self.requests:
            # 只保留最近10秒的失败尝试
            self.requests[key] = [
                t
                for t in self.requests[key]
                if current_time - t < self.brute_force_window
            ]
            # 检查是否超过暴力攻击阈值
            if (
                len(self.requests[key]) >= self.brute_force_threshold - 1
            ):  # 减1因为我们要添加当前尝试
                # 添加到黑名单
                self.blacklist[client_ip] = current_time + self.blacklist_duration
                # 记录暴力攻击事件
                audit_logger.log_security_event(
                    event_type="BRUTE_FORCE_DETECTED",
                    severity="CRITICAL",
                    message=f"Brute force attack detected from IP: {client_ip}",
                    ip_address=client_ip,
                )
        else:
            self.requests[key] = []

        # 记录新的失败尝试
        self.requests[key].append(current_time)

    def _is_blacklisted(self, client_ip: str) -> bool:
        """检查IP是否在黑名单中"""
        current_time = time.time()
        if client_ip in self.blacklist:
            # 检查黑名单是否过期
            if current_time > self.blacklist[client_ip]:
                del self.blacklist[client_ip]
                return False
            return True
        return False
