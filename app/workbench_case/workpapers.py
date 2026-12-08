"""只读 DG 底稿索引、问题/证据关联和受控正文读取。

正式源文件约定为 ``03_实施/底稿/DG-###_事项.md``；DOCX/PDF 只作为并列导出件。
本模块不创建底稿台账、不校验版本一致性，也不把登记关系等同于复核完成。
"""
from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from docx import Document

from auditengine import lib

from .case_files import CaseFileNotFound, UnsafeCasePath, resolve_in_project, split_ids

DIRECTORY = "03_实施/底稿"
SUPPORTED_FORMATS = {"md": ".md", "docx": ".docx", "pdf": ".pdf"}
TEXT_EXTENSIONS = {"md", "docx"}
MAX_TEXT_BYTES = 2 * 1024 * 1024
MAX_BINARY_BYTES = 50 * 1024 * 1024
DG_RE = re.compile(r"^(DG-[A-Za-z0-9-]+)(?:_|$)")
FORMAT_ORDER = {"md": 0, "docx": 1, "pdf": 2}


class WorkpaperReadError(ValueError):
    """目录无法安全读取；消息可展示。"""


class WorkpaperPathError(ValueError):
    code = "workpaper_path_invalid"


class WorkpaperTooLarge(ValueError):
    code = "workpaper_too_large"


def _format(path: Path) -> str | None:
    suffix = path.suffix.lower()
    return next((fmt for fmt, ext in SUPPORTED_FORMATS.items() if ext == suffix), None)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_issues(project_dir: Path, warnings: list[dict[str, Any]]) -> list[dict[str, str]]:
    path = project_dir / "问题台账.csv"
    if not path.is_file():
        warnings.append({"code": "ISSUE_LEDGER_MISSING", "message": "问题台账不存在，底稿关联信息未载入。"})
        return []
    try:
        return lib.read_csv(path, lib.ISSUE_HEADER)
    except (OSError, ValueError, UnicodeError, lib.HeaderError):
        warnings.append({
            "code": "ISSUE_LEDGER_READ_FAILED",
            "message": "问题台账无法按当前表头读取；文件清单仍显示，但问题、证据和复核关联不完整。",
        })
        return []


def read_workpaper_overview(project_dir: Path) -> dict[str, Any]:
    directory = project_dir / DIRECTORY
    warnings: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []
    if directory.is_dir():
        try:
            project_real = project_dir.resolve(strict=True)
            directory_real = directory.resolve(strict=True)
            if not directory_real.is_relative_to(project_real):
                raise WorkpaperReadError("底稿目录经链接逃逸出当前项目，已停止读取")
            candidates = sorted(directory.iterdir(), key=lambda path: path.name.casefold())
        except (OSError, RuntimeError, ValueError) as exc:
            raise WorkpaperReadError("底稿目录无法安全读取，不能将结果视为完整清单") from exc

        for candidate in candidates:
            fmt = _format(candidate)
            if fmt is None:
                continue
            try:
                resolved = candidate.resolve(strict=True)
                if not resolved.is_relative_to(directory_real) or not resolved.is_file():
                    continue
                stat = resolved.stat()
            except (OSError, RuntimeError, ValueError):
                warnings.append({
                    "code": "WORKPAPER_FILE_UNREADABLE",
                    "message": f"{candidate.name} 无法安全读取或链接逃逸，未纳入清单。",
                })
                continue
            match = DG_RE.match(candidate.name)
            workpaper_id = match.group(1) if match else ""
            files.append({
                "id": f"{DIRECTORY}/{candidate.name}",
                "name": candidate.name,
                "path": f"{DIRECTORY}/{candidate.name}",
                "format": fmt,
                "workpaper_id": workpaper_id,
                "size": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
            })
    elif directory.exists():
        raise WorkpaperReadError("底稿路径存在但不是目录，不能读取文件清单")

    issue_rows = _read_issues(project_dir, warnings)
    issues_by_dg: dict[str, list[dict[str, Any]]] = {}
    missing_by_dg: set[str] = set()
    for row in issue_rows:
        dg = row.get("底稿编号", "").strip()
        if not dg:
            continue
        issue = {
            "id": row.get("问题编号", "").strip(),
            "title": row.get("问题标题", "").strip(),
            "flow_status": row.get("流转状态", "").strip(),
            "rectification_status": row.get("整改状态", "").strip(),
            "evidence_ids": split_ids(row.get("证据编号")),
            "review_path": row.get("复核留痕路径", "").strip(),
        }
        issues_by_dg.setdefault(dg, []).append(issue)

    groups: dict[str, dict[str, Any]] = {}
    for file in files:
        dg = file["workpaper_id"]
        key = dg or f"file:{file['name']}"
        group = groups.setdefault(key, {
            "id": dg or file["name"],
            "workpaper_id": dg,
            "title": file["name"].split("_", 1)[-1].rsplit(".", 1)[0] if dg else file["name"],
            "files": [],
            "issues": [],
            "evidence_ids": [],
            "review_paths": [],
            "flow_statuses": [],
            "rectification_statuses": [],
            "registered": bool(dg and dg in issues_by_dg),
            "missing_registered": False,
            "unlinked": False,
        })
        group["files"].append(file)

    for dg, issues in issues_by_dg.items():
        group = groups.get(dg)
        if group is None:
            missing_by_dg.add(dg)
            group = groups.setdefault(dg, {
                "id": dg,
                "workpaper_id": dg,
                "title": "",
                "files": [],
                "issues": [],
                "evidence_ids": [],
                "review_paths": [],
                "flow_statuses": [],
                "rectification_statuses": [],
                "registered": True,
                "missing_registered": True,
                "unlinked": False,
            })
        group["issues"] = issues
        group["evidence_ids"] = list(dict.fromkeys(
            evidence for issue in group["issues"] for evidence in issue["evidence_ids"]
        ))
        group["review_paths"] = list(dict.fromkeys(
            issue["review_path"] for issue in issues if issue["review_path"]
        ))
        group["flow_statuses"] = list(dict.fromkeys(
            issue["flow_status"] for issue in issues if issue["flow_status"]
        ))
        group["rectification_statuses"] = list(dict.fromkeys(
            issue["rectification_status"] for issue in issues if issue["rectification_status"]
        ))

    for group in groups.values():
        group["unlinked"] = bool(
            group["workpaper_id"] and not group["issues"] and group["files"]
        )
        if not group["workpaper_id"]:
            group["unlinked"] = True

    for group in groups.values():
        group["files"].sort(key=lambda file: FORMAT_ORDER[file["format"]])
    ordered = sorted(groups.values(), key=lambda group: (not group["missing_registered"], group["id"]))
    return {
        "read_only": True,
        "directory": DIRECTORY,
        "issues_available": not any(
            warning["code"] in {"ISSUE_LEDGER_MISSING", "ISSUE_LEDGER_READ_FAILED"}
            for warning in warnings
        ),
        "files": files,
        "groups": ordered,
        "summary": {
            "total_files": len(files),
            "markdown_files": sum(file["format"] == "md" for file in files),
            "docx_files": sum(file["format"] == "docx" for file in files),
            "pdf_files": sum(file["format"] == "pdf" for file in files),
            "groups": len(groups),
            "unlinked_groups": sum(bool(group["unlinked"]) for group in ordered),
            "missing_registered": len(missing_by_dg),
        },
        "warnings": warnings,
        "empty_code": "no_supported_files" if not files and not missing_by_dg else None,
    }


