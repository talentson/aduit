"""中间件注册 - 集中管理 main.py 的中间件顺序与配置。

执行顺序(请求流向,后注册的最外层、最先执行):
  Request → RateLimiter → Compression → Security → CORS → RequestID → Performance → ErrorBoundary → 业务

注册顺序(从内到外):
  ErrorBoundary → CORS → RequestID → Performance → Security → Compression → RateLimiter

Round 17 修复:
  - 移除限流重复(只在 RateLimiterMiddleware 内部去重,装饰器仍独立工作)
  - 明确 SlowAPIMiddleware 仅作为装饰器支撑,不做 IP 全局限流
  - 健康检查/文档/指标 统一白名单,放行顺序最优先

Round 96 增强:
  - 加入 SecurityHeadersMiddleware(注入检测 + 请求体大小 + 安全头)

Round 104 增强:
  - 加入 ErrorBoundaryMiddleware(兜底异常)

安全加固修复:
  - 调整 Compression 在 Security 之后注册,确保安全头在压缩前已添加
  - 添加单个中间件注册异常处理,单个失败不影响其他
"""
from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings
from app.core.limiter import limiter, _SLOWAPI_AVAILABLE
from app.middleware import (
    PerformanceMiddleware,
    RateLimiterMiddleware,
    RequestIDMiddleware,
)
from app.middleware.compression import CompressionETagMiddleware
from app.middleware.error_boundary import ErrorBoundaryMiddleware
from app.middleware.security import SecurityHeadersMiddleware

_mw_logger = logging.getLogger("audit.middleware_setup")

# Round 17: 统一白名单(供所有中间件共享,避免散落定义)
UNIFIED_WHITELIST = (
    "/api/_health_ping",
    "/api/_startup_error",
    "/api/v1/health",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
    "/api/v1/system/metrics",
    "/metrics",
    "/healthz",  # R37: k8s liveness
    "/readyz",   # R37: k8s readiness
)


def _safe_add_middleware(app: FastAPI, middleware_cls, **kwargs) -> bool:
    """安全注册单个中间件,失败时记录日志但不中断其他中间件注册。

    Returns:
        True 表示注册成功, False 表示注册失败。
    """
    try:
        app.add_middleware(middleware_cls, **kwargs)
        _mw_logger.info("中间件注册成功: %s", middleware_cls.__name__)
        return True
    except Exception as e:
        _mw_logger.error(
            "❌ 中间件注册失败: %s, 错误: %s", middleware_cls.__name__, e,
        )
        return False


def register_middlewares(app: FastAPI, settings: Settings) -> None:
    """注册所有中间件。统一的中间件注册入口。

    重要:FastAPI 中间件"后注册的最外层"——先注册的内层,后注册的外层。

    注册顺序(从内到外):
      ErrorBoundary → CORS → RequestID → Performance → Security → Compression → RateLimiter
    """
    # 1. R104: ErrorBoundary(最内层,捕获业务异常)
    _safe_add_middleware(
        app,
        ErrorBoundaryMiddleware,
        expose_traceback=not settings.is_production,
    )

    # 2. CORS(内层,处理浏览器预检) — R1: 直接使用 Settings 强类型 list 字段
    cors_kwargs: dict = {
        "allow_origins": settings.cors_origins,
        "allow_methods": settings.cors_allow_methods,
        "allow_headers": settings.cors_allow_headers,
        "allow_credentials": settings.cors_allow_credentials,
    }
    if settings.cors_allow_origin_regex:
        cors_kwargs["allow_origin_regex"] = settings.cors_allow_origin_regex
    _safe_add_middleware(app, CORSMiddleware, **cors_kwargs)

    # 3. Request ID(全链路追踪)
    _safe_add_middleware(app, RequestIDMiddleware)

    # 4. 性能监控(写入 metrics + 慢请求日志)
    _safe_add_middleware(app, PerformanceMiddleware)

    # 5. R96: 安全中间件(安全响应头 + 请求体大小 + 注入检测)
    # 注意: Security 必须在 Compression 之前注册(更内层),
    # 这样安全头先添加,然后 Compression 再压缩,确保 Content-Length 正确
    _safe_add_middleware(
        app,
        SecurityHeadersMiddleware,
        max_body_size=settings.max_request_body_size,
        max_upload_size=settings.max_upload_size,
        enable_injection_check=True,
        enable_security_headers=True,
    )

    # 6. R42: 响应压缩 + ETag(在 Security 之后注册/更外层,
    #    确保安全头已添加后再压缩,Content-Length 反映压缩后大小)
    _safe_add_middleware(app, CompressionETagMiddleware)

    # 7. 限流(最外层,IP 全局兜底,白名单豁免健康检查)
    # R6: 改用 settings.rate_limit_requests 配置项(原硬编码 60)
    _safe_add_middleware(
        app,
        RateLimiterMiddleware,
        limit=settings.rate_limit_requests,
        window_seconds=60,
        max_ips=10000,  # R9: LRU 淘汰阈值
    )

    # 8. slowapi limiter 实例挂载到 app.state(装饰器需要,仅在 slowapi 可用时)
    if _SLOWAPI_AVAILABLE:
        try:
            app.state.limiter = limiter
            _mw_logger.info("slowapi limiter 挂载到 app.state 成功")
        except Exception as e:
            _mw_logger.error("❌ slowapi limiter 挂载失败: %s", e)
    else:
        _mw_logger.warning("slowapi 不可用,仅使用兜底限流中间件")


__all__ = [
    "register_middlewares",
    "UNIFIED_WHITELIST",
]
