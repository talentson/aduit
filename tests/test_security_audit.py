"""Tests for Security Audit - Batch 9 (Round 89)."""
from __future__ import annotations

import tempfile
from pathlib import Path

from app.security import (
    AuditEvent,
    AuditEventType,
    AuditLogger,
    AuditSeverity,
    CallbackSink,
    InMemorySink,
    JsonFileSink,
    filter_events,
    verify_hash_chain,
)


class TestAuditEvent:
    def test_default_fields(self):
        ev = AuditEvent(event_type=AuditEventType.LOGIN_SUCCESS)
        assert ev.event_id
        assert ev.timestamp > 0
        assert ev.action == "login_success"
        assert "iso_time" in ev.metadata

    def test_compute_hash_stable(self):
        ev = AuditEvent(
            event_type=AuditEventType.LOGIN_SUCCESS,
            actor_id="u1",
        )
        h1 = ev.compute_hash("secret")
        h2 = ev.compute_hash("secret")
        assert h1 == h2
        assert len(h1) == 64

    def test_compute_hash_secret_changes(self):
        ev = AuditEvent(event_type=AuditEventType.LOGIN_SUCCESS)
        h1 = ev.compute_hash("a")
        h2 = ev.compute_hash("b")
        assert h1 != h2

    def test_to_dict(self):
        ev = AuditEvent(event_type=AuditEventType.LOGIN_FAILED, severity=AuditSeverity.WARNING)
        d = ev.to_dict()
        assert d["event_type"] == "login_failed"
        assert d["severity"] == "warning"


class TestInMemorySink:
    def test_write_and_iter(self):
        sink = InMemorySink()
        for i in range(5):
            sink.write(AuditEvent(event_type=AuditEventType.SYSTEM_EVENT, actor_id=f"u{i}"))
        assert len(sink) == 5
        actors = [e.actor_id for e in sink]
        assert actors == ["u0", "u1", "u2", "u3", "u4"]

    def test_max_size(self):
        sink = InMemorySink(max_size=3)
        for _i in range(10):
            sink.write(AuditEvent(event_type=AuditEventType.SYSTEM_EVENT))
        assert len(sink) == 3


class TestJsonFileSink:
    def test_write_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            sink = JsonFileSink(path)
            try:
                sink.write(AuditEvent(event_type=AuditEventType.LOGIN_SUCCESS, actor_id="alice"))
                sink.write(AuditEvent(event_type=AuditEventType.LOGIN_FAILED, actor_id="bob"))
                sink.flush()
                content = path.read_text(encoding="utf-8")
                assert "alice" in content
                assert "bob" in content
                lines = content.strip().split("\n")
                assert len(lines) == 2
            finally:
                sink.close()

    def test_creates_parent_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "dir" / "audit.jsonl"
            sink = JsonFileSink(path)
            try:
                sink.write(AuditEvent(event_type=AuditEventType.SYSTEM_EVENT))
                assert path.exists()
            finally:
                sink.close()


class TestCallbackSink:
    def test_callback_called(self):
        received = []

        def cb(ev: AuditEvent) -> None:
            received.append(ev)

        sink = CallbackSink(cb)
        sink.write(AuditEvent(event_type=AuditEventType.LOGIN_SUCCESS))
        assert len(received) == 1

    def test_callback_exception_silent(self):
        def bad_cb(ev: AuditEvent) -> None:
            raise RuntimeError("oops")

        sink = CallbackSink(bad_cb)
        # 不应抛出
        sink.write(AuditEvent(event_type=AuditEventType.LOGIN_SUCCESS))


