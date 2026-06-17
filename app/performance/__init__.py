"""性能优化子包 - Round 91。

模块:
  - cache:缓存(LRU/TTL/分布式抽象)
  - batch:批处理与并发执行
  - pool:连接池与信号量
  - profiler:性能剖析
  - benchmark:基准测试
  - index:索引与查询优化
  - scheduler:异步任务调度
"""
from app.performance.cache import (
    CacheBackend,
    LRUCache,
    TTLCache,
    async_cached,
    cached,
    make_key,
    memoize,
)
from app.performance.batch import (
    BatchExecutor,
    chunked,
    gather_with_limit,
    run_in_batches,
)
from app.performance.pool import (
    AsyncPool,
    PooledResource,
    SemaphorePool,
)
from app.performance.profiler import (
    PerformanceMonitor,
    TimingContext,
    default_monitor,
    measure_time,
)
from app.performance.benchmark import (
    Benchmark,
    BenchmarkResult,
    compare_runs,
    run_async_benchmark,
    run_benchmark,
)
from app.performance.index import (
    IndexAdvice,
    QueryTimer,
    SlowQuery,
    SlowQueryLog,
    suggest_indexes,
)
from app.performance.scheduler import (
    AsyncScheduler,
    ScheduledTask,
    background,
    get_scheduler,
    schedule_delayed,
    schedule_periodic,
)

__all__ = [
    "CacheBackend",
    "LRUCache",
    "TTLCache",
    "cached",
    "async_cached",
    "make_key",
    "memoize",
    "BatchExecutor",
    "chunked",
    "gather_with_limit",
    "run_in_batches",
    "AsyncPool",
    "PooledResource",
    "SemaphorePool",
    "PerformanceMonitor",
    "TimingContext",
    "measure_time",
    "default_monitor",
    "Benchmark",
    "BenchmarkResult",
    "compare_runs",
    "run_benchmark",
    "run_async_benchmark",
    "IndexAdvice",
    "QueryTimer",
    "SlowQuery",
    "SlowQueryLog",
    "suggest_indexes",
    "AsyncScheduler",
    "ScheduledTask",
    "background",
    "get_scheduler",
    "schedule_delayed",
    "schedule_periodic",
]
