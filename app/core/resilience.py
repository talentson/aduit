"""重试与幂等性 (R101-R103) — 错误边界保护。

提供:
  - with_retry: 通用异步重试装饰器/上下文管理器
  - IdempotencyStore: 幂等键存储(避免重复提交)
  - CircuitBreaker: 熔断器(下游服务失败时自动熔断)
  - Bulkhead: 隔离并发槽位
"""
from __future__ import annotations

import asyncio
import hashlib
import threading
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Awaitable, Callable, TypeVar


T = TypeVar("T")


# ─── 重试 ───
class RetryStrategy(str, Enum):
    """重试退避策略。"""

    FIXED = "fixed"           # 固定间隔
    LINEAR = "linear"         # 线性递增
    EXPONENTIAL = "exponential"  # 指数退避
    JITTER = "jitter"         # 指数 + 抖动


@dataclass(slots=True)
class RetryConfig:
    """重试配置。"""

    max_attempts: int = 3
    initial_delay: float = 0.5
    max_delay: float = 30.0
    strategy: RetryStrategy = RetryStrategy.EXPONENTIAL
    multiplier: float = 2.0
    jitter: float = 0.1       # 抖动比例(0.1 = ±10%)
    exceptions: tuple[type[BaseException], ...] = (Exception,)
    on_retry: Callable[[int, BaseException, float], None] | None = None


def _compute_delay(attempt: int, cfg: RetryConfig) -> float:
    """计算第 N 次重试前的延迟(秒)。"""
    if cfg.strategy == RetryStrategy.FIXED:
        delay = cfg.initial_delay
    elif cfg.strategy == RetryStrategy.LINEAR:
        delay = cfg.initial_delay * attempt
    elif cfg.strategy == RetryStrategy.JITTER:
        base = cfg.initial_delay * (cfg.multiplier ** (attempt - 1))
        import random
        delay = base * (1 + (random.random() * 2 - 1) * cfg.jitter)
    else:  # EXPONENTIAL
        delay = cfg.initial_delay * (cfg.multiplier ** (attempt - 1))
    return min(delay, cfg.max_delay)


async def with_retry(
    func: Callable[[], Awaitable[T]],
    cfg: RetryConfig | None = None,
    *,
    operation_name: str = "op",
) -> T:
    """带重试的异步函数执行。

    Args:
        func: 异步函数(无参,使用闭包传参)
        cfg: 重试配置
        operation_name: 用于日志的标识
    """
    cfg = cfg or RetryConfig()
    last_exc: BaseException | None = None
    for attempt in range(1, cfg.max_attempts + 1):
        try:
            return await func()
        except cfg.exceptions as e:
            last_exc = e
            if attempt >= cfg.max_attempts:
                break
            delay = _compute_delay(attempt, cfg)
            if cfg.on_retry:
                try:
                    cfg.on_retry(attempt, e, delay)
                except Exception:
                    pass
            await asyncio.sleep(delay)
    # 全部失败 → 抛最后一个
    assert last_exc is not None
    raise last_exc


