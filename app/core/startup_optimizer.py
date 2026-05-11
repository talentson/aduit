"""
Optimized Startup Manager
Implements lazy loading, parallel initialization, and performance tracking for fast startup
"""

import asyncio
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, Future
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from app.core.logger import logger


class LoadPriority(Enum):
    """Loading priority levels"""
    CRITICAL = 0      # Must load before app starts
    HIGH = 1          # Should load early but can be parallel
    MEDIUM = 2        # Can be lazy loaded on demand
    LOW = 3           # Background loading, not needed immediately


@dataclass
class LoadableModule:
    """A module that can be loaded lazily or in parallel"""
    name: str
    load_func: Callable
    priority: LoadPriority = LoadPriority.MEDIUM
    required: bool = False
    category: str = "general"
    _loaded: bool = False
    _result: Any = None
    _error: Optional[Exception] = None
    _load_time: float = 0.0


class LazyProxy:
    """Proxy object for lazy loading of services"""

    def __init__(self, name: str, factory: Callable, category: str = "service"):
        self._name = name
        self._factory = factory
        self._category = category
        self._instance = None
        self._lock = threading.Lock()
        self._loading = False
        self._load_time = 0.0
        self._loaded = False

    def _load(self):
        if self._instance is not None:
            return
        with self._lock:
            if self._instance is not None:
                return
            start = time.time()
            logger.info(f"Lazy loading {self._category}: {self._name}")
            try:
                self._instance = self._factory()
                self._loaded = True
                self._load_time = time.time() - start
                logger.info(f"Lazy loaded {self._category} {self._name} in {self._load_time:.3f}s")
            except Exception as e:
                logger.error(f"Failed to lazy load {self._category} {self._name}: {e}")
                raise

    def __getattr__(self, name):
        self._load()
        return getattr(self._instance, name)

    def __call__(self, *args, **kwargs):
        self._load()
        return self._instance(*args, **kwargs)

    def is_loaded(self) -> bool:
        return self._loaded

    def get_load_time(self) -> float:
        return self._load_time


class StartupOptimizer:
    """Manages optimized startup with lazy loading and parallel initialization"""

    def __init__(self):
        self.modules: Dict[str, LoadableModule] = {}
        self.lazy_proxies: Dict[str, LazyProxy] = {}
        self.load_times: Dict[str, float] = {}
        self.start_time = 0.0
        self.executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="startup")
        self._lock = threading.Lock()

    def register_module(
        self,
        name: str,
        load_func: Callable,
        priority: LoadPriority = LoadPriority.MEDIUM,
        required: bool = False,
        category: str = "general",
    ):
        """Register a loadable module"""
        self.modules[name] = LoadableModule(
            name=name,
            load_func=load_func,
            priority=priority,
            required=required,
            category=category,
        )

    def register_lazy(
        self,
        name: str,
        factory: Callable,
        category: str = "service",
    ) -> LazyProxy:
        """Register a lazily loaded service and return proxy"""
        proxy = LazyProxy(name, factory, category)
        self.lazy_proxies[name] = proxy
        return proxy

    def get_lazy_proxy(self, name: str) -> Optional[LazyProxy]:
        """Get a lazy proxy by name"""
        return self.lazy_proxies.get(name)

    def load_critical(self) -> Dict[str, Any]:
        """Load only critical modules synchronously"""
        results = {}
        critical_modules = [
            m for m in self.modules.values()
            if m.priority == LoadPriority.CRITICAL
        ]

        for module in critical_modules:
            start = time.time()
            try:
                module._result = module.load_func()
                module._loaded = True
                module._load_time = time.time() - start
                results[module.name] = {"status": "success", "time": module._load_time}
                self.load_times[module.name] = module._load_time
                logger.info(f"Critical module {module.name} loaded in {module._load_time:.3f}s")
            except Exception as e:
                module._error = e
                module._load_time = time.time() - start
                results[module.name] = {"status": "failed", "error": str(e), "time": module._load_time}
                self.load_times[module.name] = module._load_time
                if module.required:
                    logger.error(f"Required critical module {module.name} failed: {e}")
                    raise
                logger.warning(f"Optional critical module {module.name} failed: {e}")

        return results

    def load_high_parallel(self) -> Dict[str, Any]:
        """Load high priority modules in parallel"""
        high_modules = [
            m for m in self.modules.values()
            if m.priority == LoadPriority.HIGH
        ]

        if not high_modules:
            return {}

        futures: Dict[str, Future] = {}
        for module in high_modules:
            future = self.executor.submit(self._load_module, module)
            futures[module.name] = future

        results = {}
        for name, future in futures.items():
            try:
                result = future.result(timeout=30)
                results[name] = {"status": "success", "time": result}
            except Exception as e:
                results[name] = {"status": "failed", "error": str(e)}

        return results

    def start_background_loading(self) -> List[str]:
        """Start background loading of medium/low priority modules"""
        background_modules = [
            m for m in self.modules.values()
            if m.priority in (LoadPriority.MEDIUM, LoadPriority.LOW)
        ]

        for module in background_modules:
            self.executor.submit(self._load_module_background, module)

        return [m.name for m in background_modules]

    def _load_module(self, module: LoadableModule) -> float:
        """Load a single module, returns load time"""
        start = time.time()
        try:
            module._result = module.load_func()
            module._loaded = True
            module._load_time = time.time() - start
            with self._lock:
                self.load_times[module.name] = module._load_time
            logger.info(f"Module {module.name} loaded in {module._load_time:.3f}s")
            return module._load_time
        except Exception as e:
            module._error = e
            module._load_time = time.time() - start
            with self._lock:
                self.load_times[module.name] = module._load_time
            if module.required:
                logger.error(f"Required module {module.name} failed: {e}")
                raise
            logger.warning(f"Optional module {module.name} failed: {e}")
            return module._load_time

    def _load_module_background(self, module: LoadableModule):
        """Load module in background, don't raise errors"""
        try:
            self._load_module(module)
        except Exception as e:
            logger.debug(f"Background module {module.name} failed (non-critical): {e}")

    def get_performance_report(self) -> Dict[str, Any]:
        """Get startup performance report"""
        total_time = time.time() - self.start_time if self.start_time else 0
        lazy_loaded = {
            name: {
                "loaded": proxy.is_loaded(),
                "load_time": proxy.get_load_time(),
            }
            for name, proxy in self.lazy_proxies.items()
        }

        return {
            "total_startup_time": total_time,
            "critical_modules": {
                name: {
                    "loaded": m._loaded,
                    "load_time": m._load_time,
                    "error": str(m._error) if m._error else None,
                }
                for name, m in self.modules.items()
                if m.priority == LoadPriority.CRITICAL
            },
            "high_priority_modules": {
                name: {
                    "loaded": m._loaded,
                    "load_time": m._load_time,
                    "error": str(m._error) if m._error else None,
                }
                for name, m in self.modules.items()
                if m.priority == LoadPriority.HIGH
            },
            "background_modules": {
                name: {
                    "loaded": m._loaded,
                    "load_time": m._load_time,
                    "error": str(m._error) if m._error else None,
                }
                for name, m in self.modules.items()
                if m.priority in (LoadPriority.MEDIUM, LoadPriority.LOW)
            },
            "lazy_services": lazy_loaded,
            "load_times": self.load_times,
        }

    def shutdown(self):
        """Shutdown the optimizer and release resources"""
        self.executor.shutdown(wait=False)
        logger.info("Startup optimizer shutdown complete")


startup_optimizer = StartupOptimizer()
