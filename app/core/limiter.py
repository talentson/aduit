"""SlowAPI 限流器 - 进程级单例。

为避免双重限流（slowapi + 自定义中间件），登录/刷新等敏感端点使用
装饰器: `@limiter.limit(TIER_LOGIN)`，其余端点依赖现有的
`RateLimiterMiddleware` 兜底。

如果 slowapi 不可用,降级为 NoOpLimiter,仅保留兜底中间件。

安全加固修复:
  - slowapi 初始化失败时记录详细日志(原因、降级提示)
  - NoOpLimiter 增加更多兼容属性(enabled, _limiter 等)
  - 添加模块级日志

R2 修复 (2026-06-23):
  - Windows GBK 控制台兼容: 日志消息移除 emoji,改用 ASCII 标记
  - 防止日志本身因编码错误导致初始化失败
"""
from __future__ import annotations

import logging
from typing import Any

_limiter_logger = logging.getLogger("audit.limiter")

try:
    from slowapi import Limiter
    from slowapi.util import get_remote_address

    _limiter: Any = Limiter(
        key_func=get_remote_address,
        default_limits=[],
        headers_enabled=True,
    )
    _SLOWAPI_AVAILABLE = True
    _limiter_logger.info("slowapi limiter initialized")
except Exception as _init_exc:  # pragma: no cover - 降级路径
    _SLOWAPI_AVAILABLE = False
    # R2: 安全加固 - 记录初始化失败的详细原因,使用 ASCII 避免编码问题
    _limiter_logger.warning(
        "slowapi init failed, fallback to NoOpLimiter (only baseline middleware active): %s",
        _init_exc,
    )

    class _NoOpLimiter:
        """slowapi 不可用时的占位实现 - 装饰器静默通过。

        安全加固修复:
          - 增加 enabled 属性标识当前是否为真实限流器
          - 增加 __bool__ 方法支持布尔判断
          - 增加 _limiter 属性兼容性(某些代码可能访问此属性)
        """

        enabled: bool = False

        def limit(self, *_args: Any, **_kwargs: Any) -> Any:
            def _decorator(func: Any) -> Any:
                return func

            return _decorator

        async def reset(self) -> None:  # noqa: D401 - 占位
            return None

        def __bool__(self) -> bool:
            """标识当前不是真实限流器。"""
            return False

        @property
        def _limiter(self) -> None:
            """兼容性属性 — 真实 Limiter 可能有此属性。"""
            return None

    _limiter = _NoOpLimiter()


limiter = _limiter
__all__ = ["limiter", "_SLOWAPI_AVAILABLE"]
