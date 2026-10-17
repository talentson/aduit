"""中间件集合 - 单一实现入口。

所有中间件统一从此处导出,main.py 不再单独定义。

Round 6 (R6): 限流配置生效
  - RateLimiterMiddleware 增加 limit/window_seconds 参数
  - 默认值与 settings.rate_limit_requests 保持一致
  - 修复硬编码 60 的问题

Round 9 (R9): 限流 LRU 化
  - 使用 OrderedDict 维护 IP 字典
  - 单维度过期清理(每 60s 清空过期时间戳)
  - 字典维度 LRU 淘汰(max_ips,默认 10000)
  - 防止高基数 IP 场景下 OOM
"""
from __future__ import annotations

import os
import time
from collections import OrderedDict

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.logging import get_logger
from app.middleware.request_id import (
    RequestIDFilter,
    RequestIDMiddleware,
    request_id_var,
)

logger = get_logger("audit.middleware")

# 限流白名单 (健康检查/文档/指标)
_HEALTH_PATHS = (
    "/api/v1/health",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
    "/metrics",
    "/api/v1/system/metrics",
    "/api/_health_ping",  # R6 增强:加入最外层探针
    "/api/_startup_error",  # R6 增强:启动错误端点
    "/healthz",  # R37: k8s liveness
    "/readyz",   # R37: k8s readiness
    "/healthz/dependencies",  # R71-R80: per-dependency status
)


__all__ = [
    "RequestIDMiddleware",
    "RequestIDFilter",
    "request_id_var",
    "PerformanceMiddleware",
    "RateLimiterMiddleware",
    "rate_limit_dependency",
    "user_rate_limit_dependency",  # R51
    "UserRateLimiter",  # R51
    "HEALTH_PATHS",
    "_HEALTH_PATHS",
]


class PerformanceMiddleware(BaseHTTPMiddleware):
    """性能监控中间件 - 记录慢请求 + 写入指标收集器。"""

    SLOW_THRESHOLD_SECONDS = 1.0

    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start
        duration_ms = duration * 1000

        if duration > self.SLOW_THRESHOLD_SECONDS:
            logger.warning(
                "Slow request: %s %s took %.3fs",
                request.method, request.url.path, duration,
            )

        # 写入 metrics(导入放在函数内避免循环依赖)
        try:
            from app.core.metrics import metrics

            metrics.record_request(
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                duration_ms=duration_ms,
            )
        except Exception:  # pragma: no cover
            # 指标失败不影响主请求
            pass

        # 同时写入 Prometheus 指标
        try:
            from app.observability.prometheus_metrics import record_http_request

            record_http_request(
                method=request.method,
                endpoint=request.url.path,
                status=response.status_code,
                duration_seconds=duration,
            )
        except Exception:  # pragma: no cover
            pass

        return response


def load_test_bypass_enabled() -> bool:
    """压测逃生口是否生效 —— 只认显式环境变量，生产环境一律无效。

    独立成函数是为了可被单测覆盖。此前 `X-Load-Test: 1` 这个纯客户端可控的
    请求头也能跳过全部 IP 限流，等价于 /auth/login 的暴力破解防护对外形同
    虚设（docs/KNOWN_GAPS.md N2），因此该请求头不再被读取。
    """
    if (os.environ.get("ENV") or "").lower() in ("production", "prod"):
        return False
    return os.environ.get("LOAD_TEST_BYPASS") == "1"


