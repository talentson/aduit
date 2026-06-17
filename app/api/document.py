"""Document management API routes.

设计要点:
  - 接受 UploadFile,流式校验大小后保存
  - parse 端点不再写临时文件,直接传 BytesIO 给 service
  - R11: OCR /recognize 端点统一返回 OcrRecognizeResponse
  - R12: /process 端点提供端到端文档处理管道(上传→解析→OCR→文本)
"""
from __future__ import annotations

import time
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile

from app.api.deps import get_current_user, get_document_service
from app.api.response import api_success
from app.api.schemas import (
    DocumentProcessResponse,
    OcrBackendInfoResponse,
    OcrRecognizeResponse,
)
from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.document_service import DocumentService

logger = get_logger("audit.document")
router = APIRouter(dependencies=[Depends(get_current_user)])


@router.post("/upload")
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    svc: DocumentService = Depends(get_document_service),
):
    """上传文档文件(流式大小校验)。"""
    if not file.filename:
        raise HTTPException(400, "文件名不能为空")

    try:
        file_info = await svc.save_upload(file.file, file.filename)
        return api_success(data=file_info)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.error("Upload failed: %s", e, exc_info=True)
        raise HTTPException(500, "文件上传失败")


@router.post("/extract")
async def extract_document_text(
    request: Request,
    file: UploadFile = File(...),
    svc: DocumentService = Depends(get_document_service),
):
    """上传文档并提取文本内容(不写临时文件)。"""
    if not file.filename:
        raise HTTPException(400, "文件名不能为空")

    settings = get_settings()
    limit_bytes = settings.max_upload_bytes

    # 1. 流式读取到内存(已校验大小)
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > limit_bytes:
            raise HTTPException(400, f"文件超过 {settings.max_upload_size_mb}MB 限制")
        chunks.append(chunk)
    content = b"".join(chunks)

    # 2. 落盘 + 提取
    try:
        file_info = await svc.save_upload(_BytesAsFile(content, file.filename), file.filename)
    except ValueError as e:
        raise HTTPException(400, str(e))

    try:
        text = await svc.extract_text(file_info["file_path"])
    except Exception as e:
        logger.error("Extract failed: %s", e, exc_info=True)
        text = ""

    return api_success(
        data={
            **file_info,
            "extracted_text": text[:10000],
            "text_length": len(text),
        }
    )


@router.post("/parse")
async def parse_document(
    request: Request,
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
    svc: DocumentService = Depends(get_document_service),
):
    """解析上传文档(接受任意文件类型,流式读入内存后调用 service)。"""
    if not file.filename:
        raise HTTPException(400, "文件名不能为空")

    settings = get_settings()
    limit_bytes = settings.max_upload_bytes

    # 流式读取并校验
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > limit_bytes:
            raise HTTPException(400, f"文件超过 {settings.max_upload_size_mb}MB 限制")
        chunks.append(chunk)
    content = b"".join(chunks)

    suffix = "." + (file.filename.rsplit(".", 1)[-1] if "." in file.filename else "tmp")
    file_type = suffix.lstrip(".").lower() or "tmp"

    try:
        result = await svc.parse_document(content, file_type)
        return api_success(data={
            "filename": file.filename,
            "file_type": file_type,
            "text": result["text"],
            "length": result["length"],
        })
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.error("Parse failed: %s", e, exc_info=True)
        raise HTTPException(500, "文档解析失败")


@router.get("/ocr/status")
async def ocr_status(
    request: Request,
    user: dict = Depends(get_current_user),
):
    """查询 OCR 后端状态(PaddleOCR 优先,降级到 EasyOCR/Tesseract)。

    Returns:
        - configured_backend: 配置的优先后端
        - available_backends: 当前已安装可用的后端
        - priority_order: 实际优先级
        - forced_by_env: 环境变量强制指定的后端(若有)
    """
    from app.services.document_service import get_ocr_backend_info
    info = get_ocr_backend_info()
    return api_success(data=OcrBackendInfoResponse(**info).model_dump())


@router.post("/ocr/recognize")
async def ocr_recognize(
    request: Request,
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
):
    """R11: 直接 OCR 识别上传的图片文件(PaddleOCR 优先)。

    支持图片格式: png/jpg/jpeg/bmp/tiff。
    多后端自动降级: paddle → easy → tesseract。
    """
    if not file.filename:
        raise HTTPException(400, "文件名不能为空")

    settings = get_settings()
    limit_bytes = settings.ocr_max_image_mb * 1024 * 1024

    # 流式读取图片字节
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > limit_bytes:
            raise HTTPException(400, f"图片超过 {settings.ocr_max_image_mb}MB 限制")
        chunks.append(chunk)
    content = b"".join(chunks)

    # 调用统一 OCR 门面
    from app.services.ocr import get_ocr_registry
    t0 = time.perf_counter()
    try:
        registry = await get_ocr_registry()
        result = await registry.recognize(content)
    except Exception as e:
        logger.error("OCR 调用失败: %s", e, exc_info=True)
        raise HTTPException(500, f"OCR 识别失败: {e}")

    # R11: 用 Pydantic schema 统一响应
    fallback_used = result.backend.value not in (
        settings.ocr_backend, "paddle",
    ) and result.error is None
    payload = OcrRecognizeResponse(
        text=result.text,
        backend=result.backend.value,
        confidence=result.confidence,
        blocks=result.blocks,
        duration_ms=result.duration_ms,
        chars_count=len(result.text),
        backend_fallback_used=fallback_used,
        error=result.error,
    )
    return api_success(data=payload.model_dump())


