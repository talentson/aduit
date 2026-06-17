"""R166-R169: 推理引擎 + 量化 + 路由 测试。"""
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
    print("R166-R169: 推理 + 量化 + 模型路由")
    print("=" * 70)

    # R166 推理引擎
    print("\n[R166] 推理引擎")
    t0 = time.perf_counter()
    try:
        from app.core.inference_engine import InferenceEngine, InferenceRequest
        eng = InferenceEngine(backend="mock")
        r = eng.generate(InferenceRequest(prompt="测试问题"))
        ok1 = r.text and r.completion_tokens > 0
        ok2 = eng.stats()["backend"] == "mock"
        step("R166 推理引擎", ok1 and ok2,
             f"backend={eng.backend} 输出={r.text[:30]} 速度={r.tokens_per_sec:.1f} t/s",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R166 推理引擎", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R166.2 缓存
    print("\n[R166.2] 推理缓存")
    t0 = time.perf_counter()
    try:
        from app.core.inference_engine import InferenceEngine, InferenceRequest
        eng = InferenceEngine(backend="mock", use_cache=True, cache_size=10)
        req = InferenceRequest(prompt="缓存测试")
        r1 = eng.generate(req)
        r2 = eng.generate(req)
        ok = r2.cached is True
        cstats = eng.cache.stats()
        step("R166.2 缓存", ok,
             f"命中={cstats['hits']} 未命中={cstats['misses']} 命中率={cstats['hit_rate']:.0%}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R166.2 缓存", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R167 GGUF 量化
    print("\n[R167] GGUF 量化工具")
    t0 = time.perf_counter()
    try:
        from app.core.gguf_exporter import (
            GGUFExporter, QuantConfig, QUANT_LEVELS, estimate_model_size,
        )
        exp = GGUFExporter()  # 无工具链 → dry-run
        r1 = exp.convert_to_gguf("model_path", "out.gguf")
        r2 = exp.quantize(QuantConfig(
            source_path="out.gguf",
            output_path="out_q4.gguf",
            quant_type="Q4_K_M",
        ))
        ok1 = r1["status"] == "dry-run"
        ok2 = r2["status"] == "dry-run"
        ok3 = "Q4_K_M" in QUANT_LEVELS
        # 估算大小
        est = estimate_model_size(7 * 1024**3, "Q4_K_M")  # 7B 模型
        ok4 = 2 * 1024**3 < est < 5 * 1024**3
        step("R167 GGUF 量化", ok1 and ok2 and ok3 and ok4,
             f"转换={r1['status']} 量化={r2['status']} "
             f"7B模型Q4_K_M估算={est/1024**3:.2f}GB",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R167 GGUF 量化", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R168 模型路由
    print("\n[R168] 多模型路由")
    t0 = time.perf_counter()
    try:
        from app.core.inference_engine import InferenceRequest
        from app.core.model_router import (
            ModelProfile, ModelRouter, TaskComplexity,
        )
        router = ModelRouter()
        # 注册 3 个模型
        router.register(ModelProfile(
            name="small",
            backend="mock",
            model_path="mock-small",
            capability_score=0.6,
            speed=100,
            cost_per_1k=0.001,
            complexity_levels=[TaskComplexity.SIMPLE, TaskComplexity.MEDIUM],
        ))
        router.register(ModelProfile(
            name="medium",
            backend="mock",
            model_path="mock-medium",
            capability_score=0.8,
            speed=50,
            cost_per_1k=0.01,
            complexity_levels=list(TaskComplexity),
        ))
        router.register(ModelProfile(
            name="large",
            backend="mock",
            model_path="mock-large",
            capability_score=0.95,
            speed=20,
            cost_per_1k=0.05,
            complexity_levels=[TaskComplexity.COMPLEX, TaskComplexity.EXPERT],
        ))
        # 简单任务 → 应选 small
        m1 = router.select_model(TaskComplexity.SIMPLE, prefer_speed=True)
        # 复杂任务 → 应选 large
        m2 = router.select_model(TaskComplexity.COMPLEX)
        # 生成
        r = router.generate(
            InferenceRequest(prompt="test"),
            complexity=TaskComplexity.MEDIUM,
        )
        ok1 = m1 == "small"
        ok2 = m2 == "large"
        ok3 = r.text is not None
        step("R168 多模型路由", ok1 and ok2 and ok3,
             f"简单→{m1} 复杂→{m2} 推理={r.model}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R168 多模型路由", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R169 推理统计
    print("\n[R169] 推理统计 + 监控")
    t0 = time.perf_counter()
    try:
        from app.core.inference_engine import InferenceRequest
        from app.core.model_router import ModelProfile, ModelRouter, TaskComplexity
        router2 = ModelRouter()
        router2.register(ModelProfile(
            name="main", backend="mock", model_path="mock",
        ))
        for i in range(5):
            router2.generate(InferenceRequest(prompt=f"q{i}"))
        stats = router2.stats()
        ok = stats["models"]["main"]["requests"] == 5
        step("R169 统计", ok,
             f"请求={stats['models']['main']['requests']}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R169 统计", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # 总结
    print("\n" + "=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"R166-R169 总结: {passed}/{total} 通过")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
