"""R187-R190: 前端 SDK 集成 + 实时推送端到端测试。"""
from __future__ import annotations

import asyncio
import json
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
    print("R187-R190: 前端 SDK 集成 + 实时推送端到端")
    print("=" * 70)

    # R187 前端 SDK 文件存在性
    print("\n[R187] 前端 SDK 文件检查")
    t0 = time.perf_counter()
    try:
        # 检查后端 SDK 目录
        sdk_dir = ROOT / "data" / "frontend_sdk"
        files = ["types.ts", "client.ts", "KnowledgeGraphView.tsx", "useRealtime.ts", "package.json"]
        ok1 = all((sdk_dir / f).exists() for f in files)
        # 检查前端 API 模块
        api_file = ROOT / "frontend" / "src" / "api" / "realtime.ts"
        hook_file = ROOT / "frontend" / "src" / "hooks" / "useRealtime.ts"
        ok2 = api_file.exists() and hook_file.exists()
        # 验证文件内容包含关键函数
        api_content = api_file.read_text(encoding="utf-8") if api_file.exists() else ""
        hook_content = hook_file.read_text(encoding="utf-8") if hook_file.exists() else ""
        ok3 = "subscribeSSE" in api_content and "subscribeTaskProgress" in api_content
        ok4 = "useSSE" in hook_content and "useTaskProgress" in hook_content
        ok = ok1 and ok2 and ok3 and ok4
        step("R187 前端 SDK", ok,
             f"SDK文件={ok1} 前端API={ok2} API函数={ok3} Hook={ok4}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R187 前端 SDK", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R188 任务进度广播器
    print("\n[R188] 任务进度广播")
    t0 = time.perf_counter()
    try:
        from app.core.task_progress import (
            TaskProgressTracker, get_progress_broadcaster, track_task,
            publish_task_progress, publish_task_completion,
        )
        from app.core.sse import get_sse_broker
        from app.core.websocket import get_ws_broker

        sse = get_sse_broker()
        ws = get_ws_broker()
        # 订阅
        sub_id, q = await sse.subscribe("tasks", user_id="r188-user")
        # 加入房间
        mock_class_results: list[str] = []

        class MockWS:
            def __init__(self):
                self.messages: list[str] = []
            async def send_text(self, text: str):
                self.messages.append(text)
                mock_class_results.append(text)

        mock = MockWS()
        conn = await ws.connect(mock, user_id="r188-user")
        await ws.join_room(conn.conn_id, "task:r188-task")
        # 推送进度
        await publish_task_progress("r188-task", 0.5, "处理中", user_id="r188-user")
        await asyncio.sleep(0.05)
        # 验证 SSE 收到
        sse_msg = await asyncio.wait_for(q.get(), timeout=2.0)
        # 推送完成
        await publish_task_completion("r188-task", {"id": "rep1"}, user_id="r188-user")
        await asyncio.sleep(0.05)
        completion_msg = await asyncio.wait_for(q.get(), timeout=2.0)
        ok1 = sse_msg.event == "task_progress"
        ok2 = sse_msg.data["progress"] == 0.5
        ok3 = completion_msg.event == "task_completed"
        ok4 = any("task_progress" in m for m in mock_class_results)
        ok5 = any("task_completed" in m for m in mock_class_results)
        await sse.unsubscribe("tasks", sub_id, q, user_id="r188-user")
        await ws.disconnect(conn.conn_id)
        step("R188 任务进度广播", ok1 and ok2 and ok3 and ok4 and ok5,
             f"SSE进度={ok1} SSE数据={ok2} SSE完成={ok3} WS进度={ok4} WS完成={ok5}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R188 任务进度广播", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R188.1 track_task context manager
    print("\n[R188.1] track_task 上下文管理器")
    t0 = time.perf_counter()
    try:
        from app.core.task_progress import track_task
        sse = get_sse_broker()
        sub_id, q = await sse.subscribe("tasks", user_id="r188-1")
        async with track_task("r188-1-task", user_id="r188-1", total_steps=3) as t:
            await t.update(1, "步骤1")
            await t.update(2, "步骤2")
            await t.update(3, "步骤3")
        # 给完成事件一点时间
        await asyncio.sleep(0.1)
        # 验证收到了 1 (start) + 3 (update) + 1 (complete) = 6 消息
        messages = []
        for _ in range(8):
            try:
                msg = await asyncio.wait_for(q.get(), timeout=0.5)
                messages.append(msg)
            except asyncio.TimeoutError:
                break
        ok1 = len(messages) >= 4  # 至少有 start + 3 updates
        ok2 = any(m.event == "task_completed" for m in messages)
        await sse.unsubscribe("tasks", sub_id, q, user_id="r188-1")
        step("R188.1 track_task 上下文", ok1 and ok2,
             f"消息数={len(messages)} 包含完成={ok2}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R188.1 track_task 上下文", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R189 SSE 端到端: 多订阅者 + 广播
    print("\n[R189] SSE 端到端")
    t0 = time.perf_counter()
    try:
        sse = get_sse_broker()
        # 5 个订阅者
        subs = []
        for i in range(5):
            sub_id, q = await sse.subscribe("e2e-channel", user_id=f"u{i}")
            subs.append((sub_id, q))
        # 发布 1 条消息
        sent = await sse.publish("e2e-channel", {"data": "test"}, event="e2e")
        # 验证每个订阅者都收到
        received = 0
        for sub_id, q in subs:
            try:
                msg = await asyncio.wait_for(q.get(), timeout=1.0)
                if msg.event == "e2e":
                    received += 1
            except asyncio.TimeoutError:
                pass
        for sub_id, q in subs:
            await sse.unsubscribe("e2e-channel", sub_id, q, user_id=f"u{sub_id[:4]}")
        ok1 = sent == 5
        ok2 = received == 5
        step("R189 SSE 端到端", ok1 and ok2,
             f"发送={sent} 接收={received}/5",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R189 SSE 端到端", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R189.1 WebSocket 端到端: 房间广播
    print("\n[R189.1] WebSocket 房间广播")
    t0 = time.perf_counter()
    try:
        ws = get_ws_broker()

        class MockWS:
            def __init__(self, name):
                self.name = name
                self.messages: list[str] = []
            async def send_text(self, text: str):
                self.messages.append(text)

        # 3 个连接,加入同一房间
        conns = []
        for i in range(3):
            mock = MockWS(f"c{i}")
            conn = await ws.connect(mock, user_id=f"u{i}")
            await ws.join_room(conn.conn_id, "e2e-room")
            conns.append((conn, mock))
        # 广播 1 条消息
        sent = await ws.broadcast_room(
            "e2e-room",
            WSMessage(type="chat", data={"text": "hi"}),
        )
        await asyncio.sleep(0.1)
        # 验证每个连接都收到
        received = 0
        for conn, mock in conns:
            chat_msgs = [m for m in mock.messages if "chat" in m]
            if chat_msgs:
                received += 1
        for conn, _ in conns:
            await ws.disconnect(conn.conn_id)
        ok1 = sent == 3
        ok2 = received == 3
        step("R189.1 WS 房间广播", ok1 and ok2,
             f"发送={sent} 接收={received}/3",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R189.1 WS 房间广播", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R189.2 并发连接压力测试
    print("\n[R189.2] 并发连接压力测试")
    t0 = time.perf_counter()
    try:
        sse = get_sse_broker()
        # 50 个并发订阅
        subs = await asyncio.gather(*[
            sse.subscribe("stress", user_id=f"stress-{i}")
            for i in range(50)
        ])
        # 发布
        sent = await sse.publish("stress", {"stress": True})
        # 验证
        received = 0
        async def drain(q):
            nonlocal received
            try:
                msg = await asyncio.wait_for(q.get(), timeout=1.0)
                if msg.data.get("stress"):
                    received += 1
            except asyncio.TimeoutError:
                pass
        await asyncio.gather(*[drain(q) for _, q in subs])
        # 清理
        await asyncio.gather(*[
            sse.unsubscribe("stress", sub_id, q, user_id=f"stress-{i}")
            for i, (sub_id, q) in enumerate(subs)
        ])
        ok1 = sent == 50
        ok2 = received == 50
        step("R189.2 并发压力", ok1 and ok2,
             f"订阅=50 发送={sent} 接收={received}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R189.2 并发压力", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R190 性能: 批量发布
    print("\n[R190] 批量发布性能")
    t0 = time.perf_counter()
    try:
        sse = get_sse_broker()
        sub_id, q = await sse.subscribe("perf", user_id="perf-user")
        # 批量发布 100 条
        N = 100
        pub_t0 = time.perf_counter()
        for i in range(N):
            await sse.publish("perf", {"i": i})
        pub_ms = (time.perf_counter() - pub_t0) * 1000
        # 消费
        recv_t0 = time.perf_counter()
        for _ in range(N):
            await asyncio.wait_for(q.get(), timeout=2.0)
        recv_ms = (time.perf_counter() - recv_t0) * 1000
        await sse.unsubscribe("perf", sub_id, q, user_id="perf-user")
        throughput = N / (pub_ms / 1000) if pub_ms > 0 else 0
        ok1 = pub_ms < 5000  # 100 条发布 < 5s
        ok2 = recv_ms < 5000
        step("R190 批量发布", ok1 and ok2,
             f"发布={N}条 {pub_ms:.0f}ms({throughput:.0f}/s) 消费={recv_ms:.0f}ms",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R190 批量发布", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R190.1 大消息体性能
    print("\n[R190.1] 大消息体性能")
    t0 = time.perf_counter()
    try:
        sse = get_sse_broker()
        sub_id, q = await sse.subscribe("bigmsg", user_id="big")
        # 10 条 100KB 消息
        big_data = {"payload": "x" * 100_000}
        pub_t0 = time.perf_counter()
        for _ in range(10):
            await sse.publish("bigmsg", big_data)
        pub_ms = (time.perf_counter() - pub_t0) * 1000
        for _ in range(10):
            msg = await asyncio.wait_for(q.get(), timeout=2.0)
        await sse.unsubscribe("bigmsg", sub_id, q, user_id="big")
        throughput = (10 * 100_000) / (pub_ms / 1000) / 1024  # KB/s
        ok = pub_ms < 5000
        step("R190.1 大消息体", ok,
             f"10x100KB {pub_ms:.0f}ms ({throughput:.0f} KB/s)",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R190.1 大消息体", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    print("\n" + "=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"R187-R190 总结: {passed}/{total} 通过")
    print("=" * 70)
    return 0 if passed == total else 1


# 放在主程序顶部以避免污染全局
from app.core.websocket import WSMessage  # noqa: E402

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
