"""准备阶段 DOCX 渲染、演练标识与受控下载。"""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from docx import Document
from fastapi import HTTPException

from auditengine import render as engine_render

from .fields import DOCUMENT_PATHS

MARKER = "演练样本·非真实文书（不产生送达、签字、盖章或外部效力）"
MARKER_META_KEY = "演练标识"
REGISTRY_RELATIVE = "_系统/工作台/准备文书.json"


class DocumentConflict(ValueError):
    code = "document_conflict"

    def __init__(self, message: str, *, data: dict[str, Any] | None = None):
        super().__init__(message)
        self.data = data or {}


class DocumentInputError(ValueError):
    code = "document_input_invalid"


def sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def md_hashes(project_dir: Path) -> dict[str, str | None]:
    return {relative: sha256_file(project_dir / relative) for relative in DOCUMENT_PATHS.values()}


def _safe_relative(relative: str) -> str:
    if not isinstance(relative, str) or not relative.strip():
        raise DocumentInputError("缺少文书相对路径")
    pure = PurePosixPath(relative.replace("\\", "/"))
    if pure.is_absolute() or ".." in pure.parts or "." in pure.parts:
        raise DocumentInputError("非法文书路径")
    return pure.as_posix()


def _registry_path(project_dir: Path) -> Path:
    return project_dir / REGISTRY_RELATIVE