def retry(
    *,
    max_attempts: int = 3,
    initial_delay: float = 0.5,
    max_delay: float = 30.0,
    strategy: RetryStrategy = RetryStrategy.EXPONENTIAL,
    exceptions: tuple[type[BaseException], ...] = (Exception,),
):
    """装饰器: 自动重试。"""

    def _decorator(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        cfg = RetryConfig(
            max_attempts=max_attempts,
            initial_delay=initial_delay,
            max_delay=max_delay,
            strategy=strategy,
            exceptions=exceptions,
        )

        async def _wrapper(*args: Any, **kwargs: Any) -> T:
            return await with_retry(
                lambda: func(*args, **kwargs),
                cfg=cfg,
                operation_name=func.__name__,
            )

        _wrapper.__name__ = func.__name__
        return _wrapper

    return _decorator


# ─── 幂等性存储 ───
class IdempotencyResult:
    """幂等执行结果。"""

    def __init__(
        self,
        key: str,
        response: Any = None,
        status_code: int = 200,
        completed: bool = False,
    ) -> None:
        self.key = key
        self.response = response
        self.status_code = status_code
        self.completed = completed
        self.created_at = time.time()


class IdempotencyStore:
    """幂等键存储。

    流程:
      1. 客户端传入 Idempotency-Key
      2. 首次请求 → 标记 in-progress,执行业务
      3. 后续请求(同 key) → 若 completed 返回缓存;若 in-progress 返回 409
      4. 业务结束 → 标记 completed + 存储响应
    """

    def __init__(self, ttl_seconds: int = 86400, max_size: int = 50_000) -> None:
        self._lock = threading.Lock()
        self._store: dict[str, IdempotencyResult] = {}
        self._in_progress: set[str] = set()
        self._ttl = ttl_seconds
        self._max_size = max_size
        self._last_gc = 0.0
        self._gc_interval = 60.0
        self._total_hits = 0
        self._total_misses = 0

    def start(self, key: str) -> IdempotencyResult | None:
        """尝试开始一次幂等执行。

        Returns:
            None - 可执行(调用方应执行业务后调用 finish)
            IdempotencyResult - 已有缓存结果(直接返回)
        Raises:
            ValueError - 该 key 正在执行中(并发冲突)
        """
        if not key:
            return None
        with self._lock:
            self._gc()
            if key in self._in_progress:
                raise ValueError("idempotency key in progress")
            if key in self._store:
                result = self._store[key]
                if result.completed:
                    self._total_hits += 1
                    return result
            self._in_progress.add(key)
            self._total_misses += 1
            return None

    def finish(
        self,
        key: str,
        response: Any = None,
        status_code: int = 200,
    ) -> IdempotencyResult:
        """完成幂等执行,缓存结果。"""
        with self._lock:
            self._in_progress.discard(key)
            result = IdempotencyResult(
                key=key,
                response=response,
                status_code=status_code,
                completed=True,
            )
            self._store[key] = result
            # LRU 淘汰
            while len(self._store) > self._max_size:
                # 删除最旧
                oldest = min(self._store.keys(), key=lambda k: self._store[k].created_at)
                self._store.pop(oldest, None)
            return result

    def abort(self, key: str) -> None:
        """放弃执行(失败时调用,允许后续重试)。"""
        with self._lock:
            self._in_progress.discard(key)

    def _gc(self) -> None:
        now = time.time()
        if (now - self._last_gc) < self._gc_interval:
            return
        self._last_gc = now
        cutoff = now - self._ttl
        for k in list(self._store.keys()):
            if self._store[k].created_at < cutoff:
                self._store.pop(k, None)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "cached": len(self._store),
                "in_progress": len(self._in_progress),
                "max_size": self._max_size,
                "total_hits": self._total_hits,
                "total_misses": self._total_misses,
            }

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._in_progress.clear()
            self._total_hits = 0
            self._total_misses = 0


def make_idempotency_key(*parts: Any) -> str:
    """从若干个值生成稳定的幂等键。"""
    h = hashlib.sha256()
    for p in parts:
        h.update(str(p).encode("utf-8"))
        h.update(b"|")
    return h.hexdigest()[:32]


# 全局单例
_IDEMPOTENCY: IdempotencyStore | None = None
_IDEMPOTENCY_LOCK = threading.Lock()


def get_idempotency_store() -> IdempotencyStore:
    global _IDEMPOTENCY
    if _IDEMPOTENCY is None:
        with _IDEMPOTENCY_LOCK:
            if _IDEMPOTENCY is None:
                _IDEMPOTENCY = IdempotencyStore()
    return _IDEMPOTENCY


# ─── 熔断器 ───
class CircuitState(str, Enum):
    """熔断器状态。"""

    CLOSED = "closed"          # 正常
    OPEN = "open"              # 熔断
    HALF_OPEN = "half_open"    # 半开(探测)


