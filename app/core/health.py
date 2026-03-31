"""
健康检查模块
实现快速健康检查和服务状态监控
"""

import asyncio
import time
import threading
from typing import Any, Dict, Optional
from functools import lru_cache

from app.core.logger import logger


class HealthChecker:
    """健康检查器

    检查各服务的健康状态，支持结果缓存
    """

    def __init__(self, cache_ttl: int = 10):
        """初始化健康检查器

        Args:
            cache_ttl: 缓存过期时间（秒）
        """
        self.cache_ttl = cache_ttl
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._last_check_time: Dict[str, float] = {}

    def _is_cache_valid(self, service_name: str) -> bool:
        """检查缓存是否有效"""
        if service_name not in self._last_check_time:
            return False

        elapsed = time.time() - self._last_check_time[service_name]
        return elapsed < self.cache_ttl

    def check_database(self) -> Dict[str, Any]:
        """检查数据库健康状态"""
        if self._is_cache_valid("database"):
            return self._cache["database"]

        result = {
            "service": "database",
            "status": "unknown",
            "latency_ms": 0,
            "details": {},
        }

        try:
            start_time = time.time()

            # 尝试连接数据库
            from app.database.config import SessionLocal
            from sqlalchemy import text

            with SessionLocal() as session:
                # 执行简单查询
                session.execute(text("SELECT 1"))

            latency = (time.time() - start_time) * 1000

            result["status"] = "healthy"
            result["latency_ms"] = round(latency, 2)
            result["details"]["type"] = "sqlite"

        except Exception as e:
            result["status"] = "unhealthy"
            result["details"]["error"] = str(e)
            logger.warning(f"数据库健康检查失败: {e}")

        # 缓存结果
        with self._lock:
            self._cache["database"] = result
            self._last_check_time["database"] = time.time()

        return result

    def check_ollama(self) -> Dict[str, Any]:
        """检查Ollama服务健康状态"""
        if self._is_cache_valid("ollama"):
            return self._cache["ollama"]

        result = {
            "service": "ollama",
            "status": "unknown",
            "latency_ms": 0,
            "details": {},
        }

        try:
            import requests

            start_time = time.time()

            # 检查Ollama服务
            response = requests.get("http://localhost:11434/api/tags", timeout=5)

            latency = (time.time() - start_time) * 1000

            if response.status_code == 200:
                models = response.json().get("models", [])
                result["status"] = "healthy"
                result["latency_ms"] = round(latency, 2)
                result["details"]["models"] = [m.get("name") for m in models]
                result["details"]["model_count"] = len(models)
            else:
                result["status"] = "unhealthy"
                result["details"]["error"] = f"HTTP {response.status_code}"

        except requests.exceptions.ConnectionError:
            result["status"] = "unavailable"
            result["details"]["error"] = "服务未运行"
        except Exception as e:
            result["status"] = "unhealthy"
            result["details"]["error"] = str(e)
            logger.warning(f"Ollama健康检查失败: {e}")

        # 缓存结果
        with self._lock:
            self._cache["ollama"] = result
            self._last_check_time["ollama"] = time.time()

        return result

    def check_redis(self) -> Dict[str, Any]:
        """检查Redis服务健康状态"""
        if self._is_cache_valid("redis"):
            return self._cache["redis"]

        result = {
            "service": "redis",
            "status": "unknown",
            "latency_ms": 0,
            "details": {},
        }

        try:
            import redis

            start_time = time.time()

            # 尝试连接Redis
            client = redis.Redis(host="localhost", port=6379, socket_timeout=5)
            client.ping()

            latency = (time.time() - start_time) * 1000

            result["status"] = "healthy"
            result["latency_ms"] = round(latency, 2)
            result["details"]["type"] = "redis"

        except redis.exceptions.ConnectionError:
            result["status"] = "unavailable"
            result["details"]["error"] = "服务未运行"
        except ImportError:
            result["status"] = "not_installed"
            result["details"]["error"] = "Redis库未安装"
        except Exception as e:
            result["status"] = "unhealthy"
            result["details"]["error"] = str(e)

        # 缓存结果
        with self._lock:
            self._cache["redis"] = result
            self._last_check_time["redis"] = time.time()

        return result

    def check_ai_service(self) -> Dict[str, Any]:
        """检查AI服务健康状态"""
        if self._is_cache_valid("ai_service"):
            return self._cache["ai_service"]

        result = {
            "service": "ai_service",
            "status": "unknown",
            "latency_ms": 0,
            "details": {},
        }

        try:
            from app.ai.service import LLMManager

            start_time = time.time()

            # 检查LLM管理器
            manager = LLMManager()
            available_models = list(manager.models.keys())

            latency = (time.time() - start_time) * 1000

            result["status"] = "healthy"
            result["latency_ms"] = round(latency, 2)
            result["details"]["available_providers"] = available_models

        except Exception as e:
            result["status"] = "unhealthy"
            result["details"]["error"] = str(e)
            logger.warning(f"AI服务健康检查失败: {e}")

        # 缓存结果
        with self._lock:
            self._cache["ai_service"] = result
            self._last_check_time["ai_service"] = time.time()

        return result

    def check_knowledge_base(self) -> Dict[str, Any]:
        """检查知识库健康状态"""
        if self._is_cache_valid("knowledge_base"):
            return self._cache["knowledge_base"]

        result = {
            "service": "knowledge_base",
            "status": "unknown",
            "latency_ms": 0,
            "details": {},
        }

        try:
            from app.knowledge.base import KnowledgeBase

            start_time = time.time()

            # 检查知识库
            kb = KnowledgeBase()
            # 简单检查
            result["status"] = "healthy"
            result["latency_ms"] = round((time.time() - start_time) * 1000, 2)

        except Exception as e:
            result["status"] = "unhealthy"
            result["details"]["error"] = str(e)

        # 缓存结果
        with self._lock:
            self._cache["knowledge_base"] = result
            self._last_check_time["knowledge_base"] = time.time()

        return result

    def check_all(self) -> Dict[str, Any]:
        """检查所有服务健康状态"""
        start_time = time.time()

        results = {
            "status": "healthy",
            "timestamp": time.time(),
            "services": {},
            "summary": {"total": 0, "healthy": 0, "unhealthy": 0, "unavailable": 0},
        }

        # 检查各服务
        checks = [
            ("database", self.check_database),
            ("ollama", self.check_ollama),
            ("redis", self.check_redis),
            ("ai_service", self.check_ai_service),
            ("knowledge_base", self.check_knowledge_base),
        ]

        for name, check_func in checks:
            try:
                service_result = check_func()
                results["services"][name] = service_result
                results["summary"]["total"] += 1

                if service_result["status"] == "healthy":
                    results["summary"]["healthy"] += 1
                elif service_result["status"] == "unavailable":
                    results["summary"]["unavailable"] += 1
                else:
                    results["summary"]["unhealthy"] += 1

            except Exception as e:
                results["services"][name] = {
                    "service": name,
                    "status": "error",
                    "details": {"error": str(e)},
                }
                results["summary"]["total"] += 1
                results["summary"]["unhealthy"] += 1

        # 计算总延迟
        results["total_latency_ms"] = round((time.time() - start_time) * 1000, 2)

        # 如果有服务不健康，整体状态为degraded
        if results["summary"]["unhealthy"] > 0 or results["summary"]["unavailable"] > 0:
            results["status"] = "degraded"

        return results

    def get_quick_status(self) -> Dict[str, Any]:
        """获取快速状态（使用缓存）"""
        return {
            "status": "healthy",
            "timestamp": time.time(),
            "cache_info": {
                "cached_services": list(self._cache.keys()),
                "cache_ttl": self.cache_ttl,
            },
        }

    def clear_cache(self) -> None:
        """清空缓存"""
        with self._lock:
            self._cache.clear()
            self._last_check_time.clear()


