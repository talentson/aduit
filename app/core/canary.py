"""R192: 灰度发布 (Canary Release / 金丝雀部署) 框架。

⚠️ 注意: 本模块实现的是**部署策略中的灰度发布** (Canary Deployment)，而非
安全领域的 **Canary Token (蜜罐/诱饵凭证)**。它用于：
  - 将新版本逐步发布给一小部分用户
  - 监控新版本的健康状况
  - 在发现问题时自动回滚

安全审计日志 (hash chain) 见 app/security/audit.py。
入侵检测蜜罐 (honeytoken) 尚未实现，如有需求请参考 OWASP Canary Token 方案。

特性:
  - 流量切分: 按用户/请求特征分配到新/旧版本
  - 健康度检查: 自动评估新版本健康状况
  - 自动回滚: 健康度不达标时自动回滚
  - 渐进式发布: 10% → 25% → 50% → 100%
"""
from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from app.core.logging import get_logger

logger = get_logger("audit.canary")


class CanaryStatus(StrEnum):
    PENDING = "pending"          # 等待开始
    RUNNING = "running"          # 进行中
    HEALTHY = "healthy"          # 健康
    UNHEALTHY = "unhealthy"      # 不健康
    ROLLED_BACK = "rolled_back"  # 已回滚
    COMPLETED = "completed"      # 100% 完成


@dataclass
class HealthCheck:
    """健康度检查结果。"""

    success: bool
    error_rate: float
    p99_latency_ms: float
    sample_size: int
    checked_at: float = field(default_factory=time.time)

    def is_healthy(
        self,
        *,
        max_error_rate: float = 0.05,
        max_p99_latency_ms: float = 2000.0,
    ) -> bool:
        return (
            self.success
            and self.error_rate <= max_error_rate
            and self.p99_latency_ms <= max_p99_latency_ms
        )


@dataclass
class CanaryDeployment:
    """灰度发布部署。"""

    name: str
    version_old: str
    version_new: str
    initial_percentage: float = 5.0
    target_percentage: float = 100.0
    step_percentage: float = 10.0
    step_interval_sec: float = 60.0
    health_check: Callable[..., HealthCheck] | None = None
    status: CanaryStatus = CanaryStatus.PENDING
    current_percentage: float = 0.0
    last_health: HealthCheck | None = None
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    completed_at: float | None = None

    def in_canary(self, user_id: str) -> bool:
        """判断指定用户是否在新版本中。"""
        if self.current_percentage <= 0:
            return False
        if self.current_percentage >= 100:
            return True
        h = hashlib.sha256(f"{self.name}:{user_id}".encode()).hexdigest()[:8]
        v = int(h, 16) % 100
        return v < self.current_percentage

    def next_step(self) -> float:
        """计算下一阶段百分比。"""
        return min(
            self.target_percentage,
            self.current_percentage + self.step_percentage,
        )


