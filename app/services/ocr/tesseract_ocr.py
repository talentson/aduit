"""Tesseract backend - lightweight fallback via pytesseract.

Tesseract 优势:
  - 轻量级,无 ML 模型
  - 速度快(CPU < 100ms/图)
  - 多语言数据文件 ~30MB

注意:
  - 需要系统安装 tesseract-ocr 与 tesseract-osd
  - 需要中文语言包: tesseract-ocr-chi-sim
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from app.core.logging import get_logger
from app.services.ocr.base import OcrBackend, OcrBackendAdapter, OcrInput, OcrResult

logger = get_logger("audit.ocr.tesseract")


class TesseractBackend(OcrBackendAdapter):
    """Tesseract 适配器 - 轻量级回退。"""

    name = OcrBackend.TESSERACT

    def __init__(self, lang: str = "chi_sim+eng") -> None:
        self.lang = lang

    def is_available(self) -> bool:
        try:
            import pytesseract  # type: ignore  # noqa: F401
            return True
        except ImportError:
            return False

    def initialize(self) -> None:
        # pytesseract 无需加载模型,只需确认 tesseract 二进制可用
        try:
            import pytesseract
            # 调用一次空识别检测二进制是否可用
            pytesseract.get_tesseract_version()
        except Exception as e:
            raise RuntimeError(
                f"Tesseract 不可用 (需安装 tesseract-ocr 与 tesseract-ocr-chi-sim): {e}"
            ) from e

    def _to_pil(self, source: OcrInput) -> Any:
        from PIL import Image

        if isinstance(source, (str, Path)):
            return Image.open(str(source))
        if isinstance(source, bytes):
            from io import BytesIO
            return Image.open(BytesIO(source))
        if hasattr(source, "size"):  # PIL.Image
            return source
        raise TypeError(f"不支持的输入类型: {type(source)}")

    def _recognize_sync(self, source: OcrInput, **kwargs: Any) -> OcrResult:
        start = time.perf_counter()
        try:
            import pytesseract
            from PIL import Image

            img = self._to_pil(source)
            text = pytesseract.image_to_string(img, lang=self.lang)
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            logger.warning("Tesseract 识别失败: %s", e)
            return OcrResult(
                text="",
                backend=self.name,
                duration_ms=duration,
                error=str(e),
            )

        duration = (time.perf_counter() - start) * 1000
        return OcrResult(
            text=text or "",
            backend=self.name,
            confidence=0.0,  # pytesseract 不直接提供整页置信度
            duration_ms=duration,
        )
