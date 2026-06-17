"""Tests for app.core.health - HealthChecker logic."""
from __future__ import annotations

import pytest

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
    def test_embedding_status_without_container(self):
        c = HealthChecker(container=None)
        s = c._check_embedding()
        assert s.name == "embedding"
        assert s.status in ("unavailable", "ready", "initializing", "error")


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
