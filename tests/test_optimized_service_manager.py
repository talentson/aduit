"""
Tests for optimized_service_manager consolidation:
OptimizedServiceManager, check_and_start_services_optimized.

All external calls (subprocess, requests) are mocked.
"""

import pytest
from unittest.mock import MagicMock, patch, PropertyMock


@pytest.fixture(autouse=True)
def _no_env_leak():
    """Ensure OLLAMA_AUTO_START / REDIS_AUTO_START are false for tests"""
    with patch.dict("os.environ", {"OLLAMA_AUTO_START": "false", "REDIS_AUTO_START": "false"}, clear=False):
        yield


class TestServiceRegistration:
    """Tests for service registration"""

    def test_register_service(self):
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceInfo, ServiceStatus

        mgr = OptimizedServiceManager()
        info = ServiceInfo(
            name="test-svc",
            check_func=lambda: True,
        )
        mgr.register_service(info)
        assert mgr.services["test-svc"] is info

    def test_register_defaults_with_ollama_redis(self):
        """Default services are registered"""
        from app.core.optimized_service_manager import OptimizedServiceManager

        mgr = OptimizedServiceManager()
        assert "ollama" in mgr.services
        assert "redis" in mgr.services


class TestServiceStatus:
    """Tests for get_status and status tracking"""

    def test_get_status_returns_summary(self):
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceInfo, ServiceStatus

        mgr = OptimizedServiceManager()
        status = mgr.get_status()
        assert "ollama" in status
        assert "redis" in status
        assert status["ollama"]["status"] == ServiceStatus.UNKNOWN


class TestCheckAllParallel:
    """Tests for check_all_parallel with mocked external checks"""

    @patch("requests.get")
    def test_ollama_running(self, mock_get):
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceStatus

        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = {"models": [{"name": "qwen2.5:8b"}]}

        mgr = OptimizedServiceManager()
        results = mgr.check_all_parallel(timeout=5.0)

        assert results["ollama"]["status"] == ServiceStatus.RUNNING
        assert results["ollama"]["running"] is True

    @patch("requests.get")
    def test_ollama_not_running(self, mock_get):
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceStatus

        mock_get.side_effect = ConnectionError("refused")

        mgr = OptimizedServiceManager()
        results = mgr.check_all_parallel(timeout=5.0)

        assert results["ollama"]["status"] == ServiceStatus.STOPPED
        assert results["ollama"]["running"] is False

    @patch("requests.get")
    def test_ollama_timeout_logged_as_stopped(self, mock_get):
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceStatus

        import requests
        mock_get.side_effect = requests.exceptions.Timeout("timed out")

        mgr = OptimizedServiceManager()
        results = mgr.check_all_parallel(timeout=5.0)

        assert results["ollama"]["running"] is False

    @patch("subprocess.run")
    def test_redis_running(self, mock_run):
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceStatus

        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "PONG"

        mgr = OptimizedServiceManager()
        results = mgr.check_all_parallel(timeout=5.0)

        assert results["redis"]["status"] == ServiceStatus.RUNNING

    @patch("subprocess.run")
    def test_redis_not_running(self, mock_run):
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceStatus

        mock_run.side_effect = FileNotFoundError("redis-cli not found")

        mgr = OptimizedServiceManager()
        results = mgr.check_all_parallel(timeout=5.0)

        assert results["redis"]["running"] is False


class TestCheckAndStartServicesOptimized:
    """Tests for the module-level check_and_start_services_optimized()"""

    @patch("app.core.optimized_service_manager.optimized_service_manager")
    def test_returns_combined_structure(self, mock_mgr):
        mock_mgr.check_all_parallel.return_value = {
            "ollama": {"status": "running", "running": True},
        }
        mock_mgr.start_non_blocking.return_value = {
            "ollama": {"status": "starting_background", "success": False, "fallback": "mock_llm"},
        }

        from app.core.optimized_service_manager import check_and_start_services_optimized

        result = check_and_start_services_optimized()
        assert "checks" in result
        assert "starts" in result
        assert result["checks"]["ollama"]["running"] is True


