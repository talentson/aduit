"""Tests for Performance - Batch 10 (Round 91-100)."""
from __future__ import annotations

import asyncio
import time

import pytest

from app.performance import (
    AsyncPool,
    AsyncScheduler,
    Benchmark,
    BenchmarkResult,
    IndexAdvice,
    LRUCache,
    PerformanceMonitor,
    QueryTimer,
    SemaphorePool,
    SlowQueryLog,
    TTLCache,
    async_cached,
    cached,
    chunked,
    compare_runs,
    default_monitor,
    gather_with_limit,
    get_scheduler,
    make_key,
    measure_time,
    memoize,
    run_benchmark,
    run_in_batches,
    schedule_delayed,
    schedule_periodic,
    suggest_indexes,
)


# ─── Cache ───
class TestLRUCache:
    def test_basic_set_get(self):
        c = LRUCache[str, int](max_size=3)
        c.set("a", 1)
        assert c.get("a") == 1
        assert c.get("b") is None
        assert c.stats()["misses"] == 1

    def test_eviction(self):
        c = LRUCache[str, int](max_size=2)
        c.set("a", 1)
        c.set("b", 2)
        c.set("c", 3)
        assert c.get("a") is None  # 被淘汰
        assert c.get("b") == 2
        assert c.get("c") == 3
        assert c.stats()["evictions"] == 1

    def test_lru_order(self):
        c = LRUCache[str, int](max_size=2)
        c.set("a", 1)
        c.set("b", 2)
        _ = c.get("a")  # 访问 a,b 是 LRU
        c.set("c", 3)
        assert c.get("a") == 1
        assert c.get("b") is None  # 被淘汰
        assert c.get("c") == 3

    def test_delete(self):
        c = LRUCache[str, int](max_size=2)
        c.set("a", 1)
        assert c.delete("a") is True
        assert c.get("a") is None
        assert c.delete("a") is False

    def test_invalid_size(self):
        with pytest.raises(ValueError):
            LRUCache(max_size=0)

    def test_decorator(self):
        calls = []

        @cached(LRUCache(max_size=4), prefix="f")
        def add(a, b):
            calls.append((a, b))
            return a + b

        assert add(1, 2) == 3
        assert add(1, 2) == 3
        assert len(calls) == 1  # 第二次命中缓存

    def test_memoize(self):
        @memoize()
        def square(x):
            return x * x

        assert square(5) == 25
        assert square(5) == 25


class TestTTLCache:
    def test_ttl_expire(self):
        c = TTLCache[str, int](max_size=10, default_ttl=0.1)
        c.set("a", 1)
        assert c.get("a") == 1
        time.sleep(0.15)
        assert c.get("a") is None
        assert c.stats()["expirations"] == 1

    def test_custom_ttl(self):
        c = TTLCache[str, int](max_size=10, default_ttl=10.0)
        c.set("a", 1, ttl=0.05)
        time.sleep(0.1)
        assert c.get("a") is None

    def test_overflow(self):
        c = TTLCache[str, int](max_size=2, default_ttl=10.0)
        c.set("a", 1)
        c.set("b", 2)
        c.set("c", 3)
        assert len(c) == 2


class TestMakeKey:
    def test_stable(self):
        k1 = make_key("a", 1, prefix="x")
        k2 = make_key("a", 1, prefix="x")
        assert k1 == k2

    def test_different_args(self):
        k1 = make_key("a", 1)
        k2 = make_key("a", 2)
        assert k1 != k2


class TestAsyncCached:
    @pytest.mark.asyncio
    async def test_caches_result(self):
        cache = LRUCache[str, int](max_size=4)
        calls = []

        @async_cached(cache, prefix="f")
        async def compute(x):
            calls.append(x)
            return x * 2

        assert await compute(3) == 6
        assert await compute(3) == 6
        assert len(calls) == 1


