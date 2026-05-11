import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from app.core.logger import logger


@dataclass
class ComponentStatus:
    name: str
    healthy: bool = False
    request_count: int = 0
    success_count: int = 0
    error_count: int = 0
    avg_latency_ms: float = 0.0
    last_latency_ms: float = 0.0
    last_error: str = ""
    last_checked: str = ""

    @property
    def success_rate(self) -> float:
        if self.request_count == 0:
            return 1.0
        return self.success_count / self.request_count

    def record_success(self, latency_ms: float) -> None:
        self.request_count += 1
        self.success_count += 1
        self.last_latency_ms = latency_ms
        if self.avg_latency_ms == 0:
            self.avg_latency_ms = latency_ms
        else:
            self.avg_latency_ms = self.avg_latency_ms * 0.8 + latency_ms * 0.2
        self.healthy = True
        self.last_checked = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def record_error(self, error: Exception) -> None:
        self.request_count += 1
        self.error_count += 1
        self.last_error = str(error)
        self.healthy = False
        self.last_checked = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "healthy": self.healthy,
            "request_count": self.request_count,
            "success_count": self.success_count,
            "error_count": self.error_count,
            "success_rate": round(self.success_rate, 4),
            "avg_latency_ms": round(self.avg_latency_ms, 2),
            "last_latency_ms": round(self.last_latency_ms, 2),
            "last_error": self.last_error,
            "last_checked": self.last_checked,
        }


@dataclass
class KnowledgeMonitor:
    _store: Any = None
    _search: Any = None
    _importer: Any = None
    components: Dict[str, ComponentStatus] = field(default_factory=dict)

    def __post_init__(self):
        self.components = {
            "sqlite": ComponentStatus("sqlite"),
            "faiss_index": ComponentStatus("faiss_index"),
            "embedding_model": ComponentStatus("embedding_model"),
            "importer": ComponentStatus("importer"),
        }
        self._health_check_running = False
        self._quality_engine = None
        self._quality_history: list = field(default_factory=list)
        self._last_full_scan: float = 0

    def record_request(
        self,
        component: str,
        success: bool,
        latency_ms: float,
        error: Optional[Exception] = None,
    ) -> None:
        if component not in self.components:
            return
        if success:
            self.components[component].record_success(latency_ms)
        else:
            self.components[component].record_error(error or Exception("unknown error"))

    def get_health_status(self) -> Dict[str, Any]:
        component_statuses = {
            name: cs.to_dict() for name, cs in self.components.items()
        }
        all_healthy = all(
            cs.healthy or cs.request_count == 0
            for cs in self.components.values()
        )
        return {
            "overall": "healthy" if all_healthy else "degraded",
            "components": component_statuses,
            "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    def set_quality_engine(self, engine: Any) -> None:
        self._quality_engine = engine

    def record_quality_scan(self, scan_result: Any) -> None:
        self._quality_history.append({
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "score": scan_result.overall_score,
            "issues_count": len(scan_result.issues),
            "scan_type": scan_result.scan_type,
        })
        if len(self._quality_history) > 100:
            self._quality_history = self._quality_history[-100:]

    def get_quality_trend(self, days: int = 30) -> Dict[str, Any]:
        cutoff = datetime.now() - timedelta(days=days)
        recent = [
            h for h in self._quality_history
            if datetime.strptime(h["timestamp"], "%Y-%m-%d %H:%M:%S") >= cutoff
        ]
        return {"history": recent, "count": len(recent)}

    def maybe_run_full_scan(self) -> None:
        if not self._quality_engine:
            return
        now = time.time()
        interval = 86400
        if self._quality_engine._config:
            interval = getattr(self._quality_engine._config, "QUALITY_SCAN_INTERVAL", 86400)
        if now - self._last_full_scan > interval:
            report = self._quality_engine.full_scan()
            self.record_quality_scan(report)
            self._last_full_scan = now

    def check_component(self, component_name: str) -> bool:
        if component_name == "sqlite" and self._store:
            try:
                start = time.time()
                self._store.get_entry_count()
                latency = (time.time() - start) * 1000
                self.record_request("sqlite", True, latency)
                return True
            except Exception as e:
                self.record_request("sqlite", False, 0, e)
                return False

        if component_name == "faiss_index" and self._search:
            try:
                start = time.time()
                stats = self._search.get_index_stats()
                latency = (time.time() - start) * 1000
                if stats.get("loaded"):
                    store_count = self._store.get_entry_count() if self._store else 0
                    vector_count = stats.get("total_vectors", 0)
                    if vector_count < store_count * 0.9:
                        raise Exception(
                            f"向量数({vector_count})与条目数({store_count})不一致"
                        )
                self.record_request("faiss_index", True, latency)
                return True
            except Exception as e:
                self.record_request("faiss_index", False, 0, e)
                return False

        if component_name == "embedding_model" and self._search:
            try:
                start = time.time()
                self._search._build_or_load_index()
                latency = (time.time() - start) * 1000
                self.record_request("embedding_model", True, latency)
                return True
            except Exception as e:
                self.record_request("embedding_model", False, 0, e)
                return False

        if component_name == "importer" and self._importer:
            try:
                self.record_request("importer", True, 0)
                return True
            except Exception as e:
                self.record_request("importer", False, 0, e)
                return False

        return False

    def run_full_health_check(self) -> Dict[str, Any]:
        for name in self.components:
            self.check_component(name)
        return self.get_health_status()

    def get_metrics_report(self) -> Dict[str, Any]:
        return {
            "components": {
                name: cs.to_dict() for name, cs in self.components.items()
            },
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    def get_performance_summary(self) -> Dict[str, Any]:
        summary = {}
        for name, cs in self.components.items():
            latencies = []
            if cs.request_count > 0:
                latencies.append(cs.avg_latency_ms)
            summary[name] = {
                "avg_latency_ms": round(cs.avg_latency_ms, 2),
                "success_rate": round(cs.success_rate, 4),
            }
        return {"components": summary, "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
