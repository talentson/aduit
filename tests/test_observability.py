"""Tests for Observability - Batch 8 (Round 80)."""
from __future__ import annotations

import asyncio
import time

import pytest

from app.observability import (
    Alert,
    AlertingEngine,
    AlertLevel,
    AlertRule,
    Profiler,
    ProfileStats,
    Span,
    SpanKind,
    SpanStatus,
    Tracer,
    get_alerting_engine,
    get_profiler,
    get_tracer,
    profile,
    start_span,
)
from app.observability.tracing import trace_context


# ─── Tracing ───
class TestTracing:
    def test_start_and_finish_span(self):
        tracer = Tracer()
        span = tracer.start_span("test")
        assert span.span_id
        assert span.trace_id
        time.sleep(0.01)
        tracer.finish_span(span)
        assert span.end_time > 0
        assert span.duration_ms > 0
        assert span.status == SpanStatus.OK

    def test_parent_child(self):
        Tracer()
        with start_span("parent") as p:
            with start_span("child") as c:
                assert c.parent_span_id == p.span_id
                assert c.trace_id == p.trace_id

    def test_set_attribute(self):
        Tracer()
        with start_span("test") as span:
            span.set_attribute("user", "alice")
            span.add_event("checkpoint", score=0.95)
        assert span.attributes["user"] == "alice"
        assert any(e.name == "checkpoint" for e in span.events)

    def test_exception_recording(self):
        Tracer()
        with pytest.raises(ValueError):
            with start_span("failing") as span:
                raise ValueError("boom")
        assert span.status == SpanStatus.ERROR
        assert "boom" in span.error

    def test_tracer_stats(self):
        tracer = Tracer()
        s1 = tracer.start_span("a")
        s2 = tracer.start_span("b")
        tracer.finish_span(s1)
        tracer.finish_span(s2)
        s = tracer.stats()
        assert s["total_spans"] >= 2
        assert s["error_count"] == 0

    def test_trace_context(self):
        with start_span("ctx") as span:
            ctx = trace_context()
            assert ctx["span_id"] == span.span_id
            assert ctx["trace_id"] == span.trace_id
        # 外部
        assert trace_context() == {}

    def test_async_span(self):
        async def work():
            with start_span("async"):
                await asyncio.sleep(0.001)
                return 42
        result = asyncio.run(work())
        assert result == 42

    def test_max_spans_eviction(self):
        tracer = Tracer(max_spans=5)
        for i in range(20):
            s = tracer.start_span(f"s{i}")
            tracer.finish_span(s)
        assert len(tracer._spans) == 5

    def test_global_tracer(self):
        t1 = get_tracer()
        t2 = get_tracer()
        assert t1 is t2


