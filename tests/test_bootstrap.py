"""
Tests for optimized_bootstrap consolidation:
initialize_system_optimized, get_monitoring_data, shutdown_system_optimized,
get_startup_performance_report.

All external dependencies are mocked at their source modules
(since optimized_bootstrap uses local imports inside function bodies).
"""

import pytest
from unittest.mock import MagicMock, patch


# ── Patch targets (source modules, not optimized_bootstrap) ──

STARTUP_OPTIMIZER = "app.core.startup_optimizer.startup_optimizer"
SETTINGS = "app.core.settings.settings"
SERVICE_REGISTRY = "app.core.registry.service_registry"
HEALTH_MONITOR = "app.core.health.system_health_monitor"
SYSTEM_MONITOR = "app.services.system_monitor.system_monitor"
ENHANCED_AI = "app.ai.enhanced_ai_learning.enhanced_ai_learning"


class TestInitializeSystemOptimized:
    """Tests for initialize_system_optimized()"""

    @pytest.fixture(autouse=True)
    def _patch_env(self):
        """Prevent PRELOAD_MODELS_ON_STARTUP from spawning threads"""
        with patch.dict("os.environ", {"PRELOAD_MODELS_ON_STARTUP": "false"}, clear=False):
            yield

    @patch(STARTUP_OPTIMIZER)
    @patch(SETTINGS)
    def test_returns_success_structure(self, mock_settings, mock_optimizer):
        """Happy path: returns expected dict keys"""
        mock_optimizer.load_critical.return_value = {"critical": "ok"}
        mock_optimizer.load_high_parallel.return_value = {"high": "ok"}
        mock_optimizer.start_background_loading.return_value = ["external_services", "database_init"]
        mock_optimizer.start_time = 10.0

        from app.core.optimized_bootstrap import initialize_system_optimized

        result = initialize_system_optimized()

        assert result["status"] == "success"
        assert "phases" in result
        assert "total_time" in result
        assert result["optimized"] is True
        assert result["phases"]["critical"] == {"critical": "ok"}
        assert result["phases"]["high_priority"] == {"high": "ok"}
        assert result["phases"]["background_modules"] == ["external_services", "database_init"]

    @patch(STARTUP_OPTIMIZER)
    @patch(SETTINGS)
    def test_degraded_on_critical_failure(self, mock_settings, mock_optimizer):
        """When startup_optimizer raises during phase 1, status is 'degraded'"""
        mock_optimizer.load_critical.side_effect = RuntimeError("everything broke")

        from app.core.optimized_bootstrap import initialize_system_optimized

        result = initialize_system_optimized()
        assert result["status"] == "degraded"
        assert "critical_error" in result["phases"]

    @patch(STARTUP_OPTIMIZER)
    @patch(SETTINGS)
    def test_registers_lazy_proxies(self, mock_settings, mock_optimizer):
        """register_lazy is called for rule_engine and ai_service"""
        mock_optimizer.load_critical.return_value = {}
        mock_optimizer.load_high_parallel.return_value = {}
        mock_optimizer.start_background_loading.return_value = []

        from app.core.optimized_bootstrap import initialize_system_optimized

        initialize_system_optimized()

        assert mock_optimizer.register_lazy.call_count >= 2
        names = [call[0][0] for call in mock_optimizer.register_lazy.call_args_list]
        assert "rule_engine" in names
        assert "ai_service" in names

    @patch(STARTUP_OPTIMIZER)
    @patch(SETTINGS)
    def test_settings_errors_dont_block(self, mock_settings, mock_optimizer):
        """Settings/directory errors are caught and don't stop startup"""
        mock_settings.side_effect = ImportError("settings not available")
        mock_optimizer.load_critical.return_value = {}
        mock_optimizer.load_high_parallel.return_value = {}
        mock_optimizer.start_background_loading.return_value = []

        from app.core.optimized_bootstrap import initialize_system_optimized

        result = initialize_system_optimized()
        assert result["status"] == "success"


class TestGetMonitoringData:
    """Tests for get_monitoring_data()"""

    @patch(SERVICE_REGISTRY)
    def test_returns_registry_data(self, mock_registry):
        mock_registry.list_services.return_value = {"llm": {"status": "ready"}}

        from app.core.optimized_bootstrap import get_monitoring_data

        result = get_monitoring_data()
        assert result["registry_services"] == {"llm": {"status": "ready"}}

    @patch(SERVICE_REGISTRY)
    def test_handles_registry_error(self, mock_registry):
        mock_registry.list_services.side_effect = RuntimeError("registry down")

        from app.core.optimized_bootstrap import get_monitoring_data

        result = get_monitoring_data()
        assert "registry_error" in result

    @patch(SERVICE_REGISTRY)
    @patch(STARTUP_OPTIMIZER)
    def test_includes_startup_data(self, mock_optimizer, mock_registry):
        mock_registry.list_services.return_value = {}
        mock_optimizer.get_performance_report.return_value = {"total_startup_time": 0.5}

        from app.core.optimized_bootstrap import get_monitoring_data

        result = get_monitoring_data()
        assert result["startup"]["total_startup_time"] == 0.5


class TestShutdownSystemOptimized:
    """Tests for shutdown_system_optimized()"""

    @patch(STARTUP_OPTIMIZER)
    @patch(HEALTH_MONITOR)
    def test_shutdown_calls_stop_on_service_components(
        self, mock_health, mock_optimizer
    ):
        from app.core.optimized_bootstrap import shutdown_system_optimized

        shutdown_system_optimized()

        mock_optimizer.shutdown.assert_called_once()
        mock_health.stop.assert_called_once()

    @patch(STARTUP_OPTIMIZER)
    @patch(HEALTH_MONITOR)
    def test_shutdown_tolerates_component_failures(self, mock_health, mock_optimizer):
        """Each stop can fail independently; shutdown still completes"""
        mock_optimizer.shutdown.side_effect = RuntimeError("optimizer fail")
        mock_health.stop.side_effect = RuntimeError("health fail")

        from app.core.optimized_bootstrap import shutdown_system_optimized

        shutdown_system_optimized()  # should not raise


class TestGetStartupPerformanceReport:
    """Tests for get_startup_performance_report()"""

    @patch(STARTUP_OPTIMIZER)
    def test_returns_report(self, mock_optimizer):
        mock_optimizer.get_performance_report.return_value = {"total_startup_time": 1.23}

        from app.core.optimized_bootstrap import get_startup_performance_report

        result = get_startup_performance_report()
        assert result == {"total_startup_time": 1.23}

    @patch(STARTUP_OPTIMIZER)
    def test_returns_error_on_exception(self, mock_optimizer):
        mock_optimizer.get_performance_report.side_effect = ValueError("bad")

        from app.core.optimized_bootstrap import get_startup_performance_report

        result = get_startup_performance_report()
        assert "error" in result
