"""R170: AI 推理适配器集成测试。"""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    print("=" * 70)
    print("R170: AI 推理适配器集成")
    print("=" * 70)

    # 基础调用
    t0 = time.perf_counter()
    try:
        from app.core.ai_inference_adapter import get_inference_adapter
        adapter = get_inference_adapter()
        msgs = [
            {"role": "system", "content": "你是审计专家。"},
            {"role": "user", "content": "请简述工程审计的要点。"},
        ]
        result = asyncio.run(adapter.chat(msgs))
        ok1 = isinstance(result, str)
        step_detail = f"输出={result[:50]}..." if result else "无输出"
        sym = "[OK]" if ok1 else "[FAIL]"
        print(f"  {sym} R170 适配器 ({(time.perf_counter()-t0)*1000:.0f}ms): {step_detail}")
    except Exception as e:
        print(f"  [FAIL] R170 适配器: 异常 {e}")
        return 1

    # 流式调用
    t0 = time.perf_counter()
    try:
        chunks: list[str] = []
        async def consume():
            async for c in adapter.chat_stream(msgs):
                chunks.append(c)
        asyncio.run(consume())
        ok = len(chunks) > 0
        sym = "[OK]" if ok else "[FAIL]"
        print(f"  {sym} R170 流式 ({(time.perf_counter()-t0)*1000:.0f}ms): chunks={len(chunks)}")
    except Exception as e:
        print(f"  [FAIL] R170 流式: 异常 {e}")

    # 统计
    t0 = time.perf_counter()
    try:
        stats = adapter.stats()
        ok = stats["total_calls"] >= 1
        sym = "[OK]" if ok else "[FAIL]"
        print(f"  {sym} R170 统计 ({(time.perf_counter()-t0)*1000:.0f}ms): {stats}")
    except Exception as e:
        print(f"  [FAIL] R170 统计: 异常 {e}")

    # 复杂度分类
    t0 = time.perf_counter()
    try:
        cases = [
            ("", "simple"),
            ("短问", "simple"),
            ("中等长度" * 30, "medium"),
            ("分析" + "很长" * 500, "expert"),
        ]
        all_ok = True
        for text, expected in cases:
            actual = adapter._classify_complexity(text).value
            if expected == "simple" and actual not in ("simple", "medium"):
                all_ok = False
            elif expected == "expert" and actual not in ("expert", "complex"):
                all_ok = False
        sym = "[OK]" if all_ok else "[FAIL]"
        print(f"  {sym} R170 复杂度分类 ({(time.perf_counter()-t0)*1000:.0f}ms)")
    except Exception as e:
        print(f"  [FAIL] R170 复杂度分类: 异常 {e}")

    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
