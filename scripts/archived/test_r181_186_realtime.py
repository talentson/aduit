"""R181-R186: 前端集成 + 实时推送 测试。"""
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
    print("R181-R186: 前端集成 + 实时推送")
    print("=" * 70)

    # R181 SSE Broker
    print("\n[R181] SSE 消息代理")
    t0 = time.perf_counter()
    try:
        from app.core.sse import SSEMessage, get_sse_broker
        broker = get_sse_broker()
        sub_id, q = await broker.subscribe("test", user_id="u1")
        # 推送
        sent = await broker.publish("test", {"hello": "world"}, event="greet")
        # 接收
        msg = await asyncio.wait_for(q.get(), timeout=2.0)
        ok1 = sent == 1
        ok2 = msg.event == "greet"
        ok3 = msg.data == {"hello": "world"}
        await broker.unsubscribe("test", sub_id, q, user_id="u1")
        step("R181 SSE Broker", ok1 and ok2 and ok3,
             f"发送={sent} 事件={msg.event} 数据={msg.data}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R181 SSE Broker", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R182 WebSocket Broker
    print("\n[R182] WebSocket 代理")
    t0 = time.perf_counter()
    try:
        from app.core.websocket import WSMessage, get_ws_broker
        ws_broker = get_ws_broker()

        # Mock WebSocket
        class MockWS:
            def __init__(self):
                self.messages: list[str] = []
            async def send_text(self, text: str):
                self.messages.append(text)

        mock = MockWS()
        conn = await ws_broker.connect(mock, user_id="u1")
        await ws_broker.join_room(conn.conn_id, "room-1")
        # 广播到房间
        sent = await ws_broker.broadcast_room(
            "room-1",
            WSMessage(type="chat", data={"text": "hi"}),
        )
        ok1 = sent == 1
        ok2 = "connected" in mock.messages[0]  # 初始连接消息
        ok3 = len(mock.messages) >= 2
        await ws_broker.disconnect(conn.conn_id)
        step("R182 WS Broker", ok1 and ok2 and ok3,
             f"发送={sent} 消息数={len(mock.messages)}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R182 WS Broker", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R183 实时推送 API
    print("\n[R183] 实时推送 API 路由")
    t0 = time.perf_counter()
    try:
        from app.api.realtime import router as realtime_router
        routes = [r.path for r in realtime_router.routes]
        expected = [
            "/api/v1/realtime/sse",
            "/api/v1/realtime/publish",
            "/api/v1/realtime/ws",
            "/api/v1/realtime/stats",
        ]
        ok = all(any(e in r for r in routes) for e in expected)
        step("R183 实时 API 路由", ok,
             f"路由数={len(routes)} 样本={routes[:2]}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R183 实时 API 路由", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R184 聚合 API
    print("\n[R184] 聚合 API")
    t0 = time.perf_counter()
    try:
        from app.api.aggregate import router as aggregate_router
        routes = [r.path for r in aggregate_router.routes]
        ok1 = any("/aggregate/dashboard" in r for r in routes)
        ok2 = any("/aggregate/health" in r for r in routes)
        step("R184 聚合 API", ok1 and ok2,
             f"路由数={len(routes)}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R184 聚合 API", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R185 前端 SDK 生成
    print("\n[R185] 前端 SDK 生成")
    t0 = time.perf_counter()
    try:
        from app.core.frontend_sdk import (
            generate_typescript_sdk, generate_openapi_typescript,
            _openapi_to_ts,
        )
        out_dir = ROOT / "data" / "frontend_sdk"
        paths = generate_typescript_sdk(out_dir)
        ok1 = all(p.exists() for p in paths.values())
        ok2 = (out_dir / "client.ts").stat().st_size > 1000
        # 测试 OpenAPI 生成
        schema = {
            "components": {"schemas": {
                "User": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "age": {"type": "integer"},
                        "active": {"type": "boolean"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["id"],
                },
            }},
        }
        ts_path = generate_openapi_typescript(schema, out_dir / "openapi_types.ts")
        ok3 = ts_path.exists() and "interface User" in ts_path.read_text(encoding="utf-8")
        step("R185 前端 SDK", ok1 and ok2 and ok3,
             f"文件数={len(paths)} OpenAPI类型={ts_path.name}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R185 前端 SDK", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R186 主应用集成
    print("\n[R186] 主应用集成")
    t0 = time.perf_counter()
    try:
        from app.main import app
        all_routes = [getattr(r, "path", "") for r in app.routes]
        rt_routes = [r for r in all_routes if "/realtime" in r]
        agg_routes = [r for r in all_routes if "/aggregate" in r]
        ok = len(rt_routes) >= 4 and len(agg_routes) >= 2
        step("R186 主应用", ok,
             f"实时={len(rt_routes)} 聚合={len(agg_routes)} 总={len(all_routes)}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R186 主应用", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    print("\n" + "=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"R181-R186 总结: {passed}/{total} 通过")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