class CanaryManager:
    """灰度发布管理器。"""

    def __init__(self) -> None:
        self._deployments: dict[str, CanaryDeployment] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._lock = asyncio.Lock()
        self._stats = {
            "deployments_started": 0,
            "deployments_completed": 0,
            "deployments_rolled_back": 0,
        }

    def create(
        self,
        name: str,
        *,
        version_old: str,
        version_new: str,
        initial_percentage: float = 5.0,
        target_percentage: float = 100.0,
        step_percentage: float = 10.0,
        step_interval_sec: float = 60.0,
        health_check: Callable | None = None,
    ) -> CanaryDeployment:
        """创建灰度部署。"""
        deployment = CanaryDeployment(
            name=name,
            version_old=version_old,
            version_new=version_new,
            initial_percentage=initial_percentage,
            target_percentage=target_percentage,
            step_percentage=step_percentage,
            step_interval_sec=step_interval_sec,
            health_check=health_check,
        )
        self._deployments[name] = deployment
        return deployment

    async def start(self, name: str) -> bool:
        """启动灰度发布。"""
        deployment = self._deployments.get(name)
        if not deployment:
            return False
        if deployment.status in (CanaryStatus.RUNNING, CanaryStatus.HEALTHY):
            return False
        deployment.status = CanaryStatus.RUNNING
        deployment.started_at = time.time()
        deployment.current_percentage = deployment.initial_percentage
        self._stats["deployments_started"] += 1
        # 启动后台任务
        self._tasks[name] = asyncio.create_task(
            self._run_canary(deployment),
            name=f"canary-{name}",
        )
        return True

    async def rollback(self, name: str, *, reason: str = "") -> bool:
        """回滚到旧版本。"""
        deployment = self._deployments.get(name)
        if not deployment:
            return False
        async with self._lock:
            deployment.status = CanaryStatus.ROLLED_BACK
            deployment.current_percentage = 0.0
            deployment.completed_at = time.time()
            self._stats["deployments_rolled_back"] += 1
            logger.warning(
                "灰度回滚: %s reason=%s", name, reason,
            )
        # 取消任务
        task = self._tasks.pop(name, None)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except Exception:
                pass
        return True

    async def _run_canary(self, deployment: CanaryDeployment) -> None:
        """后台执行灰度发布。"""
        try:
            while deployment.current_percentage < deployment.target_percentage:
                await asyncio.sleep(deployment.step_interval_sec)
                # 健康度检查
                if deployment.health_check:
                    try:
                        health = await self._run_health_check(deployment)
                        deployment.last_health = health
                        if not health.is_healthy():
                            await self.rollback(
                                deployment.name,
                                reason=f"unhealthy: error_rate={health.error_rate} p99={health.p99_latency_ms}ms",
                            )
                            return
                    except Exception as e:
                        logger.error("健康度检查异常: %s", e)
                # 进入下一阶段
                next_pct = deployment.next_step()
                deployment.current_percentage = next_pct
                logger.info(
                    "灰度 %s 推进: %s%%", deployment.name, next_pct,
                )
            # 100% 完成
            deployment.status = CanaryStatus.COMPLETED
            deployment.completed_at = time.time()
            self._stats["deployments_completed"] += 1
            logger.info("灰度 %s 已完成 100%%", deployment.name)
        except asyncio.CancelledError:
            logger.info("灰度 %s 任务被取消", deployment.name)
        except Exception as e:
            logger.error("灰度 %s 异常: %s", deployment.name, e)
            await self.rollback(deployment.name, reason=f"exception: {e}")

    async def _run_health_check(
        self, deployment: CanaryDeployment,
    ) -> HealthCheck:
        """执行健康度检查。"""
        if not deployment.health_check:
            return HealthCheck(success=True, error_rate=0, p99_latency_ms=0, sample_size=0)
        result = deployment.health_check()
        if asyncio.iscoroutine(result):
            result = await result
        return result

    def get(self, name: str) -> CanaryDeployment | None:
        return self._deployments.get(name)

    def list(self) -> list[CanaryDeployment]:
        return list(self._deployments.values())

    def in_canary(self, name: str, user_id: str) -> bool:
        """判断用户是否在灰度版本中。"""
        deployment = self._deployments.get(name)
        if not deployment:
            return False
        return deployment.in_canary(user_id)

    def stats(self) -> dict[str, Any]:
        return {
            **self._stats,
            "active": sum(
                1 for d in self._deployments.values()
                if d.status in (CanaryStatus.RUNNING, CanaryStatus.HEALTHY)
            ),
            "total_deployments": len(self._deployments),
        }


# 全局管理器
_manager: CanaryManager | None = None


def get_canary_manager() -> CanaryManager:
    global _manager
    if _manager is None:
        _manager = CanaryManager()
    return _manager


__all__ = [
    "CanaryStatus",
    "HealthCheck",
    "CanaryDeployment",
    "CanaryManager",
    "get_canary_manager",
]
