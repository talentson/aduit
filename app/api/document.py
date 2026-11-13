"""Document management API routes.

设计要点:
  - 接受 UploadFile,流式校验大小后保存
  - parse 端点不再写临时文件,直接传 BytesIO 给 service
  - R11: OCR /recognize 端点统一返回 OcrRecognizeResponse
  - R12: /process 端点提供端到端文档处理管道(上传→解析→OCR→文本)
  - 文档列表/预览/下载/删除:基于文件系统扫描 upload_dir
"""
from __future__ import annotations

import asyncio
import os
import time
import uuid as _uuid
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import get_current_user, get_document_service
from app.api.response import api_success
from app.api.schemas import (
    DocumentProcessResponse,
    OcrBackendInfoResponse,
    OcrRecognizeResponse,
)
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.offload import run_blocking
from app.services.document_service import DocumentService
from app.services.path_guards import validate_document_id, validate_project_id_for_path

if TYPE_CHECKING:
    from PIL.Image import Image as PILImage

    from app.services.ocr.registry import OcrRegistry

logger = get_logger("audit.document")
router = APIRouter(dependencies=[Depends(get_current_user)])

# R51-R60: Allowed file extensions for upload endpoints (whitelist approach).
# Prevents upload of executable/script files that could be served or executed.
ALLOWED_DOCUMENT_EXTENSIONS: frozenset[str] = frozenset({
    # 文本类
    ".txt", ".csv", ".md", ".json", ".xml", ".yaml", ".yml", ".log",
    # PDF
    ".pdf",
    # Office Word
    ".docx", ".doc",
    # Office Excel
    ".xlsx", ".xls",
    # Office PowerPoint
    ".pptx", ".ppt",
    # WPS Office
    ".wps", ".et", ".dps",
    # 网页/富文本
    ".html", ".htm", ".rtf",
    # LibreOffice/OpenDocument
    ".ods", ".odt", ".odp",
    # 电子书
    ".epub", ".mobi",
    # 图片
    ".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp", ".svg", ".gif",
    # 压缩包
    ".zip", ".rar", ".7z", ".tar", ".gz",
    # CAD/工程文件
    ".dwg", ".dxf",
})

ALLOWED_IMAGE_EXTENSIONS: frozenset[str] = frozenset({
    ".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp", ".svg",
})


def _validate_file_extension(filename: str, allowed: frozenset[str]) -> str:
    """R51-R60: Validate file extension against whitelist. Returns lowercase suffix.

    Raises HTTPException(400) if extension is missing or not in whitelist.
    """
    if not filename:
        raise HTTPException(400, "文件名不能为空")
    suffix = Path(filename).suffix.lower()
    if not suffix:
        raise HTTPException(400, "文件缺少扩展名")
    if suffix not in allowed:
        raise HTTPException(
            400,
            f"不支持的文件类型: {suffix} (允许: {', '.join(sorted(allowed))})",
        )
    return suffix


# ─── 同步工作单元（P2-1：以下函数都是同步阻塞的，只能经 run_blocking 调用） ───


def _pdf_ocr_pages_sync(
    registry: OcrRegistry, file_path: str, max_pages: int
) -> tuple[list[str], str | None]:
    """/documents/process 的扫描件 PDF 兜底：拆页 + 逐页识别，整块离线跑。

    为什么这两步必须成对留在同一个同步函数里：`convert_from_path` 起 poppler 子进程
    把每页渲染成位图，逐页识别是 CPU 密集；把它们留在事件循环上，`workers=1` 时
    一份扫描版 PDF 就能把整站心跳一起拖死。而"拆页 → 逐页 OCR"又是一个整体：
    拆开各挪一次线程，预算（`ocr_timeout_seconds + 30`）就盖不住全流程了。

    逐页识别走 `OcrRegistry.recognize_sync()`（B0.1 加的**公开**同步入口）。
    这里以前直接读 `registry._backends`、调 `backend._recognize_sync`——私有访问
    没有热备降级，于是"主后端这一页识别失败"变成了"这一页作废"；异步侧
    `recognize()` 的语义是按 paddle → easy → tesseract 换后端再试一次。
    对审计产品来说这两者的差别就是少一页证据，现在两者一致了。

    行为要点：`recognize_sync()` 永远返回 `OcrResult`（不抛），识别不出来的页
    （所有后端都失败）仍然跳过、整篇继续——与逐文件容错同一口径，一页空白
    不该否决整份文档；`error` 已在 registry 内部进 warning 日志。
    """
    from pdf2image import convert_from_path

    images: list[PILImage] = convert_from_path(
        file_path,
        first_page=1,
        last_page=max_pages,
    )
    page_texts: list[str] = []
    backend_label: str | None = None
    for img in images:
        r = registry.recognize_sync(img)
        if r.is_success:
            page_texts.append(r.text)
            backend_label = r.backend.value
        elif r.error == "无可用 OCR 后端":
            # 与 registry.recognize 的"无可用后端"分支一致：不识别、也不算 used_ocr
            logger.warning("无可用 OCR 后端，跳过 PDF 逐页识别: %s", file_path)
            return [], None
        else:
            logger.warning(
                "PDF 第 %d 页 OCR 全部后端失败，跳过该页: %s",
                len(page_texts) + 1,
                r.error,
            )
    return page_texts, backend_label