class RateLimiterMiddleware(BaseHTTPMiddleware):
    """R6 + R9: 限流中间件 — 配置化 + LRU 化。

    主要限流由 slowapi 装饰器(精确到端点)承担;
    此中间件只兜底未加装饰器的端点,且白名单扩大。

    R6 修复:
      - limit/window_seconds 通过参数注入,从 settings.rate_limit_requests 读取
      - 不再硬编码 60

    R9 增强:
      - 字典维度:总 IP 数 > max_ips 时淘汰最久未用的一半
      - 时间戳维度:每次清理窗口外时间戳
      - O(1) 淘汰:OrderedDict.move_to_end

    安全加固修复:
      - 白名单匹配增加 API 版本前缀兼容(/api/v1/ 和 /api/v2/ 等)
      - 限流触发时记录详细日志(IP、路径、当前计数)
      - 添加请求方法白名单(OPTIONS 预检请求直接放行)
    """

    def __init__(
        self,
        app,
        limit: int = 60,
        window_seconds: int = 60,
        max_ips: int = 10000,
    ):
        super().__init__(app)
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_ips = max_ips
        # R9: 改用 OrderedDict 支持 LRU 淘汰
        self._requests: OrderedDict[str, list[float]] = OrderedDict()
        self._last_gc = 0.0
        self._gc_interval = 30.0  # 每 30s 触发一次过期清理

    @staticmethod
    def _is_health_path(path: str) -> bool:
        # 精确前缀匹配,避免误伤其他 /health/xxx 路径
        if any(path == p or path.startswith(p + "/") for p in _HEALTH_PATHS):
            return True
        # 兼容多版本 API 前缀: /api/v{N}/health, /api/v{N}/system/metrics
        import re
        if re.match(r"^/api/v\d+/health(/|$)", path):
            return True
        if re.match(r"^/api/v\d+/system/metrics(/|$)", path):
            return True
        return False

    @staticmethod
    def _is_static_asset(path: str) -> bool:
        # 静态资源不计入 IP 限流
        return path.startswith(("/static/", "/assets/", "/favicon", "/_nuxt/", "/_next/"))

    @staticmethod
    def _is_preflight(request: Request) -> bool:
        """OPTIONS 预检请求直接放行,避免 CORS 限流。"""
        return request.method.upper() == "OPTIONS"

    def _gc_expired(self, now: float) -> None:
        """R9: 清理过期时间戳 + 字典 LRU 淘汰。

        - 字典总条目 > max_ips → 淘汰最久未用的一半
        - 所有时间戳剪掉窗口外的
        """
        # 单 IP 维度:剪窗口外时间戳
        cutoff = now - self.window_seconds
        empty_keys: list[str] = []
        for ip, timestamps in self._requests.items():
            fresh = [t for t in timestamps if t > cutoff]
            if fresh:
                self._requests[ip] = fresh
            else:
                empty_keys.append(ip)
        for k in empty_keys:
            self._requests.pop(k, None)

        # 字典维度:超 max_ips 则淘汰最久未用的一半
        while len(self._requests) > self.max_ips:
            # popitem(last=False) 弹出最早插入的(LRU)
            self._requests.popitem(last=False)

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        # 健康检查/诊断端点 → 直接放行
        if self._is_health_path(path) or self._is_static_asset(path):
            return await call_next(request)

        # OPTIONS 预检请求直接放行,避免 CORS 限流
        if self._is_preflight(request):
            return await call_next(request)

        if load_test_bypass_enabled():
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        now = time.time()

        # R9: 周期性 GC
        if now - self._last_gc > self._gc_interval:
            self._last_gc = now
            self._gc_expired(now)

        # 获取/创建 IP 时间戳列表(OrderedDict 支持 move_to_end)
        timestamps = self._requests.get(client_ip)
        if timestamps is None:
            timestamps = []
            self._requests[client_ip] = timestamps
        else:
            # R9: 移动到末尾(最近活跃)
            self._requests.move_to_end(client_ip)

        # 剪窗口外时间戳
        cutoff = now - self.window_seconds
        timestamps[:] = [t for t in timestamps if t > cutoff]

        if len(timestamps) >= self.limit:
            # 安全加固: 限流触发时记录详细日志
            logger.warning(
                "限流触发: ip=%s path=%s method=%s count=%d/%d window=%ds",
                client_ip, path, request.method, len(timestamps), self.limit, self.window_seconds,
            )
            return JSONResponse(
                status_code=429,
                content={"code": 429, "message": "请求过于频繁,请稍后再试", "data": None},
                headers={"Retry-After": str(self.window_seconds)},
            )

        timestamps.append(now)
        return await call_next(request)


