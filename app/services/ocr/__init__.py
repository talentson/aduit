"""OCR 公共 API - 统一入口。

使用方式:
    from app.services.ocr import get_ocr_registry

    registry = await get_ocr_registry()
    result = await registry.recognize("image.png")
    print(result.text)
"""
from app.services.ocr.base import (
    OcrBackend,
    OcrBackendAdapter,
    OcrInput,
    OcrResult,
)
from app.services.ocr.registry import (
    OcrRegistry,
    OcrStats,
    get_ocr_registry,
    reset_ocr_registry,
)

__all__ = [
    "OcrBackend",
    "OcrBackendAdapter",
    "OcrInput",
    "OcrRegistry",
    "OcrResult",
    "OcrStats",
    "get_ocr_registry",
    "reset_ocr_registry",
]