def _extract_zip_members_sync(
    content: bytes, project_dir: Path, project_id: str
) -> tuple[list[dict[str, Any]], int]:
    """upload-batch 的压缩包分支：zipfile 解压 + 逐条目落盘（同步，整块离线跑）。

    保留原有记账形状：跳过目录条目、跳过白名单外后缀、zip-slip 防护
    （解析后的绝对路径必须仍在 project_dir 内），返回逐条目结果与成功条数。

    安全收口(走查缺陷 #7):此前仅校验 zip 文件本身 ≤ `max_upload_bytes`,
    解压循环无单条目/总大小/条目数上限,50MB 高压缩率 zip 可解出 5GB
    把磁盘写满。现加三道闸:
      - 单条目 ≤ `max_upload_bytes`(与单文件上传同档)
      - 累计解压总字节 ≤ `_ZIP_TOTAL_EXTRACT_LIMIT_BYTES`(默认 1GB)
      - 条目数 ≤ `_ZIP_MAX_ENTRIES`(默认 10000)
    任一闸触发即抛 `ValueError`,`run_blocking` 翻成 503,响应里能看见原因。
    """
    import io
    import zipfile

    from app.core.config import get_settings

    settings = get_settings()
    per_member_limit = settings.max_upload_bytes
    total_limit = _ZIP_TOTAL_EXTRACT_LIMIT_BYTES
    max_entries = _ZIP_MAX_ENTRIES

    base = str(project_dir.resolve())
    items: list[dict[str, Any]] = []
    extracted_count = 0
    total_bytes = 0
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        names = zf.namelist()
        if len(names) > max_entries:
            raise ValueError(
                f"zip 条目数 {len(names)} 超过上限 {max_entries}, 拒绝解压(疑似 zip 炸弹)"
            )
        for member in names:
            if member.endswith("/"):
                continue
            member_suffix = Path(member).suffix.lower()
            if member_suffix not in ALLOWED_DOCUMENT_EXTENSIONS:
                continue
            # 先看 zipinfo 的 uncompressed_size,避免真的 read() 一份大对象再丢
            info = zf.getinfo(member)
            if info.file_size > per_member_limit:
                raise ValueError(
                    f"zip 条目 {member!r} 解压后 {info.file_size} 字节超过单文件上限 "
                    f"{per_member_limit} 字节, 拒绝解压"
                )
            if total_bytes + info.file_size > total_limit:
                raise ValueError(
                    f"zip 累计解压 {total_bytes + info.file_size} 字节超过总上限 "
                    f"{total_limit} 字节, 拒绝解压(疑似 zip 炸弹)"
                )
            member_data = zf.read(member)
            member_name = Path(member).name
            file_id = str(_uuid.uuid4())
            safe_name = f"{file_id}_{member_name}"
            target_path = (project_dir / safe_name).resolve()
            if not str(target_path).startswith(base):
                continue
            target_path.write_bytes(member_data)
            stat = target_path.stat()
            total_bytes += stat.st_size
            items.append({
                "id": file_id,
                "filename": member_name,
                "relative_path": member,
                "status": "success",
                "size": stat.st_size,
                "project_id": project_id,
                "source": "zip_extracted",
            })
            extracted_count += 1
    return items, extracted_count


# zip 解压安全上限(走查缺陷 #7)。常量而非 settings,因为这些是安全阈值,
# 不应被部署方无意调到 0;真要调,改这里的常量并重跑安全测试。
_ZIP_TOTAL_EXTRACT_LIMIT_BYTES = 1024 * 1024 * 1024  # 1 GiB
_ZIP_MAX_ENTRIES = 10_000


def _write_upload_bytes_sync(target_path: Path, content: bytes) -> int:
    """upload-batch 的单文件落盘 + 取尺寸（同步 IO，只能经 run_blocking 调）。

    路径合法性（zip-slip / 非法文件名）必须在调用方判完再进来：这里抛出去会被
    `run_blocking` 统一翻成 503，而"非法文件名"是 400。
    """
    target_path.write_bytes(content)
    return int(target_path.stat().st_size)