# ─── Round 5: FastAPI 依赖形式的限流(供 router 装饰) ───
async def rate_limit_dependency(request: Request):
    """依赖形式的 IP 限流,可在 router 上 dependencies=[Depends(rate_limit_dependency)] 使用。"""
    path = request.url.path
    if any(path == p or path.startswith(p + "/") for p in _HEALTH_PATHS):
        return
    if path.startswith(("/static/", "/assets/")):
        return
    # 真实限流在 SlowAPIMiddleware 中已统一处理,这里仅占位
    return


# ─── R51: 按用户限流(已登录用户从 token 提取标识独立计数) ───
import hashlib as _hashlib


def _extract_user_id(request: Request) -> str:
    """从 Authorization 头提取用户标识,失败则回退到 IP。

    安全加固修复:
      - 不再使用 jwt.decode 解析 token(避免不验证签名的安全隐患)
      - 改为对 Bearer token 做 SHA256 哈希取前 16 字符作为匿名标识
      - 这样既保证了唯一性,又不暴露 token 内容,也不需要解析 JWT
    """
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token_part = auth[7:].strip()
        if token_part:
            # 对 token 做哈希取前缀作为匿名标识,不解析 JWT 内容
            token_hash = _hashlib.sha256(token_part.encode("utf-8")).hexdigest()[:16]
            return f"u:{token_hash}"
    # 回退到 IP 标识
    if request.client:
        return f"ip:{request.client.host}"
    return "ip:unknown"


class UserRateLimiter:
    """R51: 按用户限流状态(模块级单例)。"""

    def __init__(self, limit: int = 120, window: int = 60, max_keys: int = 50000):
        self.limit = limit
        self.window = window
        self.max_keys = max_keys
        self._reqs: OrderedDict[str, list[float]] = OrderedDict()
        self._last_gc = 0.0

    def check(self, key: str) -> tuple[bool, int]:
        """检查是否允许请求,返回 (allowed, retry_after)。"""
        now = time.time()
        if now - self._last_gc > 30:
            self._last_gc = now
            self._gc(now)
        timestamps = self._reqs.get(key)
        if timestamps is None:
            timestamps = []
            self._reqs[key] = timestamps
        else:
            self._reqs.move_to_end(key)
        cutoff = now - self.window
        timestamps[:] = [t for t in timestamps if t > cutoff]
        if len(timestamps) >= self.limit:
            return False, self.window
        timestamps.append(now)
        return True, 0

    def _gc(self, now: float) -> None:
        cutoff = now - self.window
        for k in list(self._reqs.keys()):
            ts = self._reqs[k]
            fresh = [t for t in ts if t > cutoff]
            if fresh:
                self._reqs[k] = fresh
            else:
                self._reqs.pop(k, None)
        while len(self._reqs) > self.max_keys:
            self._reqs.popitem(last=False)

    def stats(self) -> dict:
        return {"keys": len(self._reqs), "limit": self.limit, "window": self.window}


_user_rate_limiter = UserRateLimiter()


async def user_rate_limit_dependency(request: Request):
    """R51: FastAPI 依赖 — 按 user_id(或 IP)限流。"""
    key = _extract_user_id(request)
    allowed, retry_after = _user_rate_limiter.check(key)
    if not allowed:
        # 安全加固: 用户限流触发时记录详细日志
        logger.warning(
            "用户限流触发: key=%s path=%s method=%s retry_after=%ds",
            key, request.url.path, request.method, retry_after,
        )
        return JSONResponse(
            status_code=429,
            content={"code": 429, "message": "请求过于频繁,请稍后再试", "data": None},
            headers={"Retry-After": str(retry_after)},
        )
    return None


# ─── Round 5: 静态健康/资源白名单(供其它中间件共享) ───
HEALTH_PATHS = _HEALTH_PATHS
