"""PaddleOCR backend - highest accuracy for Chinese text.

PaddleOCR 优势:
  - 中文识别精度业界领先(PP-OCRv6 模型，随 paddleocr 3.x 提供)
  - 支持中英文混合、竖排、手写体
  - 轻量级: 移动端 < 10MB,服务器端 ~100MB
  - 支持方向检测、文字行检测

性能考虑:
  - 模型首次加载 5-15s(下载/解压)
  - 单张图识别 < 500ms (CPU)
  - 通过单例模式复用 OCR 引擎

降级策略:
  - 未安装 paddleocr / paddlepaddle → RuntimeError
  - 初始化失败 → RuntimeError
  - 识别异常 → 返回错误结果(由 registry 决定降级)
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from app.core.logging import get_logger
from app.services.ocr.base import OcrBackend, OcrBackendAdapter, OcrInput, OcrResult

logger = get_logger("audit.ocr.paddle")


class PaddleOcrBackend(OcrBackendAdapter):
    """PaddleOCR 适配器 - 中文识别首选。"""

    name = OcrBackend.PADDLE

    def __init__(
        self,
        lang: str = "ch",
        use_angle_cls: bool = True,
        use_gpu: bool = False,
        enable_mkldnn: bool = True,
        show_log: bool = False,
        ocr_version: str = "PP-OCRv6",
    ) -> None:
        self.lang = lang
        self.use_angle_cls = use_angle_cls
        self.use_gpu = use_gpu
        self.enable_mkldnn = enable_mkldnn
        self.show_log = show_log
        self.ocr_version = ocr_version
        self._ocr: Any = None  # 延迟到 initialize()

    def is_available(self) -> bool:
        """检测 paddleocr 与 paddlepaddle 是否已安装。"""
        try:
            import paddleocr  # noqa: F401
            return True
        except ImportError:
            return False

    def initialize(self) -> None:
        """加载 PaddleOCR 模型 - 首次 5-15s。

        Raises:
            RuntimeError: 依赖缺失或加载失败
        """
        try:
            from paddleocr import PaddleOCR  # type: ignore
        except ImportError as e:
            raise RuntimeError(
                "paddleocr 未安装。请执行: pip install paddleocr paddlepaddle"
            ) from e

        try:
            logger.info(
                "PaddleOCR 初始化中 (lang=%s, gpu=%s, mkldnn=%s, version=%s)...",
                self.lang, self.use_gpu, self.enable_mkldnn, self.ocr_version,
            )
            # 兼容 PaddleOCR 2.6+ 与 3.x API；PP-OCRv6 随 3.x 提供
            kwargs: dict[str, Any] = {
                "use_angle_cls": self.use_angle_cls,
                "lang": self.lang,
                "show_log": self.show_log,
                "use_gpu": self.use_gpu,
                "enable_mkldnn": self.enable_mkldnn,
            }
            # ocr_version 仅 PaddleOCR 3.x 支持；2.x 传此参数会报错，故按主版本号判定后附加
            try:
                import paddleocr as _po  # type: ignore

                _major = _po.__version__.split(".")[0]
                if _major.isdigit() and int(_major) >= 3:
                    kwargs["ocr_version"] = self.ocr_version
            except Exception:
                pass
            self._ocr = PaddleOCR(**kwargs)
            logger.info("PaddleOCR 初始化完成")
        except Exception as e:
            raise RuntimeError(f"PaddleOCR 初始化失败: {e}") from e

    def _to_ocr_input(self, source: OcrInput) -> Any:
        """将不同类型输入转换为 PaddleOCR 接受的格式。

        PaddleOCR 接受: str 路径 / numpy.ndarray / bytes
        """
        if isinstance(source, (str, Path)):
            return str(source)
        if isinstance(source, bytes):
            # bytes → numpy array
            try:
                from io import BytesIO

                import numpy as np
                from PIL import Image
                img = Image.open(BytesIO(source))
                return np.array(img)
            except Exception as e:
                raise ValueError(f"无法解码图片字节: {e}") from e
        if hasattr(source, "size"):  # PIL.Image
            try:
                import numpy as np
                return np.array(source)
            except Exception as e:
                raise ValueError(f"无法转换 PIL.Image: {e}") from e
        raise TypeError(f"不支持的输入类型: {type(source)}")

    def _call_engine(self, img: Any) -> Any:
        """版本无关的识别调用：PaddleOCR 3.x 用 predict()，2.x 用 ocr()。"""
        if self._ocr is None:
            return None
        try:
            import paddleocr as _po  # type: ignore

            _major = _po.__version__.split(".")[0]
            if _major.isdigit() and int(_major) >= 3:
                return self._ocr.predict(img)
        except Exception:
            pass
        return self._ocr.ocr(img, cls=self.use_angle_cls)

    def _recognize_sync(self, source: OcrInput, **kwargs: Any) -> OcrResult:
        """执行 PaddleOCR 识别（兼容 2.x/3.x 返回结构）。"""
        start = time.perf_counter()
        if self._ocr is None:
            return OcrResult(
                text="",
                backend=self.name,
                error="PaddleOCR 未初始化",
            )

        try:
            img = self._to_ocr_input(source)
            raw = self._call_engine(img)
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            logger.warning("PaddleOCR 识别失败: %s", e)
            return OcrResult(
                text="",
                backend=self.name,
                duration_ms=duration,
                error=str(e),
            )

        blocks: list[dict[str, Any]] = []
        text_parts: list[str] = []
        confidences: list[float] = []

        def _ingest(texts: list, scores: list, polys: list) -> None:
            for i, t in enumerate(texts):
                if not t:
                    continue
                conf = float(scores[i]) if i < len(scores) else 0.0
                poly = polys[i] if i < len(polys) else []
                text_parts.append(str(t))
                confidences.append(conf)
                blocks.append({
                    "text": str(t),
                    "confidence": conf,
                    "box": [[float(x) for x in pt] for pt in poly] if poly else [],
                })

        try:
            # PaddleOCR 3.x: predict() 返回 OCRResult 列表，含 rec_texts/rec_scores/dt_polys
            if raw and hasattr(raw[0], "rec_texts"):
                for res in raw:
                    _ingest(
                        getattr(res, "rec_texts", []) or [],
                        getattr(res, "rec_scores", []) or [],
                        getattr(res, "dt_polys", []) or [],
                    )
            # PaddleOCR 2.x: ocr() 返回 [[(box, (text, conf)), ...]]
            elif raw and raw[0]:
                for line in raw[0]:
                    if not line:
                        continue
                    # line: (box, (text, conf)) 或 (box, text, conf)
                    if len(line) >= 2 and isinstance(line[1], tuple) and len(line[1]) == 2:
                        box = line[0]
                        text, conf = line[1]
                    elif len(line) >= 3:
                        box, text, conf = line[0], line[1], line[2]
                    else:
                        continue
                    if text:
                        text_parts.append(str(text))
                        confidences.append(float(conf))
                        blocks.append({
                            "text": str(text),
                            "confidence": float(conf),
                            "box": [[float(x) for x in pt] for pt in box] if box else [],
                        })
        except Exception as e:
            logger.warning("PaddleOCR 结果解析失败: %s", e)

        duration = (time.perf_counter() - start) * 1000
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        return OcrResult(
            text="\n".join(text_parts),
            backend=self.name,
            confidence=avg_conf,
            blocks=blocks,
            duration_ms=duration,
        )
