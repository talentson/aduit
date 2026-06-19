# 可观测性契约（OBSERVABILITY）

> 版本：v1 (R75) | 来源：QW-8

## 模块清单

```
app/observability/
├── __init__.py         # 公共导出（Span / Tracer / Alert / Profiler / profile）
├── tracing.py          # OpenTelemetry 风格的轻量级追踪（Span / SpanEvent / Tracer / start_span）
├── alerting.py         # 告警引擎（Alert / AlertLevel / AlertRule / AlertingEngine）
├── alerting_rules.py   # 启动时注册的系统级内置告警规则
└── profiling.py        # 函数级持续剖析（ProfileStats / Profiler / @profile 装饰器）
```

## Span 数据契约（`app.observability.tracing`）

### 类型枚举

| 枚举 | 取值 | 用途 |
|---|---|---|
| `SpanKind` | `internal` / `server` / `client` / `producer` / `consumer` | 区分 Span 角色 |
| `SpanStatus` | `unset` / `ok` / `error` | 终态判定 |

### Span / SpanEvent

```python
@dataclass
class SpanEvent:
    name: str
    timestamp: float                       # time.time() 时间戳
    attributes: dict[str, Any] = {}

@dataclass
class Span:
    span_id: str                           # uuid hex[:16]
    trace_id: str                          # uuid hex（沿用父 span 的 trace）
    parent_span_id: str | None = None
    name: str
    kind: SpanKind = SpanKind.INTERNAL
    start_time: float                      # time.time()
    end_time: float = 0.0                  # finish() 时填充
    status: SpanStatus = SpanStatus.UNSET
    attributes: dict[str, Any] = {}
    events: list[SpanEvent] = []
    error: str = ""                        # 记录异常时为 "Type: msg"

    def set_attribute(key: str, value: Any) -> None: ...
    def add_event(name: str, **attributes: Any) -> None: ...
    def record_exception(exc: BaseException) -> None: ...
    def finish(status: SpanStatus | None = None) -> None: ...
    @property
    def duration_ms(self) -> float: ...    # 实时计算 (now - start_time) * 1000
    def to_dict(self) -> dict: ...
```

`to_dict()` 输出 JSON 形态（前后端一致）：

```json
{
  "span_id": "…",
  "trace_id": "…",
  "parent_span_id": "…或 null",
  "name": "llm.invoke",
  "kind": "internal",
  "status": "ok",
  "duration_ms": 12.345,
  "start_time": 1718600000.123,
  "end_time":   1718600000.135,
  "attributes": { "model": "gpt-4o-mini" },
  "events":     [ { "name": "exception", "timestamp": …, "attributes": {…} } ],
  "error": ""
}
```

### Tracer

```python
@dataclass
class Tracer:
    service_name: str = "audit-system"
    sampler: float = 1.0                  # 1.0 = 全采样
    max_spans: int = 5000                 # 超出后淘汰最旧

    def start_span(name, kind=INTERNAL, attributes=None) -> Span
    def finish_span(span: Span) -> None
    def recent(limit: int = 50) -> list[Span]   # 时间倒序
    def stats() -> dict                       # total_spans / error_count / error_rate / top_spans

# 全局单例
def get_tracer() -> Tracer: ...

# 上下文管理器（推荐用法）
@contextmanager
def start_span(name, kind=INTERNAL, attributes=None) -> Iterator[Span]: ...
    # 内部用 contextvar 跨 async 传递父 span
    # 异常自动 record_exception 后 raise

# 跨服务传递
def trace_context() -> dict[str, str]:   # 返回 {trace_id, span_id}，header 注入用
```

## 告警规则契约（`app.observability.alerting`）

### AlertLevel（4 档）

`info` / `warning` / `error` / `critical`。

### Alert / AlertRule

```python
@dataclass
class Alert:
    rule_id: str
    title: str
    message: str                                  # 触发时由引擎自动组装
    level: AlertLevel = WARNING
    value: float = 0.0                           # 触发时的实际值
    threshold: float = 0.0                       # rule.threshold
    timestamp: float                             # time.time()
    labels: dict[str, str] = {}                   # 调用方附带的标签
    resolved: bool = False                       # 不再触发后置 True

@dataclass
class AlertRule:
    id: str
    name: str
    description: str = ""
    level: AlertLevel = WARNING
    threshold: float | None = None               # 阈值：value > threshold 触发
    rate_threshold: float | None = None          # 变化率：|Δ|/prev > rate 触发
    evaluate: Callable[[float, list[float]], bool] | None = None
        # 自定义评估：参数为 (current_value, history_values)
    cooldown_seconds: int = 300                  # 5 分钟抑制窗口
    callback: Callable[[Alert], None] | None = None
    enabled: bool = True
```

### AlertingEngine

