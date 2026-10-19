"""OCR backend abstraction.

设计目标:
  - Strategy 模式: 每个后端实现统一接口
  - 优先级: PaddleOCR > EasyOCR > Tesseract
  - 健康检查: 启动时验证后端可用,失败则降级
  - 异步执行: 同步阻塞调用通过 run_in_executor 包装
  - 图像与 PDF 输入: 接口支持 str/Path/bytes/PIL.Image
"""
from __future__ import annotations

import abc
import asyncio
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Union

from PIL import Image

from app.core.logging import get_logger

logger = get_logger("audit.ocr.base")


class OcrBackend(StrEnum):
    """OCR 后端标识。"""

    PADDLE = "paddle"        # 优先级 1 - 中文识别精度最高
    EASY = "easy"            # 优先级 2 - 多语言通用
    TESSERACT = "tesseract"  # 优先级 3 - 轻量级回退
    NONE = "none"            # 全部不可用


@dataclass(slots=True, frozen=True)
class OcrResult:
    """OCR 识别结果 - 统一返回格式。"""

    text: str
    backend: OcrBackend
    confidence: float = 0.0
    blocks: list[dict[str, Any]] = field(default_factory=list)
    duration_ms: float = 0.0
    error: str | None = None

    @property
    def is_empty(self) -> bool:
        return not self.text or not self.text.strip()

    @property
    def is_success(self) -> bool:
        return self.error is None and not self.is_empty


# ─── 输入类型联合 ───
OcrInput = Union[str, Path, bytes, Image.Image]


class OcrBackendAdapter(abc.ABC):
    """OCR 后端适配器抽象基类。

    所有后端必须实现:
      - name: 后端标识
      - is_available(): 模块是否可导入(不强制初始化模型)
      - initialize(): 加载模型(可能耗时,失败抛错)
      - recognize(): 执行识别,返回 OcrResult
    """

    name: OcrBackend = OcrBackend.NONE

    @abc.abstractmethod
    def is_available(self) -> bool:
        """检测依赖是否已安装(轻量级)。"""
        raise NotImplementedError

    @abc.abstractmethod
    def initialize(self) -> None:
        """加载模型(可能耗时,失败时抛 RuntimeError)。"""
        raise NotImplementedError

    @abc.abstractmethod
    def _recognize_sync(self, source: OcrInput, **kwargs: Any) -> OcrResult:
        """同步执行 OCR - 子类核心实现（**私有**，调用方请走下面两个公开入口）。"""
        raise NotImplementedError

    def recognize_sync(self, source: OcrInput, **kwargs: Any) -> OcrResult:
        """**公开**的同步识别入口（Fix round 1 F-5.2）。

        为什么要有它：`OcrRegistry` 的两条路径此前只能调 `backend._recognize_sync(...)`
        —— 跨对象访问下划线成员，等于把"子类内部实现"变成注册表的依赖。
        语义与 `recognize()` 完全一致：同样要求已 `prepare()`（否则抛 `RuntimeError`），
        同样只是把子类核心实现交出去，不做任何降级（降级是 registry 的职责）。

        给谁用：已经跑在线程里的调用方（`app/services/ocr/registry.py` 的
        `recognize_sync()`/`_try_fallback_sync()`）。从事件循环上调它会阻塞循环，
        那种调用方请用 `recognize()`。
        """
        if not self._initialized:
            raise RuntimeError(f"{self.name.value} 未初始化")
        return self._recognize_sync(source, **kwargs)

    async def recognize(self, source: OcrInput, **kwargs: Any) -> OcrResult:
        """异步执行 OCR - 通过 executor 包装同步调用。

        优点: 适配 FastAPI 异步事件循环,不阻塞其他请求。
        """
        if not self._initialized:
            raise RuntimeError(f"{self.name.value} 未初始化")

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None, lambda: self._recognize_sync(source, **kwargs)
        )

    # ─── 内部状态 ───
    _initialized: bool = False

    def _ensure_initialized(self) -> None:
        if not self._initialized:
            self.initialize()
            self._initialized = True

    def prepare(self) -> None:
        """准备后端: 检测可用性 → 初始化 → 标记可用。

        Raises:
            RuntimeError: 当依赖缺失或初始化失败时
        """
        if not self.is_available():
            raise RuntimeError(f"{self.name.value} 依赖未安装")
        self.initialize()
        self._initialized = True
        logger.info("OCR 后端就绪: %s", self.name.value)

    @property
    def initialized(self) -> bool:
        return self._initialized
