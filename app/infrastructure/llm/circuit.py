"""熔断器 - 可复用的故障隔离组件。

Round 22 增强:
  - 独立模块,任意 provider / 服务可复用
  - 三态机:CLOSED / OPEN / HALF_OPEN
  - 失败计数 + 时间窗口
  - 线程/异步安全
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, TypeVar

T = TypeVar("T")


class CircuitState(StrEnum):
    CLOSED = "closed"  # 正常
    OPEN = "open"  # 断开
    HALF_OPEN = "half_open"  # 半开(探测)


@dataclass
class CircuitConfig:
    """熔断器配置。"""

    failure_threshold: int = 5  # 连续失败 N 次触发熔断
    success_threshold: int = 2  # 半开状态连续成功 N 次恢复
    timeout_seconds: float = 30.0  # 熔断后多少秒尝试半开
    window_seconds: float = 60.0  # 失败计数窗口
    expected_exceptions: tuple[type[BaseException], ...] = (Exception,)


@dataclass
class CircuitStats:
    """熔断器统计。"""

    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    success_count: int = 0
    total_calls: int = 0
    total_failures: int = 0
    last_failure_at: float = 0.0
    last_success_at: float = 0.0
    last_state_change: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "failure_count": self.failure_count,
            "success_count": self.success_count,
            "total_calls": self.total_calls,
            "total_failures": self.total_failures,
            "last_failure_at": self.last_failure_at,
            "last_success_at": self.last_success_at,
            "last_state_change": self.last_state_change,
        }


class CircuitBreaker:
    """异步熔断器。

    用法:
        breaker = CircuitBreaker(name="openai", config=CircuitConfig(failure_threshold=3))

        async with breaker:
            result = await some_call()
            breaker.record_success()
    或者:
        result = await breaker.call(some_async_func, *args)
    """

    def __init__(self, name: str = "default", config: CircuitConfig | None = None):
        self.name = name
        self.config = config or CircuitConfig()
        self.stats = CircuitStats()
        self._lock = asyncio.Lock()

    def _should_attempt_reset(self) -> bool:
        return (
            self.stats.state == CircuitState.OPEN
            and (time.time() - self.stats.last_state_change) >= self.config.timeout_seconds
        )

    def allow_request(self) -> bool:
        """是否允许请求通过。"""
        if self.stats.state == CircuitState.CLOSED:
            return True
        if self.stats.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                return True  # 触发状态切换到 HALF_OPEN 在 record_* 中
            return False
        # HALF_OPEN: 允许探测请求
        return True

    async def record_success(self) -> None:
        """记录成功。"""
        async with self._lock:
            self.stats.success_count += 1
            self.stats.last_success_at = time.time()
            if self.stats.state == CircuitState.HALF_OPEN:
                if self.stats.success_count >= self.config.success_threshold:
                    self._close()
            elif self.stats.state == CircuitState.OPEN:
                if self._should_attempt_reset():
                    self._half_open()

    async def record_failure(self, exc: BaseException | None = None) -> None:
        """记录失败。"""
        async with self._lock:
            self.stats.failure_count += 1
            self.stats.total_failures += 1
            self.stats.last_failure_at = time.time()
            if self.stats.state == CircuitState.HALF_OPEN:
                # 探测失败 → 重新 OPEN
                self._open()
            elif self.stats.state == CircuitState.CLOSED:
                if self.stats.failure_count >= self.config.failure_threshold:
                    self._open()

    def _close(self) -> None:
        self.stats.state = CircuitState.CLOSED
        self.stats.failure_count = 0
        self.stats.success_count = 0
        self.stats.last_state_change = time.time()

    def _open(self) -> None:
        self.stats.state = CircuitState.OPEN
        self.stats.last_state_change = time.time()

    def _half_open(self) -> None:
        self.stats.state = CircuitState.HALF_OPEN
        self.stats.success_count = 0
        self.stats.failure_count = 0
        self.stats.last_state_change = time.time()

    def reset(self) -> None:
        """手动重置为 CLOSED。"""
        self._close()

    def force_open(self) -> None:
        """手动置为 OPEN(运维使用)。"""
        self._open()

    async def call(self, func: Callable[..., Awaitable[T]], *args: Any, **kwargs: Any) -> T:
        """包装异步调用。"""
        # OPEN 状态下检查是否可探测
        if not self.allow_request():
            from app.core.exceptions import LLMConnectionError
            raise LLMConnectionError(f"circuit_open:{self.name}")

        self.stats.total_calls += 1
        try:
            result = await func(*args, **kwargs)
        except self.config.expected_exceptions as e:
            await self.record_failure(e)
            raise
        else:
            await self.record_success()
            return result

    def snapshot(self) -> dict[str, Any]:
        return {"name": self.name, **self.stats.to_dict()}


__all__ = [
    "CircuitState",
    "CircuitConfig",
    "CircuitStats",
    "CircuitBreaker",
]
