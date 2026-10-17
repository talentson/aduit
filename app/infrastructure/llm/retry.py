"""指数退避重试策略。

Round 23 增强:
  - 可配置最大重试次数
  - 指数退避 + 抖动
  - 选择性重试:仅对特定异常重试
  - 同步/异步统一接口
"""
from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, TypeVar

T = TypeVar("T")


@dataclass
class RetryConfig:
    """重试配置。"""

    max_retries: int = 3
    initial_delay: float = 1.0
    max_delay: float = 30.0
    exponential_base: float = 2.0
    jitter: float = 0.1  # ±10% 抖动
    retryable_exceptions: tuple[type[BaseException], ...] = (Exception,)


def compute_delay(attempt: int, config: RetryConfig) -> float:
    """计算第 N 次重试的延迟(秒)。"""
    delay = min(config.initial_delay * (config.exponential_base ** attempt), config.max_delay)
    if config.jitter > 0:
        delay *= 1.0 + random.uniform(-config.jitter, config.jitter)
    return max(0.0, delay)


async def retry_async(
    func: Callable[..., Awaitable[T]],
    *args: Any,
    config: RetryConfig | None = None,
    on_retry: Callable[[int, BaseException, float], None] | None = None,
    **kwargs: Any,
) -> T:
    """异步重试 - 失败后按指数退避重试。

    Args:
        func: 异步函数
        config: 重试配置(默认 3 次,1s 起步)
        on_retry: 每次重试前的回调 (attempt, exception, next_delay_seconds)
    """
    cfg = config or RetryConfig()
    last_exc: BaseException | None = None
    for attempt in range(cfg.max_retries + 1):
        try:
            return await func(*args, **kwargs)
        except cfg.retryable_exceptions as e:
            last_exc = e
            if attempt >= cfg.max_retries:
                break
            delay = compute_delay(attempt, cfg)
            if on_retry:
                try:
                    on_retry(attempt, e, delay)
                except Exception:
                    pass
            await asyncio.sleep(delay)
    assert last_exc is not None
    raise last_exc


def retry_sync(
    func: Callable[..., T],
    *args: Any,
    config: RetryConfig | None = None,
    on_retry: Callable[[int, BaseException, float], None] | None = None,
    **kwargs: Any,
) -> T:
    """同步重试版本(在线程中等待)。"""
    cfg = config or RetryConfig()
    last_exc: BaseException | None = None
    for attempt in range(cfg.max_retries + 1):
        try:
            return func(*args, **kwargs)
        except cfg.retryable_exceptions as e:
            last_exc = e
            if attempt >= cfg.max_retries:
                break
            delay = compute_delay(attempt, cfg)
            if on_retry:
                try:
                    on_retry(attempt, e, delay)
                except Exception:
                    pass
            import time as _t
            _t.sleep(delay)
    assert last_exc is not None
    raise last_exc


__all__ = [
    "RetryConfig",
    "compute_delay",
    "retry_async",
    "retry_sync",
]