def _preview_locate_sync(upload_dir: Path, document_id: str) -> tuple[Path, os.stat_result] | None:
    """preview 端点的"找文件 + 取尺寸"，一次线程往返做完（Fix round 1 F-2）。

    这两处是本轮最后留在事件循环上的同步文件系统工作：`upload_dir.glob(f"{document_id}*")`
    在真实目录里是一次**全目录扫描**（`upload_dir` 下有几千份资料时按几千次计），
    `file_path.stat()` 再要一次系统调用。`app/api/document.py` 的分派项里 preview 本就
    在名单上，只是落地时漏了（详见报告 F-2 的"漏交付"一节）。

    为什么要合成一个单元而不是两次 `run_blocking`：候选文件与它的尺寸必须来自同一次
    观察，拆成"找一次、稍后再 stat 一次"既多一次线程调度，又让响应里的 size/ctime
    可能来自另一份文件（同名竞态）。

    形状与原实现严格对齐：取 `glob` 的**第一个**匹配（不挑 `is_file()`，原代码也没挑），
    然后对它 `stat()`。唯一的可观察差别是"文件在两次观察之间消失"这一条既有竞态：
    原实现会带着一个陈旧 path 走进 `extract_text` 并回 500，这里改为如实回 404，
    因为此时"文档不存在"就是事实。`stat()` 的 OSError 在这个单元里就地收敛，
    不允许被 `run_blocking` 翻成 503 —— 那会让一次预览读起来像服务挂了。
    """
    for candidate in upload_dir.glob(f"{document_id}*"):
        try:
            return candidate, candidate.stat()
        except OSError as e:
            logger.warning("预览目标在扫描后消失: %s (%s)", document_id, e)
            return None
    return None


@router.post("/upload")
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    svc: DocumentService = Depends(get_document_service),
):
    """上传文档文件(流式大小校验)。"""
    # R51-R60: Validate file extension against whitelist before processing.
    _validate_file_extension(file.filename or "", ALLOWED_DOCUMENT_EXTENSIONS)

    try:
        file_info = await svc.save_upload(file.file, file.filename)
        return api_success(data=file_info)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except AppError:
        raise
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
    # R51-R60: Validate file extension against whitelist before processing.
    _validate_file_extension(file.filename or "", ALLOWED_DOCUMENT_EXTENSIONS)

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
    except AppError:
        raise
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
    # R51-R60: Validate file extension against whitelist before processing.
    _validate_file_extension(file.filename or "", ALLOWED_DOCUMENT_EXTENSIONS)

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
    except AppError:
        raise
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
    # R51-R60: Validate file extension - only image files allowed for OCR.
    _validate_file_extension(file.filename or "", ALLOWED_IMAGE_EXTENSIONS)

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
    time.perf_counter()
    try:
        registry = await get_ocr_registry()
        result = await registry.recognize(content)
    except AppError:
        raise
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
    # R51-R60: Validate file extension against whitelist before processing.
    _validate_file_extension(file.filename or "", ALLOWED_DOCUMENT_EXTENSIONS)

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
    except AppError:
        raise
    except Exception as e:
        logger.error("R12 extract failed: %s", e, exc_info=True)
        error = f"extract_error: {e}"

    # 4. OCR 兜底(图片/扫描PDF)
    if auto_ocr and (suffix in (".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp", ".svg") or
                     (suffix == ".pdf" and not text.strip())):
        try:
            from app.services.ocr import get_ocr_registry
            registry = await get_ocr_registry()
            if suffix == ".pdf":
                # PDF: 拆页 → 逐页 OCR，整块交给解析线程池（P2-1 收尾）
                try:
                    page_texts, ocr_backend_name = await run_blocking(
                        _pdf_ocr_pages_sync,
                        registry,
                        file_info["file_path"],
                        max_pages,
                        label="process.pdf_ocr",
                        # 为什么是 ocr_timeout_seconds + 30：`ocr_timeout_seconds`
                        # (config.py:331) 的语义是"单次识别"的上限，而本单元是
                        # "poppler 拆页 + 最多 max_pages 次识别"，还要算上专用池排队；
                        # +30 秒的那份余量给全流程包一个 deadline，既不放松单次识别的
                        # 语义，也让"配了 ocr_timeout_seconds 却零调用点"到此为止。
                        timeout=settings.ocr_timeout_seconds + 30,
                    )
                    if page_texts:
                        text = "\n--- Page Break ---\n".join(page_texts)
                        used_ocr = True
                        ocr_backend = ocr_backend_name
                except AppError:
                    raise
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
        except AppError:
            raise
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
    except AppError:
        raise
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


# ──────────────────────────────────────────────────────────
# 文档管理端点(列表/预览/下载/删除)
# ──────────────────────────────────────────────────────────

