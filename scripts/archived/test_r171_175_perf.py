"""R171-R175: Postgres 迁移 + 性能优化 测试。"""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RESULTS: list[tuple[str, bool, str, float]] = []


def step(name: str, ok: bool, detail: str = "", ms: float = 0.0) -> None:
    sym = "[OK]" if ok else "[FAIL]"
    print(f"  {sym} {name} ({ms:.0f}ms): {detail}")
    RESULTS.append((name, ok, detail, ms))


def main() -> int:
    print("=" * 70)
    print("R171-R175: Postgres 迁移 + 性能优化")
    print("=" * 70)

    # R171 Alembic 迁移配置
    print("\n[R171] Alembic 迁移脚本")
    t0 = time.perf_counter()
    try:
        mig = ROOT / "alembic" / "versions" / "2026_06_08_r171_postgres_perf.py"
        ok = mig.exists()
        if ok:
            content = mig.read_text(encoding="utf-8")
            n_idx = content.count("op.create_index")
            n_pg = content.count("postgresql")
            detail = f"索引={n_idx} PG 专属={n_pg}"
        else:
            detail = "文件不存在"
        step("R171 迁移脚本", ok, detail, (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R171 迁移脚本", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R172 高级数据库(无连接测试配置,仅验证模块加载)
    print("\n[R172] 高级数据库模块")
    t0 = time.perf_counter()
    try:
        from app.core.advanced_db import AdvancedDatabase, PoolConfig, PoolStats
        db = AdvancedDatabase(
            primary_url="postgresql+asyncpg://user:pass@localhost/audit",
            config=PoolConfig(min_size=5, max_size=20),
        )
        ok1 = db.config.max_size == 20
        ok2 = db.config.statement_timeout_ms == 30_000
        # 未初始化时应抛错
        try:
            db._select_factory(read_only=False)
            ok3 = False
        except RuntimeError:
            ok3 = True
        step("R172 高级数据库", ok1 and ok2 and ok3,
             f"主URL={db.primary_url[:30]}... 池={db.config.max_size} 未初始化保护=OK",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R172 高级数据库", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R173 多级缓存
    print("\n[R173] 多级缓存")
    t0 = time.perf_counter()
    try:
        from app.core.multi_level_cache import MultiLevelCache
        cache = MultiLevelCache(l1_max_size=100)
        # 用 asyncio 测试
        async def test_cache():
            await cache.set("k1", {"v": 1}, tags=["user:1"])
            v1 = await cache.get("k1")
            v2 = await cache.get("k1")  # L1 命中
            v3 = await cache.get("nonexistent")  # 未命中
            count = await cache.invalidate_tag("user:1")
            return v1, v2, v3, count
        v1, v2, v3, count = asyncio.run(test_cache())
        ok1 = v1 == {"v": 1}
        ok2 = v2 == {"v": 1}
        ok3 = v3 is None
        ok4 = count == 1
        s = cache.stats()
        ok5 = s["l1_hits"] >= 1
        step("R173 多级缓存", ok1 and ok2 and ok3 and ok4 and ok5,
             f"L1命中={s['l1_hits']} 未命中={s['l1_misses']} 失效={count}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R173 多级缓存", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R174 请求合并(RequestCoalescer)
    print("\n[R174] 请求合并(Coalescer)")
    t0 = time.perf_counter()
    try:
        from app.core.async_batcher import RequestCoalescer
        call_count = 0
        async def test_coalescer():
            coalescer = RequestCoalescer(ttl_ms=100)
            async def loader():
                nonlocal_count[0] += 1
                await asyncio.sleep(0.01)
                return "value"
            # 同时发起 5 个相同 key 请求
            tasks = [coalescer.coalesce("key1", loader) for _ in range(5)]
            results = await asyncio.gather(*tasks)
            return results
        nonlocal_count = [0]
        results = asyncio.run(test_coalescer())
        call_count = nonlocal_count[0]
        # 5 个相同 key → 仅 1 次 loader 调用
        ok = call_count == 1 and len(results) == 5
        step("R174 请求合并", ok,
             f"5个相同请求→实际调用={call_count}次 节省={5-call_count}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R174 请求合并", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R175 综合性能对比
    print("\n[R175] 性能优化综合")
    t0 = time.perf_counter()
    try:
        # 用 SQLite 当前实现做基线
        import sqlite3
        # 多级缓存命中
        from app.core.multi_level_cache import MultiLevelCache
        cache = MultiLevelCache()
        async def perf_test():
            t1 = time.perf_counter()
            for i in range(100):
                await cache.set(f"k{i}", i * 2)
            t_set = (time.perf_counter() - t1) * 1000
            t1 = time.perf_counter()
            for i in range(100):
                v = await cache.get(f"k{i}")
            t_get = (time.perf_counter() - t1) * 1000
            return t_set, t_get
        t_set, t_get = asyncio.run(perf_test())
        s = cache.stats()
        hit_rate = s["l1_hit_rate"]
        ok = t_get < 50 and hit_rate > 0.5  # 100次写+100次读,读应在50ms内
        step("R175 性能基线", ok,
             f"100写={t_set:.0f}ms 100读={t_get:.0f}ms 命中率={hit_rate:.0%}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R175 性能基线", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # 总结
    print("\n" + "=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"R171-R175 总结: {passed}/{total} 通过")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
