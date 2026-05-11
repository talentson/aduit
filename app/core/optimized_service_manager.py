"""
Optimized External Service Manager
Implements non-blocking health checks, parallel startup, and lazy service verification
"""

import platform
import subprocess
import time
import threading
from concurrent.futures import ThreadPoolExecutor, Future
from typing import Any, Callable, Dict, Optional

from app.core.logger import logger
from app.core.settings import settings


class ServiceStatus:
    RUNNING = "running"
    STOPPED = "stopped"
    STARTING = "starting"
    ERROR = "error"
    UNKNOWN = "unknown"


class ServiceInfo:
    def __init__(
        self,
        name: str,
        check_func: Callable,
        start_func: Optional[Callable] = None,
        stop_func: Optional[Callable] = None,
        required: bool = False,
        auto_start: bool = True,
        fallback: Optional[str] = None,
        timeout: float = 5.0,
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
        self.timeout = timeout


class OptimizedServiceManager:
    """Optimized service manager with parallel checks and non-blocking startup"""

    def __init__(self):
        self.services: Dict[str, ServiceInfo] = {}
        self._register_default_services()

    def _register_default_services(self):
        import os

        ollama_auto_start = settings.OLLAMA_AUTO_START
        self.register_service(
            ServiceInfo(
                name="ollama",
                check_func=self._check_ollama,
                start_func=self._start_ollama,
                stop_func=self._stop_ollama,
                required=False,
                auto_start=ollama_auto_start,
                fallback="mock_llm",
                timeout=3.0,
            )
        )

        redis_auto_start = settings.REDIS_AUTO_START
        self.register_service(
            ServiceInfo(
                name="redis",
                check_func=self._check_redis,
                start_func=self._start_redis,
                stop_func=self._stop_redis,
                required=False,
                auto_start=redis_auto_start,
                fallback="local_cache",
                timeout=2.0,
            )
        )

    def register_service(self, service: ServiceInfo):
        self.services[service.name] = service

    def _check_ollama(self) -> bool:
        try:
            import requests
            import os
            ollama_host = settings.OLLAMA_HOST
            response = requests.get(f"{ollama_host}/api/tags", timeout=2)
            if response.status_code == 200:
                models = response.json().get("models", [])
                if models:
                    model_names = [m.get("name", "") for m in models]
                    logger.debug(f"Ollama running, models: {', '.join(model_names)}")
                return True
        except Exception as exc:
            logger.warning(f"[core.optimized_service_manager] Unhandled Exception: {exc}", exc_info=True)
            pass
        return False

    def _start_ollama(self) -> bool:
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
            for i in range(10):
                time.sleep(1)
                if self._check_ollama():
                    logger.info("Ollama started successfully")
                    return True
            logger.warning("Ollama startup timeout")
            return False
        except FileNotFoundError:
            logger.warning("Ollama not installed")
            return False
        except Exception as e:
            logger.error(f"Ollama startup failed: {e}")
            return False

    def _stop_ollama(self) -> bool:
        try:
            if platform.system() == "Windows":
                subprocess.run(
                    ["taskkill", "/F", "/IM", "ollama.exe"],
                    capture_output=True,
                    timeout=5,
                )
            else:
                subprocess.run(["pkill", "ollama"], capture_output=True, timeout=5)
            logger.info("Ollama stopped")
            return True
        except Exception as e:
            logger.error(f"Ollama stop failed: {e}")
            return False

    def _check_redis(self) -> bool:
        try:
            result = subprocess.run(
                ["redis-cli", "ping"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            if result.returncode == 0 and "PONG" in result.stdout:
                return True
        except Exception as exc:
            logger.warning(f"[core.optimized_service_manager] Unhandled Exception: {exc}", exc_info=True)
            pass
        return False

    def _start_redis(self) -> bool:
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
            for i in range(5):
                time.sleep(1)
                if self._check_redis():
                    logger.info("Redis started successfully")
                    return True
            logger.warning("Redis startup timeout")
            return False
        except FileNotFoundError:
            logger.warning("Redis not installed")
            return False
        except Exception as e:
            logger.error(f"Redis startup failed: {e}")
            return False

    def _stop_redis(self) -> bool:
        try:
            subprocess.run(
                ["redis-cli", "shutdown"],
                capture_output=True,
                timeout=5,
            )
            logger.info("Redis stopped")
            return True
        except Exception as e:
            logger.error(f"Redis stop failed: {e}")
            return False

    def check_all_parallel(self, timeout: float = 5.0) -> Dict[str, Any]:
        """Check all services in parallel with timeout"""
        results = {}
        with ThreadPoolExecutor(max_workers=len(self.services)) as executor:
            futures: Dict[str, Future] = {}
            for name, service in self.services.items():
                futures[name] = executor.submit(self._check_single_with_timeout, service, timeout)
            
            for name, future in futures.items():
                try:
                    is_running = future.result(timeout=timeout + 1)
                    self.services[name].status = ServiceStatus.RUNNING if is_running else ServiceStatus.STOPPED
                    results[name] = {
                        "status": self.services[name].status,
                        "running": is_running,
                    }
                except Exception as e:
                    self.services[name].status = ServiceStatus.ERROR
                    self.services[name].error_message = str(e)
                    results[name] = {
                        "status": ServiceStatus.ERROR,
                        "running": False,
                        "error": str(e),
                    }
        return results

    def _check_single_with_timeout(self, service: ServiceInfo, timeout: float) -> bool:
        """Check single service with timeout"""
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as exec:
            future = exec.submit(service.check_func)
            try:
                return future.result(timeout=timeout)
            except concurrent.futures.TimeoutError:
                logger.warning(f"Service check timeout: {service.name}")
                return False

    def start_non_blocking(self) -> Dict[str, Any]:
        """Start services without blocking - uses fallback immediately if needed"""
        results = {}

        for name, service in self.services.items():
            if service.status == ServiceStatus.RUNNING:
                results[name] = {"status": "already_running", "success": True}
                continue

            if not service.auto_start:
                results[name] = {"status": "skipped", "success": False, "fallback": service.fallback}
                continue

            results[name] = {"status": "starting_background", "success": False, "fallback": service.fallback}

            if service.start_func:
                import threading
from app.core.logger import logger
# logger migrated to app.core.logger
                def start_in_background(svc: ServiceInfo):
                    success = svc.start_func()
                    svc.status = ServiceStatus.RUNNING if success else ServiceStatus.ERROR
                    if success:
                        logger.info(f"Background service {svc.name} started successfully")
                    else:
                        logger.warning(f"Background service {svc.name} failed, using fallback: {svc.fallback}")

                thread = threading.Thread(target=start_in_background, args=(service,), daemon=True)
                thread.start()
                logger.info(f"Started {service.name} in background")

        return results

    def stop_all_services(self) -> Dict[str, bool]:
        """Stop all services"""
        results = {}
        for name in self.services:
            results[name] = self.stop_service(name)
        return results

    def stop_service(self, name: str) -> bool:
        """Stop single service"""
        if name not in self.services:
            return False
        service = self.services[name]
        if service.stop_func:
            try:
                return service.stop_func()
            except Exception as e:
                logger.error(f"Stop {name} failed: {e}")
                return False
        return False

    def get_status(self) -> Dict[str, Any]:
        """Get all services status"""
        return {
            name: {
                "status": service.status,
                "required": service.required,
                "fallback": service.fallback,
                "error": service.error_message,
            }
            for name, service in self.services.items()
        }


optimized_service_manager = OptimizedServiceManager()


def check_and_start_services_optimized() -> Dict[str, Any]:
    """Optimized service check and start - non-blocking"""
    logger.info("Checking external services (non-blocking)...")

    check_results = optimized_service_manager.check_all_parallel(timeout=5.0)

    for name, result in check_results.items():
        if result["running"]:
            logger.info(f"Service {name}: running")
        else:
            logger.debug(f"Service {name}: not running (will use fallback)")

    start_results = optimized_service_manager.start_non_blocking()

    combined = {"checks": check_results, "starts": start_results}
    return combined
