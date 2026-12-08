"""案卷外脱敏副本批次：生成、复核、完整性核对与受控读取。

本模块不把副本写回案卷，也不保存附加精确词、命中原文或复核意见到审计元数据。
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from docx import Document
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.infrastructure.models import WorkbenchMaskedExport

from .case_files import CaseFileNotFound, UnsafeCasePath, logical_relative, resolve_in_project
from .masking import (
    REVIEW_WARNINGS,
    RULE_VERSION,
    MaskingConversionError,
    MaskingStats,
    mask_csv,
    mask_docx,
    mask_text,
    normalize_extra_terms,
)

SOURCE_DIRECTORIES = ("03_实施/证据", "03_实施/底稿")
SUPPORTED_SUFFIXES = {".md": "md", ".txt": "txt", ".csv": "csv", ".docx": "docx"}
MAX_SOURCE_BYTES = 20 * 1024 * 1024
EXPORT_DIRECTORY_NAME = "workbench-masked-exports"
MEDIA_TYPES = {
    "md": "text/markdown; charset=utf-8",
    "txt": "text/plain; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
WARNING_MESSAGES = {
    "automatic_detection_limits": REVIEW_WARNINGS[0],
    "docx_unscanned_parts": REVIEW_WARNINGS[1],
    "docx_formatting_collapsed": REVIEW_WARNINGS[2],
    "human_review_not_absolute_proof": REVIEW_WARNINGS[3],
}


class MaskedExportError(ValueError):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_source(project_dir: Path, raw_path: str) -> tuple[Path, str, str]:
    try:
        relative = logical_relative(raw_path)
        candidate, resolved, project_real = resolve_in_project(project_dir, relative)
        parent = resolved.parent
        allowed = False
        for directory in SOURCE_DIRECTORIES:
            candidate_directory = project_dir / directory
            if not candidate_directory.exists():
                # 项目可能只有证据或只有底稿；缺少另一个可选目录不应让有效来源失败。
                continue
            directory_real = candidate_directory.resolve(strict=True)
            if directory_real.is_relative_to(project_real) and parent == directory_real:
                allowed = True
                break
        if not allowed:
            raise UnsafeCasePath("只能选择证据或底稿目录第一层的文件")
        if not resolved.is_file():
            raise CaseFileNotFound("源文件不存在")
    except CaseFileNotFound as exc:
        raise MaskedExportError(404, "source_not_found", "待脱敏源文件不存在") from exc
    except (UnsafeCasePath, OSError, RuntimeError, ValueError) as exc:
        raise MaskedExportError(
            422, "source_path_invalid", "源文件路径不安全、越过允许目录或链接逃逸",
        ) from exc

    fmt = SUPPORTED_SUFFIXES.get(resolved.suffix.lower())
    if fmt is None:
        raise MaskedExportError(
            422, "source_format_unsupported", "首批仅支持 Markdown、TXT、CSV 和 DOCX",
        )
    try:
        size = resolved.stat().st_size
    except OSError as exc:
        raise MaskedExportError(503, "source_unreadable", "无法读取源文件状态") from exc
    if size > MAX_SOURCE_BYTES:
        raise MaskedExportError(413, "source_too_large", "源文件超过 20 MiB 处理限制")
    return resolved, relative, fmt


def export_root(settings: Any) -> Path:
    return Path(settings.backup_dir) / EXPORT_DIRECTORY_NAME


def resolve_output(settings: Any, row: WorkbenchMaskedExport) -> Path:
    root = export_root(settings)
    try:
        relative = logical_relative(row.output_path)
        root_real = root.resolve(strict=True)
        candidate = root / relative
        resolved = candidate.resolve(strict=True)
        if not resolved.is_relative_to(root_real) or not resolved.is_file():
            raise UnsafeCasePath("副本路径逃逸或文件不存在")
        return resolved
    except (OSError, RuntimeError, UnsafeCasePath, ValueError) as exc:
        raise MaskedExportError(409, "copy_unavailable", "脱敏副本缺失或路径不安全，禁止下载") from exc


def _convert(source: Path, fmt: str, terms: list[str]) -> tuple[bytes, MaskingStats, list[str]]:
    try:
        raw = source.read_bytes()
        if fmt == "docx":
            output, stats = mask_docx(raw, terms)
            codes = ["automatic_detection_limits", "docx_unscanned_parts", "docx_formatting_collapsed"]
        elif fmt == "csv":
            output, stats = mask_csv(raw, terms)
            codes = ["automatic_detection_limits"]
        else:
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise MaskingConversionError("仅支持 UTF-8/UTF-8 BOM 文本") from exc
            result = mask_text(text, terms)
            stats = MaskingStats(result.counts)
            output = result.text.encode("utf-8")
            if raw.startswith(b"\xef\xbb\xbf"):
                output = b"\xef\xbb\xbf" + output
            codes = ["automatic_detection_limits"]
        codes.append("human_review_not_absolute_proof")
        return output, stats, codes
    except MaskingConversionError as exc:
        raise MaskedExportError(422, "source_conversion_failed", str(exc)) from exc
    except OSError as exc:
        raise MaskedExportError(503, "source_unreadable", "源文件读取失败，未生成副本") from exc


def serialize_batch(row: WorkbenchMaskedExport, *, include_note: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": row.id,
        "project_id": row.project_id,
        "created_by": row.created_by,
        "source_path": row.source_path,
        "source_sha256": row.source_sha256,
        "source_size": row.source_size,
        "output_sha256": row.output_sha256,
        "output_size": row.output_size,
        "format": row.media_type,
        "rule_version": row.rule_version,
        "replacement_counts": json.loads(row.replacement_json).get("counts", {}),
        "replacement_total": json.loads(row.replacement_json).get("total", 0),
        "warnings": [
            {"code": code, "message": WARNING_MESSAGES.get(code, code)}
            for code in json.loads(row.warning_codes_json)
        ],
        "status": row.status,
        "reviewed_by": row.reviewed_by,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "downloaded_at": row.downloaded_at.isoformat() if row.downloaded_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
    if include_note:
        data["review_note"] = row.review_note
    return data


async def get_batch(session: AsyncSession, *, project_id: str, export_id: str) -> WorkbenchMaskedExport:
    row = await session.scalar(
        select(WorkbenchMaskedExport).where(
            WorkbenchMaskedExport.id == export_id,
            WorkbenchMaskedExport.project_id == str(project_id),
        )
    )
    if row is None:
        raise MaskedExportError(404, "export_not_found", "脱敏批次不存在")
    return row


def discard_uncommitted_batch(settings: Any, project_id: str, export_id: str) -> None:
    """仅清理本次请求新建、但平台事务未提交的 UUID 批次目录。"""
    root = export_root(settings).resolve(strict=False)
    batch_dir = (root / str(project_id) / str(export_id)).resolve(strict=False)
    if batch_dir.parent != root / str(project_id) or not batch_dir.name:
        return
    if len(batch_dir.name) != 36:
        return
    shutil.rmtree(batch_dir, ignore_errors=True)


def _persist_output(root: Path, project_id: str, export_id: str, suffix: str, output: bytes) -> str:
    batch_dir = root / project_id / export_id
    relative_output = f"{project_id}/{export_id}/masked{suffix}"
    try:
        batch_dir.mkdir(parents=True, exist_ok=False)
        output_path = batch_dir / f"masked{suffix}"
        temporary = batch_dir / ".generating"
        temporary.write_bytes(output)
        temporary.replace(output_path)
    except OSError as exc:
        raise MaskedExportError(503, "export_write_failed", "脱敏副本无法写入受控导出区") from exc
    return relative_output


async def create_batch(
    session: AsyncSession,
    *,
    project_id: str,
    actor_id: str,
    project_dir: Path,
    settings: Any,
    source_path: str,
    extra_terms: list[str] | None,
) -> dict[str, Any]:
    try:
        terms = normalize_extra_terms(extra_terms)
    except MaskingConversionError as exc:
        raise MaskedExportError(422, "invalid_extra_terms", str(exc)) from exc

    source, relative, fmt = await run_in_threadpool(resolve_source, project_dir, source_path)
    source_hash = await run_in_threadpool(sha256_file, source)
    source_size = await run_in_threadpool(lambda: source.stat().st_size)
    output, stats, warning_codes = await run_in_threadpool(_convert, source, fmt, terms)

    from app.infrastructure.models import _uuid

    export_id = _uuid()
    relative_output = await run_in_threadpool(
        _persist_output, export_root(settings), str(project_id), export_id,
        source.suffix.lower(), output,
    )

    row = WorkbenchMaskedExport(
        id=export_id,
        project_id=str(project_id),
        created_by=str(actor_id),
        source_path=relative,
        source_sha256=source_hash,
        source_size=source_size,
        output_path=relative_output,
        output_sha256=hashlib.sha256(output).hexdigest(),
        output_size=len(output),
        media_type=fmt,
        rule_version=RULE_VERSION,
        replacement_json=json.dumps(stats.as_dict(), ensure_ascii=False, sort_keys=True),
        warning_codes_json=json.dumps(warning_codes, ensure_ascii=False),
        status="pending",
    )
    session.add(row)
    await session.flush()
    return serialize_batch(row)


def verify_rule_version(row: WorkbenchMaskedExport) -> None:
    if row.rule_version != RULE_VERSION:
        raise MaskedExportError(
            409, "rule_version_outdated",
            "该批次使用的脱敏规则已更新；请重新生成并重新复核，旧批次不得继续批准或下载",
        )


def verify_source_and_copy(
    project_dir: Path, settings: Any, row: WorkbenchMaskedExport, *, check_source: bool = True,
) -> bytes:
    verify_rule_version(row)
    if check_source:
        source, _relative, _fmt = resolve_source(project_dir, row.source_path)
        if sha256_file(source) != row.source_sha256:
            raise MaskedExportError(409, "source_changed", "原件在生成后已变化；请重新生成批次并重新复核")
    output = resolve_output(settings, row)
    try:
        data = output.read_bytes()
    except OSError as exc:
        raise MaskedExportError(409, "copy_unavailable", "脱敏副本无法读取，禁止下载") from exc
    if hashlib.sha256(data).hexdigest() != row.output_sha256 or len(data) != row.output_size:
        raise MaskedExportError(409, "copy_changed", "脱敏副本缺失、被改动或与批次哈希不一致；禁止下载")
    return data


async def review_batch(
    session: AsyncSession,
    *,
    row: WorkbenchMaskedExport,
    actor_id: str,
    role: str,
    decision: str,
    note: str,
    confirmation_checked: bool,
    project_dir: Path,
    settings: Any,
) -> dict[str, Any]:
    if role not in {"reviewer", "admin", "superadmin"}:
        raise MaskedExportError(403, "review_role_required", "仅 reviewer/admin 可复核脱敏外发批次")
    if row.created_by == str(actor_id):
        raise MaskedExportError(403, "self_review_forbidden", "生成人不能复核本人批次，请由另一管理员或复核人处理")
    if row.status != "pending":
        if row.reviewed_by == str(actor_id) and row.status == decision:
            return serialize_batch(row, include_note=True)
        raise MaskedExportError(409, "batch_already_reviewed", "该批次已复核，不能重复或改判")

    verify_rule_version(row)
    # 批准或退回前也必须确认仍是同一份原件和副本，避免复核一个已被替换的文件。
    await run_in_threadpool(verify_source_and_copy, project_dir, settings, row)
    now = datetime.now(UTC)
    result = await session.execute(
        update(WorkbenchMaskedExport)
        .where(
            WorkbenchMaskedExport.id == row.id,
            WorkbenchMaskedExport.status == "pending",
            WorkbenchMaskedExport.created_by != str(actor_id),
        )
        .values(
            status=decision,
            reviewed_by=str(actor_id),
            reviewed_at=now,
            review_note=note,
            updated_at=now,
        )
    )
    if result.rowcount != 1:
        await session.rollback()
        raise MaskedExportError(409, "review_concurrent_conflict", "批次状态已变化，请刷新后核对")
    await session.refresh(row)
    return serialize_batch(row, include_note=True)


def read_masked_preview(settings: Any, row: WorkbenchMaskedExport) -> dict[str, Any]:
    data = verify_source_and_copy(Path("."), settings, row, check_source=False)
    fmt = row.media_type
    if fmt == "docx":
        try:
            document = Document(io.BytesIO(data))
            parts = [paragraph.text for paragraph in document.paragraphs]
            for table in document.tables:
                for table_row in table.rows:
                    parts.extend(cell.text for cell in table_row.cells)
            text = "\n".join(parts)
        except Exception as exc:
            raise MaskedExportError(503, "preview_extract_failed", "DOCX 副本无法提取文本，请核对文件后重试") from exc
    else:
        try:
            text = data.decode("utf-8-sig")
        except (OSError, UnicodeError) as exc:
            raise MaskedExportError(503, "preview_read_failed", "脱敏副本无法以文本方式预览") from exc
    return {
        "id": row.id,
        "format": fmt,
        "text": text,
        "sha256": row.output_sha256,
        "status": row.status,
        "layout_preserved": False,
        "message": "以下为脱敏后的文本预览，不代表原件或完整版式；仍可能存在未识别信息。",
    }