def load_registry(project_dir: Path) -> dict[str, Any]:
    path = _registry_path(project_dir)
    if not path.is_file():
        return {"documents": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DocumentConflict("文书生成清单损坏，拒绝猜测可下载文件") from exc
    if not isinstance(data, dict) or not isinstance(data.get("documents"), dict):
        raise DocumentConflict("文书生成清单格式无效")
    return data


def save_registry(project_dir: Path, registry: dict[str, Any]) -> None:
    path = _registry_path(project_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(registry, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8",
    )
    temporary.replace(path)


def ensure_markdown_marker(path: Path) -> bool:
    """在 YAML front-matter 登记专用标识；返回是否改变文件。"""
    raw = path.read_bytes()
    had_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    newline = "\r\n" if b"\r\n" in raw else "\n"
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise DocumentConflict(f"{path.name} 缺少 YAML front-matter，不能安全登记演练标识")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise DocumentConflict(f"{path.name} front-matter 未闭合")
    prefix = f"{MARKER_META_KEY}:"
    existing = [i for i in range(1, end) if lines[i].startswith(prefix)]
    if existing:
        if len(existing) != 1 or lines[existing[0]].split(":", 1)[1].strip().strip("\"'") != MARKER:
            raise DocumentConflict(f"{path.name} 的演练标识重复或内容不一致，拒绝覆盖")
        return False
    lines.insert(end, f'{MARKER_META_KEY}: "{MARKER}"')
    updated = newline.join(lines) + newline
    path.write_bytes((b"\xef\xbb\xbf" if had_bom else b"") + updated.encode("utf-8"))
    return True


def _docx_text(path: Path) -> str:
    document = Document(str(path))
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def ensure_docx_marker(path: Path) -> None:
    """幂等插入首段；保存后再次提取正文和表格核对。"""
    document = Document(str(path))
    paragraphs = document.paragraphs
    if paragraphs and MARKER in paragraphs[0].text:
        return
    first = paragraphs[0] if paragraphs else document.add_paragraph()
    marker_paragraph = first.insert_paragraph_before(MARKER)
    if first.style is not None:
        try:
            marker_paragraph.style = first.style
        except (KeyError, ValueError):
            pass
    for run in marker_paragraph.runs:
        run.bold = True
    document.save(str(path))


def render_documents(
    project_dir: Path,
    expected_md_hashes: dict[str, str | None],
    only: str | None = None,
) -> dict[str, Any]:
    current = md_hashes(project_dir)
    if only is not None and only not in DOCUMENT_PATHS:
        raise DocumentInputError("不支持的单份文书标识")
    # 前端同时持有项目卡/台账哈希；这里只校验本文书模块负责的五个键。
    if any(key not in expected_md_hashes for key in current) or any(
        current[key] != expected_md_hashes.get(key) for key in current
    ):
        changed = [key for key in current if current[key] != expected_md_hashes.get(key)]
        raise DocumentConflict(
            "以下 Markdown 已变化或未提供完整哈希：" + "、".join(changed),
            data={"code": "file_changed", "file_hashes": current},
        )

    registry = load_registry(project_dir)
    results: list[dict[str, Any]] = []
    changed_markdown: list[str] = []
    complete = True
    for document_key, relative in DOCUMENT_PATHS.items():
        if only is not None and document_key != only:
            continue
        md_path = project_dir / relative
        docx_path = md_path.with_suffix(".docx")
        item: dict[str, Any] = {
            "document": document_key,
            "md_path": relative,
            "docx_path": docx_path.relative_to(project_dir).as_posix(),
            "marker_verified": False,
            "status": "failed",
        }
        try:
            if not md_path.is_file():
                raise DocumentInputError("Markdown 文书不存在")
            prior = registry["documents"].get(item["docx_path"])
            docx_digest = sha256_file(docx_path)
            # 新增元数据前先执行引擎的 mtime 保护，避免绕过人工修改检查。
            if docx_path.is_file():
                from auditengine.render import _mtime
                if _mtime(docx_path) > _mtime(md_path):
                    already_registered = (
                        isinstance(prior, dict) and prior.get("docx_sha256") == docx_digest
                    )
                    if not already_registered:
                        raise DocumentConflict(
                            f"{docx_path.name} 可能被手工修改，引擎拒绝覆盖；请先比对 DOCX 与 Markdown",
                            data={"code": "stale_docx", "document": document_key},
                        )
            md_changed = ensure_markdown_marker(md_path)
            if md_changed:
                changed_markdown.append(relative)
            md_digest = sha256_file(md_path)
            if (
                not md_changed
                and isinstance(prior, dict)
                and prior.get("md_sha256") == md_digest
                and prior.get("docx_sha256") == docx_digest
                and docx_digest is not None
                and MARKER in _docx_text(docx_path)
            ):
                item.update({
                    "status": "unchanged", "size": docx_path.stat().st_size,
                    "sha256": docx_digest, "marker_verified": True,
                })
                results.append(item)
                continue
            before_hash = docx_digest
            try:
                engine_render.render(
                    md_path, root=project_dir.parent,
                    ignored_meta=("模拟签署日期", MARKER_META_KEY),
                )
            except engine_render.StaleTarget as exc:
                raise DocumentConflict(
                    f"{docx_path.name} 可能被手工修改，引擎拒绝覆盖；请先比对 DOCX 与 Markdown",
                    data={"code": "stale_docx", "document": document_key},
                ) from exc
            ensure_docx_marker(docx_path)
            text = _docx_text(docx_path)
            if MARKER not in text:
                raise DocumentConflict("DOCX 生成后未提取到演练标识，不能视为成功")
            after_hash = sha256_file(docx_path)
            item.update({
                "status": "rendered" if before_hash != after_hash else "unchanged",
                "size": docx_path.stat().st_size,
                "sha256": after_hash,
                "marker_verified": True,
            })
            registry["documents"][item["docx_path"]] = {
                "document": document_key,
                "md_path": relative,
                "md_sha256": sha256_file(md_path),
                "docx_sha256": after_hash,
                "marker": MARKER,
                "rendered_at": datetime.now(UTC).isoformat(),
            }
        except DocumentInputError as exc:
            complete = False
            item["error"] = str(exc)
            item["code"] = exc.code
        except DocumentConflict as exc:
            # 单份 stale/结构错误不伪装成全部成功，但也不阻断其余独立文书。
            complete = False
            item["error"] = str(exc)
            item["code"] = exc.data.get("code", exc.code)
        except Exception as exc:  # 引擎逐份隔离，逐项报告失败
            complete = False
            item["error"] = f"{type(exc).__name__}: {exc}"[:500]
        results.append(item)

    registry["updated_at"] = datetime.now(UTC).isoformat()
    save_registry(project_dir, registry)
    return {
        "status": "complete" if complete else "partial",
        "documents": results,
        "md_hashes": md_hashes(project_dir),
        "changed_files": changed_markdown,
    }


def resolve_preparation_source(project_dir: Path, relative: str) -> tuple[Path, dict[str, Any]]:
    """下载五份受控 Markdown 事实源；不接受其他项目内路径。"""
    relative = _safe_relative(relative)
    if relative not in set(DOCUMENT_PATHS.values()):
        raise HTTPException(status_code=404, detail={
            "message": "该 Markdown 不在允许下载的五份准备文书中",
            "data": {"code": "document_not_registered"},
        })
    target = (project_dir / relative).resolve()
    try:
        target.relative_to(project_dir.resolve())
    except ValueError as exc:
        raise DocumentInputError("文件路径逃逸出项目目录") from exc
    if not target.is_file():
        raise HTTPException(status_code=404, detail={
            "message": "Markdown 文书不存在", "data": {"code": "document_missing"},
        })
    raw = target.read_bytes()
    text = raw.decode("utf-8-sig")
    if f"{MARKER_META_KEY}:" not in text or MARKER not in text:
        raise HTTPException(status_code=409, detail={
            "message": "Markdown 尚未登记演练标识；请先生成/更新准备 DOCX",
            "data": {"code": "marker_missing"},
        })
    return target, {"md_sha256": sha256_file(target)}


def document_text(project_dir: Path, relative: str) -> dict[str, Any]:
    target, entry = resolve_registered_download(project_dir, relative)
    text = _docx_text(target)
    return {
        "path": relative,
        "sha256": entry["docx_sha256"],
        "marker_verified": MARKER in text,
        "text": text,
    }


def resolve_registered_download(project_dir: Path, relative: str) -> tuple[Path, dict[str, Any]]:
    relative = _safe_relative(relative)
    registry = load_registry(project_dir)
    entry = registry["documents"].get(relative)
    if not isinstance(entry, dict) or entry.get("docx_sha256") is None:
        raise HTTPException(status_code=404, detail={
            "message": "该文件不在本项目已生成文书清单中",
            "data": {"code": "document_not_registered"},
        })
    target = (project_dir / relative).resolve()
    try:
        target.relative_to(project_dir.resolve())
    except ValueError as exc:
        raise DocumentInputError("文件路径逃逸出项目目录") from exc
    if not target.is_file() or target.suffix.lower() != ".docx":
        raise HTTPException(status_code=404, detail={
            "message": "登记的 DOCX 已不存在，请重新生成",
            "data": {"code": "document_missing"},
        })
    actual = sha256_file(target)
    if actual != entry["docx_sha256"]:
        raise HTTPException(status_code=409, detail={
            "message": "DOCX 在生成后发生变化；为避免下载未核对版本，已拒绝",
            "data": {"code": "document_changed"},
        })
    if MARKER not in _docx_text(target):
        raise HTTPException(status_code=409, detail={
            "message": "DOCX 缺少演练标识，拒绝作为演练样本下载",
            "data": {"code": "marker_missing"},
        })
    return target, entry
