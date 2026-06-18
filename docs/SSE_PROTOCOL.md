# SSE 流式协议契约（SSE_PROTOCOL）

> 版本：2026-06-17（R0+）| 维护：平台组 | 来源：QW-4 v2
> 配套实现：`app/core/sse.py`、`app/core/streaming.py`、`app/core/task_progress.py`、`app/api/realtime.py`、`frontend/src/utils/sseClient.ts`

## 1. 端到端通道

```
浏览器 (EventSource / fetch-stream)  →  sseClient.ts
                                            │
                                            ▼
                       GET  /api/v1/realtime/sse/{channel}      (SSE 端点)
                       POST /api/v1/realtime/publish             (内部发布)
                                            │
                                            ▼
                          app/api/realtime.py
                                            │
                          ┌─────────────────┴─────────────────┐
                          ▼                                   ▼
                app/core/sse.py                       app/core/streaming.py
                ├─ SSEBroker (Pub/Sub)                ├─ sse_stream()
                ├─ SSEMessage.encode()                ├─ make_sse_response()
                └─ sse_response()                     └─ ndjson_stream()
                          │
                          ▼
                app/core/task_progress.py
                ├─ TaskProgressTracker
                ├─ track_task() (async context manager)
                ├─ publish_task_progress()    → event="task_progress"
                └─ publish_task_completion()  → event="task_completed"

                app/core/websocket.py
                └─ TaskProgressBroadcaster
```

## 2. HTTP 端点契约

| 端点 | 方法 | 用途 |
|---|---|---|
| `/api/v1/realtime/sse/{channel}` | `GET` | 订阅指定 channel 的 SSE 流，query 参数 `user_id` |
| `/api/v1/realtime/sse` | `GET` | 默认 channel SSE 流 |
| `/api/v1/realtime/publish` | `POST` | 内部发布消息（body: `{channel, event, data}`） |
| `/api/v1/realtime/tasks/progress` | `POST` | 上报任务进度（body: `{task_id, progress, message, user_id}`） |
| `/api/v1/realtime/tasks/complete` | `POST` | 上报任务完成（body: `{task_id, result, success, user_id}`） |
| `/api/v1/realtime/stats` | `GET` | 实时推送统计信息 |

## 3. 事件类型清单（v1 契约）

下表中的事件类型由 `app/core/sse_events.py` 中 `SseEventType` 枚举定义，与后端实际广播保持一致：

| `event` 字段 | 触发场景 | `data` payload 字段 | 必填 | 来源 |
|---|---|---|---|---|
| `connected` | 客户端订阅后首条消息 | `type: "connected"`, `sub_id: string`, `channel: string` | ✅ | `SSEBroker.stream()` 初始 yield |
| `heartbeat` | 心跳保活（默认 15 秒） | `type: "heartbeat"`, `ts: number` | ✅ | `SSEBroker.stream()` 超时分支 |
| `message` | 通过 `publish()` 发送的默认事件 | 任意（`data` 字段原样下发） | ✅ | `SSEMessage.encode()` 默认 event |
| `task_progress` | 任务进度上报 | `task_id: string`, `progress: float (0-1)`, `message: string`, `ts: number` | ✅ | `TaskProgressBroadcaster.report_progress()` |
| `task_completed` | 任务完成 | `task_id: string`, `status: "completed"\|"failed"`, `result: any`, `ts: number` | ✅ | `TaskProgressBroadcaster.report_completion()` |
| `token` | LLM 流式输出增量 | `delta: string` | ✅ | `encode_sse_event()` 显式调用 |
| `progress` | 通用进度（非任务） | `progress: float (0-1)`, `stage: string` | ✅ | `encode_sse_event()` 显式调用 |
| `finding` | 审计发现 | `id: string`, `severity: enum`, `summary: string` | ✅ | `encode_sse_event()` 显式调用 |
| `metric` | 实时指标 | `name: string`, `value: number`, `tags: object` | ✅ | `encode_sse_event()` 显式调用 |
| `issue` | 实时告警 | `id: string`, `level: enum`, `message: string` | ✅ | `encode_sse_event()` 显式调用 |
| `done` | 流结束（自定义） | `result: object` | ✅ | `encode_sse_event()` 显式调用 |
| `error` | 错误 | `code: string`, `message: string`, `retryable: bool` | ✅ | `encode_sse_event()` 显式调用 |

> 说明：
> - `connected` / `heartbeat` / `message` / `task_progress` / `task_completed` 来自现有 `SSEBroker` 路径（`app/core/sse.py`）。
> - `token` / `progress` / `finding` / `metric` / `issue` / `done` / `error` 是 `encode_sse_event()` 暴露的 v1 契约事件类型，可在自定义流式端点中使用。
> - `SseEventType.HEARTBEAT` 与 `heartbeat` 事件对应，但 `SSEBroker.stream()` 使用小写 `event: heartbeat` 字段名。

