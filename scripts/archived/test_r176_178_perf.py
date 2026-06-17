"""R176-R178: 备份 + 性能压测 测试。"""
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
    print("R176-R178: 备份 + 性能压测")
    print("=" * 70)

    # R176 备份管理
    print("\n[R176] 备份与恢复")
    t0 = time.perf_counter()
    try:
        from app.core.backup_manager import BackupManager
        mgr = BackupManager(
            backup_dir=str(ROOT / "data" / "test_backups"),
            max_keep=5,
        )
        # 创建测试数据库(在 with 块外,确保连接关闭)
        test_db = ROOT / "data" / "test_backup.db"
        test_db.parent.mkdir(exist_ok=True)
        if test_db.exists():
            test_db.unlink()
        import sqlite3
        conn = sqlite3.connect(test_db)
        conn.execute("CREATE TABLE t (a INTEGER, b TEXT)")
        for i in range(100):
            conn.execute(
                "INSERT INTO t VALUES (?, ?)",
                (i, f"row_{i}" * 10),
            )
        conn.commit()
        conn.close()  # 关键:关闭连接释放文件锁
        # 备份
        result = mgr.backup_sqlite(str(test_db), compress=True)
        ok1 = Path(result.backup_path).exists()
        ok2 = result.size_bytes > 0
        ok3 = len(result.sha256) == 64
        # 恢复
        target = ROOT / "data" / "test_restored.db"
        if target.exists():
            target.unlink()
        restore_result = mgr.restore_sqlite(result.backup_path, str(target))
        ok4 = Path(restore_result["target"]).exists() and restore_result["verified"]
        # 验证数据
        verify_conn = sqlite3.connect(target)
        n = verify_conn.execute("SELECT COUNT(*) FROM t").fetchone()[0]
        verify_conn.close()
        ok5 = n == 100
        # 列出备份
        backups = mgr.list_backups()
        ok6 = len(backups) >= 1
        # 清理
        test_db.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
        step("R176 备份恢复", ok1 and ok2 and ok3 and ok4 and ok5 and ok6,
             f"大小={result.size_bytes}B SHA={result.sha256[:8]} 恢复行数={n} 备份数={len(backups)}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R176 备份恢复", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R177 性能压测
    print("\n[R177] 性能压测框架")
    t0 = time.perf_counter()
    try:
        from app.core.perf_bench import PerformanceBenchmark
        bench = PerformanceBenchmark(warmup=3)
        # 测试 1: 空函数
        r1 = bench.run_sync("empty_func", lambda: None, iterations=5000)
        # 测试 2: 简单计算
        r2 = bench.run_sync("sum_100", lambda: sum(range(100)), iterations=2000)
        # 测试 3: 字典操作
        d = {i: i for i in range(100)}
        r3 = bench.run_sync("dict_get", lambda: d.get(50), iterations=5000)
        # 瓶颈分析
        bottlenecks = bench.identify_bottlenecks()
        ok = (
            r1.ops_per_sec > 1000
            and r2.ops_per_sec > 100
            and r3.ops_per_sec > 1000
        )
        step("R177 性能压测", ok,
             f"空函数={r1.ops_per_sec:.0f} ops/s "
             f"求和={r2.ops_per_sec:.0f} ops/s "
             f"字典={r3.ops_per_sec:.0f} ops/s",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R177 性能压测", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R178 异步压测 + 报告
    print("\n[R178] 异步压测 + 报告")
    t0 = time.perf_counter()
    try:
        from app.core.perf_bench import PerformanceBenchmark
        bench2 = PerformanceBenchmark(warmup=2)
        async def small_io():
            await asyncio.sleep(0.001)
        # 异步基准
        r = asyncio.run(bench2.run_async(
            "async_io", small_io, iterations=200, concurrency=20,
        ))
        # 导出报告
        report_path = ROOT / "data" / "perf_report_r176_180.json"
        bench2.export_report(report_path)
        ok = (
            r.ops_per_sec > 100
            and report_path.exists()
        )
        step("R178 异步压测", ok,
             f"异步IO={r.ops_per_sec:.0f} ops/s 并发={r.extra.get('concurrency')} 报告={report_path.name}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R178 异步压测", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # 总结
    print("\n" + "=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"R176-R178 总结: {passed}/{total} 通过")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