class TestAuditLogger:
    def test_basic_log(self):
        logger = AuditLogger(sinks=[InMemorySink()])
        ev = logger.log(
            AuditEventType.LOGIN_SUCCESS,
            actor_id="u1",
            outcome="success",
        )
        assert ev.event_id
        assert logger.total == 1

    def test_min_severity_filter(self):
        sink = InMemorySink()
        logger = AuditLogger(sinks=[sink], min_severity=AuditSeverity.WARNING)
        logger.log(AuditEventType.LOGIN_SUCCESS, severity=AuditSeverity.INFO)
        logger.log(AuditEventType.LOGIN_FAILED, severity=AuditSeverity.WARNING)
        assert len(sink) == 1
        assert next(iter(sink)).event_type == AuditEventType.LOGIN_FAILED

    def test_hash_chain(self):
        logger = AuditLogger(sinks=[InMemorySink()], secret="topsecret")
        ev1 = logger.log(AuditEventType.LOGIN_SUCCESS, actor_id="u1")
        ev2 = logger.log(AuditEventType.LOGIN_FAILED, actor_id="u2")
        assert ev1.hash != ""
        assert ev2.hash != ""
        assert ev2.prev_hash == ev1.hash
        # 验证
        ok, bad = verify_hash_chain([ev1, ev2], secret="topsecret")
        assert ok
        assert bad == []

    def test_hash_chain_tampered(self):
        logger = AuditLogger(sinks=[InMemorySink()], secret="s")
        ev1 = logger.log(AuditEventType.LOGIN_SUCCESS)
        ev2 = logger.log(AuditEventType.LOGIN_FAILED)
        # 篡改 ev1 的 actor_id
        ev1.actor_id = "attacker"
        ok, bad = verify_hash_chain([ev1, ev2], secret="s")
        assert not ok
        assert ev1.event_id in bad

    def test_string_event_type(self):
        sink = InMemorySink()
        logger = AuditLogger(sinks=[sink])
        logger.log("login_success", actor_id="u1")
        ev = next(iter(sink))
        assert ev.event_type == AuditEventType.LOGIN_SUCCESS

    def test_convenience_methods(self):
        sink = InMemorySink()
        logger = AuditLogger(sinks=[sink])
        logger.login_success(actor_id="u1")
        logger.login_failed(actor_id="u2")
        logger.authz_failed(actor_id="u3")
        logger.sensitive_access(actor_id="u1", target_id="r1")
        logger.injection_attempt(ip_address="1.2.3.4")
        logger.rate_limited(ip_address="1.2.3.4")
        logger.secret_detected(target_id="repo1")
        assert len(sink) == 7

    def test_default_singleton(self):
        a = AuditLogger.default()
        b = AuditLogger.default()
        assert a is b

    def test_multiple_sinks(self):
        received = []

        def cb(ev):
            received.append(ev)

        logger = AuditLogger(
            sinks=[InMemorySink(max_size=100), CallbackSink(cb)],
        )
        logger.log(AuditEventType.LOGIN_SUCCESS, actor_id="u1")
        # 两个 sink 都收到
        assert len(received) == 1


class TestFilter:
    def _setup(self) -> list[AuditEvent]:
        return [
            AuditEvent(event_type=AuditEventType.LOGIN_SUCCESS, actor_id="alice", timestamp=100),
            AuditEvent(event_type=AuditEventType.LOGIN_FAILED, actor_id="bob", severity=AuditSeverity.WARNING, timestamp=200),
            AuditEvent(event_type=AuditEventType.AUTHZ_FAILED, actor_id="alice", severity=AuditSeverity.WARNING, timestamp=300),
        ]

    def test_filter_by_type(self):
        evs = filter_events(self._setup(), event_type=AuditEventType.LOGIN_SUCCESS)
        assert len(evs) == 1

    def test_filter_by_actor(self):
        evs = filter_events(self._setup(), actor_id="alice")
        assert len(evs) == 2

    def test_filter_by_severity(self):
        evs = filter_events(self._setup(), min_severity=AuditSeverity.WARNING)
        assert len(evs) == 2

    def test_filter_by_time_range(self):
        evs = filter_events(self._setup(), since_ts=150, until_ts=250)
        assert len(evs) == 1
        assert evs[0].actor_id == "bob"


class TestImports:
    def test_all(self):
        from app.security import (
            AuditEvent,
            AuditEventType,
            AuditLogger,
            AuditSeverity,
            AuditSink,
            CallbackSink,
            InMemorySink,
            JsonFileSink,
            filter_events,
            verify_hash_chain,
        )
        assert all([
            AuditEvent, AuditEventType, AuditLogger, AuditSeverity,
            AuditSink, CallbackSink, InMemorySink, JsonFileSink,
            filter_events, verify_hash_chain,
        ])