class TestServiceLifecycle:
    """Tests for start/stop individual services"""

    @patch("subprocess.Popen")
    @patch("app.core.optimized_service_manager.OptimizedServiceManager._check_ollama")
    def test_start_ollama_success(self, mock_check, mock_popen):
        from app.core.optimized_service_manager import OptimizedServiceManager

        mock_check.return_value = True

        mgr = OptimizedServiceManager()
        result = mgr._start_ollama()
        assert result is True

    @patch("subprocess.Popen")
    @patch("app.core.optimized_service_manager.OptimizedServiceManager._check_ollama")
    def test_start_ollama_timeout(self, mock_check, mock_popen):
        from app.core.optimized_service_manager import OptimizedServiceManager

        mock_check.return_value = False  # never starts

        mgr = OptimizedServiceManager()
        result = mgr._start_ollama()
        assert result is False

    @patch("subprocess.Popen")
    @patch("app.core.optimized_service_manager.OptimizedServiceManager._check_ollama")
    def test_ollama_not_installed(self, mock_check, mock_popen):
        from app.core.optimized_service_manager import OptimizedServiceManager

        mock_popen.side_effect = FileNotFoundError("ollama not found")

        mgr = OptimizedServiceManager()
        result = mgr._start_ollama()
        assert result is False

    @patch("subprocess.run")
    def test_stop_ollama_success(self, mock_run):
        from app.core.optimized_service_manager import OptimizedServiceManager

        mock_run.return_value.returncode = 0

        mgr = OptimizedServiceManager()
        result = mgr._stop_ollama()
        assert result is True

    @patch("subprocess.run")
    def test_stop_ollama_failure(self, mock_run):
        from app.core.optimized_service_manager import OptimizedServiceManager

        mock_run.side_effect = RuntimeError("no such process")

        mgr = OptimizedServiceManager()
        result = mgr._stop_ollama()
        assert result is False

    @patch("subprocess.Popen")
    @patch("app.core.optimized_service_manager.OptimizedServiceManager._check_redis")
    def test_start_redis_success(self, mock_check, mock_popen):
        from app.core.optimized_service_manager import OptimizedServiceManager

        mock_check.return_value = True

        mgr = OptimizedServiceManager()
        result = mgr._start_redis()
        assert result is True

    @patch("subprocess.run")
    def test_stop_redis_success(self, mock_run):
        from app.core.optimized_service_manager import OptimizedServiceManager

        mock_run.return_value.returncode = 0

        mgr = OptimizedServiceManager()
        result = mgr._stop_redis()
        assert result is True

    def test_stop_service_not_found(self):
        from app.core.optimized_service_manager import OptimizedServiceManager

        mgr = OptimizedServiceManager()
        result = mgr.stop_service("nonexistent")
        assert result is False

    def test_stop_all_services_returns_dict(self):
        from app.core.optimized_service_manager import OptimizedServiceManager

        mgr = OptimizedServiceManager()
        results = mgr.stop_all_services()
        assert isinstance(results, dict)
        assert "ollama" in results
        assert "redis" in results


class TestStartNonBlocking:
    """Tests for start_non_blocking"""

    @patch("app.core.optimized_service_manager.OptimizedServiceManager._start_ollama")
    def test_skips_auto_start_disabled(self, mock_start):
        from app.core.optimized_service_manager import OptimizedServiceManager

        # REDIS_AUTO_START is already false from the fixture
        mgr = OptimizedServiceManager()
        result = mgr.start_non_blocking()

        assert "ollama" in result
        # auto_start is false, should be skipped
        assert result["ollama"]["status"] == "skipped"

    @patch("app.core.optimized_service_manager.OptimizedServiceManager._start_ollama")
    def test_skips_already_running(self, mock_start):
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceStatus

        mgr = OptimizedServiceManager()
        mgr.services["ollama"].status = ServiceStatus.RUNNING
        mgr.services["ollama"].auto_start = True

        result = mgr.start_non_blocking()
        assert result["ollama"]["status"] == "already_running"


class TestStartNonBlockingWithAutoStart:
    """Runs with OLLAMA_AUTO_START=true to exercise the start path"""

    @patch.dict("os.environ", {"OLLAMA_AUTO_START": "true", "REDIS_AUTO_START": "false"}, clear=False)
    @patch("app.core.optimized_service_manager.OptimizedServiceManager._start_ollama")
    def test_starts_in_background(self, mock_start):
        from app.core.optimized_service_manager import OptimizedServiceManager

        mgr = OptimizedServiceManager()
        result = mgr.start_non_blocking()

        # Should indicate background start was launched
        assert result["ollama"]["status"] == "starting_background"
        assert result["ollama"]["fallback"] == "mock_llm"


class TestCheckSingleWithTimeout:
    """Tests for _check_single_with_timeout"""

    def test_returns_check_result(self):
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceInfo

        mgr = OptimizedServiceManager()
        info = ServiceInfo(name="test", check_func=lambda: True, timeout=1.0)
        result = mgr._check_single_with_timeout(info, timeout=5.0)
        assert result is True

    def test_exception_leaks_from_internal_method(self):
        """_check_single_with_timeout only catches TimeoutError, not general exceptions.
        The caller (check_all_parallel) is responsible for catching."""
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceInfo

        def _fail():
            raise RuntimeError("check failed")

        mgr = OptimizedServiceManager()
        info = ServiceInfo(name="test", check_func=_fail, timeout=1.0)
        with pytest.raises(RuntimeError, match="check failed"):
            mgr._check_single_with_timeout(info, timeout=5.0)

    def test_check_all_parallel_catches_exception(self):
        """check_all_parallel wraps each result and reports ERROR status"""
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceInfo, ServiceStatus

        def _fail():
            raise RuntimeError("check failed")

        mgr = OptimizedServiceManager()
        mgr.services.clear()
        info = ServiceInfo(name="test", check_func=_fail, timeout=1.0)
        mgr.register_service(info)

        results = mgr.check_all_parallel(timeout=5.0)
        assert results["test"]["status"] == ServiceStatus.ERROR
        assert results["test"]["running"] is False
        assert "check failed" in results["test"]["error"]

    def test_returns_false_on_timeout(self):
        import time
        from app.core.optimized_service_manager import OptimizedServiceManager, ServiceInfo

        def _slow():
            time.sleep(10)
            return True

        mgr = OptimizedServiceManager()
        info = ServiceInfo(name="test", check_func=_slow, timeout=0.05)
        result = mgr._check_single_with_timeout(info, timeout=0.01)
        assert result is False


class TestServiceInfo:
    """Tests for ServiceInfo dataclass"""

    def test_default_values(self):
        from app.core.optimized_service_manager import ServiceInfo, ServiceStatus

        info = ServiceInfo(name="test", check_func=lambda: True)
        assert info.name == "test"
        assert info.status == ServiceStatus.UNKNOWN
        assert info.required is False
        assert info.auto_start is True
        assert info.fallback is None
        assert info.error_message == ""
        assert info.timeout == 5.0