# ─── Alerting ───
class TestAlerting:
    def setup_method(self):
        import app.observability.alerting as mod
        mod._engine = None

    def test_threshold_rule(self):
        eng = AlertingEngine()
        eng.add_rule(AlertRule(
            id="t1", name="高错误率", threshold=0.1, cooldown_seconds=0,
        ))
        a = eng.feed("t1", 0.5)
        assert a is not None
        assert a.value == 0.5
        assert a.level == AlertLevel.WARNING

    def test_no_trigger(self):
        eng = AlertingEngine()
        eng.add_rule(AlertRule(id="t1", name="T", threshold=10))
        assert eng.feed("t1", 1) is None

    def test_cooldown(self):
        eng = AlertingEngine()
        eng.add_rule(AlertRule(id="t1", name="T", threshold=5, cooldown_seconds=10))
        a1 = eng.feed("t1", 10)
        a2 = eng.feed("t1", 10)  # 冷却期内
        assert a1 is not None
        assert a2 is None

    def test_resolved(self):
        eng = AlertingEngine()
        eng.add_rule(AlertRule(id="t1", name="T", threshold=5, cooldown_seconds=0))
        eng.feed("t1", 10)
        assert len(eng.active()) == 1
        eng.feed("t1", 1)  # 恢复
        assert len(eng.active()) == 0

    def test_custom_evaluate(self):
        eng = AlertingEngine()
        # 自定义规则:历史中存在过异常值(>50) 且 当前值回归正常(<10)
        eng.add_rule(AlertRule(
            id="t1", name="recover",
            evaluate=lambda v, hist: v < 10 and any(h > 50 for h in hist),
            cooldown_seconds=0,
        ))
        eng.feed("t1", 100)  # 历史大
        a = eng.feed("t1", 5)  # 当前小,触发
        assert a is not None

    def test_rate_threshold(self):
        eng = AlertingEngine()
        eng.add_rule(AlertRule(id="t1", name="rate", rate_threshold=0.5, cooldown_seconds=0))
        eng.feed("t1", 10)
        eng.feed("t1", 100)  # 变化率 9 > 0.5
        a = eng.feed("t1", 200)
        assert a is not None

    def test_subscribe(self):
        eng = AlertingEngine()
        eng.add_rule(AlertRule(id="t1", name="T", threshold=1, cooldown_seconds=0))
        received: list[Alert] = []
        eng.subscribe(lambda a: received.append(a))
        eng.feed("t1", 10)
        assert len(received) == 1

    def test_callback(self):
        eng = AlertingEngine()
        cb_triggered = []
        eng.add_rule(AlertRule(
            id="t1", name="T", threshold=1, cooldown_seconds=0,
            callback=lambda a: cb_triggered.append(a),
        ))
        eng.feed("t1", 10)
        assert len(cb_triggered) == 1

    def test_disabled_rule(self):
        eng = AlertingEngine()
        eng.add_rule(AlertRule(id="t1", name="T", threshold=1, enabled=False))
        assert eng.feed("t1", 10) is None

    def test_stats(self):
        eng = AlertingEngine()
        eng.add_rule(AlertRule(id="t1", name="T", threshold=1, cooldown_seconds=0))
        eng.feed("t1", 10)
        s = eng.stats()
        assert s["rules"] == 1
        assert s["active_alerts"] == 1

    def test_global_engine(self):
        e1 = get_alerting_engine()
        e2 = get_alerting_engine()
        assert e1 is e2
        # 内置规则应已加载
        assert "error_rate_high" in e1.rules


# ─── Profiling ───
class TestProfiling:
    def test_record(self):
        p = Profiler()
        p.record("fn", 10)
        p.record("fn", 20)
        s = p.get("fn")
        assert s.call_count == 2
        assert s.total_ms == 30
        assert s.max_ms == 20

    def test_error_count(self):
        p = Profiler()
        p.record("fn", 10)
        p.record("fn", 20, error=True)
        s = p.get("fn")
        assert s.error_count == 1

    def test_top_by_count(self):
        p = Profiler()
        for _i in range(5):
            p.record("a", 1)
        for _i in range(3):
            p.record("b", 2)
        top = p.top_by_count()
        assert top[0].name == "a"
        assert top[0].call_count == 5

    def test_stats(self):
        p = Profiler()
        p.record("a", 10)
        p.record("a", 20, error=True)
        s = p.stats()
        assert s["functions"] == 1
        assert s["total_calls"] == 2
        assert s["total_errors"] == 1

    def test_profile_decorator_sync(self):
        @profile(name="sync_fn")
        def add(a, b):
            return a + b

        assert add(1, 2) == 3
        prof = get_profiler()
        s = prof.get("sync_fn")
        assert s.call_count == 1

    def test_profile_decorator_async(self):
        @profile(name="async_fn")
        async def fetch():
            await asyncio.sleep(0.001)
            return "ok"

        result = asyncio.run(fetch())
        assert result == "ok"
        prof = get_profiler()
        s = prof.get("async_fn")
        assert s.call_count == 1

    def test_profile_records_error(self):
        @profile(name="err_fn")
        def bad():
            raise RuntimeError("oops")

        with pytest.raises(RuntimeError):
            bad()
        prof = get_profiler()
        s = prof.get("err_fn")
        assert s.error_count == 1

    def test_reset(self):
        p = Profiler()
        p.record("a", 1)
        p.reset()
        assert p.stats()["functions"] == 0

    def test_global_profiler(self):
        p1 = get_profiler()
        p2 = get_profiler()
        assert p1 is p2


# ─── Imports ───
class TestImports:
    def test_all(self):
        from app.observability import (
            Alert,
            AlertingEngine,
            AlertLevel,
            AlertRule,
            Profiler,
            SpanStatus,
            Tracer,
            get_alerting_engine,
            get_profiler,
            get_tracer,
            profile,
            start_span,
        )
        assert all([
            Alert, AlertLevel, AlertRule, AlertingEngine,
            Span, SpanKind, SpanStatus, Tracer,
            ProfileStats, Profiler,
            get_tracer, get_alerting_engine, get_profiler,
            start_span, profile,
        ])