# ──────────────────────────────────────────────────────────
# R12: 端到端文档处理管道
# ──────────────────────────────────────────────────────────

@router.post("/process", summary="R12 端到端文档处理管道")
async def process_document(
    request: Request,
    file: UploadFile = File(...),
    auto_ocr: bool = True,
    max_pages: int = 10,
    svc: DocumentService = Depends(get_document_service),
):
    """R12: 端到端文档处理。

    管道: 上传 → 校验 → 落盘 → 文本提取 → (PDF/图片 OCR 兜底) → 返回结构化结果

    Args:
        file: 任意支持格式(PDF/DOCX/XLSX/TXT/PNG/JPG...)
        auto_ocr: PDF/图片无文本时是否启用 OCR 兜底
        max_pages: PDF 最大处理页数(超过截断)
    """
    if not file.filename:
        raise HTTPException(400, "文件名不能为空")

    settings = get_settings()
    limit_bytes = settings.max_upload_bytes

    # 1. 流式读取
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > limit_bytes:
            raise HTTPException(400, f"文件超过 {settings.max_upload_size_mb}MB 限制")
        chunks.append(chunk)
    content = b"".join(chunks)

    # 2. 落盘
    try:
        file_info = await svc.save_upload(_BytesAsFile(content, file.filename), file.filename)
    except ValueError as e:
        raise HTTPException(400, str(e))

    t0 = time.perf_counter()
    suffix = Path(file.filename).suffix.lower()

    # 3. 文本提取
    text = ""
    used_ocr = False
    ocr_backend: str | None = None
    error: str | None = None
    try:
        text = await svc.extract_text(file_info["file_path"])
    except Exception as e:
        logger.error("R12 extract failed: %s", e, exc_info=True)
        error = f"extract_error: {e}"

    # 4. OCR 兜底(图片/扫描PDF)
    if auto_ocr and (suffix in (".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif") or
                     (suffix == ".pdf" and not text.strip())):
        try:
            from app.services.ocr import get_ocr_registry
            registry = await get_ocr_registry()
            if suffix == ".pdf":
                # PDF: 拆页 → OCR
                try:
                    from pdf2image import convert_from_path
                    images = convert_from_path(
                        file_info["file_path"],
                        first_page=1,
                        last_page=max_pages,
                    )
                    page_texts: list[str] = []
                    for img in images:
                        r = await registry.recognize(img)
                        if r.is_success:
                            page_texts.append(r.text)
                            ocr_backend = r.backend.value
                    if page_texts:
                        text = "\n--- Page Break ---\n".join(page_texts)
                        used_ocr = True
                except Exception as e:
                    logger.warning("R12 PDF→OCR 失败: %s", e)
                    error = f"pdf_ocr_error: {e}"
            else:
                # 图片: 直接 OCR
                r = await registry.recognize(file_info["file_path"])
                if r.is_success:
                    text = r.text
                    ocr_backend = r.backend.value
                    used_ocr = True
                elif r.error:
                    error = f"ocr_error: {r.error}"
        except Exception as e:
            logger.error("R12 OCR 兜底失败: %s", e, exc_info=True)
            error = f"ocr_exception: {e}"

    duration = (time.perf_counter() - t0) * 1000
    payload = DocumentProcessResponse(
        file_id=file_info["id"],
        filename=file_info["filename"],
        file_type=suffix.lstrip(".") or "unknown",
        text=text,
        length=len(text),
        used_ocr=used_ocr,
        ocr_backend=ocr_backend,
        duration_ms=duration,
        error=error,
    )
    return api_success(data=payload.model_dump())


@router.get("/ocr/stats")
async def ocr_stats(
    request: Request,
    user: dict = Depends(get_current_user),
):
    """查询 OCR 调用统计(总数/成功/失败/降级/按后端)。"""
    from app.services.ocr import get_ocr_registry
    try:
        registry = await get_ocr_registry()
        s = registry.stats
        return api_success(data={
            "total_calls": s.total_calls,
            "success_calls": s.success_calls,
            "failed_calls": s.failed_calls,
            "fallbacks": s.fallbacks,
            "avg_duration_ms": round(s.avg_duration_ms, 2),
            "by_backend": dict(s.by_backend),
            "active_backend": registry.active_backend.value if registry.active_backend else None,
        })
    except Exception as e:
        logger.warning("ocr_stats 失败: %s", e)
        return api_success(data={
            "total_calls": 0, "success_calls": 0, "failed_calls": 0,
            "fallbacks": 0, "avg_duration_ms": 0.0,
            "by_backend": {}, "active_backend": None,
        })


class _BytesAsFile:
    """把 bytes 包装成具有 .read() 的类文件对象,供 save_upload 复用。"""

    def __init__(self, data: bytes, name: str = "") -> None:
        self._data = data
        self._pos = 0
        self.name = name

    def read(self, size: int = -1) -> bytes:
        if size < 0:
            chunk = self._data[self._pos:]
            self._pos = len(self._data)
            return chunk
        chunk = self._data[self._pos : self._pos + size]
        self._pos += len(chunk)
        return chunk
