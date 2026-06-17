"""EasyOCR backend - multilingual fallback.

EasyOCR 优势:
  - 多语言支持(80+ 语言)
  - GPU/CPU 自适应
  - 文本框+置信度+文字内容

性能:
  - 模型首次加载 30s+(下载 ~200MB)
  - CPU 单图 1-3s
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from app.core.logging import get_logger
from app.services.ocr.base import OcrBackend, OcrBackendAdapter, OcrInput, OcrResult

logger = get_logger("audit.ocr.easy")


class EasyOcrBackend(OcrBackendAdapter):
    """EasyOCR 适配器 - 多语言通用回退。"""

    name = OcrBackend.EASY

    def __init__(
        self,
        languages: list[str] | None = None,
        gpu: bool = False,
    ) -> None:
        self.languages = languages or ["ch_sim", "en"]
        self.gpu = gpu
        self._reader: Any = None

    def is_available(self) -> bool:
        try:
            import easyocr  # noqa: F401
            return True
        except ImportError:
            return False

    def initialize(self) -> None:
        try:
            import easyocr  # type: ignore
            logger.info(
                "EasyOCR 初始化中 (langs=%s, gpu=%s) - 首次较慢...",
                self.languages, self.gpu,
            )
            self._reader = easyocr.Reader(self.languages, gpu=self.gpu)
            logger.info("EasyOCR 初始化完成")
        except Exception as e:
            raise RuntimeError(f"EasyOCR 初始化失败: {e}") from e

    def _recognize_sync(self, source: OcrInput, **kwargs: Any) -> OcrResult:
        if self._reader is None:
            return OcrResult(
                text="",
                backend=self.name,
                error="EasyOCR 未初始化",
            )

        start = time.perf_counter()
        try:
            # EasyOCR readtext 接受 str/Path/bytes/numpy
            if isinstance(source, (str, Path)):
                input_arg = str(source)
            elif isinstance(source, bytes):
                input_arg = source
            else:
                # PIL.Image → numpy
                try:
                    import numpy as np
                    input_arg = np.array(source)
                except Exception as e:
                    raise ValueError(f"无法转换 PIL.Image: {e}") from e

            results = self._reader.readtext(input_arg)
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            logger.warning("EasyOCR 识别失败: %s", e)
            return OcrResult(
                text="",
                backend=self.name,
                duration_ms=duration,
                error=str(e),
            )

        blocks: list[dict[str, Any]] = []
        text_parts: list[str] = []
        confidences: list[float] = []

        try:
            for line in results:
                if not line or len(line) < 3:
                    continue
                box, text, conf = line[0], line[1], line[2]
                if text:
                    text_parts.append(str(text))
                    confidences.append(float(conf))
                    blocks.append({
                        "text": str(text),
                        "confidence": float(conf),
                        "box": [[float(x) for x in pt] for pt in (box or [])],
                    })
        except Exception as e:
            logger.warning("EasyOCR 结果解析失败: %s", e)

        duration = (time.perf_counter() - start) * 1000
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        return OcrResult(
            text="\n".join(text_parts),
            backend=self.name,
            confidence=avg_conf,
            blocks=blocks,
            duration_ms=duration,
        )
