import pytest

from app.engine.monitoring import KnowledgeMonitor, ComponentStatus


class TestComponentStatus:
    def test_init(self):
        cs = ComponentStatus("test")
        assert cs.name == "test"
        assert cs.healthy is False
        assert cs.request_count == 0
        assert cs.success_count == 0

    def test_record_success(self):
        cs = ComponentStatus("test")
        cs.record_success(100.5)
        assert cs.success_count == 1
        assert cs.request_count == 1
        assert cs.healthy is True
        assert cs.last_latency_ms == 100.5

    def test_record_error(self):
        cs = ComponentStatus("test")
        cs.record_error(Exception("test error"))
        assert cs.error_count == 1
        assert cs.request_count == 1
        assert "test error" in cs.last_error

    def test_success_rate(self):
        cs = ComponentStatus("test")
        assert cs.success_rate == 1.0
        cs.record_success(50)
        assert cs.success_rate == 1.0
        cs.record_error(Exception("fail"))
        assert cs.success_rate == 0.5

    def test_latency_average(self):
        cs = ComponentStatus("test")
        cs.record_success(100)
        cs.record_success(200)
        assert 100 < cs.avg_latency_ms < 200


class TestKnowledgeMonitor:
    def test_init(self):
        monitor = KnowledgeMonitor()
        assert len(monitor.components) == 4
        assert "sqlite" in monitor.components
        assert "faiss_index" in monitor.components
        assert "embedding_model" in monitor.components
        assert "importer" in monitor.components

    def test_record_request_success(self):
        monitor = KnowledgeMonitor()
        monitor.record_request("sqlite", True, 10.5)
        assert monitor.components["sqlite"].success_count == 1

    def test_record_request_error(self):
        monitor = KnowledgeMonitor()
        monitor.record_request("faiss_index", False, 0, Exception("timeout"))
        assert monitor.components["faiss_index"].error_count == 1

    def test_get_health_status(self):
        monitor = KnowledgeMonitor()
        monitor.record_request("sqlite", True, 5.0)
        status = monitor.get_health_status()
        assert "overall" in status
        assert "components" in status
        assert "sqlite" in status["components"]

    def test_get_metrics_report(self):
        monitor = KnowledgeMonitor()
        report = monitor.get_metrics_report()
        assert "components" in report
        assert "generated_at" in report

    def test_get_performance_summary(self):
        monitor = KnowledgeMonitor()
        monitor.record_request("sqlite", True, 10.0)
        summary = monitor.get_performance_summary()
        assert "components" in summary
        comp = summary["components"]["sqlite"]
        assert comp["avg_latency_ms"] == 10.0
