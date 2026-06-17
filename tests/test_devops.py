"""Tests for DevOps - Batch 12 (Round 111-120)."""
from __future__ import annotations

import tempfile
import time
from pathlib import Path

import pytest

from app.infrastructure.devops import (
    Deployment,
    DeploymentRegistry,
    DeploymentStatus,
    FeatureFlag,
    FeatureFlagStore,
    HealthAggregator,
    LogAggregator,
    LogEntry,
    RollbackManager,
    ServiceHealth,
    current_version,
)


class TestDeployment:
    def test_to_dict(self):
        d = Deployment(version="1.0.0", commit_sha="abc123", environment="production")
        out = d.to_dict()
        assert out["version"] == "1.0.0"
        assert out["status"] == "pending"

    def test_finish(self):
        d = Deployment(version="1.0.0", commit_sha="x", environment="staging")
        d.finish(DeploymentStatus.HEALTHY)
        assert d.status == DeploymentStatus.HEALTHY
        assert d.duration_s >= 0


class TestDeploymentRegistry:
    def test_record_and_latest(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg = DeploymentRegistry(storage_path=Path(tmp) / "deploys.json")
            d1 = Deployment(version="1.0.0", commit_sha="a", environment="prod")
            d1.finish(DeploymentStatus.HEALTHY)
            reg.record(d1)
            time.sleep(0.01)  # 确保时间戳不同
            d2 = Deployment(version="1.1.0", commit_sha="b", environment="prod")
            reg.record(d2)
            latest = reg.latest("prod")
            assert latest is not None
            assert latest.version == "1.1.0"

    def test_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg = DeploymentRegistry(storage_path=Path(tmp) / "d.json")
            for i in range(5):
                d = Deployment(version=f"1.{i}.0", commit_sha=str(i), environment="prod")
                reg.record(d)
            hist = reg.history("prod", limit=3)
            assert len(hist) == 3

    def test_previous_successful(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg = DeploymentRegistry(storage_path=Path(tmp) / "d.json")
            d1 = Deployment(version="1.0.0", commit_sha="a", environment="prod")
            d1.finish(DeploymentStatus.HEALTHY)
            reg.record(d1)
            d2 = Deployment(version="1.1.0", commit_sha="b", environment="prod")
            d2.finish(DeploymentStatus.FAILED)
            reg.record(d2)
            prev = reg.previous_successful("prod")
            assert prev is not None
            assert prev.version == "1.0.0"


class TestHealthAggregator:
    def test_all_healthy(self):
        agg = HealthAggregator()
        agg.report(ServiceHealth(name="api", healthy=True, latency_ms=10))
        agg.report(ServiceHealth(name="db", healthy=True, latency_ms=5))
        assert agg.all_healthy()
        s = agg.summary()
        assert s["status"] == "healthy"
        assert s["total"] == 2

    def test_degraded(self):
        agg = HealthAggregator()
        agg.report(ServiceHealth(name="api", healthy=True, latency_ms=10))
        agg.report(ServiceHealth(name="db", healthy=False, message="connection refused"))
        assert not agg.all_healthy()
        s = agg.summary()
        assert s["status"] == "degraded"


class TestRollback:
    def test_plan_to_specific_version(self):
        rm = RollbackManager()
        plan = rm.plan("1.2.0", "prod", target_version="1.1.0")
        assert plan.target_version == "1.1.0"
        assert plan.current_version == "1.2.0"
        assert len(plan.steps) > 0

    def test_plan_to_previous_successful(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg = DeploymentRegistry(storage_path=Path(tmp) / "d.json")
            d = Deployment(version="1.0.0", commit_sha="a", environment="prod")
            d.finish(DeploymentStatus.HEALTHY)
            reg.record(d)
            rm = RollbackManager(registry=reg)
            plan = rm.plan("1.1.0", "prod")
            assert plan.target_version == "1.0.0"

    def test_plan_no_history(self):
        rm = RollbackManager()
        with pytest.raises(ValueError):
            rm.plan("1.0.0", "prod")

    def test_execute_dry_run(self):
        rm = RollbackManager()
        plan = rm.plan("1.1.0", "prod", target_version="1.0.0")
        assert rm.execute(plan) is True
        assert len(rm.history()) == 1


class TestFeatureFlag:
    def test_disabled(self):
        flag = FeatureFlag("new_ui", enabled=False)
        assert not flag.allow(user_id="alice")

    def test_full_rollout(self):
        flag = FeatureFlag("new_ui", enabled=True, rollout_pct=100)
        for i in range(20):
            assert flag.allow(user_id=f"u{i}")

    def test_partial_rollout(self):
        flag = FeatureFlag("new_ui", enabled=True, rollout_pct=50)
        hits = sum(1 for i in range(200) if flag.allow(user_id=f"u{i}"))
        # 期望 100 左右,允许 ±30 误差
        assert 70 <= hits <= 130

    def test_whitelist(self):
        flag = FeatureFlag("new_ui", enabled=True, rollout_pct=0)
        flag.add_to_whitelist("vip1")
        assert flag.allow(user_id="vip1")
        assert not flag.allow(user_id="normal")

    def test_blacklist_overrides(self):
        flag = FeatureFlag("new_ui", enabled=True, rollout_pct=100)
        flag.add_to_blacklist("blocked")
        assert not flag.allow(user_id="blocked")
        assert flag.allow(user_id="other")

    def test_environment_override(self):
        flag = FeatureFlag("new_ui", enabled=True, rollout_pct=0)
        flag.set_environment("staging", True)
        assert not flag.allow(user_id="u1", environment="production")
        assert flag.allow(user_id="u1", environment="staging")


class TestFeatureFlagStore:
    def test_register_and_check(self):
        store = FeatureFlagStore()
        store.register(FeatureFlag("x", enabled=True, rollout_pct=100))
        assert store.is_enabled("x")
        assert not store.is_enabled("nonexistent")


class TestLogAggregator:
    def test_add_and_query(self):
        agg = LogAggregator()
        agg.add(LogEntry(level="INFO", service="api", message="ok"))
        agg.add(LogEntry(level="ERROR", service="db", message="connection lost"))
        agg.add(LogEntry(level="INFO", service="api", message="login"))
        assert len(agg.query()) == 3
        assert len(agg.query(level="INFO")) == 2
        assert len(agg.query(service="db")) == 1
        assert len(agg.query(keyword="login")) == 1

    def test_stats(self):
        agg = LogAggregator()
        for i in range(3):
            agg.add(LogEntry(level="INFO", service="api", message=f"m{i}"))
        agg.add(LogEntry(level="ERROR", service="api", message="bad"))
        s = agg.stats()
        assert s["api"]["INFO"] == 3
        assert s["api"]["ERROR"] == 1


class TestUtils:
    def test_current_version(self):
        v = current_version()
        # 不为空
        assert isinstance(v, str)
        assert len(v) > 0
