"""Health monitoring mixin for UnifiedKnowledgeBase."""

import asyncio
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from app.core.logger import logger
from app.services.knowledge.models import ComponentStatus
from app.core.logger import logger
# logger migrated to app.core.logger
class UnifiedKnowledgeBaseHealthMixin:
    """Health monitoring functionality for UnifiedKnowledgeBase.

    Requires the host class to provide:
    - self.db: asyncpg.Connection
    - self.vector_index: FAISSVectorIndex
    - self.cache: RedisCacheManager
    - self.mq: MessageQueueManager
    - self.component_status: Dict[str, ComponentStatus]
    - self.degraded_mode: bool
    - self.degraded_reason: str
    """

    # ── Health monitoring ──

    async def start_health_monitoring(self) -> None:
        if self._running:
            return
        self._running = True
        self._health_check_task = asyncio.create_task(self._health_check_loop())
        logger.info(f"健康检查循环已启动，间隔: {self._health_check_interval}秒")

    async def stop_health_monitoring(self) -> None:
        self._running = False
        if self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError as exc:
                logger.warning(f"[services.knowledge.health] Unhandled Attribute(value=Name(id='asyncio', ctx=Load()), attr='CancelledError', ctx=Load()): {exc}", exc_info=True)
                pass
            self._health_check_task = None
        logger.info("健康检查循环已停止")

    async def _health_check_loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(self._health_check_interval)
                await self.health_check()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"健康检查循环异常: {e}")

    def register_alert_callback(self, callback: Callable) -> None:
        self.alert_callbacks.append(callback)

    async def _trigger_alert(self, component: str, message: str) -> None:
        alert_data = {
            "component": component,
            "message": message,
            "timestamp": datetime.now().isoformat(),
            "healthy": self.component_status[component].healthy,
            "error_count": self.component_status[component].error_count,
        }
        for callback in self.alert_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(alert_data)
                else:
                    callback(alert_data)
            except Exception as e:
                logger.error(f"告警回调执行失败: {e}")

    def get_metrics_report(self) -> dict:
        report = {
            "timestamp": datetime.now().isoformat(),
            "degraded_mode": self.degraded_mode,
            "degraded_reason": self.degraded_reason,
            "components": {},
        }

        for name, status in self.component_status.items():
            report["components"][name] = {
                "healthy": status.healthy,
                "request_count": status.request_count,
                "success_count": status.success_count,
                "success_rate": round(status.success_rate, 4),
                "avg_latency_ms": round(status.avg_latency_ms, 2),
                "last_latency_ms": round(status.last_latency_ms, 2),
                "error_count": status.error_count,
                "error_message": status.error_message,
                "last_check": status.last_check.isoformat() if status.last_check else None,
                "last_success": status.last_success.isoformat() if status.last_success else None,
            }

        return report

    # ── Initialization ──

    async def initialize(self) -> bool:
        logger.info("开始初始化统一知识库服务...")

        try:
            for component in self.startup_order:
                success = await self._initialize_component(component)
                if not success:
                    logger.warning(f"组件 {component} 初始化失败")
                    if component in ["database", "vector_index"]:
                        logger.error(f"关键组件 {component} 初始化失败，启用降级模式")
                        self.degraded_mode = True
                        self.degraded_reason = f"关键组件 {component} 初始化失败"
                        return False

            await self.start_health_monitoring()

            logger.success("统一知识库服务初始化完成")
            return True

        except Exception as e:
            logger.error(f"知识库初始化失败: {e}")
            self.degraded_mode = True
            self.degraded_reason = f"初始化异常: {str(e)}"
            return False

    async def _initialize_component(self, component: str) -> bool:
        start = datetime.now()
        try:
            checks = {
                "database": self._check_database_health,
                "vector_index": self._check_vector_index_health,
                "cache": self._check_cache_health,
                "message_queue": self._check_mq_health,
                "hybrid_search": self._check_hybrid_search_health,
            }
            checker = checks.get(component)
            if not checker:
                logger.warning(f"未知组件: {component}")
                return False

            result = await checker()
            latency_ms = (datetime.now() - start).total_seconds() * 1000

            if result:
                self.component_status[component].record_success(latency_ms)
            else:
                raise Exception(self.component_status[component].error_message or "健康检查失败")

            return result

        except Exception as e:
            latency_ms = (datetime.now() - start).total_seconds() * 1000
            self.component_status[component].record_error(e)
            logger.error(f"组件 {component} 检查失败: {e}")
            return False

    async def _check_database_health(self) -> bool:
        try:
            result = await self.db.fetchval("SELECT 1")
            if result == 1:
                self.component_status["database"].healthy = True
                self.component_status["database"].last_check = datetime.now()
                logger.success("数据库连接正常")
                return True
            else:
                self.component_status["database"].healthy = False
                self.component_status["database"].error_message = "数据库查询返回异常"
                logger.error("数据库查询返回异常")
                return False
        except Exception as e:
            self.component_status["database"].healthy = False
            self.component_status["database"].error_message = str(e)
            logger.error(f"数据库连接失败: {e}")
            return False

    async def _check_vector_index_health(self) -> bool:
        try:
            if not self.vector_index or not self.vector_index.index:
                self.component_status["vector_index"].healthy = False
                self.component_status["vector_index"].error_message = "向量索引未加载"
                logger.error("向量索引未加载")
                return False

            if hasattr(self.vector_index, "config"):
                dim = self.vector_index.config.VECTOR_DIM
                if dim != 384:
                    logger.warning(f"向量索引维度异常: {dim} (期望384)")

            try:
                results = await self.vector_index.search("测试", 1, 0.0)
                if results is not None:
                    self.component_status["vector_index"].healthy = True
                    self.component_status["vector_index"].last_check = datetime.now()
                    logger.success("向量索引功能正常")
                    return True
                else:
                    self.component_status["vector_index"].healthy = False
                    self.component_status["vector_index"].error_message = "向量搜索返回空结果"
                    return False
            except Exception as e:
                self.component_status["vector_index"].healthy = False
                self.component_status["vector_index"].error_message = f"向量搜索失败: {e}"
                return False

        except Exception as e:
            self.component_status["vector_index"].healthy = False
            self.component_status["vector_index"].error_message = str(e)
            logger.error(f"向量索引检查失败: {e}")
            return False

    async def _check_cache_health(self) -> bool:
        try:
            test_key = "health_check"
            test_value = "ok"
            await self.cache.set(test_key, test_value, ttl=5)
            cached_value = await self.cache.get(test_key)

            if cached_value == test_value:
                self.component_status["cache"].healthy = True
                self.component_status["cache"].last_check = datetime.now()
                logger.success("缓存连接正常")
                return True
            else:
                self.component_status["cache"].healthy = False
                self.component_status["cache"].error_message = "缓存数据不一致"
                logger.error("缓存数据不一致")
                return False

        except Exception as e:
            self.component_status["cache"].healthy = False
            self.component_status["cache"].error_message = str(e)
            logger.warning(f"缓存连接失败: {e}，降级到无缓存模式")
            return True

    async def _check_mq_health(self) -> bool:
        try:
            if hasattr(self.mq, "is_connected"):
                if self.mq.is_connected():
                    self.component_status["message_queue"].healthy = True
                    self.component_status["message_queue"].last_check = datetime.now()
                    logger.success("消息队列连接正常")
                    return True
                else:
                    self.component_status["message_queue"].healthy = False
                    self.component_status["message_queue"].error_message = "消息队列未连接"
                    logger.warning("消息队列未连接，降级到无消息队列模式")
                    return True
            else:
                self.component_status["message_queue"].healthy = True
                logger.info("消息队列功能可用")
                return True

        except Exception as e:
            self.component_status["message_queue"].healthy = False
            self.component_status["message_queue"].error_message = str(e)
            logger.warning(f"消息队列检查失败: {e}，降级到无消息队列模式")
            return True

    async def _check_hybrid_search_health(self) -> bool:
        try:
            if self.component_status["vector_index"].healthy and self.component_status["cache"].healthy:
                self.component_status["hybrid_search"].healthy = True
                self.component_status["hybrid_search"].last_check = datetime.now()
                logger.success("混合搜索组件正常")
                return True
            else:
                self.component_status["hybrid_search"].healthy = False
                missing = []
                if not self.component_status["vector_index"].healthy:
                    missing.append("向量索引")
                if not self.component_status["cache"].healthy:
                    missing.append("缓存")
                self.component_status["hybrid_search"].error_message = f"依赖组件缺失: {', '.join(missing)}"
                logger.warning(f"混合搜索依赖组件缺失: {', '.join(missing)}")
                return True

        except Exception as e:
            self.component_status["hybrid_search"].healthy = False
            self.component_status["hybrid_search"].error_message = str(e)
            logger.warning(f"混合搜索检查失败: {e}，降级到向量搜索模式")
            return True

    async def get_health_status(self) -> Dict[str, Any]:
        status = {
            "overall": not self.degraded_mode,
            "degraded_mode": self.degraded_mode,
            "degraded_reason": self.degraded_reason if self.degraded_mode else "",
            "components": {},
        }

        for name, comp in self.component_status.items():
            status["components"][name] = {
                "healthy": comp.healthy,
                "last_check": comp.last_check.isoformat() if comp.last_check else None,
                "error_count": comp.error_count,
                "error_message": comp.error_message,
            }

        return status

    async def health_check(self) -> bool:
        all_healthy = True

        for component in ["database", "vector_index", "cache", "message_queue", "hybrid_search"]:
            if component not in self.component_status:
                continue

            start = datetime.now()
            try:
                checks = {
                    "database": self._check_database_health,
                    "vector_index": self._check_vector_index_health,
                    "cache": self._check_cache_health,
                    "message_queue": self._check_mq_health,
                    "hybrid_search": self._check_hybrid_search_health,
                }
                checker = checks.get(component)
                if not checker:
                    continue

                result = await checker()
                latency_ms = (datetime.now() - start).total_seconds() * 1000

                if result:
                    self.component_status[component].record_success(latency_ms)
                else:
                    raise Exception(self.component_status[component].error_message or "健康检查失败")

            except Exception as e:
                latency_ms = (datetime.now() - start).total_seconds() * 1000
                self.component_status[component].record_error(e)
                all_healthy = False

                if component in ["database", "vector_index"]:
                    self.degraded_mode = True
                    self.degraded_reason = f"关键组件 {component} 健康检查失败"
                    await self._trigger_alert(component, str(e))

        if not all_healthy and not self.degraded_mode:
            self.degraded_mode = True
            self.degraded_reason = "部分组件健康检查失败"

        if self.degraded_mode:
            if all(
                self.component_status[c].healthy
                for c in ["database", "vector_index"]
                if c in self.component_status
            ):
                self.degraded_mode = False
                self.degraded_reason = ""
                logger.info("系统从降级模式恢复")

        return not self.degraded_mode