```python
@dataclass
class AlertingEngine:
    _history: dict[rule_id, list[(ts, value)]]    # 每规则最多 _max_history=100 个点
    _last_fired: dict[rule_id, float]             # 抑制判定
    _active_alerts: dict[rule_id, Alert]
    _subscribers: list[Callable[[Alert], None]]

    def add_rule(rule: AlertRule) -> None
    def remove_rule(rule_id: str) -> None
    def subscribe(callback: Callable[[Alert], None]) -> None
    def feed(rule_id: str, value: float, labels=None) -> Alert | None
        # 写入历史 + 评估 + 冷却 + 触发回调
    def active() -> list[Alert]
    def stats() -> dict                            # rules / active_alerts / history_points / subscribers

def get_alerting_engine() -> AlertingEngine: ...
    # 首次调用时自动 register_builtin_rules
```

### 内置告警规则（`alerting_rules.register_builtin_rules`）

| rule_id | level | 触发条件 | cooldown |
|---|---|---|---|
| `error_rate_high` | ERROR | HTTP 5xx 错误率 > 0.1 | 300s |
| `slow_request_spike` | WARNING | 平均响应时间 > 2000ms | 300s |
| `db_connection_high` | WARNING | 连接池使用率 > 0.8 | 300s |
| `llm_failure_rate` | ERROR | 最近 3 次 LLM 调用失败率均 > 0.5 | 600s |
| `disk_usage_high` | CRITICAL | 磁盘使用率 > 0.9 | 900s |

## 持续剖析契约（`app.observability.profiling`）

```python
@dataclass
class ProfileStats:
    name: str
    call_count: int = 0
    total_ms: float = 0.0
    min_ms: float = inf
    max_ms: float = 0.0
    error_count: int = 0
    last_called: float = 0.0

    def avg_ms(self) -> float
    def to_dict(self) -> dict

@dataclass
class Profiler:
    slow_threshold_ms: float = 500.0            # max_ms 超过此值进入 slow_calls

    def record(name: str, duration_ms: float, error: bool = False) -> None
    def get(name: str) -> ProfileStats | None
    def top_by_count(limit: int = 10) -> list[ProfileStats]
    def top_by_avg(limit: int = 10) -> list[ProfileStats]
    def slow_calls(limit: int = 20) -> list[dict]   # 仅含 max_ms >= threshold
    def stats() -> dict                              # functions / total_calls / total_errors / error_rate
    def reset() -> None

# 装饰器（同步 + 异步函数均可）
def profile(name: str | None = None) -> Callable
    # 自动检测 CO_COROUTINE 标志，async 函数走 async_wrapper
    # 调用 Profiler.record(name, duration_ms, error)
```

## 关键使用模式

```python
from app.observability import start_span, get_tracer, get_alerting_engine, profile
from app.observability.alerting import AlertRule, AlertLevel

# 1) 追踪
with start_span("llm.invoke", attributes={"model": "gpt-4o-mini"}) as span:
    span.set_attribute("user_id", uid)
    result = call_llm(...)
    span.add_event("response_received", tokens=len(result))

# 2) 告警
engine = get_alerting_engine()
engine.add_rule(AlertRule(id="custom", name="…", level=WARNING, threshold=0.5))
engine.feed("custom", 0.83, labels={"region": "cn-east"})
for alert in engine.active(): ...

# 3) 剖析
@profile(name="ocr.parse")
def parse_doc(path): ...
profiler = get_profiler()
profiler.stats()  # → 全局摘要
```

## 外部暴露

| 端点 | 模块 | 格式 |
|---|---|---|
| `GET /metrics` | `app/api/system.py` | Prometheus 文本格式（由 `app.core.metrics` 渲染） |

> Trace / Alert 详细查询 API 暂无独立 HTTP 端点；如需查询请通过 `Tracer.recent()` / `AlertingEngine.active()` 在进程内调用，或后续在 `app/api/` 下挂载（不在本契约范围）。

## 指标埋点

`app.core.metrics` 自动注册（中间件级）：

- `audit_http_requests_total{method,path,status}` — Counter
- `audit_http_request_duration_ms{method,path}` — Histogram
- `audit_http_in_flight` — Gauge
- `audit_slow_requests_total{path}` — Counter（> 阈值）

业务级可手工埋点：`engine.feed(rule_id, value, labels)` 喂入告警引擎；`span.set_attribute / add_event` 给 Span 加属性。

## 错误码

| 失败模式 | 处理 |
|---|---|
| Span 不 finish | `Tracer.finish_span` 内部兜底，调用方不强制 |
| 告警回调异常 | `engine.feed` 内部 `try/except` 记录 `logger.warning` 后继续派发其它订阅者 |
| 自定义 evaluate 抛异常 | 视为评估失败（`False`），不触发告警 |
| Profiler 装饰器异常 | 仍执行 `prof.record(name, dur, error=True)`，原异常向上传播 |
