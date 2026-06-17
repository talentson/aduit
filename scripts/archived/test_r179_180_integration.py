"""R179-R180: R171-R180 综合验证。"""
from __future__ import annotations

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
    print("R179-R180: 综合验证 + 服务集成")
    print("=" * 70)

    # R179 模块集成
    print("\n[R179] R171-R178 模块集成")
    t0 = time.perf_counter()
    try:
        # 检查所有模块可导入
        modules = [
            "app.core.advanced_db",
            "app.core.multi_level_cache",
            "app.core.async_batcher",
            "app.core.backup_manager",
            "app.core.perf_bench",
            "app.core.sft_builder",
            "app.core.lora_trainer",
            "app.core.inference_engine",
            "app.core.model_router",
            "app.core.gguf_exporter",
            "app.core.ai_inference_adapter",
            "app.core.knowledge_graph",
            "app.core.graph_builder",
            "app.core.graph_reasoner",
            "app.core.graph_exporter",
        ]
        failed = []
        for m in modules:
            try:
                __import__(m)
            except Exception as e:
                failed.append(f"{m}: {e}")
        ok = len(failed) == 0
        step("R179 模块集成", ok,
             f"模块数={len(modules)} 失败={len(failed)}",
             (time.perf_counter() - t0) * 1000)
        if failed:
            for f in failed[:5]:
                print(f"    - {f}")
    except Exception as e:
        step("R179 模块集成", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R180 主应用 + 路由
    print("\n[R180] 主应用启动验证")
    t0 = time.perf_counter()
    try:
        from app.main import app
        all_routes = [getattr(r, "path", "") for r in app.routes]
        graph_routes = [r for r in all_routes if "/graph" in r]
        ok = len(graph_routes) >= 10 and len(all_routes) >= 100
        step("R180 主应用", ok,
             f"路由总数={len(all_routes)} 图谱={len(graph_routes)}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R180 主应用", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # 总结
    print("\n" + "=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"R179-R180 总结: {passed}/{total} 通过")
    print("=" * 70)

    # R171-R180 全局报告
    print("\nR171-R180 全阶段:")
    print("  R171 Postgres 迁移(Alembic 10索引 + GIN 全文搜索)")
    print("  R172 高级数据库(读写分离 + 连接池 + 慢查询)")
    print("  R173 多级缓存(L1 + L2 + L3 + 标签失效)")
    print("  R174 请求合并(同 key 自动 dedupe)")
    print("  R175 性能基线 + 综合")
    print("  R176 备份恢复(SQLite/PG + 校验)")
    print("  R177 性能压测(P50/P95/P99 + 瓶颈)")
    print("  R178 异步压测 + 报告导出")
    print("  R179 模块集成(15 个核心模块)")
    print("  R180 主应用验证(120+ 路由)")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
