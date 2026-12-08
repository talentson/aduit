"""只读证据台账与关联定位。

这里刻意不调用 ``auditengine.ledger.query_evidence``：该入口在 CSV 模式可能迁移
表头，在切库模式可能读取 SQLite。证据浏览只读取 CSV 和文件元数据，不创建台账库、
不写日志、不修复编号，也不返回可用于读取盘外文件的路径。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from auditengine import lib

from .case_files import (
    UnsafeCasePath as UnsafeEvidencePath,
    logical_relative as _logical_relative,
    resolve_in_project as _resolve_in_base,
    split_ids as _ids,
)

PROJECT_STAGES = {"准备", "实施", "报告", "整改", "归档", "结项"}


class EvidenceReadError(ValueError):
    """证据主表无法按受支持结构读取；消息可安全展示。"""


def _read_optional_rows(
    path: Path,
    header: list[str],
    warnings: list[dict[str, Any]],
    *,
    code: str,
    label: str,
) -> list[dict[str, str]]:
    if not path.is_file():
        warnings.append({"code": f"{code}_MISSING", "message": f"{label}不存在，关联信息未载入。"})
        return []
    try:
        return lib.read_csv(path, header)
    except (OSError, ValueError, UnicodeError, lib.HeaderError):
        warnings.append({
            "code": f"{code}_READ_FAILED",
            "message": f"{label}无法按当前表头读取；证据清单仍显示，但关联名称未载入。",
        })
        return []


def _project_stage(root: Path, project_code: str, warnings: list[dict[str, Any]]) -> str:
    path = root / "_系统" / "项目台账.csv"
    if not path.is_file():
        return ""
    try:
        rows = lib.read_csv(path, lib.PROJECT_HEADER)
    except (OSError, ValueError, UnicodeError, lib.HeaderError):
        warnings.append({
            "code": "PROJECT_STAGE_UNAVAILABLE",
            "message": "项目阶段无法读取；空台账提示不按准备或实施阶段推断。",
        })
        return ""
    matches = [row for row in rows if row.get("项目编号", "").strip() == project_code]
    if len(matches) != 1:
        return ""
    stage = matches[0].get("阶段", "").strip()
    return stage if stage in PROJECT_STAGES else ""


def _relative_to(base: Path, path: Path) -> str:
    return path.resolve(strict=False).relative_to(base.resolve(strict=True)).as_posix()


def _file_result(
    project_dir: Path,
    root: Path,
    evidence_id: str,
    raw_path: str,
) -> dict[str, Any]:
    if raw_path.strip():
        try:
            relative = _logical_relative(raw_path)
            _candidate, resolved, _project_real = _resolve_in_base(project_dir, relative)
        except (UnsafeEvidencePath, OSError, RuntimeError, ValueError):
            return {
                "status": "unsafe",
                "source": "registered",
                "message": "登记路径为绝对路径、包含父目录、指向其他项目或链接逃逸；未访问盘外文件。",
            }

        try:
            if resolved.is_file():
                return {
                    "status": "present",
                    "source": "registered",
                    "path": relative,
                }
            if _candidate.exists():
                return {
                    "status": "not_file",
                    "source": "registered",
                    "path": relative,
                    "message": "登记路径存在，但不是可核对的文件。",
                }
        except OSError:
            pass
        return {
            "status": "missing",
            "source": "registered",
            "path": relative,
            "message": "台账登记了路径，但未在当前项目目录中找到文件。",
        }

    # 未登记路径不等于证据缺失：只按引擎既有约定查找唯一 ZJ-###_* 文件。
    directory = project_dir / "03_实施" / "证据"
    if not evidence_id or not directory.is_dir():
        return {
            "status": "unregistered",
            "source": "none",
            "message": "台账未登记文件路径，也未找到编号约定文件；不据此判定证据缺失。",
        }
    matches: list[str] = []
    try:
        for candidate in directory.iterdir():
            if not candidate.name.startswith(f"{evidence_id}_"):
                continue
            try:
                _candidate, resolved, _project_real = _resolve_in_base(
                    project_dir, f"03_实施/证据/{candidate.name}",
                )
                if resolved.is_file():
                    matches.append(f"03_实施/证据/{candidate.name}")
            except (UnsafeEvidencePath, OSError, RuntimeError):
                return {
                    "status": "unsafe",
                    "source": "convention",
                    "message": "编号约定文件经链接逃逸出项目目录；未访问盘外文件。",
                }
    except OSError:
        return {
            "status": "unreadable",
            "source": "convention",
            "message": "证据目录无法读取，不能判断文件是否存在。",
        }
    matches.sort()
    if not matches:
        return {
            "status": "unregistered",
            "source": "none",
            "message": "台账未登记文件路径，也未找到编号约定文件；不据此判定证据缺失。",
        }
    if len(matches) > 1:
        return {
            "status": "ambiguous",
            "source": "convention",
            "candidates": matches,
            "message": "同一证据编号匹配多个文件；请人工核对台账路径，系统不自动选择。",
        }
    return {"status": "present", "source": "convention", "path": matches[0]}


def read_evidence_overview(
    project_dir: Path,
    project_code: str,
    *,
    root: Path | None = None,
) -> dict[str, Any]:
    root = root or project_dir.parent
    evidence_path = project_dir / "证据台账.csv"
    if evidence_path.is_file():
        try:
            evidence_rows = lib.read_csv(evidence_path, lib.EVIDENCE_HEADER)
        except (OSError, ValueError, UnicodeError, lib.HeaderError) as exc:
            raise EvidenceReadError(
                "证据台账无法按当前标准表头读取或文件被占用；未将其视为空表，也未自动迁移。"
            ) from exc
        ledger_present = True
    else:
        evidence_rows = []
        ledger_present = False

    warnings: list[dict[str, Any]] = []
    if not ledger_present:
        warnings.append({
            "code": "EVIDENCE_LEDGER_MISSING",
            "message": "证据台账.csv 尚不存在，当前按零条记录展示；系统不会自动创建。",
        })

    issue_rows = _read_optional_rows(
        project_dir / "问题台账.csv", lib.ISSUE_HEADER, warnings,
        code="ISSUE_LEDGER", label="问题台账",
    )
    item_rows = _read_optional_rows(
        project_dir / "事项清单.csv", lib.ITEM_HEADER, warnings,
        code="ITEM_LEDGER", label="事项清单",
    )
    stage = _project_stage(root, project_code, warnings)

    issues_by_id: dict[str, dict[str, str]] = {}
    for row in issue_rows:
        issue_id = row.get("问题编号", "").strip()
        if issue_id:
            issues_by_id[issue_id] = row
    items_by_id = {
        row.get("事项编号", "").strip(): row
        for row in item_rows if row.get("事项编号", "").strip()
    }
    reverse_issues: dict[str, list[str]] = {}
    for row in issue_rows:
        issue_id = row.get("问题编号", "").strip()
        for evidence_id in _ids(row.get("证据编号")):
            if issue_id:
                reverse_issues.setdefault(evidence_id, []).append(issue_id)

    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    unresolved_issue_links = 0
    unresolved_item_links = 0

    for row_number, row in enumerate(evidence_rows, start=2):
        evidence_id = row.get("证据编号", "").strip()
        if evidence_id in seen_ids:
            warnings.append({
                "code": "DUPLICATE_EVIDENCE_ID",
                "evidence_id": evidence_id,
                "message": f"证据编号 {evidence_id} 在台账中重复；请人工核对，系统不自动重编号。",
            })
        seen_ids.add(evidence_id)

        issue_ids = list(dict.fromkeys([
            *_ids(row.get("问题编号")),
            *reverse_issues.get(evidence_id, []),
        ]))
        issue_links: list[dict[str, Any]] = []
        item_ids: list[str] = []
        for issue_id in issue_ids:
            issue = issues_by_id.get(issue_id)
            if issue is None:
                unresolved_issue_links += 1
                issue_links.append({
                    "id": issue_id, "title": "", "status": "missing", "item_ids": [],
                })
                warnings.append({
                    "code": "ISSUE_NOT_FOUND",
                    "evidence_id": evidence_id,
                    "issue_id": issue_id,
                    "message": f"证据 {evidence_id or f'第{row_number}行'} 指向的问题 {issue_id} 不存在。",
                })
                continue
            source_item_ids = _ids(issue.get("来源事项"))
            item_ids.extend(source_item_ids)
            issue_links.append({
                "id": issue_id,
                "title": issue.get("问题标题", ""),
                "status": "found",
                "item_ids": source_item_ids,
                "workpaper_id": issue.get("底稿编号", ""),
            })

        item_links: list[dict[str, Any]] = []
        for item_id in dict.fromkeys(item_ids):
            item = items_by_id.get(item_id)
            if item is None:
                unresolved_item_links += 1
                item_links.append({"id": item_id, "name": "", "status": "missing"})
                warnings.append({
                    "code": "ITEM_NOT_FOUND",
                    "evidence_id": evidence_id,
                    "item_id": item_id,
                    "message": f"关联问题指向的事项 {item_id} 不存在。",
                })
            else:
                item_links.append({
                    "id": item_id,
                    "name": item.get("事项名称", ""),
                    "status": "found",
                    "responsible": item.get("责任人", ""),
                    "completion_status": item.get("完成状态", ""),
                })

        records.append({
            "row_number": row_number,
            "id": evidence_id,
            "name": row.get("证据名称", ""),
            "category": row.get("证据分类", ""),
            "attachment_type": row.get("附件类型", ""),
            "purpose": row.get("证明事项", ""),
            "completeness": row.get("完整性", ""),
            "relevance": row.get("针对性", ""),
            "obtained_at": row.get("取得时间", ""),
            "workpaper_id": row.get("底稿编号", ""),
            "issue_ids": issue_ids,
            "issues": issue_links,
            "items": item_links,
            "file": _file_result(project_dir, root, evidence_id, row.get("文件路径", "")),
            "values": {field: row.get(field, "") for field in lib.EVIDENCE_HEADER},
        })

    summary = {
        "total": len(records),
        "file_present": sum(r["file"]["status"] == "present" for r in records),
        "file_missing": sum(r["file"]["status"] == "missing" for r in records),
        "file_unregistered": sum(r["file"]["status"] == "unregistered" for r in records),
        "file_ambiguous": sum(r["file"]["status"] == "ambiguous" for r in records),
        "file_unsafe": sum(r["file"]["status"] == "unsafe" for r in records),
        "file_not_file": sum(r["file"]["status"] == "not_file" for r in records),
        "file_unreadable": sum(r["file"]["status"] == "unreadable" for r in records),
        "unresolved_issue_links": unresolved_issue_links,
        "unresolved_item_links": unresolved_item_links,
        "completeness_missing": sum(r["completeness"] == "缺失" for r in records),
    }
    empty_code = None
    if not records:
        if stage == "准备":
            empty_code = "preparation_empty"
        elif stage == "实施":
            empty_code = "implementation_empty"
        else:
            empty_code = "ledger_empty"

    return {
        "read_only": True,
        "stage": stage,
        "ledger_present": ledger_present,
        "fields": lib.EVIDENCE_HEADER,
        "records": records,
        "summary": summary,
        "warnings": warnings,
        "empty_code": empty_code,
    }
