"""OCR backend registry - priority-based selection with graceful degradation.

设计目标:
  - 按优先级尝试后端: paddle → easy → tesseract
  - 后端不可用时自动降级,无需上层处理
  - 单例模式: 进程级共享 reader 池
  - 配置覆盖: 允许通过设置指定首选后端
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any

from app.core.logging import get_logger
from app.services.ocr.base import OcrBackend, OcrBackendAdapter, OcrInput, OcrResult

logger = get_logger("audit.ocr.registry")


# 后端优先级顺序 - PaddleOCR 最高优先级
DEFAULT_PRIORITY: list[OcrBackend] = [
    OcrBackend.PADDLE,
    OcrBackend.EASY,
    OcrBackend.TESSERACT,
]


@dataclass(slots=True, frozen=True)
class OcrStats:
    """OCR 调用统计 - 用于监控与降级决策。"""

    total_calls: int = 0
    success_calls: int = 0
    failed_calls: int = 0
    fallbacks: int = 0  # 降级次数
    avg_duration_ms: float = 0.0
    by_backend: dict[str, int] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.by_backend is None:
            # frozen dataclass 不允许直接赋值,改用 object.__setattr__
            object.__setattr__(self, "by_backend", {})


class OcrRegistry:
    """OCR 后端注册表(单例)。

    用法:
        registry = OcrRegistry()
        result = await registry.recognize("image.png")

    内部:
        - 按优先级维护已初始化的后端
        - 首个可用的后端完成识别即返回
        - 全部失败时返回错误结果
    """

    def __init__(self, priority: list[OcrBackend] | None = None) -> None:
        self._priority: list[OcrBackend] = list(priority or DEFAULT_PRIORITY)
        self._backends: dict[OcrBackend, OcrBackendAdapter] = {}
        self._lock = asyncio.Lock()
        self._initialized = False
        self._stats = OcrStats()
        self._stats_lock = asyncio.Lock()
        # 强制指定后端(环境变量 OCR_BACKEND=paddle|easy|tesseract)
        forced = os.environ.get("OCR_BACKEND", "").strip().lower()
        if forced:
            try:
                self._forced_backend = OcrBackend(forced)
                logger.info("OCR 后端被环境变量强制指定: %s", forced)
            except ValueError:
                self._forced_backend = None
        else:
            self._forced_backend = None

    @property
    def active_backend(self) -> OcrBackend | None:
        """返回当前已激活的后端(已初始化且可用)。"""
        for backend_name in self._priority:
            if backend_name in self._backends:
                return backend_name
        return None

    @property
    def stats(self) -> OcrStats:
        return self._stats

    async def initialize(self) -> None:
        """初始化所有可用后端(按优先级)。

        - 仅初始化第一个可用的后端(节省资源)
        - 其余作为热备,在当前后端失败时动态激活
        """
        async with self._lock:
            if self._initialized:
                return
            self._initialized = True

            # 如果强制指定了后端,只尝试该后端
            if self._forced_backend is not None:
                self._priority = [self._forced_backend]

            for backend_name in self._priority:
                backend = self._create_backend(backend_name)
                if backend is None:
                    continue
                try:
                    backend.prepare()
                    self._backends[backend_name] = backend
                    logger.info("OCR 后端激活: %s", backend_name.value)
                    # 首个可用后端就够了,其余热备
                    break
                except Exception as e:
                    logger.warning(
                        "OCR 后端 %s 初始化失败: %s", backend_name.value, e,
                    )

            if not self._backends:
                logger.error("所有 OCR 后端均不可用,系统将降级返回空文本")

    def _create_backend(self, name: OcrBackend) -> OcrBackendAdapter | None:
        """按名称创建后端实例。"""
        if name == OcrBackend.PADDLE:
            from app.services.ocr.paddle_ocr import PaddleOcrBackend
            return PaddleOcrBackend()
        if name == OcrBackend.EASY:
            from app.services.ocr.easy_ocr import EasyOcrBackend
            return EasyOcrBackend()
        if name == OcrBackend.TESSERACT:
            from app.services.ocr.tesseract_ocr import TesseractBackend
            return TesseractBackend()
        return None

    async def _try_fallback(
        self, failed: OcrBackend, source: OcrInput, **kwargs: Any
    ) -> OcrResult:
        """当前后端失败时,尝试其他后端。"""
        # 找出未尝试过的后端
        for backend_name in self._priority:
            if backend_name == failed:
                continue
            backend = self._create_backend(backend_name)
            if backend is None or not backend.is_available():
                continue
            try:
                backend.prepare()
                self._backends[backend_name] = backend
                async with self._stats_lock:
                    self._stats = OcrStats(
                        total_calls=self._stats.total_calls,
                        success_calls=self._stats.success_calls,
                        failed_calls=self._stats.failed_calls,
                        fallbacks=self._stats.fallbacks + 1,
                        avg_duration_ms=self._stats.avg_duration_ms,
                        by_backend=dict(self._stats.by_backend),
                    )
                logger.info("OCR 降级到后端: %s", backend_name.value)
                result = await backend.recognize(source, **kwargs)
                if result.is_success:
                    return result
            except Exception as e:
                logger.warning("降级后端 %s 失败: %s", backend_name.value, e)
                continue
        # 全部失败
        return OcrResult(
            text="",
            backend=OcrBackend.NONE,
            error="所有 OCR 后端均失败",
        )

    async def recognize(self, source: OcrInput, **kwargs: Any) -> OcrResult:
        """识别输入,自动选择最优后端并处理降级。

        Returns:
            OcrResult - 始终返回,失败时 text="" 且 error 非空
        """
        if not self._initialized:
            await self.initialize()

        # 按优先级尝试已激活的后端
        active_name = self.active_backend
        if active_name is None:
            return OcrResult(
                text="",
                backend=OcrBackend.NONE,
                error="无可用 OCR 后端",
            )

        active = self._backends[active_name]
        try:
            result = await active.recognize(source, **kwargs)
        except Exception as e:
            logger.warning("OCR 后端 %s 调用异常: %s", active_name.value, e)
            result = OcrResult(
                text="",
                backend=active_name,
                error=str(e),
            )

        # 更新统计
        async with self._stats_lock:
            total = self._stats.total_calls + 1
            success = self._stats.success_calls + (1 if result.is_success else 0)
            failed = self._stats.failed_calls + (0 if result.is_success else 1)
            by_b = dict(self._stats.by_backend)
            by_b[result.backend.value] = by_b.get(result.backend.value, 0) + 1
            avg = (
                (self._stats.avg_duration_ms * self._stats.total_calls + result.duration_ms)
                / total
            )
            self._stats = OcrStats(
                total_calls=total,
                success_calls=success,
                failed_calls=failed,
                fallbacks=self._stats.fallbacks,
                avg_duration_ms=avg,
                by_backend=by_b,
            )

        # 失败时尝试降级
        if not result.is_success and len(self._priority) > 1:
            return await self._try_fallback(active_name, source, **kwargs)

        return result

    async def recognize_text(self, source: OcrInput, **kwargs: Any) -> str:
        """便捷方法: 只返回识别文本(降级为字符串)。"""
        result = await self.recognize(source, **kwargs)
        return result.text


# ─── 全局单例 ───
_REGISTRY: OcrRegistry | None = None
_REGISTRY_LOCK = asyncio.Lock()


async def get_ocr_registry() -> OcrRegistry:
    """获取全局 OCR 注册表(单例,惰性初始化)。"""
    global _REGISTRY
    if _REGISTRY is not None:
        return _REGISTRY
    async with _REGISTRY_LOCK:
        if _REGISTRY is None:
            _REGISTRY = OcrRegistry()
            await _REGISTRY.initialize()
    return _REGISTRY


def reset_ocr_registry() -> None:
    """重置全局注册表(仅供测试使用)。"""
    global _REGISTRY
    _REGISTRY = None
