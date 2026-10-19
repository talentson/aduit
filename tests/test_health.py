"""Tests for app.core.health - HealthChecker logic."""
from __future__ import annotations

from app.core.health import (
    HealthChecker,
    HealthReport,
    ServiceStatus,
    get_health_checker,
    get_uptime_seconds,
    mark_startup_time,
)


class TestServiceStatus:
    def test_to_dict_omits_none(self):
        s = ServiceStatus(name="db", status="ok")
        d = s.to_dict()
        assert d["name"] == "db"
        assert d["status"] == "ok"
        assert "message" not in d
        assert "details" not in d

    def test_to_dict_includes_message(self):
        s = ServiceStatus(name="db", status="error", message="boom")
        d = s.to_dict()
        assert d["message"] == "boom"


class TestHealthReport:
    def test_is_ready_true(self):
        r = HealthReport(
            status="ready",
            services={
                "database": ServiceStatus("database", "ok"),
                "cache": ServiceStatus("cache", "healthy"),
            },
        )
        assert r.is_ready is True

    def test_is_ready_false_when_db_missing(self):
        r = HealthReport(status="ready", services={"cache": ServiceStatus("cache", "healthy")})
        assert r.is_ready is False

    def test_is_ready_false_when_cache_unavailable(self):
        r = HealthReport(
            status="degraded",
            services={
                "database": ServiceStatus("database", "ok"),
                "cache": ServiceStatus("cache", "unavailable"),
            },
        )
        assert r.is_ready is False

    def test_checks_summary(self):
        r = HealthReport(
            status="ready",
            services={
                "database": ServiceStatus("database", "ok"),
                "cache": ServiceStatus("cache", "healthy"),
            },
        )
        assert r.checks_summary() == {"database": "ok", "cache": "healthy"}


class TestHealthCheckerBasic:
    def test_basic_returns_required_fields(self):
        c = HealthChecker(version="7.0.0")
        b = c.basic()
        assert b["status"] == "ok"
        assert b["service"] == "audit-system"
        assert b["version"] == "7.0.0"
        assert "uptime_seconds" in b
        assert "timestamp" in b

    def test_basic_without_container(self):
        c = HealthChecker(container=None, version="1.2.3")
        b = c.basic()
        assert b["version"] == "1.2.3"


class TestHealthCheckerLLM:
    def test_llm_status_without_container(self):
        c = HealthChecker(container=None)
        s = c._check_llm()
        assert s.name == "llm"
        assert s.status in ("unavailable", "ready", "error")


class TestHealthCheckerEmbedding:
    """`_check_embedding()` 的判据必须来自 `vector_store.state()`，不是旗标。

    这里原来写的是 `s.status in ("unavailable", "ready", "initializing", "error")`
    —— 四个值全收，等于没有断言：索引死了（`unavailable`）也从这条测试上绿过去。
    Phase 2 Task 3 起逐项钉死，且把"unavailable 必须是失败"写进断言里。
    """

    class _Store:
        def __init__(self, state):
            self._state = state

        def state(self):
            return dict(self._state)

    class _Container:
        def __init__(self, store):
            self._store = store

        def has(self, name):
            return True

        def vector_store(self):
            return self._store

    def test_no_container_is_unavailable_not_ready(self):
        s = HealthChecker(container=None)._check_embedding()
        assert s.status == "unavailable"
        assert s.details["available"] is False

    def test_broken_index_reports_unavailable(self):
        """旧实现的形状：`_initialized=True` 就报 ready，还去读不存在的 `_backend`。"""
        store = self._Store({
            "available": False,
            "initialized": True,
            "embedding": "chroma-default",
            "count": -1,
            "last_error": "ModuleNotFoundError: No module named 'chromadb'",
        })
        s = HealthChecker(container=self._Container(store))._check_embedding()
        assert s.status == "unavailable", "初始化过但不可用 ≠ ready"
        assert "chromadb" in (s.message or "")
        assert s.details["count"] == -1
        assert s.details["embedding"] == "chroma-default"

    def test_never_initialized_reports_initializing(self):
        store = self._Store({
            "available": False,
            "initialized": False,
            "embedding": "unbuilt:auto",
            "count": -1,
            "last_error": None,
        })
        s = HealthChecker(container=self._Container(store))._check_embedding()
        assert s.status == "initializing"

    def test_healthy_index_reports_ready_with_reality(self):
        store = self._Store({
            "available": True,
            "initialized": True,
            "embedding": "ollama:nomic-embed-text",
            "count": 3524,
            "last_error": None,
        })
        s = HealthChecker(container=self._Container(store))._check_embedding()
        assert s.status == "ready"
        assert s.details == {
            "available": True,
            "embedding": "ollama:nomic-embed-text",
            "count": 3524,
            "last_error": None,
        }

    def test_empty_index_is_ready_not_unavailable(self):
        """空索引与坏索引是两个答案：count=0 且 available=True → ready。"""
        store = self._Store({
            "available": True,
            "initialized": True,
            "embedding": "hash-384",
            "count": 0,
            "last_error": None,
        })
        s = HealthChecker(container=self._Container(store))._check_embedding()
        assert s.status == "ready"
        assert s.details["count"] == 0

    def test_state_read_failure_is_error_not_ready(self):
        class _Boom:
            def state(self):
                raise RuntimeError("state() 读不出来")

        s = HealthChecker(container=self._Container(_Boom()))._check_embedding()
        assert s.status == "error"
        assert s.status != "ready"

    def test_vector_store_check_also_comes_from_state(self):
        store = self._Store({
            "available": False,
            "initialized": True,
            "embedding": "unbuilt:auto",
            "count": -1,
            "last_error": "boom",
        })
        s = HealthChecker(container=self._Container(store))._check_vector_store()
        assert s.status == "unhealthy"
        assert s.details["embedding"] == "unbuilt:auto"



class TestUptime:
    def test_mark_and_get_uptime(self):
        mark_startup_time()
        import time
        time.sleep(0.05)
        assert get_uptime_seconds() > 0

    def test_mark_with_custom_time(self):
        import time
        mark_startup_time(time.time() - 100)
        assert get_uptime_seconds() >= 100


class TestFactory:
    def test_get_health_checker_default(self):
        c = get_health_checker()
        assert isinstance(c, HealthChecker)

    def test_get_health_checker_with_container_override(self):
        c = get_health_checker(container=None, version="9.9.9")
        b = c.basic()
        assert b["version"] == "9.9.9"
