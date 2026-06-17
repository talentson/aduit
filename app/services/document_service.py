"""Document service for file upload and text extraction.

设计要点:
  - OCR 后端: PaddleOCR 优先,降级到 EasyOCR/Tesseract
    (详见 app.services.ocr 模块)
  - 流式大小校验:分块读取,超限立即抛错
  - 统一文本提取入口:支持 str 路径 / BytesIO
  - 容错优先:任何依赖缺失都降级为空字符串 + 警告日志
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import BinaryIO, Union

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.ocr import get_ocr_registry

logger = get_logger("audit.document")


class DocumentService:
    """Service for document management."""

    def __init__(self, upload_dir: str | None = None):
        settings = get_settings()
        self._upload_dir = upload_dir or settings.upload_dir
        self._max_size_mb = settings.max_upload_size_mb

    # ─── 上传(流式大小校验) ───
    async def save_upload(
        self, file: BinaryIO, filename: str, max_size_mb: int | None = None
    ) -> dict:
        """流式分块读取上传文件,超限立即抛错。"""
        upload_path = Path(self._upload_dir)
        upload_path.mkdir(parents=True, exist_ok=True)

        import uuid as _uuid

        file_id = str(_uuid.uuid4())
        safe_name = f"{file_id}_{filename}"
        file_path = upload_path / safe_name

        limit_mb = max_size_mb or self._max_size_mb
        limit_bytes = limit_mb * 1024 * 1024

        chunks: list[bytes] = []
        total = 0
        chunk_size = 64 * 1024  # 64KB

        # 同步 file.read 在协程中可接受(底层 read 是 syscall)
        # 但分块循环尽快检查 size
        while True:
            chunk = file.read(chunk_size)
            if not chunk:
                break
            total += len(chunk)
            if total > limit_bytes:
                # 立即抛错,避免 OOM
                raise ValueError(
                    f"文件超过 {limit_mb}MB 限制 (已读 {total // 1024}KB)"
                )
            chunks.append(chunk)

        content = b"".join(chunks)
        file_path.write_bytes(content)

        return {
            "id": file_id,
            "filename": filename,
            "file_path": str(file_path),
            "file_size": total,
            "content_type": self._guess_content_type(filename),
        }

    # ─── 文本提取统一入口 ───
    async def extract_text(self, source: Union[str, BinaryIO, bytes]) -> str:
        """根据文件后缀选择解析器。source 支持路径、BytesIO、bytes。"""
        if isinstance(source, (bytes, bytearray)):
            # 字节流需要先落到临时位置或读后缀;此处仅支持路径
            return ""

        if hasattr(source, "read"):
            # BinaryIO:仅 txt 走 BytesIO 内存路径,其他类型先看 filename
            name = getattr(source, "name", "")
            suffix = Path(name or "").suffix.lower()
            if suffix == ".txt":
                try:
                    data = source.read()
                    return data.decode("utf-8", errors="replace")
                except Exception as e:
                    logger.warning("BytesIO .txt 解析失败: %s", e)
                    return ""
            # 其它类型无路径,降级返回空
            logger.warning("BytesIO 类型 %s 不支持直接提取,请先保存到磁盘", suffix)
            return ""

        path = Path(source)
        if not path.exists():
            return ""
        suffix = path.suffix.lower()
        try:
            if suffix == ".txt":
                return path.read_text(encoding="utf-8", errors="replace")
            elif suffix == ".pdf":
                return self._parse_pdf(str(path))
            elif suffix in (".docx", ".doc"):
                return self._extract_docx_text(path)
            elif suffix in (".xlsx", ".xls"):
                return self._extract_excel_text(path)
            elif suffix in (".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif"):
                return await self._parse_image(str(path))
            else:
                logger.warning("Unsupported file type: %s", suffix)
                return ""
        except Exception as e:
            logger.error("Text extraction failed for %s: %s", source, e)
            return ""

    # ─── 解析器(原样) ───
    def _extract_docx_text(self, path: Path) -> str:
        try:
            from docx import Document

            doc = Document(str(path))
            return "\n".join([p.text for p in doc.paragraphs])
        except ImportError:
            return "[DOCX文本提取不可用]"
        except Exception as e:
            logger.warning("DOCX 解析失败: %s", e)
            return ""

    def _extract_excel_text(self, path: Path) -> str:
        try:
            import pandas as pd

            dfs = pd.read_excel(str(path), sheet_name=None)
            texts = []
            for sheet_name, df in dfs.items():
                texts.append(f"--- Sheet: {sheet_name} ---")
                texts.append(df.to_string(index=False))
            return "\n".join(texts)
        except ImportError:
            return "[Excel文本提取不可用]"
        except Exception as e:
            logger.warning("Excel 解析失败: %s", e)
            return ""

    async def _parse_image(self, file_path: str) -> str:
        """OCR 图片 - 使用统一 OCR 门面,自动按优先级选择后端(PaddleOCR > EasyOCR > Tesseract)。

        优势:
          - PaddleOCR 中文识别精度业界领先
          - 后端不可用时自动降级
          - 进程级单例复用 reader,避免重复加载模型
        """
        try:
            registry = await get_ocr_registry()
            result = await registry.recognize(file_path)
            if result.error:
                logger.warning(
                    "OCR 识别失败 (backend=%s): %s",
                    result.backend.value, result.error,
                )
            else:
                logger.info(
                    "OCR 识别成功 (backend=%s, conf=%.2f, duration=%.0fms, chars=%d)",
                    result.backend.value, result.confidence,
                    result.duration_ms, len(result.text),
                )
            return result.text
        except Exception as e:
            logger.error("OCR 调用异常: %s", e, exc_info=True)
            return ""

    def _parse_pdf_with_ocr(self, file_path: str) -> str:
        try:
            from pdf2image import convert_from_path

            images = convert_from_path(file_path, first_page=1, last_page=10)
            texts = []
            for img in images:
                text = self._parse_image_from_pil(img)
                if text.strip():
                    texts.append(text)
            return "\n--- Page Break ---\n".join(texts)
        except Exception:
            return ""

    async def _parse_image_from_pil_async(self, img) -> str:
        """异步版本 - 用于 PDF 多页并发 OCR。"""
        try:
            registry = await get_ocr_registry()
            result = await registry.recognize(img)
            return result.text
        except Exception:
            return ""

    def _parse_image_from_pil(self, img) -> str:
        """同步包装(向后兼容) - 实际调用异步 OCR。"""
        try:
            loop = asyncio.new_event_loop()
            try:
                return loop.run_until_complete(self._parse_image_from_pil_async(img))
            finally:
                loop.close()
        except Exception:
            return ""

    async def parse_document(self, source: Union[str, bytes], file_type: str) -> dict:
        """解析文档并提取文本。支持路径或 bytes。"""
        if isinstance(source, bytes):
            # bytes 类型:先写到临时文件
            import tempfile
            import os

            suffix = f".{file_type}" if file_type else ".tmp"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(source)
                tmp_path = tmp.name
            try:
                text = await self.extract_text(tmp_path)
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
        else:
            text = await self.extract_text(source)

        return {"text": text, "file_type": file_type, "length": len(text)}

    # ─── 兼容旧接口 ───
    def _parse_pdf(self, file_path: str) -> str:
        text = ""
        try:
            import fitz  # PyMuPDF

            doc = fitz.open(file_path)
            text = "\n".join(page.get_text() for page in doc)
            doc.close()
        except ImportError:
            try:
                from PyPDF2 import PdfReader

                reader = PdfReader(file_path)
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
            except Exception:
                pass

        # If no text extracted, try OCR (scanned PDF)
        if not text.strip():
            text = self._parse_pdf_with_ocr(file_path)

        return text

    def _parse_docx(self, file_path: str) -> str:
        return self._extract_docx_text(Path(file_path))

    def _parse_xlsx(self, file_path: str) -> str:
        return self._extract_excel_text(Path(file_path))

    def _parse_txt(self, file_path: str) -> str:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()
        except UnicodeDecodeError:
            with open(file_path, "r", encoding="gbk") as f:
                return f.read()

    @staticmethod
    def _guess_content_type(filename: str) -> str:
        suffix = Path(filename).suffix.lower()
        mapping = {
            ".pdf": "application/pdf",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".doc": "application/msword",
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ".xls": "application/vnd.ms-excel",
            ".txt": "text/plain",
            ".csv": "text/csv",
        }
        return mapping.get(suffix, "application/octet-stream")


# ─── 模块级 OCR 后端信息(供健康检查) ───
def get_ocr_backend_info() -> dict:
    """同步获取 OCR 后端信息(供健康检查)。

    注意: 此函数不应触发后端初始化(避免阻塞健康检查)。
    通过环境变量与本地状态推断当前可用后端。
    """
    forced = ""
    try:
        import os
        forced = os.environ.get("OCR_BACKEND", "").strip().lower()
    except Exception:
        pass

    settings = get_settings()
    info: dict = {
        "configured_backend": settings.ocr_backend,
        "fallback_enabled": settings.ocr_fallback_enabled,
        "forced_by_env": forced or None,
        "available_backends": [],
        "active_backend": None,
    }

    # 探测每个后端的可用性(轻量级,仅检测 import)
    try:
        import paddleocr  # noqa: F401
        info["available_backends"].append("paddle")
    except ImportError:
        pass
    try:
        import easyocr  # noqa: F401
        info["available_backends"].append("easy")
    except ImportError:
        pass
    try:
        import pytesseract  # noqa: F401
        info["available_backends"].append("tesseract")
    except ImportError:
        pass

    return info
