"""健康检查核心模块 - 业务逻辑与路由分离。

设计要点:
  - 纯业务逻辑,不依赖 FastAPI Request
  - 注入式收集各依赖(数据库/缓存/向量/LLM)的状态
  - 返回结构化报告,供 API 层序列化
  - 启动时间集中维护,所有 health 端点共享

Round 20 拆出:从 app/api/health.py 提取业务逻辑
  - HealthChecker: 健康检查核心
  - HealthReport: 报告数据类
  - ServiceStatus: 单个服务状态数据类
  - 启动时间戳:模块级单例
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

try:
    import psutil
except ImportError:
    psutil = None


# ─── 启动时间戳(进程级单例) ───
_startup_time: float = time.time()


def mark_startup_time(ts: float | None = None) -> None:
    """重置启动时间戳(供测试使用)。"""
    global _startup_time
    _startup_time = ts if ts is not None else time.time()


def get_uptime_seconds() -> float:
    """获取当前进程启动至今的秒数。"""
    return round(time.time() - _startup_time, 2)


# ─── 数据类 ───
@dataclass
class ServiceStatus:
    """单个服务的健康状态。"""

    name: str
    status: str  # ok / unhealthy / degraded / unavailable / initializing / error
    message: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """序列化为字典 - 省略 None 和空 dict。"""
        result: dict[str, Any] = {"name": self.name, "status": self.status}
        if self.message is not None:
            result["message"] = self.message
        if self.details:
            result["details"] = self.details
        return result


@dataclass
class HealthReport:
    """健康检查汇总报告。

    - status: ok / degraded / not_ready
    - services: 各依赖状态明细
    - uptime: 启动时长
    - memory_mb: RSS 内存占用
    - timestamp: ISO 时间戳
    """

    status: str
    services: dict[str, ServiceStatus] = field(default_factory=dict)
    uptime_seconds: float = 0.0
    memory_usage_mb: int = 0
    timestamp: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "services": {k: v.to_dict() for k, v in self.services.items()},
            "uptime_seconds": self.uptime_seconds,
            "memory_usage_mb": self.memory_usage_mb,
            "timestamp": self.timestamp or datetime.now(UTC).isoformat(),
        }

    @property
    def is_ready(self) -> bool:
        """是否就绪(数据库 + 缓存可用)。

        接受的状态值:
          - database: ok / connected
          - cache:    ok / healthy / ready(任一非 unavailable)
        """
        db = self.services.get("database")
        cache = self.services.get("cache")
        if not db or not cache:
            return False
        db_ok = db.status in ("ok", "connected")
        cache_ok = cache.status not in ("unavailable", "down", "error", "disconnected")
        return db_ok and cache_ok

    def checks_summary(self) -> dict[str, str]:
        """返回精简的 checks 摘要(供 /ready 使用)。"""
        return {k: v.status for k, v in self.services.items()}


# ─── 检查器 ───
class HealthChecker:
    """健康检查核心 - 收集各依赖状态。

    用法:
        checker = HealthChecker(container, version)
        report = await checker.collect_full()
        # 或仅检测一个
        cache_status = await checker.check_cache()
    """

    # 核心依赖(失败时服务未就绪)
    CRITICAL_SERVICES = frozenset({"database", "cache"})
    # 降级可接受(LLM/向量失败不影响主流程)
    DEGRADABLE_SERVICES = frozenset({"vector_store", "llm", "embedding"})

    def __init__(self, container: Any | None = None, version: str = "0.0.0"):
        self._container = container
        self._version = version

    # ─── 收集类 ───
    async def collect_full(self) -> HealthReport:
        """收集所有依赖状态 - 用于 /detailed 端点。"""
        services: dict[str, ServiceStatus] = {}

        # 数据库
        try:
            if self._container is not None:
                db = self._container.database()
                db_health = await db.health()
                services["database"] = ServiceStatus(
                    name="database",
                    status=db_health.get("status", "unknown"),
                    message=db_health.get("message"),
                    details=db_health,
                )
            else:
                services["database"] = ServiceStatus("database", "unavailable", "no container")
        except Exception as e:
            services["database"] = ServiceStatus("database", "error", str(e))

        # 缓存
        try:
            if self._container is not None:
                cache = self._container.cache()
                cache_health = await cache.health()
                services["cache"] = ServiceStatus(
                    name="cache",
                    status=cache_health.get("status", "unknown"),
                    details=cache_health,
                )
            else:
                services["cache"] = ServiceStatus("cache", "unavailable", "no container")
        except Exception as e:
            services["cache"] = ServiceStatus("cache", "unavailable", str(e))

        # 向量库
        try:
            from app.infrastructure.vector.store import chromadb_pool
            chroma_ok = chromadb_pool.is_healthy()
            services["vector_store"] = ServiceStatus(
                name="vector_store",
                status="healthy" if chroma_ok else "unhealthy",
            )
        except Exception as e:
            services["vector_store"] = ServiceStatus("vector_store", "unhealthy", str(e))

        # LLM
        services["llm"] = self._check_llm()

        # Embedding(通常与 vector_store 共用)
        services["embedding"] = self._check_embedding()

        # OCR 后端(PaddleOCR > EasyOCR > Tesseract)
        services["ocr"] = self._check_ocr()

        # 整体状态
        db_status = services.get("database", ServiceStatus("database", "unknown")).status
        overall = "ok" if db_status == "connected" else "degraded"

        # 内存
        memory_mb = 0
        if psutil:
            try:
                memory_mb = psutil.Process().memory_info().rss // 1024 // 1024
            except Exception:
                pass

        return HealthReport(
            status=overall,
            services=services,
            uptime_seconds=get_uptime_seconds(),
            memory_usage_mb=memory_mb,
            timestamp=datetime.now(UTC).isoformat(),
        )

    async def collect_readiness(self) -> HealthReport:
        """收集就绪状态 - 用于 /ready 端点(快速检查)。"""
        services: dict[str, ServiceStatus] = {}

        # 数据库(关键)
        try:
            if self._container is not None:
                db = self._container.database()
                db_health = await db.health()
                services["database"] = ServiceStatus(
                    name="database",
                    status=db_health.get("status", "unknown"),
                )
            else:
                services["database"] = ServiceStatus("database", "unavailable")
        except Exception as e:
            services["database"] = ServiceStatus("database", "disconnected", str(e))

        # 缓存(关键)
        try:
            if self._container is not None:
                cache = self._container.cache()
                cache_health = await cache.health()
                services["cache"] = ServiceStatus(
                    name="cache",
                    status=cache_health.get("status", "unknown"),
                )
            else:
                services["cache"] = ServiceStatus("cache", "unavailable")
        except Exception:
            services["cache"] = ServiceStatus("cache", "unavailable")

        # 向量库 + LLM + Embedding(可降级,快速检查)
        try:
            from app.infrastructure.vector.store import chromadb_pool
            services["vector_store"] = ServiceStatus(
                name="vector_store",
                status="healthy" if chromadb_pool.is_healthy() else "unhealthy",
            )
        except Exception:
            services["vector_store"] = ServiceStatus("vector_store", "unhealthy")

        services["llm"] = self._check_llm()
        services["embedding"] = self._check_embedding()

        # 整体状态:若核心依赖失败 → not_ready
        db_s = services["database"].status
        cache_s = services["cache"].status
        if db_s != "ok" or cache_s == "unavailable":
            overall = "not_ready"
        else:
            overall = "ready"

        return HealthReport(
            status=overall,
            services=services,
            uptime_seconds=get_uptime_seconds(),
            timestamp=datetime.now(UTC).isoformat(),
        )

    # ─── 基础 ping ───
    def basic(self) -> dict[str, Any]:
        """基础健康 - 仅返回服务标识与启动时间。"""
        return {
            "status": "ok",
            "service": "audit-system",
            "version": self._version,
            "uptime_seconds": get_uptime_seconds(),
            "timestamp": datetime.now(UTC).isoformat(),
        }

    # ─── 内部:LLM / Embedding 检查 ───
    def _check_llm(self) -> ServiceStatus:
        try:
            if self._container is None or not self._container.has("llm_manager"):
                return ServiceStatus("llm", "unavailable", "llm_manager not registered")
            mgr = self._container.llm_manager()
            if mgr is None:
                return ServiceStatus("llm", "unavailable", "llm_manager is None")
            primary = getattr(mgr, "primary", None)
            if primary is None:
                return ServiceStatus(
                    "llm",
                    "ready",
                    message="no primary provider; rule_engine fallback enabled",
                    details={"provider": "none", "fallback": "rule_engine"},
                )
            provider = getattr(primary, "provider_name", "unknown")
            return ServiceStatus("llm", "ready", details={"provider": provider})
        except Exception as e:
            return ServiceStatus("llm", "error", str(e))

    def _check_embedding(self) -> ServiceStatus:
        try:
            if self._container is None or not self._container.has("vector_store"):
                return ServiceStatus("embedding", "unavailable", "vector_store not registered")
            vs = self._container.vector_store()
            if vs is None:
                return ServiceStatus("embedding", "unavailable", "vector_store is None")
            if not getattr(vs, "_initialized", False):
                return ServiceStatus("embedding", "initializing", "vector_store not yet initialized")
            return ServiceStatus(
                "embedding",
                "ready",
                details={"backend": getattr(vs, "_backend", "unknown")},
            )
        except Exception as e:
            return ServiceStatus("embedding", "error", str(e))

    def _check_ocr(self) -> ServiceStatus:
        """检查 OCR 后端状态 - PaddleOCR > EasyOCR > Tesseract。

        状态说明:
          - ready: 至少一个 OCR 后端可用
          - unavailable: 所有后端都不可用
          - initializing: 正在加载
        """
        try:
            from app.services.document_service import get_ocr_backend_info
            info = get_ocr_backend_info()
            available = info.get("available_backends", [])
            if not available:
                return ServiceStatus(
                    "ocr",
                    "unavailable",
                    "no OCR backend installed (need paddleocr / easyocr / pytesseract)",
                    details=info,
                )
            return ServiceStatus(
                "ocr",
                "ready",
                message=f"{len(available)} backend(s) available",
                details={
                    "configured_backend": info.get("configured_backend"),
                    "available_backends": available,
                    "fallback_enabled": info.get("fallback_enabled"),
                    "priority_order": ["paddle", "easy", "tesseract"],
                },
            )
        except Exception as e:
            return ServiceStatus("ocr", "error", str(e))


# ─── 工厂 ───
def get_health_checker(container: Any | None = None, version: str = "0.0.0") -> HealthChecker:
    """获取 HealthChecker 实例。

    优先从全局容器获取 settings.version。
    """
    if container is None:
        try:
            from app.core.container import get_container
            container = get_container()
        except Exception:
            container = None

    if version == "0.0.0" and container is not None:
        try:
            version = container.settings().version
        except Exception:
            pass

    return HealthChecker(container=container, version=version)


__all__ = [
    "HealthChecker",
    "HealthReport",
    "ServiceStatus",
    "get_health_checker",
    "mark_startup_time",
    "get_uptime_seconds",
]