@router.get("/", summary="列出已上传文档")
async def list_documents(
    request: Request,
    user: dict = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    """列出 upload_dir 中的文档(基于文件系统扫描,分页)。"""
    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    if not upload_dir.exists():
        return api_success(data={"items": [], "total": 0, "page": page, "page_size": page_size})

    DOC_TYPE_MAP = {
        "audit_report": "审计报告",
        "audit_summary": "审计摘要",
        "audit_notice": "审计通知书",
        "audit_decision": "审计决定书",
        "audit_evidence": "审计取证单",
        "audit_worksheet": "审计工作底稿",
        "audit_implementation_plan": "审计实施方案",
    }

    FILE_TYPE_MAP = {
        "doc": "Word文档",
        "docx": "Word文档",
        "xls": "Excel表格",
        "xlsx": "Excel表格",
        "pdf": "PDF文档",
        "txt": "文本文档",
        "png": "图片",
        "jpg": "图片",
        "jpeg": "图片",
        "bmp": "图片",
        "tiff": "图片",
        "tif": "图片",
        "webp": "图片",
        "svg": "图片",
        "md": "Markdown",
        "csv": "CSV文件",
        "json": "JSON文件",
        "xml": "XML文件",
        "pptx": "PPT演示",
        "ppt": "PPT演示",
        "html": "网页",
        "htm": "网页",
        "rtf": "富文本",
        "ods": "OpenDocument表格",
        "odt": "OpenDocument文档",
        "odp": "OpenDocument演示",
        "epub": "电子书",
    }

    files: list[dict] = []
    for f in upload_dir.iterdir():
        if f.is_file() and not f.name.startswith("."):
            stat = f.stat()
            name_part = f.stem
            file_id = f.stem
            doc_status = "approved"

            if "_" in f.stem:
                parts = f.stem.split("_", 1)
                if len(parts[0]) == 36:
                    file_id = parts[0]
                    name_part = parts[1] if len(parts) > 1 else f.stem

            suffix = f.suffix.lstrip(".").lower()
            doc_type_key = suffix
            type_label = FILE_TYPE_MAP.get(suffix, suffix.upper() if suffix else "未知")
            display_name = name_part

            template_keys = ["audit_notice", "audit_report", "audit_decision", "audit_summary", "audit_evidence", "audit_worksheet", "audit_implementation_plan"]
            matched_template = False
            for tk in template_keys:
                if name_part.startswith(tk + "_") or name_part == tk:
                    doc_type_key = tk
                    type_label = DOC_TYPE_MAP.get(tk, tk)
                    ts_part = name_part[len(tk) + 1:] if name_part.startswith(tk + "_") else ""
                    try:
                        dt = datetime.strptime(ts_part, "%Y%m%d%H%M%S")
                        display_name = f"{type_label}-{dt.strftime('%Y%m%d')}"
                    except (ValueError, TypeError):
                        display_name = type_label
                    matched_template = True
                    break

            if not matched_template and not name_part:
                display_name = f.name

            files.append({
                "id": file_id,
                "filename": display_name,
                "name": display_name,
                "file_type": suffix,
                "type": doc_type_key,
                "content_type": suffix,
                "size": stat.st_size,
                "file_size": stat.st_size,
                "size_bytes": stat.st_size,
                "size_mb": round(stat.st_size / (1024 * 1024), 2),
                "status": doc_status,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(stat.st_ctime)),
                "uploaded_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(stat.st_ctime)),
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(stat.st_mtime)),
                "project_id": "",
                "extracted_text": None,
            })

    files.sort(key=lambda x: x["created_at"], reverse=True)
    total = len(files)
    start = (page - 1) * page_size
    end = start + page_size
    items = files[start:end]

    return api_success(data={
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.get("/{document_id}/preview", summary="预览文档内容")
async def preview_document(
    request: Request,
    document_id: str,
    user: dict = Depends(get_current_user),
    svc: DocumentService = Depends(get_document_service),
):
    """预览文档内容(提取文本,最多返回前 10000 字符)。"""
    document_id = validate_document_id(document_id)
    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    # Fix round 1 F-2：目录扫描 + stat 整体进解析池，循环上一个同步 IO 都不留。
    located = await run_blocking(
        _preview_locate_sync, upload_dir, document_id, label="document.preview.locate"
    )
    if located is None:
        raise HTTPException(404, f"文档不存在: {document_id}")
    file_path, stat = located

    try:
        text = await svc.extract_text(str(file_path))

        DOC_TYPE_MAP_PREVIEW = {
            "audit_report": "审计报告",
            "audit_summary": "审计摘要",
            "audit_notice": "审计通知书",
            "audit_decision": "审计决定书",
            "audit_evidence": "审计取证单",
            "audit_worksheet": "审计工作底稿",
            "audit_implementation_plan": "审计实施方案",
        }
        FILE_TYPE_MAP_PREVIEW = {
            "doc": "Word文档", "docx": "Word文档",
            "xls": "Excel表格", "xlsx": "Excel表格",
            "pdf": "PDF文档", "txt": "文本文档",
            "png": "图片", "jpg": "图片", "jpeg": "图片",
            "bmp": "图片", "tiff": "图片", "tif": "图片",
            "webp": "图片", "svg": "图片",
            "md": "Markdown", "csv": "CSV文件",
            "json": "JSON文件", "xml": "XML文件",
            "pptx": "PPT演示", "ppt": "PPT演示",
            "html": "网页", "htm": "网页", "rtf": "富文本",
            "ods": "OpenDocument表格", "odt": "OpenDocument文档",
            "odp": "OpenDocument演示", "epub": "电子书",
        }

        name_part = file_path.stem
        if "_" in file_path.stem:
            parts = file_path.stem.split("_", 1)
            if len(parts[0]) == 36:
                name_part = parts[1] if len(parts) > 1 else file_path.stem

        suffix = file_path.suffix.lstrip(".").lower()
        IMAGE_EXTS = {"png", "jpg", "jpeg", "bmp", "tiff", "tif", "webp", "svg", "gif"}
        is_image = suffix in IMAGE_EXTS
        is_pdf = suffix == "pdf"
        is_text = suffix in {"txt", "md", "csv", "json", "xml", "html", "htm"}
        preview_url = f"/api/v1/documents/{document_id}/download?inline=1" if is_image or is_pdf else None
        download_url = f"/api/v1/documents/{document_id}/download"

        display_name = name_part
        display_type = FILE_TYPE_MAP_PREVIEW.get(suffix, suffix.upper() if suffix else "未知")
        template_keys = ["audit_notice", "audit_report", "audit_decision", "audit_summary", "audit_evidence", "audit_worksheet"]
        for tk in template_keys:
            if name_part.startswith(tk + "_") or name_part == tk:
                type_label = DOC_TYPE_MAP_PREVIEW.get(tk, tk)
                ts_part = name_part[len(tk) + 1:] if name_part.startswith(tk + "_") else ""
                try:
                    dt = datetime.strptime(ts_part, "%Y%m%d%H%M%S")
                    display_name = f"{type_label}-{dt.strftime('%Y%m%d')}"
                except (ValueError, TypeError):
                    display_name = type_label
                display_type = type_label
                break

        return api_success(data={
            "document_id": document_id,
            "id": document_id,
            "filename": display_name,
            "name": display_name,
            "original_filename": file_path.name,
            "extension": suffix,
            "file_type": display_type,
            "file_size": stat.st_size,
            "size": stat.st_size,
            "is_image": is_image,
            "is_pdf": is_pdf,
            "is_text": is_text,
            "preview_url": preview_url,
            "download_url": download_url,
            "content": text[:10000],
            "text": text[:10000],
            "text_length": len(text),
            "truncated": len(text) > 10000,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(stat.st_ctime)),
        })
    except AppError:
        raise
    except Exception as e:
        logger.error("Preview failed: %s", e, exc_info=True)
        raise HTTPException(500, f"文档预览失败: {e}")


@router.get("/{document_id}/download", summary="下载文档")
async def download_document(
    request: Request,
    document_id: str,
    inline: bool = Query(False, description="是否内联显示(用于预览)"),
    user: dict = Depends(get_current_user),
):
    """下载或内联预览原始文档文件。"""
    document_id = validate_document_id(document_id)
    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    candidates = list(upload_dir.glob(f"{document_id}*"))
    if not candidates:
        raise HTTPException(404, f"文档不存在: {document_id}")
    file_path = candidates[0]

    if not file_path.is_file():
        raise HTTPException(404, f"文件不存在: {document_id}")

    download_name = file_path.name
    if "_" in file_path.stem:
        parts = file_path.stem.split("_", 1)
        if len(parts[0]) == 36 and len(parts) > 1:
            download_name = parts[1] + file_path.suffix

    from urllib.parse import quote
    quoted_name = quote(download_name, safe="")
    ascii_name = download_name.encode("ascii", "replace").decode()

    media_types = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".doc": "application/msword",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.ms-excel",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".txt": "text/plain; charset=utf-8",
        ".csv": "text/csv; charset=utf-8",
        ".json": "application/json",
        ".xml": "application/xml",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".bmp": "image/bmp",
        ".webp": "image/webp",
        ".svg": "image/svg+xml",
        ".html": "text/html",
        ".md": "text/markdown",
    }
    media_type = media_types.get(file_path.suffix.lower(), "application/octet-stream")

    # 安全收口(走查缺陷 #5):SVG 与 HTML 内嵌可执行 JS,在 audit 同源下 inline 渲染
    # 等于存储型 XSS 直通 token。即便调用方传 `inline=1`,这两类也强制 attachment,
    # 并对所有响应补 `X-Content-Type-Options: nosniff` 阻止浏览器 MIME 嗅探绕过。
    unsafe_inline_suffixes = {".svg", ".html", ".htm"}
    force_attachment = file_path.suffix.lower() in unsafe_inline_suffixes
    disposition_type = "attachment" if (force_attachment or not inline) else "inline"
    return FileResponse(
        path=str(file_path),
        filename=download_name if (disposition_type == "attachment") else None,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f"{disposition_type}; filename=\"{ascii_name}\"; "
                f"filename*=UTF-8''{quoted_name}"
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{document_id}", summary="删除文档")
async def delete_document(
    request: Request,
    document_id: str,
    user: dict = Depends(get_current_user),
):
    """删除已上传的文档文件。"""
    document_id = validate_document_id(document_id)
    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    candidates = list(upload_dir.glob(f"{document_id}*"))
    if not candidates:
        raise HTTPException(404, f"文档不存在: {document_id}")
    file_path = candidates[0]

    try:
        file_path.unlink()
        logger.info("文档已删除: %s by user=%s", file_path.name, user.get("id"))
        return api_success(data={"deleted": True, "id": document_id, "filename": file_path.name})
    except AppError:
        raise
    except Exception as e:
        logger.error("Delete failed: %s", e, exc_info=True)
        raise HTTPException(500, f"文档删除失败: {e}")


@router.post("/generate", summary="生成文档(从模板)")
async def generate_document(
    request: Request,
    body: dict = None,
    user: dict = Depends(get_current_user),
):
    """根据模板类型生成规范排版的审计文书(DOCX格式)。"""
    if body is None:
        body = {}

    template = body.get("template", body.get("template_name", "audit_notice"))
    project_id = body.get("project_id", body.get("variables", {}).get("project_id", ""))
    variables = body.get("variables", {})

    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    TEMPLATE_TITLES = {
        "audit_notice": "审计通知书",
        "audit_report": "审计报告",
        "audit_decision": "审计决定书",
        "audit_summary": "审计摘要",
        "audit_evidence": "审计取证单",
        "audit_worksheet": "审计工作底稿",
        "audit_implementation_plan": "审计实施方案",
    }
    title = TEMPLATE_TITLES.get(template, "审计文书")
    ext = "docx"
    filename = f"{template}_{datetime.now().strftime('%Y%m%d%H%M%S')}.{ext}"
    display_name = f"{title}-{datetime.now().strftime('%Y%m%d')}"

    file_id = str(_uuid.uuid4())
    safe_name = f"{file_id}_{filename}"
    file_path = upload_dir / safe_name

    try:
        from app.services.document_generator import generate_docx
        generate_docx(template, variables, file_path)
    except ImportError:
        logger.warning("python-docx 未安装，降级生成纯文本")
        fallback = f"{title}\n\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n项目ID: {project_id}"
        file_path.write_bytes(fallback.encode("utf-8"))
    except AppError:
        raise
    except Exception as e:
        logger.error("DOCX 生成失败: %s，降级纯文本", e, exc_info=True)
        fallback = f"{title}\n\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n项目ID: {project_id}"
        file_path.write_bytes(fallback.encode("utf-8"))

    stat = file_path.stat()

    document_info = {
        "id": file_id,
        "filename": display_name,
        "name": display_name,
        "file_type": ext,
        "type": template,
        "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "size": stat.st_size,
        "file_size": stat.st_size,
        "size_bytes": stat.st_size,
        "size_mb": round(stat.st_size / (1024 * 1024), 2),
        "status": "draft",
        "created_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "uploaded_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "project_id": project_id,
        "message": f"{title}生成成功(DOCX格式)",
    }

    logger.info("文档生成成功: %s by user=%s", filename, user.get("id"))
    return api_success(data=document_info)


@router.post("/{document_id}/analyze", summary="智能分析文档")
async def analyze_document(
    request: Request,
    document_id: str,
    user: dict = Depends(get_current_user),
    svc: DocumentService = Depends(get_document_service),
):
    """智能分析文档：提取关键数据、附件、识别潜在审计问题。"""
    document_id = validate_document_id(document_id)
    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    candidates = list(upload_dir.glob(f"{document_id}*"))
    if not candidates:
        raise HTTPException(404, f"文档不存在: {document_id}")
    file_path = candidates[0]
    if not file_path.is_file():
        raise HTTPException(404, f"文件不存在: {document_id}")

    try:
        result = await svc.analyze_document(str(file_path))
        if "error" in result:
            raise HTTPException(400, result["error"])
        return api_success(data=result)
    except HTTPException:
        raise
    except AppError:
        raise
    except Exception as e:
        logger.error("文档分析失败: %s", e, exc_info=True)
        raise HTTPException(500, f"文档分析失败: {e}")


@router.post("/upload-batch", summary="批量上传文档(支持多文件夹+压缩包)")
async def upload_batch_documents(
    request: Request,
    files: list[UploadFile] = File(...),
    project_id: str = Form(default="", description="关联项目ID"),
    auto_extract_zip: bool = Form(default=True, description="是否自动解压压缩包"),
    svc: DocumentService = Depends(get_document_service),
    user: dict = Depends(get_current_user),
):
    """批量上传多个文档/文件夹,支持zip压缩包自动解压"""
    project_id = validate_project_id_for_path(project_id, allow_empty=True)
    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    project_dir = upload_dir / f"project_{project_id}" if project_id else upload_dir / "general"
    project_dir.mkdir(parents=True, exist_ok=True)

    results = []
    total_success = 0
    total_failed = 0

    for file in files:
        try:
            suffix = Path(file.filename or "").suffix.lower()
            if suffix not in ALLOWED_DOCUMENT_EXTENSIONS:
                results.append({"filename": file.filename, "status": "failed", "error": f"不支持的格式: {suffix}"})
                total_failed += 1
                continue

            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = await file.read(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > settings.max_upload_bytes:
                    raise ValueError(f"文件超过 {settings.max_upload_size_mb}MB 限制")
                chunks.append(chunk)
            content = b"".join(chunks)

            zip_failure: str | None = None
            if auto_extract_zip and suffix in (".zip",):
                try:
                    # zipfile 解压 + 逐条目落盘是同步阻塞的：整块进解析线程池
                    extracted_items, extracted_count = await run_blocking(
                        _extract_zip_members_sync,
                        content,
                        project_dir,
                        project_id,
                        label="upload_batch.zip_extract",
                    )
                    for item in extracted_items:
                        results.append(item)
                        total_success += 1
                    if extracted_count > 0:
                        results.append({
                            "filename": file.filename,
                            "status": "success",
                            "message": f"解压成功，提取了 {extracted_count} 个文件",
                            "extracted_count": extracted_count,
                        })
                        continue
                except AppError as ae:
                    # 逐文件容错（修复轮 1 F-1）：`run_blocking` 把线程里抛出的**任何**
                    # 异常（`zipfile.BadZipFile` 在内）统一翻成 503 形状的
                    # `ServiceUnavailableError`（`AppError` 子类）。旧姿势是
                    # `except AppError: raise`，于是一份坏压缩包把整批请求、包括同批
                    # 还没落盘的那些文件，一起带走了 —— 与本 Phase 的可用性目标相反，
                    # 也是 Phase 1 修复轮 1 F3 已清过两类的回归。
                    # 改动前的退路（warning + 保存原始文件）保持不变，只是失败原因现在
                    # 还要进响应，不静默。单文件端点没有"整批"可保，那边的 503 契约不动。
                    logger.warning("ZIP解压失败，直接保存原文件: %s", ae)
                    zip_failure = str(ae.message)
                except Exception as ze:
                    logger.warning("ZIP解压失败，直接保存原文件: %s", ze)
                    zip_failure = str(ze)

            file_id = str(_uuid.uuid4())
            clean_name = Path(file.filename).name
            safe_name = f"{file_id}_{clean_name}"
            target_path = (project_dir / safe_name).resolve()
            if not str(target_path).startswith(str(project_dir.resolve())):
                raise HTTPException(400, "非法文件名")
            try:
                size = await run_blocking(
                    _write_upload_bytes_sync, target_path, content, label="upload_batch.write"
                )
            except AppError as we:
                # 同一形状的第二处：写盘失败也只是这一个文件的事。
                logger.warning("批量上传落盘失败 %s: %s", file.filename, we)
                write_reason = f"保存失败: {we.message}"
                if zip_failure is not None:
                    write_reason = (
                        f"压缩包解压失败: {zip_failure}；作为退路的原始文件也未能保存: {we.message}"
                    )
                results.append({
                    "filename": file.filename,
                    "status": "failed",
                    "error": write_reason,
                    "project_id": project_id,
                })
                total_failed += 1
                continue
            if zip_failure is not None:
                # 解压没成功，但用户传的字节保住了：两条事实都要在响应里看得见 ——
                # 这一条为什么失败、以及它现在以什么形态躺在哪里。
                results.append({
                    "id": file_id,
                    "filename": file.filename,
                    "status": "failed",
                    "error": f"压缩包解压失败: {zip_failure}",
                    "saved_as_raw": True,
                    "size": size,
                    "file_path": str(target_path),
                    "project_id": project_id,
                })
                total_failed += 1
                continue
            results.append({
                "id": file_id,
                "filename": file.filename,
                "status": "success",
                "size": size,
                "file_path": str(target_path),
                "project_id": project_id,
            })
            total_success += 1
        except AppError as ae:
            # 逐文件容错的兜底：这个 try 包住的是"**这一个文件**的全流程"，
            # 所以 503 形状的失败在这里同样只该牺牲自己，而不是否决整批。
            # （写成 `except AppError: raise` 时，循环里任何一次
            # `run_blocking` 失败都会让其余文件根本不会被处理。）
            logger.error("批量上传文件失败 %s: %s", file.filename, ae, exc_info=True)
            results.append({"filename": file.filename, "status": "failed", "error": str(ae.message)})
            total_failed += 1
        except Exception as e:
            logger.error("批量上传文件失败 %s: %s", file.filename, e)
            results.append({"filename": file.filename, "status": "failed", "error": str(e)})
            total_failed += 1

    return api_success(data={
        "total": len(files),
        "success": total_success,
        "failed": total_failed,
        "items": results,
        "project_id": project_id,
    })


@router.get("/project/{project_id}", summary="获取项目关联的所有文档")
async def list_project_documents(
    request: Request,
    project_id: str,
    user: dict = Depends(get_current_user),
    svc: DocumentService = Depends(get_document_service),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    include_text: bool = Query(default=False, description="是否包含提取的文本内容"),
):
    """获取指定项目关联的所有文档及其文本内容(用于取证单/方案自动生成)"""
    project_id = validate_project_id_for_path(project_id, allow_empty=False)
    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    project_dirs = [
        upload_dir / f"project_{project_id}",
        upload_dir,
    ]

    FILE_TYPE_MAP = {
        "doc": "Word文档", "docx": "Word文档", "wps": "WPS文档",
        "xls": "Excel表格", "xlsx": "Excel表格", "et": "WPS表格",
        "pdf": "PDF文档", "txt": "文本文档", "md": "Markdown",
        "csv": "CSV文件", "json": "JSON文件", "xml": "XML文件",
        "pptx": "PPT演示", "ppt": "PPT演示", "dps": "WPS演示",
        "html": "网页", "htm": "网页", "rtf": "富文本",
        "png": "图片", "jpg": "图片", "jpeg": "图片", "bmp": "图片",
        "tiff": "图片", "tif": "图片", "webp": "图片", "gif": "图片",
    }

    docs = []
    for search_dir in project_dirs:
        if not search_dir.exists():
            continue
        for f in search_dir.rglob("*"):
            # rglob 的遍历本身是同步的（每条目一次 stat），逐个解析也在文件系统上；
            # 每条目先让出一拍，长目录扫描才能被心跳打断。解析本身走
            # `DocumentService.extract_text`（内部已是 run_blocking 的专用解析池）。
            await asyncio.sleep(0)
            if not f.is_file() or f.name.startswith("."):
                continue
            suffix = f.suffix.lower().lstrip(".")
            if suffix not in FILE_TYPE_MAP and f.suffix.lower() not in ALLOWED_DOCUMENT_EXTENSIONS:
                continue
            try:
                stat = f.stat()
                doc_info = {
                    "id": f.stem.split("_")[0] if "_" in f.stem and len(f.stem.split("_")[0]) == 36 else f.stem,
                    "filename": f.name,
                    "file_type": suffix,
                    "type_label": FILE_TYPE_MAP.get(suffix, suffix.upper()),
                    "file_path": str(f),
                    "size": stat.st_size,
                    "size_mb": round(stat.st_size / (1024 * 1024), 2),
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(stat.st_ctime)),
                    "project_id": project_id,
                }

                if include_text and suffix not in ("zip", "rar", "7z", "tar", "gz", "dwg", "dxf"):
                    try:
                        text = await svc.extract_text(str(f))
                        doc_info["text"] = text[:50000]
                        doc_info["text_length"] = len(text)
                    except AppError as pe:
                        # 逐文件容错：一份坏文件不得否决整批请求（Phase 2 可用性目标）。
                        # 仍然显式记账——这一条自己带失败原因，不静默变空串。
                        logger.warning("跳过无法解析的文件 %s: %s", f.name, pe)
                        doc_info["text"] = ""
                        doc_info["text_length"] = 0
                        doc_info["parse_error"] = str(pe.message)
                    except Exception as te:
                        logger.debug("提取文本失败 %s: %s", f.name, te)
                        doc_info["text"] = ""
                        doc_info["text_length"] = 0

                docs.append(doc_info)
            except AppError:
                raise
            except Exception as e:
                logger.debug("读取文件信息失败 %s: %s", f, e)

    docs.sort(key=lambda x: x["created_at"], reverse=True)
    total = len(docs)
    start = (page - 1) * page_size
    end = start + page_size
    items = docs[start:end]

    return api_success(data={
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "project_id": project_id,
    })