# ─── Batch ───
class TestChunked:
    def test_even(self):
        assert list(chunked([1, 2, 3, 4], 2)) == [[1, 2], [3, 4]]

    def test_odd(self):
        assert list(chunked([1, 2, 3, 4, 5], 2)) == [[1, 2], [3, 4], [5]]

    def test_invalid(self):
        with pytest.raises(ValueError):
            list(chunked([1, 2], 0))


class TestGatherLimit:
    @pytest.mark.asyncio
    async def test_order_preserved(self):
        async def slow(i: int) -> int:
            await asyncio.sleep(0.01)
            return i * 10

        coros = [slow(i) for i in range(10)]
        results = await gather_with_limit(coros, limit=3)
        assert results == [i * 10 for i in range(10)]


class TestRunInBatches:
    @pytest.mark.asyncio
    async def test_processes_all(self):
        async def handler(x):
            return x + 1

        results = await run_in_batches([1, 2, 3, 4, 5], handler, batch_size=2, concurrency=2)
        assert sorted(results) == [2, 3, 4, 5, 6]


# ─── Pool ───
class TestAsyncPool:
    @pytest.mark.asyncio
    async def test_reuse(self):
        created = []

        def factory():
            o = object()
            created.append(o)
            return o

        pool = AsyncPool(factory, max_size=2)
        try:
            v1 = await pool.acquire()
            await pool.release(v1)
            v2 = await pool.acquire()
            assert v1 is v2
            assert len(created) == 1
            assert pool.stats()["created"] == 1
        finally:
            await pool.close()

    @pytest.mark.asyncio
    async def test_max_size(self):
        def factory():
            return object()

        pool = AsyncPool(factory, max_size=2)
        try:
            await pool.acquire()
            await pool.acquire()
            assert pool.size == 2
            assert pool.in_use == 2
        finally:
            await pool.close()


class TestSemaphorePool:
    @pytest.mark.asyncio
    async def test_concurrency_limit(self):
        pool = SemaphorePool(2)
        active = 0
        peak = 0

        async def task():
            nonlocal active, peak
            async with pool:
                active += 1
                peak = max(peak, active)
                await asyncio.sleep(0.02)
                active -= 1

        await asyncio.gather(*[task() for _ in range(10)])
        assert peak <= 2


# ─── Profiler ───
class TestPerformanceMonitor:
    def test_record_and_stats(self):
        mon = PerformanceMonitor()
        for _ in range(100):
            mon.record("op", 10.0)
        s = mon.stats("op")
        assert s is not None
        assert s.count == 100
        assert s.min_ms == 10.0
        assert s.max_ms == 10.0

    def test_percentiles(self):
        mon = PerformanceMonitor()
        for i in range(1, 101):
            mon.record("op", float(i))
        s = mon.stats("op")
        assert s is not None
        assert s.p50_ms == 50.0 or s.p50_ms == 51.0

    def test_measure_time(self):
        mon = PerformanceMonitor()
        with measure_time("x", mon):
            time.sleep(0.01)
        s = mon.stats("x")
        assert s is not None
        assert s.count == 1
        assert s.max_ms >= 10

    def test_decorator(self):
        mon = PerformanceMonitor()

        @mon.record_call("compute")
        def compute(x):
            return x * 2

        compute(5)
        compute(10)
        s = mon.stats("compute")
        assert s is not None
        assert s.count == 2


# ─── Benchmark ───
class TestBenchmark:
    def test_run(self):
        def f():
            return sum(range(100))

        result = run_benchmark(f, iterations=50, warmup=5, name="sum")
        assert result.iterations == 50
        assert result.mean_ms >= 0
        assert result.ops_per_sec > 0

    def test_benchmark_context(self):
        with Benchmark("ctx") as b:
            _ = sum(range(100))
        assert b.elapsed_ms >= 0

    def test_compare(self):
        a = BenchmarkResult("a", 10, 100, 10, 10, 10, 10, 10, 0, 100)
        b = BenchmarkResult("b", 10, 50, 5, 5, 5, 5, 5, 0, 200)
        cmp = compare_runs(a, b)
        assert "b" in cmp
        assert cmp["b"]["speedup"] == 2.0