## 4. 事件 wire 格式（Server-Sent Events）

每条事件由若干 `field: value` 行组成，事件之间以空行分隔。`app/core/sse_events.py::encode_sse_event()` 是统一编码器。

```
event: token
id: evt_abc123
data: {"delta": "审计"}

event: progress
id: evt_abc124
data: {"progress": 0.5, "stage": "analyzing"}

event: done
id: evt_abc125
data: {"result": {"status": "ok"}}

```

编码规则：
1. 第一行固定为 `event: <type>`。
2. 若提供 `event_id`，则追加 `id: <event_id>`。
3. payload 通过 `json.dumps(payload, ensure_ascii=False)` 序列化后写入 `data:` 行。
4. 多行 payload 会拆成多个 `data:` 行（每行前缀 `data: `）。
5. 事件以 `\n\n` 双换行结束。

`SSEMessage.encode()`（`app/core/sse.py`）也遵循相同格式，但顺序为 `id → event → retry → data`。

## 5. HTTP 响应头

`StreamingResponse` 在 `sse_response()` 与 `make_sse_response()` 中均设置以下头：

```
Content-Type: text/event-stream
Cache-Control: no-cache
Connection: keep-alive
X-Accel-Buffering: no        # 禁用 nginx 缓冲
```

## 6. 客户端调用（TypeScript）

```typescript
import { createSseClient, SseEventType, parseSseEvent } from '@/utils/sseClient';

const client = createSseClient('/api/v1/realtime/sse/default?user_id=u1', {
  onEvent: (parsed) => {
    switch (parsed.type) {
      case SseEventType.TASK_PROGRESS:
        updateProgressBar(parsed.payload.progress, parsed.payload.message);
        break;
      case SseEventType.TASK_COMPLETED:
        finishTask(parsed.payload.result);
        break;
      case SseEventType.HEARTBEAT:
        // 忽略或刷新 lastSeen
        break;
      default:
        console.debug('SSE:', parsed);
    }
  },
  onError: (err) => console.error('SSE error', err),
});
client.start();
// client.cancel()  → 内部 AbortController
```

POST 形式（自定义流式端点，例如 AI 对话）：

```typescript
import { sseClient } from '@/utils/sseClient';
await sseClient.stream(
  { url: '/ai/chat', body: { prompt: '...' } },
  {
    onChunk: (text) => appendToBuffer(text),
    onResult: (result) => finishTask(result),
  },
);
```

## 7. 心跳、超时与重连

- **心跳间隔**：默认 15 秒（`SSEBroker(heartbeat_sec=15.0)`），可由 broker 构造参数覆盖。
- **客户端超时**：`sseClient.stream` 通过 `fetch` 读取流；浏览器 EventSource 默认 5 分钟无数据断开，建议设置 `retry:` 字段引导浏览器重连。
- **服务端断开检测**：`SSEBroker.stream()` 通过 `request.is_disconnected()` 主动检测，断开时清理订阅。
- **队列满策略**：`SSEBroker.publish()` 中队列容量 100，满时丢弃最老消息后入队新消息，避免阻塞。
- **重连**：浏览器 EventSource 默认 3 秒重连，可在响应中携带 `retry: <ms>` 调整。

## 8. 任务进度通道约定

- 全局 broker 通过 `get_progress_broadcaster()` 获取。
- 业务侧推荐使用 `app.core.task_progress.track_task` 异步上下文管理器：

```python
from app.core.task_progress import track_task

async with track_task("report-123", user_id="u1", total_steps=3) as t:
    await t.update(1, "收集数据")
    await t.update(2, "AI 分析")
    await t.update(3, "生成报告")
    await t.complete({"url": "/reports/123"})
```

- 完成事件通过 SSE channel `tasks` 广播（`SSEBroker.publish("tasks", data, event="task_progress")`），同时按 `user_id` 单独推送（`publish_to_user`）并广播到 WebSocket room `task:<task_id>`。

## 9. 版本与兼容

- 当前版本：`v1`。
- 向后兼容规则：
  - **新增** `event` 类型对老客户端无影响（`addEventListener` 收不到时不会报错）。
  - **新增可选字段** 对老客户端无影响。
  - **删除/重命名** 事件类型属于破坏性变更，必须提升主版本号。
- 任何契约变更必须同步修改：
  - `app/core/sse_events.py::SseEventType`
  - `frontend/src/utils/sseClient.ts::SseEventType` + `parseSseEvent`
  - `tests/test_sse_events.py` 与 `frontend/src/utils/sseClient.contract.test.ts`

## 10. 验证清单

- [ ] **V-1**：`docs/SSE_PROTOCOL.md` 存在
- [ ] **V-2**：`pytest tests/test_sse_events.py -v` 3 passed
- [ ] **V-3**：`cd frontend && npx vitest run src/utils/sseClient.contract.test.ts` 3 passed
