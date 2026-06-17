"""DevOps 工具 - Round 111。

提供:
  - Deployment:版本化部署追踪
  - HealthAggregator:多服务健康聚合
  - RollbackManager:回滚管理
  - LogAggregator:日志聚合
  - FeatureFlag:灰度发布
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any


class DeploymentStatus(str, Enum):
    """部署状态。"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


@dataclass(slots=True)
class Deployment:
    """一次部署记录。"""
    version: str
    commit_sha: str
    environment: str
    status: DeploymentStatus = DeploymentStatus.PENDING
    started_at: float = field(default_factory=time.time)
    finished_at: float = 0.0
    deployed_by: str = "system"
    notes: str = ""
    health_checks: list[dict[str, Any]] = field(default_factory=list)

    @property
    def duration_s(self) -> float:
        end = self.finished_at or time.time()
        return end - self.started_at

    def finish(self, status: DeploymentStatus) -> None:
        self.finished_at = time.time()
        self.status = status

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        d["duration_s"] = self.duration_s
        return d


class DeploymentRegistry:
    """部署历史注册表。

    持久化到本地 JSON 文件,支持灰度版本查询。
    """

    def __init__(self, storage_path: str | Path = "data/deployments.json") -> None:
        self._path = Path(storage_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock_path = self._path.with_suffix(".lock")
        self._deployments: list[Deployment] = []
        self._load()

    def _load(self) -> None:
        if self._path.exists():
            try:
                data = json.loads(self._path.read_text(encoding="utf-8"))
                self._deployments = [
                    Deployment(
                        version=d["version"],
                        commit_sha=d["commit_sha"],
                        environment=d["environment"],
                        status=DeploymentStatus(d.get("status", "pending")),
                        started_at=d.get("started_at", time.time()),
                        finished_at=d.get("finished_at", 0.0),
                        deployed_by=d.get("deployed_by", "system"),
                        notes=d.get("notes", ""),
                        health_checks=d.get("health_checks", []),
                    )
                    for d in data
                ]
            except (json.JSONDecodeError, KeyError, ValueError):
                self._deployments = []

    def _save(self) -> None:
        # 简单文件锁
        if self._lock_path.exists():
            age = time.time() - self._lock_path.stat().st_mtime
            if age > 30:  # 30s 锁过期
                self._lock_path.unlink(missing_ok=True)
        try:
            self._lock_path.touch()
            self._path.write_text(
                json.dumps([d.to_dict() for d in self._deployments], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        finally:
            self._lock_path.unlink(missing_ok=True)

    def record(self, deployment: Deployment) -> None:
        self._deployments.append(deployment)
        self._save()

    def latest(self, environment: str | None = None) -> Deployment | None:
        items = [d for d in self._deployments if not environment or d.environment == environment]
        if not items:
            return None
        return max(items, key=lambda d: d.started_at)

    def history(self, environment: str | None = None, limit: int = 20) -> list[Deployment]:
        items = [d for d in self._deployments if not environment or d.environment == environment]
        items.sort(key=lambda d: d.started_at, reverse=True)
        return items[:limit]

    def previous_successful(self, environment: str) -> Deployment | None:
        for d in sorted(self._deployments, key=lambda d: d.started_at, reverse=True):
            if d.environment == environment and d.status == DeploymentStatus.HEALTHY:
                return d
        return None


# ─── 健康聚合 ───
@dataclass(slots=True)
class ServiceHealth:
    """单个服务的健康状态。"""
    name: str
    healthy: bool
    latency_ms: float = 0.0
    message: str = ""
    timestamp: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "healthy": self.healthy,
            "latency_ms": self.latency_ms,
            "message": self.message,
            "timestamp": self.timestamp,
            **self.metadata,
        }


class HealthAggregator:
    """聚合多个服务的健康状态。"""

    def __init__(self) -> None:
        self._services: dict[str, ServiceHealth] = {}

    def report(self, health: ServiceHealth) -> None:
        self._services[health.name] = health

    def get(self, name: str) -> ServiceHealth | None:
        return self._services.get(name)

    def all_healthy(self) -> bool:
        return all(s.healthy for s in self._services.values())

    def summary(self) -> dict[str, Any]:
        total = len(self._services)
        healthy = sum(1 for s in self._services.values() if s.healthy)
        return {
            "total": total,
            "healthy": healthy,
            "unhealthy": total - healthy,
            "status": "healthy" if healthy == total else ("degraded" if healthy > 0 else "unhealthy"),
            "services": [s.to_dict() for s in self._services.values()],
            "timestamp": time.time(),
        }


# ─── 回滚管理 ───
@dataclass(slots=True)
class RollbackPlan:
    """回滚计划。"""
    target_version: str
    current_version: str
    environment: str
    steps: list[str] = field(default_factory=list)
    estimated_downtime_s: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RollbackManager:
    """版本回滚管理器。

    - 维护当前/历史版本
    - 生成回滚步骤
    - 记录回滚执行
    """

    def __init__(self, registry: DeploymentRegistry | None = None) -> None:
        self._registry = registry or DeploymentRegistry()
        self._executions: list[dict[str, Any]] = []

    def plan(
        self,
        current_version: str,
        environment: str,
        target_version: str | None = None,
    ) -> RollbackPlan:
        target = target_version
        if not target:
            prev = self._registry.previous_successful(environment)
            if prev is None:
                raise ValueError(f"未找到 {environment} 环境的上一个健康版本")
            target = prev.version
        steps = [
            f"1. 停止 {current_version} 服务",
            f"2. 备份 {current_version} 数据库 schema 与数据",
            f"3. 切换到 {target} 配置/镜像",
            f"4. 启动 {target} 服务",
            f"5. 等待健康检查通过(超时 60s)",
            "6. 验证关键接口",
            "7. 恢复流量",
            "8. 通知运维群",
        ]
        return RollbackPlan(
            target_version=target,
            current_version=current_version,
            environment=environment,
            steps=steps,
            estimated_downtime_s=60.0,
        )

    def execute(
        self,
        plan: RollbackPlan,
        executor: Callable[[RollbackPlan], bool] | None = None,
    ) -> bool:
        if executor is not None:
            ok = executor(plan)
        else:
            # 默认:dry-run
            ok = True
        self._executions.append(
            {
                "plan": plan.to_dict(),
                "executed_at": time.time(),
                "success": ok,
            }
        )
        return ok

    def history(self, limit: int = 20) -> list[dict[str, Any]]:
        return self._executions[-limit:]


# ─── 灰度发布 ───
class FeatureFlag:
    """简单特性开关,支持环境/比例/白名单灰度。"""

    def __init__(self, name: str, enabled: bool = False, rollout_pct: float = 0.0) -> None:
        self.name = name
        self.enabled = enabled
        self.rollout_pct = max(0.0, min(100.0, rollout_pct))
        self._whitelist: set[str] = set()
        self._blacklist: set[str] = set()
        self._environment_overrides: dict[str, bool] = {}

    def allow(self, user_id: str = "", environment: str = "production") -> bool:
        if not self.enabled:
            return False
        if environment in self._environment_overrides:
            return self._environment_overrides[environment]
        if user_id in self._blacklist:
            return False
        if user_id in self._whitelist:
            return True
        if self.rollout_pct >= 100:
            return True
        if self.rollout_pct <= 0:
            return False
        # 用 hash 取模
        h = int(hashlib.sha1(f"{self.name}:{user_id}".encode("utf-8")).hexdigest()[:8], 16)
        bucket = h % 100
        return bucket < self.rollout_pct

    def add_to_whitelist(self, user_id: str) -> None:
        self._whitelist.add(user_id)

    def add_to_blacklist(self, user_id: str) -> None:
        self._blacklist.add(user_id)

    def set_environment(self, env: str, enabled: bool) -> None:
        self._environment_overrides[env] = enabled

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "enabled": self.enabled,
            "rollout_pct": self.rollout_pct,
            "whitelist": sorted(self._whitelist),
            "blacklist": sorted(self._blacklist),
            "environment_overrides": self._environment_overrides,
        }


class FeatureFlagStore:
    """特性开关存储。"""

    def __init__(self) -> None:
        self._flags: dict[str, FeatureFlag] = {}

    def register(self, flag: FeatureFlag) -> None:
        self._flags[flag.name] = flag

    def get(self, name: str) -> FeatureFlag | None:
        return self._flags.get(name)

    def is_enabled(self, name: str, user_id: str = "", environment: str = "production") -> bool:
        flag = self._flags.get(name)
        if flag is None:
            return False
        return flag.allow(user_id, environment)

    def list(self) -> list[dict[str, Any]]:
        return [f.to_dict() for f in self._flags.values()]


# ─── 日志聚合 ───
@dataclass(slots=True)
class LogEntry:
    level: str
    service: str
    message: str
    timestamp: float = field(default_factory=time.time)
    context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LogAggregator:
    """跨服务日志聚合与查询。"""

    def __init__(self, max_size: int = 10000) -> None:
        self._buffer: deque[LogEntry] = deque(maxlen=max_size)

    def add(self, entry: LogEntry) -> None:
        self._buffer.append(entry)

    def query(
        self,
        *,
        level: str | None = None,
        service: str | None = None,
        keyword: str | None = None,
        since_ts: float | None = None,
        limit: int = 100,
    ) -> list[LogEntry]:
        items = list(self._buffer)
        if level:
            items = [e for e in items if e.level == level]
        if service:
            items = [e for e in items if e.service == service]
        if keyword:
            kw = keyword.lower()
            items = [e for e in items if kw in e.message.lower()]
        if since_ts:
            items = [e for e in items if e.timestamp >= since_ts]
        return items[-limit:]

    def stats(self) -> dict[str, dict[str, int]]:
        by_service: dict[str, dict[str, int]] = {}
        for e in self._buffer:
            s = by_service.setdefault(e.service, {})
            s[e.level] = s.get(e.level, 0) + 1
        return by_service

    def clear(self) -> None:
        self._buffer.clear()


# ─── 工具 ───
def current_git_sha() -> str:
    """获取当前 git commit SHA(短)。"""
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if r.returncode == 0:
            return r.stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return "unknown"


def current_version() -> str:
    """获取当前版本号:R14 优先从 Settings 读取,然后环境变量,然后 package.json。"""
    try:
        from app.core.config import get_settings
        s = get_settings()
        if s.app_version_override:
            return s.app_version_override
        if s.version and s.version != "0.0.0":
            return s.version
    except Exception:
        pass
    env = os.environ.get("APP_VERSION")
    if env:
        return env
    pkg = Path("package.json")
    if pkg.exists():
        try:
            return json.loads(pkg.read_text(encoding="utf-8")).get("version", "0.0.0")
        except (json.JSONDecodeError, KeyError):
            pass
    return "0.0.0"


__all__ = [
    "Deployment",
    "DeploymentStatus",
    "DeploymentRegistry",
    "ServiceHealth",
    "HealthAggregator",
    "RollbackPlan",
    "RollbackManager",
    "FeatureFlag",
    "FeatureFlagStore",
    "LogEntry",
    "LogAggregator",
    "current_git_sha",
    "current_version",
]
