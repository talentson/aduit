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
        clean_filename = Path(filename).name
        safe_name = f"{file_id}_{clean_filename}"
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
            elif suffix == ".csv":
                return self._extract_csv_text(path)
            elif suffix == ".md":
                return path.read_text(encoding="utf-8", errors="replace")
            elif suffix == ".json":
                return self._extract_json_text(path)
            elif suffix == ".xml":
                return self._extract_xml_text(path)
            elif suffix == ".pdf":
                return self._parse_pdf(str(path))
            elif suffix in (".docx", ".doc"):
                return self._extract_docx_text(path)
            elif suffix in (".xlsx", ".xls"):
                return self._extract_excel_text(path)
            elif suffix in (".pptx", ".ppt"):
                return self._extract_pptx_text(path)
            elif suffix in (".html", ".htm"):
                return self._extract_html_text(path)
            elif suffix == ".rtf":
                return self._extract_rtf_text(path)
            elif suffix in (".ods", ".odt", ".odp"):
                return self._extract_opendocument_text(path)
            elif suffix == ".epub":
                return self._extract_epub_text(path)
            elif suffix in (".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp", ".svg"):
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
            parts = []
            for para in doc.paragraphs:
                if para.text.strip():
                    parts.append(para.text.strip())
            for table in doc.tables:
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if cells:
                        parts.append(" | ".join(cells))
            return "\n".join(parts)
        except ImportError:
            logger.warning("python-docx 未安装，DOCX文本提取不可用")
            return "[DOCX文本提取不可用，请安装 python-docx: pip install python-docx]"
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

    # ─── 新增解析器 ───

    def _extract_csv_text(self, path: Path) -> str:
        """提取 CSV 文本内容。"""
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning("CSV 解析失败: %s", e)
            return ""

    def _extract_json_text(self, path: Path) -> str:
        """提取 JSON 文本内容。"""
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning("JSON 解析失败: %s", e)
            return ""

    def _extract_xml_text(self, path: Path) -> str:
        """提取 XML 文本内容，去除标签保留纯文本。"""
        try:
            import re
            content = path.read_text(encoding="utf-8", errors="replace")
            # 去除 XML 标签，保留纯文本
            text = re.sub(r"<[^>]+>", " ", content)
            # 压缩多余空白
            text = re.sub(r"\s+", " ", text).strip()
            return text
        except Exception as e:
            logger.warning("XML 解析失败: %s", e)
            return ""

    def _extract_pptx_text(self, path: Path) -> str:
        """提取 PPTX/PPT 文本内容（幻灯片文本+备注）。"""
        if path.suffix.lower() == ".ppt":
            # .ppt 旧格式: python-pptx 不支持，尝试用 LibreOffice 转换或降级
            return self._extract_opendocument_text(path)
        try:
            from pptx import Presentation

            prs = Presentation(str(path))
            slides_text: list[str] = []
            for slide_num, slide in enumerate(prs.slides, 1):
                slide_texts: list[str] = []
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        slide_texts.append(shape.text.strip())
                    # 提取备注
                    if hasattr(shape, "has_notes_frame") and shape.has_notes_frame:
                        notes_text = shape.notes_frame.text.strip()
                        if notes_text:
                            slide_texts.append(f"[备注] {notes_text}")
                if slide_texts:
                    slides_text.append(f"--- 幻灯片{slide_num} ---\n" + "\n".join(slide_texts))
            return "\n\n".join(slides_text)
        except ImportError:
            logger.warning("python-pptx 未安装，PPT 文本提取不可用")
            return "[PPT文本提取不可用，请安装 python-pptx]"
        except Exception as e:
            logger.warning("PPTX 解析失败: %s", e)
            return ""

    def _extract_html_text(self, path: Path) -> str:
        """提取 HTML/HTM 纯文本，去除标签/脚本/样式。"""
        try:
            from bs4 import BeautifulSoup

            content = path.read_text(encoding="utf-8", errors="replace")
            soup = BeautifulSoup(content, "html.parser")
            # 移除脚本和样式
            for tag in soup(["script", "style", "noscript"]):
                tag.decompose()
            text = soup.get_text(separator="\n", strip=True)
            return text
        except ImportError:
            # 降级: 简单正则去除标签
            import re
            try:
                content = path.read_text(encoding="utf-8", errors="replace")
                # 去除 script/style 块
                content = re.sub(r"<script[^>]*>[\s\S]*?</script>", "", content, flags=re.IGNORECASE)
                content = re.sub(r"<style[^>]*>[\s\S]*?</style>", "", content, flags=re.IGNORECASE)
                # 去除 HTML 标签
                text = re.sub(r"<[^>]+>", " ", content)
                text = re.sub(r"\s+", " ", text).strip()
                return text
            except Exception as e:
                logger.warning("HTML 简易解析失败: %s", e)
                return ""
        except Exception as e:
            logger.warning("HTML 解析失败: %s", e)
            return ""

    def _extract_rtf_text(self, path: Path) -> str:
        """提取 RTF 纯文本。"""
        try:
            from rtf import Rtf

            content = path.read_text(encoding="utf-8", errors="replace")
            doc = Rtf(content)
            return doc.get_text()
        except ImportError:
            # 降级: 尝试 striprtf
            try:
                from striprtf import rtf_to_text

                content = path.read_text(encoding="utf-8", errors="replace")
                return rtf_to_text(content)
            except ImportError:
                # 最终降级: 正则粗略提取
                import re
                try:
                    content = path.read_text(encoding="utf-8", errors="replace")
                    # 去除 RTF 控制字
                    text = re.sub(r"\\[a-z]+\d*\s?", " ", content)
                    text = re.sub(r"[{}]", "", text)
                    text = re.sub(r"\s+", " ", text).strip()
                    return text
                except Exception as e:
                    logger.warning("RTF 解析失败: %s", e)
                    return ""
        except Exception as e:
            logger.warning("RTF 解析失败: %s", e)
            return ""

    def _extract_opendocument_text(self, path: Path) -> str:
        """提取 ODS/ODT/ODP 文本（需要 LibreOffice/unoconv 或相关库）。

        优雅降级: 如果缺少转换工具，返回友好提示。
        """
        suffix = path.suffix.lower()
        format_names = {".ods": "OpenDocument表格", ".odt": "OpenDocument文档", ".odp": "OpenDocument演示"}
        format_label = format_names.get(suffix, "OpenDocument")

        # 尝试 1: 用 pandas 读取 ODS
        if suffix == ".ods":
            try:
                import pandas as pd
                dfs = pd.read_excel(str(path), sheet_name=None, engine="odf")
                texts = []
                for sheet_name, df in dfs.items():
                    texts.append(f"--- Sheet: {sheet_name} ---")
                    texts.append(df.to_string(index=False))
                return "\n".join(texts)
            except Exception:
                pass

        # 尝试 2: 用 odfpy 提取 ODT/ODP 文本
        if suffix in (".odt", ".odp"):
            try:
                from odf.opendocument import load as odf_load
                from odf.text import P

                doc = odf_load(str(path))
                paragraphs = doc.getElementsByType(P)
                texts = [str(p) for p in paragraphs if str(p).strip()]
                return "\n".join(texts)
            except ImportError:
                pass
            except Exception as e:
                logger.warning("odfpy 解析 %s 失败: %s", suffix, e)

        # 尝试 3: 用 LibreOffice 命令行转换
        import subprocess
        import tempfile

        libreoffice_cmds = ["libreoffice", "soffice"]
        for cmd in libreoffice_cmds:
            try:
                with tempfile.TemporaryDirectory() as tmp_dir:
                    result = subprocess.run(
                        [cmd, "--headless", "--convert-to", "txt:Text",
                         "--outdir", tmp_dir, str(path)],
                        capture_output=True, text=True, timeout=60,
                    )
                    if result.returncode == 0:
                        txt_path = Path(tmp_dir) / (path.stem + ".txt")
                        if txt_path.exists():
                            return txt_path.read_text(encoding="utf-8", errors="replace")
            except FileNotFoundError:
                continue
            except Exception as e:
                logger.warning("LibreOffice 转换 %s 失败: %s", suffix, e)
                continue

        # 降级: 返回基础信息
        logger.warning(
            "%s 格式解析不可用: 需要安装 odfpy (pip install odfpy) 或 LibreOffice",
            format_label,
        )
        stat = path.stat()
        return (
            f"[{format_label}文件，无法提取文本内容]\n"
            f"文件: {path.name}\n"
            f"大小: {stat.st_size} 字节\n"
            f"提示: 请安装 odfpy (pip install odfpy) 或 LibreOffice 以支持此格式"
        )

    def _extract_epub_text(self, path: Path) -> str:
        """提取 EPUB 电子书文本。"""
        try:
            from ebooklib import epub as epub_lib

            book = epub_lib.read_epub(str(path))
            texts: list[str] = []
            for item in book.get_items_of_type(epub_lib.ITEM_DOCUMENT):
                content = item.get_content().decode("utf-8", errors="replace")
                # 简易去除 HTML 标签
                import re
                # 去除 script/style
                content = re.sub(r"<script[^>]*>[\s\S]*?</script>", "", content, flags=re.IGNORECASE)
                content = re.sub(r"<style[^>]*>[\s\S]*?</style>", "", content, flags=re.IGNORECASE)
                text = re.sub(r"<[^>]+>", " ", content)
                text = re.sub(r"\s+", " ", text).strip()
                if text:
                    texts.append(text)
            return "\n\n".join(texts)
        except ImportError:
            logger.warning("ebooklib 未安装，EPUB 文本提取不可用")
            return "[EPUB文本提取不可用，请安装 ebooklib (pip install ebooklib)]"
        except Exception as e:
            logger.warning("EPUB 解析失败: %s", e)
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
            import os
            import tempfile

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

    async def analyze_document(self, file_path: str) -> dict:
        """智能解析文档：提取结构化内容、关键数据、附件、潜在问题。"""
        from app.services.document_analyzer import get_analyzer
        path = Path(file_path)
        if not path.exists():
            return {"error": "文件不存在"}
        suffix = path.suffix.lower().lstrip(".")
        analyzer = get_analyzer()

        if suffix in ("docx", "doc"):
            result = analyzer.parse_docx(path)
        elif suffix == "pdf":
            result = analyzer.parse_pdf(path)
        elif suffix in ("xlsx", "xls"):
            result = analyzer.parse_excel(path)
        elif suffix in ("pptx", "ppt"):
            text = self._extract_pptx_text(path)
            result = analyzer.analyze_text(text, suffix)
        elif suffix in ("html", "htm"):
            text = self._extract_html_text(path)
            result = analyzer.analyze_text(text, suffix)
        elif suffix == "rtf":
            text = self._extract_rtf_text(path)
            result = analyzer.analyze_text(text, suffix)
        elif suffix in ("ods", "odt", "odp"):
            text = self._extract_opendocument_text(path)
            result = analyzer.analyze_text(text, suffix)
        elif suffix == "epub":
            text = self._extract_epub_text(path)
            result = analyzer.analyze_text(text, suffix)
        else:
            text = await self.extract_text(str(path))
            result = analyzer.analyze_text(text, suffix)

        analysis = analyzer.to_dict(result)
        text = "\n".join(result.paragraphs) if result.paragraphs else ""
        analysis["text_preview"] = text[:2000]
        analysis["text_length"] = len(text)
        return analysis

    # ─── 兼容旧接口 ───
    def _parse_pdf(self, file_path: str) -> str:
        text = ""
        try:
            import pdfplumber
            with pdfplumber.open(file_path) as pdf:
                parts = []
                for page in pdf.pages:
                    page_text = page.extract_text() or ""
                    if page_text.strip():
                        parts.append(page_text)
                    tables = page.extract_tables()
                    for table in tables:
                        for row in table:
                            cells = [str(c).strip() for c in row if c and str(c).strip()]
                            if cells:
                                parts.append(" | ".join(cells))
                text = "\n".join(parts)
        except ImportError:
            pass
        except Exception as e:
            logger.warning("pdfplumber 解析PDF失败: %s", e)

        if not text.strip():
            try:
                import fitz
                doc = fitz.open(file_path)
                try:
                    text = "\n".join(page.get_text() for page in doc)
                finally:
                    doc.close()
            except ImportError:
                pass
            except Exception as e:
                logger.warning("PyMuPDF 解析PDF失败: %s", e)

        if not text.strip():
            try:
                from pypdf import PdfReader
                reader = PdfReader(file_path)
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
            except Exception:
                pass

        if not text.strip():
            text = self._parse_pdf_with_ocr(file_path)
        return text

    def _parse_docx(self, file_path: str) -> str:
        return self._extract_docx_text(Path(file_path))

    def _parse_xlsx(self, file_path: str) -> str:
        return self._extract_excel_text(Path(file_path))

    def _parse_txt(self, file_path: str) -> str:
        try:
            with open(file_path, encoding="utf-8") as f:
                return f.read()
        except UnicodeDecodeError:
            with open(file_path, encoding="gbk") as f:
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
            ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            ".ppt": "application/vnd.ms-powerpoint",
            ".txt": "text/plain",
            ".csv": "text/csv",
            ".md": "text/markdown",
            ".json": "application/json",
            ".xml": "application/xml",
            ".html": "text/html",
            ".htm": "text/html",
            ".rtf": "application/rtf",
            ".ods": "application/vnd.oasis.opendocument.spreadsheet",
            ".odt": "application/vnd.oasis.opendocument.text",
            ".odp": "application/vnd.oasis.opendocument.presentation",
            ".epub": "application/epub+zip",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".bmp": "image/bmp",
            ".tiff": "image/tiff",
            ".tif": "image/tiff",
            ".webp": "image/webp",
            ".svg": "image/svg+xml",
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