class SystemHealthMonitor:
    """系统健康监控器

    定期检查系统健康状态
    """

    def __init__(self, check_interval: int = 60):
        """初始化监控器

        Args:
            check_interval: 检查间隔（秒）
        """
        self.check_interval = check_interval
        self.health_checker = HealthChecker()
        self._running = False
        self._monitor_thread: Optional[threading.Thread] = None
        self._last_result: Optional[Dict[str, Any]] = None

    def start(self) -> None:
        """启动监控"""
        if self._running:
            return

        self._running = True
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()
        logger.info("系统健康监控已启动")

    def stop(self) -> None:
        """停止监控"""
        self._running = False
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5)
        logger.info("系统健康监控已停止")

    def _monitor_loop(self) -> None:
        """监控循环"""
        while self._running:
            try:
                self._last_result = self.health_checker.check_all()
            except Exception as e:
                logger.error(f"健康检查异常: {e}")

            time.sleep(self.check_interval)

    def get_last_result(self) -> Optional[Dict[str, Any]]:
        """获取最近一次检查结果"""
        return self._last_result


# 全局健康检查器实例
health_checker = HealthChecker()
system_health_monitor = SystemHealthMonitor()


def get_readiness() -> dict:
    """Kubernetes-style readiness probe: can we serve traffic?"""
    try:
        from app.database.config import SessionLocal
        from sqlalchemy import text

        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected"}
    except Exception as e:
        return {"status": "unready", "database": str(e)}, 503


def get_liveness() -> dict:
    """Kubernetes-style liveness probe: is the process alive?"""
    return {"status": "alive", "version": "1.0.0"}