# ─── Index ───
class TestIndex:
    def test_suggest(self):
        advices = suggest_indexes("users", ["id", "email", "phone", "random_col"])
        cols = [a.column for a in advices]
        assert "id" in cols
        assert "email" in cols
        assert "phone" in cols
        assert "random_col" not in cols

    def test_to_sql(self):
        a = IndexAdvice(table="users", column="email", index_type="unique", reason="r")
        sql = a.to_sql()
        assert "UNIQUE" in sql
        assert "users" in sql
        assert "email" in sql

    def test_slow_query_log(self):
        log = SlowQueryLog(threshold_ms=10.0)
        log.record("SELECT * FROM users WHERE id=1", 5.0)  # 不记录
        log.record("SELECT * FROM users WHERE id=2", 50.0)  # 记录
        log.record("SELECT * FROM users WHERE id=3", 100.0)  # 记录
        assert len(log.recent()) == 2
        top = log.top()
        assert len(top) >= 1

    def test_query_timer(self):
        log = SlowQueryLog(threshold_ms=1.0)
        with QueryTimer("SELECT 1", log):
            time.sleep(0.005)
        assert len(log.recent()) == 1


# ─── Scheduler ───
class TestScheduler:
    @pytest.mark.asyncio
    async def test_delayed(self):
        sch = AsyncScheduler()
        executed = []

        async def task():
            executed.append(1)

        t = await sch.schedule(task, delay=0.05, name="t1")
        assert t.task_id
        await asyncio.sleep(0.2)
        assert executed == [1]

    @pytest.mark.asyncio
    async def test_periodic(self):
        sch = AsyncScheduler()
        count = [0]

        async def task():
            count[0] += 1

        await sch.schedule(task, interval=0.02, name="periodic")
        await asyncio.sleep(0.15)
        assert count[0] >= 3
        await sch.shutdown()

    @pytest.mark.asyncio
    async def test_cancel(self):
        sch = AsyncScheduler()

        async def task():
            await asyncio.sleep(10)

        t = await sch.schedule(task, delay=0.01)
        assert await sch.cancel(t.task_id) is True
        assert t.cancelled is True

    @pytest.mark.asyncio
    async def test_get_scheduler_singleton(self):
        a = await get_scheduler()
        b = await get_scheduler()
        assert a is b


# ─── Imports ───
class TestImports:
    def test_all(self):
        from app.performance import (
            AsyncPool,
            AsyncScheduler,
            BatchExecutor,
            Benchmark,
            BenchmarkResult,
            IndexAdvice,
            LRUCache,
            PerformanceMonitor,
            PooledResource,
            QueryTimer,
            ScheduledTask,
            SemaphorePool,
            SlowQuery,
            SlowQueryLog,
            TimingContext,
            TTLCache,
            async_cached,
            background,
            cached,
            chunked,
            compare_runs,
            gather_with_limit,
            get_scheduler,
            make_key,
            measure_time,
            memoize,
            run_async_benchmark,
            run_benchmark,
            run_in_batches,
            suggest_indexes,
        )
        assert all([
            LRUCache, TTLCache, cached, async_cached, make_key, memoize,
            BatchExecutor, chunked, gather_with_limit, run_in_batches,
            AsyncPool, PooledResource, SemaphorePool,
            PerformanceMonitor, TimingContext, measure_time, default_monitor,
            Benchmark, BenchmarkResult, compare_runs, run_benchmark, run_async_benchmark,
            IndexAdvice, QueryTimer, SlowQuery, SlowQueryLog, suggest_indexes,
            AsyncScheduler, ScheduledTask, get_scheduler, schedule_delayed, schedule_periodic, background,
        ])
