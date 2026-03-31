"""
External Service Manager
Responsible for checking, starting, and managing external dependency services (Ollama, Redis, etc.)
Supports auto-start, health checks, and fallback mechanisms
"""

import platform
import subprocess
import time
from typing import Any, Callable, Dict, Optional

import requests

from app.core.logger import logger


class ServiceStatus:
    """Service status enum"""

    RUNNING = "running"
    STOPPED = "stopped"
    STARTING = "starting"
    ERROR = "error"
    UNKNOWN = "unknown"


class ServiceInfo:
    """Service information"""

    def __init__(
        self,
        name: str,
        check_func: Callable,
        start_func: Optional[Callable] = None,
        stop_func: Optional[Callable] = None,
        required: bool = False,
        auto_start: bool = True,
        fallback: Optional[str] = None,
    ):
        self.name = name
        self.check_func = check_func
        self.start_func = start_func
        self.stop_func = stop_func
        self.required = required
        self.auto_start = auto_start
        self.fallback = fallback
        self.status = ServiceStatus.UNKNOWN
        self.error_message = ""


class ServiceManager:
    """External service manager"""

    def __init__(self):
        self.services: Dict[str, ServiceInfo] = {}
        self._register_default_services()

    def _register_default_services(self):
        """Register default services"""
        import os

        # Ollama service
        ollama_auto_start = (
            os.environ.get("OLLAMA_AUTO_START", "true").lower() == "true"
        )
        self.register_service(
            ServiceInfo(
                name="ollama",
                check_func=self._check_ollama,
                start_func=self._start_ollama,
                stop_func=self._stop_ollama,
                required=False,  # Not required, has fallback
                auto_start=ollama_auto_start,
                fallback="mock_llm",
            )
        )

        # Redis service
        redis_auto_start = os.environ.get("REDIS_AUTO_START", "false").lower() == "true"
        self.register_service(
            ServiceInfo(
                name="redis",
                check_func=self._check_redis,
                start_func=self._start_redis,
                stop_func=self._stop_redis,
                required=False,  # Not required, has fallback
                auto_start=redis_auto_start,
                fallback="local_cache",
            )
        )

    def register_service(self, service: ServiceInfo):
        """Register service"""
        self.services[service.name] = service
        logger.debug(f"Service registered: {service.name}")

    def _check_ollama(self) -> bool:
        """Check Ollama service status"""
        try:
            import os

            ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
            response = requests.get(f"{ollama_host}/api/tags", timeout=2)
            if response.status_code == 200:
                models = response.json().get("models", [])
                if models:
                    model_names = [m.get("name", "") for m in models]
                    logger.info(
                        f"Ollama service running, available models: {', '.join(model_names)}"
                    )
                else:
                    logger.warning("Ollama service running, but no models installed")
                return True
        except requests.exceptions.ConnectionError:
            logger.debug("Ollama service not running")
        except Exception as e:
            logger.debug(f"Ollama check failed: {e}")
        return False

    def _start_ollama(self) -> bool:
        """Start Ollama service"""
        try:
            logger.info("Starting Ollama service...")

            if platform.system() == "Windows":
                subprocess.Popen(
                    ["ollama", "serve"],
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                subprocess.Popen(
                    ["ollama", "serve"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

            for i in range(15):
                time.sleep(1)
                if self._check_ollama():
                    logger.info("Ollama service started successfully")
                    return True

            logger.warning("Ollama service startup timeout")
            return False

        except FileNotFoundError:
            logger.warning("Ollama not installed, visit https://ollama.com to download")
            return False
        except Exception as e:
            logger.error(f"Ollama service startup failed: {e}")
            return False

    def _stop_ollama(self) -> bool:
        """Stop Ollama service"""
        try:
            if platform.system() == "Windows":
                subprocess.run(
                    ["taskkill", "/F", "/IM", "ollama.exe"],
                    capture_output=True,
                    timeout=5,
                )
            else:
                subprocess.run(["pkill", "ollama"], capture_output=True, timeout=5)
            logger.info("Ollama service stopped")
            return True
        except Exception as e:
            logger.error(f"Ollama service stop failed: {e}")
            return False

    def _check_redis(self) -> bool:
        """Check Redis service status"""
        try:
            result = subprocess.run(
                ["redis-cli", "ping"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            if result.returncode == 0 and "PONG" in result.stdout:
                logger.info("Redis service running")
                return True
        except FileNotFoundError:
            logger.debug("Redis not installed")
        except Exception as e:
            logger.debug(f"Redis check failed: {e}")
        return False

    def _start_redis(self) -> bool:
        """Start Redis service"""
        try:
            logger.info("Starting Redis service...")

            if platform.system() == "Windows":
                subprocess.Popen(
                    ["redis-server"],
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                subprocess.Popen(
                    ["redis-server"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

            for i in range(10):
                time.sleep(1)
                if self._check_redis():
                    logger.info("Redis service started successfully")
                    return True

            logger.warning("Redis service startup timeout")
            return False

        except FileNotFoundError:
            logger.warning("Redis not installed")
            return False
        except Exception as e:
            logger.error(f"Redis service startup failed: {e}")
            return False

    def _stop_redis(self) -> bool:
        """Stop Redis service"""
        try:
            subprocess.run(
                ["redis-cli", "shutdown"],
                capture_output=True,
                timeout=5,
            )
            logger.info("Redis service stopped")
            return True
        except Exception as e:
            logger.error(f"Redis service stop failed: {e}")
            return False

    def check_service(self, service_name: str) -> bool:
        """Check single service status"""
        if service_name not in self.services:
            logger.error(f"Unknown service: {service_name}")
            return False

        service = self.services[service_name]
        is_running = service.check_func()
        service.status = ServiceStatus.RUNNING if is_running else ServiceStatus.STOPPED
        return is_running

    def start_service(self, service_name: str) -> bool:
        """Start single service"""
        if service_name not in self.services:
            logger.error(f"Unknown service: {service_name}")
            return False

        service = self.services[service_name]

        if self.check_service(service_name):
            logger.info(f"Service {service_name} already running")
            return True

        if not service.auto_start:
            logger.info(f"Service {service_name} not configured for auto-start")
            return False

        if service.start_func:
            service.status = ServiceStatus.STARTING
            success = service.start_func()
            service.status = ServiceStatus.RUNNING if success else ServiceStatus.ERROR
            return success
        else:
            logger.warning(f"Service {service_name} has no start function")
            return False

    def stop_service(self, service_name: str) -> bool:
        """Stop single service"""
        if service_name not in self.services:
            logger.error(f"Unknown service: {service_name}")
            return False

        service = self.services[service_name]

        if service.stop_func:
            success = service.stop_func()
            service.status = ServiceStatus.STOPPED if success else ServiceStatus.ERROR
            return success
        else:
            logger.warning(f"Service {service_name} has no stop function")
            return False

    def check_all_services(self) -> Dict[str, bool]:
        """Check all services status"""
        results = {}
        for service_name in self.services:
            results[service_name] = self.check_service(service_name)
        return results

    def start_all_services(self) -> Dict[str, Any]:
        """Start all services (based on configuration)"""
        results = {}

        for service_name, service in self.services.items():
            if self.check_service(service_name):
                results[service_name] = {
                    "status": "already_running",
                    "success": True,
                }
                continue

            if service.auto_start:
                success = self.start_service(service_name)
                results[service_name] = {
                    "status": "started" if success else "failed",
                    "success": success,
                    "fallback": service.fallback if not success else None,
                }
            else:
                results[service_name] = {
                    "status": "skipped",
                    "success": False,
                    "fallback": service.fallback,
                }

        return results

    def stop_all_services(self) -> Dict[str, bool]:
        """Stop all services"""
        results = {}
        for service_name in self.services:
            results[service_name] = self.stop_service(service_name)
        return results

    def get_service_status(self, service_name: str) -> str:
        """Get service status"""
        if service_name in self.services:
            return self.services[service_name].status
        return ServiceStatus.UNKNOWN

    def get_all_status(self) -> Dict[str, str]:
        """Get all services status"""
        return {name: service.status for name, service in self.services.items()}


# Global service manager instance
service_manager = ServiceManager()


def check_and_start_services() -> Dict[str, Any]:
    """Check and start all services (called by bootstrap)"""
    logger.info("Checking external services...")

    status = service_manager.check_all_services()

    results = service_manager.start_all_services()

    for service_name, result in results.items():
        if result["success"]:
            logger.info(f"Service {service_name}: {result['status']}")
        else:
            fallback = result.get("fallback")
            if fallback:
                logger.warning(
                    f"Service {service_name}: {result['status']}, using fallback: {fallback}"
                )
            else:
                logger.warning(f"Service {service_name}: {result['status']}")

    return results
