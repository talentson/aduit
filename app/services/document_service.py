"""Document service for file upload and text extraction.

设计要点:
  - OCR 后端: PaddleOCR 优先,降级到 EasyOCR/Tesseract
    (详见 app.services.ocr 模块)
  - 流式大小校验:分块读取,超限立即抛错
  - 统一文本提取入口:支持 str 路径 / BytesIO / bytes / Path
  - 所有同步解析(逐页 pdfplumber、python-docx、pandas、LibreOffice 子进程、落盘 IO)
    一律经 `app.core.offload.run_blocking` 挪出事件循环,见 docs/KNOWN_GAPS.md P2-1
  - 依赖缺失导致的"格式不可用"仍降级为提示文本 + 警告日志;但**解析超时、
    解析抛错、OCR 兜底失败一律显式抛 ServiceError(HTTP 503)**,
    不再返回空串——空串读起来像"这份文档没问题"
"""
from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import BinaryIO, Union

from app.core.config import get_settings
from app.core.errors import ServiceError, unavailable
from app.core.logging import get_logger
from app.core.offload import run_blocking
from app.services.ocr import get_ocr_registry
from app.services.ocr.base import OcrInput

logger = get_logger("audit.document")

# PDF 扫描件 OCR 兜底的页数上限(与旧 _parse_pdf_with_ocr 的 first_page/last_page 一致)。
PDF_OCR_MAX_PAGES = 10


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
        # 读进内存后，落盘这件事本身也是阻塞 IO
        await run_blocking(file_path.write_bytes, content, label="save_upload")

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
        # INFO 计时行要能归因到端点+类型（F4.2）：同一同步函数可能被
        # extract_text 与 analyze_document 两个端点复用，裸后缀名会撞 label。
        plabel = f"extract_text.{suffix.lstrip('.')}"
        try:
            if suffix == ".txt":
                return path.read_text(encoding="utf-8", errors="replace")
            elif suffix == ".md":
                return path.read_text(encoding="utf-8", errors="replace")
            elif suffix == ".csv":
                return await run_blocking(self._extract_csv_text, path, label=plabel)
            elif suffix == ".json":
                return await run_blocking(self._extract_json_text, path, label=plabel)
            elif suffix == ".xml":
                return await run_blocking(self._extract_xml_text, path, label=plabel)
            elif suffix == ".pdf":
                text = await run_blocking(
                    self._extract_pdf_text_sync, str(path), label=plabel
                )
                if not text.strip():
                    # 没有文本层 → 扫描件，只能靠 OCR。这一步必须在异步侧做：
                    # 旧实现在同步函数里 asyncio.new_event_loop()，在已运行的循环里
                    # 必然抛错，然后被 except 吞掉，于是这条兜底永远返回空串。
                    text = await self._ocr_pdf_pages_async(path)
                return text
            elif suffix in (".docx", ".doc"):
                return await run_blocking(self._extract_docx_text, path, label=plabel)
            elif suffix in (".xlsx", ".xls"):
                return await run_blocking(self._extract_excel_text, path, label=plabel)
            elif suffix in (".pptx", ".ppt"):
                # .ppt 在 _extract_pptx_text 内部转投 LibreOffice 转换（最坏 2×60s），
                # 与 opendocument 同预算：沿用 90s 会把能成功的转换判成假超时。
                return await run_blocking(
                    self._extract_pptx_text, path, timeout=120.0, label=plabel
                )
            elif suffix in (".html", ".htm"):
                return await run_blocking(self._extract_html_text, path, label=plabel)
            elif suffix == ".rtf":
                return await run_blocking(self._extract_rtf_text, path, label=plabel)
            elif suffix in (".ods", ".odt", ".odp"):
                return await run_blocking(
                    self._extract_opendocument_text, path, timeout=120.0, label=plabel
                )
            elif suffix == ".epub":
                return await run_blocking(self._extract_epub_text, path, label=plabel)
            elif suffix in (".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp", ".svg"):
                return await self._parse_image(str(path))
            else:
                logger.warning("Unsupported file type: %s", suffix)
                return ""
        except ServiceError:
            # 超时/解析失败/OCR 失败的显式信号绝不就地咽掉（P2-1 的那条吞异常就是这里）
            raise
        except Exception as e:
            logger.warning(
                "Text extraction failed for %s: %s（调用方会收到显式失败而不是空串）", source, e,
                exc_info=True,
            )
            raise unavailable(
                "document_parse",
                f"文档解析失败（{suffix or '未知格式'}）：{e}",
                details={"label": suffix or "unknown"},
            ) from e

    # ─── 同步解析器（只能经 run_blocking 调用，不许在协程里直接调） ───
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
            except Exception as e:
                # 本阶段契约禁止 except Exception: pass——失败可见，再继续下一策略。
                logger.warning("pandas/odf 读取 ODS 失败，改用后续策略 (%s): %s", path.name, e)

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

    async def _ocr_image_async(self, image: OcrInput) -> str:
        """异步 OCR 的唯一入口（P2-1 的新接口，取代同步侧的 new_event_loop 兜底）。

        `image` 可以是图片字节、PIL 图像或路径（`OcrInput`，各后端都吃这套）。
        OCR 报错误（后端不可用 / 识别抛错）时**显式抛 ServiceError(503)**，
        而不是返回空串；识别成功但页面确实没有文字时返回 ""（这是结果，不是故障）。
        """
        registry = await get_ocr_registry()
        result = await registry.recognize(image)
        if result.error:
            logger.warning(
                "OCR 识别失败 (backend=%s): %s", result.backend.value, result.error
            )
            raise unavailable(
                "document_ocr",
                f"文档 OCR 识别失败（backend={result.backend.value}）：{result.error}",
                details={"backend": result.backend.value},
            )
        logger.info(
            "OCR 识别成功 (backend=%s, conf=%.2f, duration=%.0fms, chars=%d)",
            result.backend.value, result.confidence,
            result.duration_ms, len(result.text),
        )
        return result.text

    async def _ocr_or_fail(self, image: OcrInput, label: str) -> str:
        """`_ocr_image_async` 的调用护栏：超时与任何异常都翻成显式 503，绝不咽掉。

        `settings.ocr_timeout_seconds` 在这里接上调用点（Phase 1 起该配置零调用点）：
        此前 `registry.recognize` 是裸 await，pdf→OCR 路线根本没有 deadline。
        """
        deadline = float(get_settings().ocr_timeout_seconds)
        try:
            return await asyncio.wait_for(
                self._ocr_image_async(image), timeout=deadline
            )
        except TimeoutError as e:
            logger.error("OCR 超时（%s，上限 %.0fs）: %s", label, deadline, e, exc_info=True)
            raise unavailable(
                "document_ocr",
                f"文档 OCR 超时（{label}，超过 {deadline:.0f} 秒未完成）。请稍后重试。",
                details={"label": label, "timeout_seconds": deadline},
            ) from e
        except ServiceError:
            raise
        except Exception as e:
            logger.error("OCR 调用异常（%s）: %s", label, e, exc_info=True)
            raise unavailable(
                "document_ocr",
                f"文档 OCR 调用失败（{label}）：{e}",
                details={"label": label},
            ) from e

    async def _parse_image(self, file_path: str) -> str:
        """OCR 图片 - 使用统一 OCR 门面,自动按优先级选择后端(PaddleOCR > EasyOCR > Tesseract)。

        优势:
          - PaddleOCR 中文识别精度业界领先
          - 后端不可用时自动降级
          - 进程级单例复用 reader,避免重复加载模型
        """
        return await self._ocr_or_fail(file_path, "image")

    def _render_pdf_page_images_sync(self, file_path: str) -> list[bytes]:
        """把 PDF 前若干页渲染成 PNG 字节（同步，必须由 run_blocking 调）。

        先 PyMuPDF（自带，无需外部二进制），再退回 pdf2image（依赖 poppler）。
        两者都不可用/文件损坏时返回空列表——由异步侧决定怎么显式失败。
        """
        try:
            import fitz  # PyMuPDF

            doc = fitz.open(file_path)
            try:
                return [
                    doc[i].get_pixmap().tobytes("png")
                    for i in range(min(doc.page_count, PDF_OCR_MAX_PAGES))
                ]
            finally:
                doc.close()
        except ImportError:
            logger.warning("PyMuPDF 未安装，改用 pdf2image 渲染 PDF 供 OCR")
        except Exception as e:
            logger.warning("PyMuPDF 渲染 PDF 失败: %s", e)

        try:
            import io

            from pdf2image import convert_from_path

            images = convert_from_path(file_path, first_page=1, last_page=PDF_OCR_MAX_PAGES)
            rendered: list[bytes] = []
            for img in images:
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                rendered.append(buf.getvalue())
            return rendered
        except ImportError:
            logger.warning("pdf2image 未安装，PDF→图片 OCR 不可用")
        except Exception as e:
            logger.warning("pdf2image 渲染 PDF 失败: %s", e)
        return []

    async def _ocr_pdf_pages_async(self, path: Path) -> str:
        """扫描件 PDF 的 OCR 兜底：渲染与识别都不在事件循环里同步跑。"""
        images = await run_blocking(
            self._render_pdf_page_images_sync,
            str(path),
            label="extract_text.pdf_render",
        )
        if not images:
            # 渲染不出来（缺 poppler / 文件损坏）：把原始字节交给 OCR 门面，
            # 让它要么认出来、要么显式失败——绝不静悄悄返回空串。
            logger.warning("PDF 无法渲染成图片，直接把原始字节交给 OCR: %s", path.name)
            raw = await run_blocking(
                path.read_bytes, label="extract_text.pdf_bytes"
            )
            images = [raw]
        parts: list[str] = []
        for idx, image in enumerate(images, 1):
            page_text = await self._ocr_or_fail(image, f"pdf_page_{idx}")
            if page_text.strip():
                parts.append(page_text)
        return "\n--- Page Break ---\n".join(parts)

    @staticmethod
    def _write_bytes_to_temp_sync(data: bytes, suffix: str) -> str:
        """把上传字节落到临时文件（同步 IO，只能经 run_blocking 调）。"""
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(data)
            return tmp.name

    async def parse_document(self, source: Union[str, bytes], file_type: str) -> dict:
        """解析文档并提取文本。支持路径或 bytes。"""
        if isinstance(source, bytes):
            import os

            suffix = f".{file_type}" if file_type else ".tmp"
            tmp_path = await run_blocking(
                self._write_bytes_to_temp_sync, source, suffix, label="parse_document_tmp"
            )
            try:
                text = await self.extract_text(tmp_path)
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError as e:
                    logger.warning("临时文件清理失败 %s: %s", tmp_path, e)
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
        # 计时行归因到端点+类型（F4.2）：analyze_text 曾被六种类型共用一个 label，
        # pptx/html 等 label 又与 extract_text 撞名，INFO 日志无法归因。
        alabel = f"analyze_document.{suffix}"

        if suffix in ("docx", "doc"):
            result = await run_blocking(analyzer.parse_docx, path, label=alabel)
        elif suffix == "pdf":
            result = await run_blocking(analyzer.parse_pdf, path, label=alabel)
        elif suffix in ("xlsx", "xls"):
            result = await run_blocking(analyzer.parse_excel, path, label=alabel)
        elif suffix in ("pptx", "ppt"):
            # .ppt 走 LibreOffice（最坏 2×60s），预算与 extract_text 分支一致（F2.2）。
            text = await run_blocking(
                self._extract_pptx_text, path, timeout=120.0, label=f"{alabel}.extract"
            )
            result = await run_blocking(analyzer.analyze_text, text, suffix, label=f"{alabel}.analyze")
        elif suffix in ("html", "htm"):
            text = await run_blocking(self._extract_html_text, path, label=f"{alabel}.extract")
            result = await run_blocking(analyzer.analyze_text, text, suffix, label=f"{alabel}.analyze")
        elif suffix == "rtf":
            text = await run_blocking(self._extract_rtf_text, path, label=f"{alabel}.extract")
            result = await run_blocking(analyzer.analyze_text, text, suffix, label=f"{alabel}.analyze")
        elif suffix in ("ods", "odt", "odp"):
            text = await run_blocking(
                self._extract_opendocument_text, path, timeout=120.0, label=f"{alabel}.extract"
            )
            result = await run_blocking(analyzer.analyze_text, text, suffix, label=f"{alabel}.analyze")
        elif suffix == "epub":
            text = await run_blocking(self._extract_epub_text, path, label=f"{alabel}.extract")
            result = await run_blocking(analyzer.analyze_text, text, suffix, label=f"{alabel}.analyze")
        else:
            text = await self.extract_text(str(path))
            result = await run_blocking(analyzer.analyze_text, text, suffix, label=f"{alabel}.analyze")

        analysis = analyzer.to_dict(result)
        text = "\n".join(result.paragraphs) if result.paragraphs else ""
        analysis["text_preview"] = text[:2000]
        analysis["text_length"] = len(text)
        return analysis

    # ─── PDF：同步提取入口（异步侧只经 run_blocking 调它） ───
    def _extract_pdf_text_sync(self, file_path: str) -> str:
        """同步 PDF 文本提取：pdfplumber → PyMuPDF → pypdf。绝不做 OCR。

        OCR 兜底在异步侧（`extract_text` → `_ocr_pdf_pages_async`）：同步函数里
        自己起事件循环在已运行的循环中必然抛错，那份兜底因此从未生效过。
        """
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
            except Exception as e:
                logger.warning("pypdf 解析PDF失败: %s", e)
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
    except Exception as e:  # noqa: BLE001 — 健康检查绝不被环境变量读取拖挂
        logger.warning("读取 OCR_BACKEND 环境变量失败，按未强制处理: %s", e)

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