def resolve_workpaper_file(
    project_dir: Path, raw_path: str, *, mode: str = "text",
) -> tuple[Path, dict[str, Any]]:
    try:
        candidate, resolved, project_real = resolve_in_project(project_dir, raw_path)
        directory_real = (project_dir / DIRECTORY).resolve(strict=True)
        if not directory_real.is_relative_to(project_real) or not resolved.is_relative_to(directory_real):
            raise UnsafeCasePath("只能访问当前项目的底稿目录")
        if not resolved.is_file():
            raise CaseFileNotFound("底稿文件不存在")
    except UnsafeCasePath as exc:
        raise WorkpaperPathError(str(exc)) from exc
    except (OSError, RuntimeError) as exc:
        raise WorkpaperPathError("底稿路径无法安全解析") from exc

    fmt = _format(resolved)
    allowed = {
        "text": TEXT_EXTENSIONS,
        "binary": {"docx", "pdf"},
        "download": set(SUPPORTED_FORMATS),
    }[mode]
    if fmt not in allowed:
        raise WorkpaperPathError("文件格式不在该读取端点允许范围内")
    size = resolved.stat().st_size
    limit = MAX_BINARY_BYTES if mode != "text" else MAX_TEXT_BYTES
    if size > limit:
        raise WorkpaperTooLarge(f"文件超过 {limit // (1024 * 1024)} MiB 读取限制")
    return resolved, {"format": fmt, "size": size}


def read_workpaper_text(project_dir: Path, raw_path: str) -> dict[str, Any]:
    path, meta = resolve_workpaper_file(project_dir, raw_path, mode="text")
    if meta["format"] == "md":
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeError as exc:
            raise WorkpaperReadError("Markdown 不是有效 UTF-8 文本，未强行解码") from exc
    else:
        try:
            document = Document(str(path))
            parts = [paragraph.text for paragraph in document.paragraphs]
            for table in document.tables:
                for row in table.rows:
                    parts.extend(cell.text for cell in row.cells)
            text = "\n".join(parts)
        except Exception as exc:  # python-docx 对损坏包可抛多种异常，不回显内部细节。
            raise WorkpaperReadError("DOCX 无法提取文本；请下载后用 Word 核对原文件") from exc
    return {
        "path": raw_path.replace("\\", "/"),
        "format": meta["format"],
        "text": text,
        "sha256": _sha256(path),
        "layout_preserved": False,
        "message": "仅显示正文和表格文本，不保留原版式；空白签字或日期不代表已完成复核。",
    }
