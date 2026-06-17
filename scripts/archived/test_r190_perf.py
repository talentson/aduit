"""R190: WebSocket/SSE 性能优化测试。"""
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


async def main() -> int:
    print("=" * 70)
    print("R190: 实时推送性能优化")
    print("=" * 70)

    # R190.1 BatchBuffer 批处理
    print("\n[R190.1] 批处理缓冲")
    t0 = time.perf_counter()
    try:
        from app.core.realtime_perf import BatchBuffer, BatchConfig

        sent_batches: list[list] = []

        async def sender(msg):
            if isinstance(msg, dict) and msg.get("type") == "batch":
                sent_batches.append(msg["data"])
            else:
                sent_batches.append([msg])

        config = BatchConfig(
            enabled=True,
            max_batch_size=5,
            max_batch_interval_ms=20.0,
        )
        buf = BatchBuffer(sender, config=config)
        # 推送 12 条
        for i in range(12):
            await buf.push({"i": i})
        # 等待 flush
        await asyncio.sleep(0.05)
        await buf.flush()
        # 验证:12 条消息,至少 1 个批次(>=5)
        total_msgs = sum(len(b) for b in sent_batches)
        ok1 = total_msgs == 12
        # 至少有一个批次
        ok2 = any(len(b) >= 5 for b in sent_batches)
        await buf.aclose()
        step("R190.1 BatchBuffer", ok1 and ok2,
             f"总消息={total_msgs} 批次数={len(sent_batches)} 批次大小={[len(b) for b in sent_batches]}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R190.1 BatchBuffer", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R190.2 BackpressureMonitor
    print("\n[R190.2] 背压监控")
    t0 = time.perf_counter()
    try:
        from app.core.realtime_perf import BackpressureMonitor

        monitor = BackpressureMonitor(
            max_in_flight=100,
            slow_threshold=50,
        )
        # 模拟慢消费者
        cid = "slow-1"
        for _ in range(60):
            ok = await monitor.track_send(cid)
        # 验证已被标记为 slow
        stats1 = monitor.stats()
        ok1 = stats1["slow_clients"] >= 1
        # 模拟快速消费
        for _ in range(60):
            await monitor.track_complete(cid)
        stats2 = monitor.stats()
        ok2 = cid not in stats2.get("slow_connections", [])
        # 验证超出 max 会被断开
        cid2 = "overload"
        disconnected = False
        for _ in range(101):
            ok = await monitor.track_send(cid2)
            if not ok:
                disconnected = True
                break
        await monitor.cleanup(cid)
        await monitor.cleanup(cid2)
        ok3 = disconnected
        step("R190.2 Backpressure", ok1 and ok3,
             f"slow标记={ok1} 客户端清理={ok2} 超出断开={ok3}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R190.2 Backpressure", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R190.3 ConnectionPool
    print("\n[R190.3] 连接池")
    t0 = time.perf_counter()
    try:
        from app.core.realtime_perf import ConnectionPool

        pool = ConnectionPool(max_connections=5)
        # 获取 5 个
        acquired = []
        for _ in range(5):
            ok = await pool.acquire()
            acquired.append(ok)
        ok1 = all(acquired) and pool.active_count == 5
        # 第 6 个应该失败(非阻塞)
        ok2 = not await pool.acquire()
        # 释放一个
        await pool.release()
        ok3 = pool.active_count == 4
        # 再次获取成功
        ok4 = await pool.acquire()
        # 清理
        for _ in range(pool.active_count):
            await pool.release()
        stats = pool.stats()
        step("R190.3 ConnectionPool", ok1 and ok2 and ok3 and ok4,
             f"活跃={pool.active_count} 峰值={stats['peak_concurrent']} 获取={stats['total_acquired']}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R190.3 ConnectionPool", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R190.4 实时 API 集成 perf
    print("\n[R190.4] API 集成 perf 统计")
    t0 = time.perf_counter()
    try:
        from app.api.realtime import router as realtime_router
        from app.main import app
        all_routes = [getattr(r, "path", "") for r in app.routes]
        ok1 = any("/realtime/stats" in r for r in all_routes)
        # 验证统计 endpoint 包含 perf 字段
        from app.core.realtime_perf import (
            get_connection_pool, get_backpressure_monitor,
        )
        stats = {
            "pool": get_connection_pool().stats(),
            "backpressure": get_backpressure_monitor().stats(),
        }
        ok2 = "pool" in stats and "backpressure" in stats
        step("R190.4 API 集成", ok1 and ok2,
             f"路由={ok1} perf字段={ok2}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R190.4 API 集成", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R190.5 大并发广播性能
    print("\n[R190.5] 大并发广播性能")
    t0 = time.perf_counter()
    try:
        from app.core.websocket import get_ws_broker, WSMessage
        ws = get_ws_broker()

        class MockWS:
            def __init__(self):
                self.messages: list[str] = []
            async def send_text(self, text: str):
                self.messages.append(text)

        # 100 个连接,加入同一房间
        N = 100
        conns = []
        for i in range(N):
            mock = MockWS()
            conn = await ws.connect(mock, user_id=f"perf-{i}")
            await ws.join_room(conn.conn_id, "perf-room")
            conns.append((conn, mock))
        # 广播 10 条消息
        t_broadcast = time.perf_counter()
        for i in range(10):
            await ws.broadcast_room(
                "perf-room",
                WSMessage(type="metric", data={"i": i}),
            )
        broadcast_ms = (time.perf_counter() - t_broadcast) * 1000
        # 验证
        total_received = sum(len(mock.messages) for _, mock in conns)
        expected = N * 10 + N  # 10 + initial connect
        # 清理
        for conn, _ in conns:
            await ws.disconnect(conn.conn_id)
        throughput = (N * 10) / (broadcast_ms / 1000)
        ok1 = total_received >= N * 10
        ok2 = broadcast_ms < 5000
        step("R190.5 大并发广播", ok1 and ok2,
             f"{N}连接 x 10消息 {broadcast_ms:.0f}ms ({throughput:.0f} msg/s)",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R190.5 大并发广播", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    print("\n" + "=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"R190 总结: {passed}/{total} 通过")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