class CircuitBreaker:
    """熔断器(线程安全)。

    状态机:
      CLOSED → (失败达到阈值) → OPEN
      OPEN → (冷却期结束) → HALF_OPEN
      HALF_OPEN → (探测成功) → CLOSED
      HALF_OPEN → (探测失败) → OPEN
    """

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_seconds: float = 30.0,
        half_open_max_calls: int = 3,
        name: str = "circuit",
    ) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_seconds = recovery_seconds
        self.half_open_max_calls = half_open_max_calls
        self.name = name
        self._lock = threading.Lock()
        self._state = CircuitState.CLOSED
        self._failures = 0
        self._successes = 0
        self._half_open_calls = 0
        self._opened_at = 0.0
        self._total_calls = 0
        self._total_failures = 0
        self._total_short_circuits = 0

    @property
    def state(self) -> CircuitState:
        with self._lock:
            self._maybe_half_open()
            return self._state

    def _maybe_half_open(self) -> None:
        """OPEN 状态经过冷却期后切换到 HALF_OPEN。"""
        if (
            self._state == CircuitState.OPEN
            and (time.time() - self._opened_at) >= self.recovery_seconds
        ):
            self._state = CircuitState.HALF_OPEN
            self._half_open_calls = 0
            self._successes = 0

    def _allow(self) -> bool:
        """检查是否允许调用。"""
        self._maybe_half_open()
        with self._lock:
            if self._state == CircuitState.CLOSED:
                return True
            if self._state == CircuitState.OPEN:
                self._total_short_circuits += 1
                return False
            # HALF_OPEN
            if self._half_open_calls < self.half_open_max_calls:
                self._half_open_calls += 1
                return True
            return False

    def _on_success(self) -> None:
        with self._lock:
            self._total_calls += 1
            if self._state == CircuitState.HALF_OPEN:
                self._successes += 1
                if self._successes >= self.half_open_max_calls:
                    self._state = CircuitState.CLOSED
                    self._failures = 0
            elif self._state == CircuitState.CLOSED:
                self._failures = 0

    def _on_failure(self) -> None:
        with self._lock:
            self._total_calls += 1
            self._total_failures += 1
            self._failures += 1
            if self._state == CircuitState.HALF_OPEN:
                self._state = CircuitState.OPEN
                self._opened_at = time.time()
            elif self._state == CircuitState.CLOSED:
                if self._failures >= self.failure_threshold:
                    self._state = CircuitState.OPEN
                    self._opened_at = time.time()

    async def call(self, func: Callable[[], Awaitable[T]]) -> T:
        """通过熔断器执行调用。"""
        if not self._allow():
            from app.core.exceptions import ServiceError
            raise ServiceError(
                message=f"服务 {self.name} 已被熔断",
                service=self.name,
                details={
                    "circuit": self.name,
                    "state": self._state.value,
                    "failures": self._failures,
                },
            )
        try:
            result = await func()
        except Exception:
            self._on_failure()
            raise
        else:
            self._on_success()
            return result

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "name": self.name,
                "state": self._state.value,
                "failures": self._failures,
                "total_calls": self._total_calls,
                "total_failures": self._total_failures,
                "total_short_circuits": self._total_short_circuits,
            }

    def reset(self) -> None:
        with self._lock:
            self._state = CircuitState.CLOSED
            self._failures = 0
            self._successes = 0
            self._half_open_calls = 0


# ─── Bulkhead(信号量隔离) ───
class Bulkhead:
    """并发槽位隔离。

    限制同时执行的并发数,避免下游过载。
    """

    def __init__(self, max_concurrent: int = 10, name: str = "bulkhead") -> None:
        self.max_concurrent = max_concurrent
        self.name = name
        self._sem = asyncio.Semaphore(max_concurrent)
        self._total = 0
        self._rejected = 0
        self._lock = threading.Lock()

    @asynccontextmanager
    async def acquire(self, timeout: float | None = None):
        try:
            if timeout:
                await asyncio.wait_for(self._sem.acquire(), timeout=timeout)
            else:
                await self._sem.acquire()
            with self._lock:
                self._total += 1
            try:
                yield
            finally:
                self._sem.release()
        except asyncio.TimeoutError:
            with self._lock:
                self._rejected += 1
            from app.core.exceptions import ServiceError
            raise ServiceError(
                message=f"{self.name} 并发槽位已满",
                service=self.name,
            )

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "name": self.name,
                "max_concurrent": self.max_concurrent,
                "total_acquired": self._total,
                "total_rejected": self._rejected,
            }


# ─── 错误边界装饰器 ───
def safe_call(
    *,
    fallback: Any = None,
    exceptions: tuple[type[BaseException], ...] = (Exception,),
    on_error: Callable[[BaseException], None] | None = None,
    log_errors: bool = True,
):
    """装饰器: 捕获所有异常,返回 fallback(避免单点失败拖垮整个请求)。"""

    def _decorator(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        from app.core.logging import get_logger
        logger = get_logger("audit.safe")

        async def _wrapper(*args: Any, **kwargs: Any) -> T:
            try:
                return await func(*args, **kwargs)
            except exceptions as e:
                if log_errors:
                    logger.warning(
                        "safe_call 捕获异常: func=%s err=%s",
                        func.__name__, e,
                    )
                if on_error:
                    try:
                        on_error(e)
                    except Exception:
                        pass
                return fallback  # type: ignore[return-value]

        _wrapper.__name__ = func.__name__
        return _wrapper

    return _decorator


__all__ = [
    "RetryStrategy",
    "RetryConfig",
    "with_retry",
    "retry",
    "IdempotencyStore",
    "IdempotencyResult",
    "get_idempotency_store",
    "make_idempotency_key",
    "CircuitState",
    "CircuitBreaker",
    "Bulkhead",
    "safe_call",
]
