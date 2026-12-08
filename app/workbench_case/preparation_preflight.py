"""准备保存前的只读兼容预检。

本模块不调用 ensure_ledger/db.connect，不创建 SQLite，不写审计或备份。
所有业务值均不进入报告；只返回字段键、数量、稳定错误代码和固定处理指引。
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from auditengine import csvstore, db, ledger, lib

from .fields import FieldValidationError, UnknownFieldError
from .preparation import (
    _ledger_available,
    build_save_plan,
    read_ledger_values,
    read_preparation,
    validate_cross_fields,
    validate_required,
)
from .preparation_values import PREPARATION_HASH_PATHS

EXPECTED_ITEM_IDS = [f"SX-{number:03d}" for number in range(1, 13)]

ACTIONS = {
    "STAGE_MISMATCH": "当前项目不在准备阶段；不要用准备表单回写。请进入当前阶段工作台，或由有权限人员按正式流程处理阶段。",
    "STAGE_READONLY": "准备表单不能推进阶段。请先完成文书与准备门禁，再使用显式的“进入实施”操作。",
    "ITEM_SET_MISMATCH": "请先人工核对事项清单，确保存在唯一、有序的 SX-001 至 SX-012 共 12 项，并保留原事项内容。系统不会自动重编号、合并或新增事项。",
    "ITEM_READ_FAILED": "事项清单无法按当前标准表头读取或文件被占用。请保留原文件，由人工核对编码、表头和占用情况；系统不会自动覆盖或重编号。",
    "PROJECT_CARD_MISSING": "项目卡 00_项目信息.md 缺失，准备字段无法可靠读取和写回。请从同版本受控模板恢复并由人工核对现有项目信息；预检不会自动创建项目卡。",
    "LEDGER_PROJECT_MISSING": "请先在项目台账中登记唯一的本案记录，并核对项目编号与项目目录；不要由预检自动创建或覆盖项目。",
    "LEDGER_PROJECT_DUPLICATE": "项目台账中本案记录不唯一。请先由有权限人员核对并消除重复登记，系统不会自动选择其中一行。",
    "LEDGER_READ_FAILED": "项目台账无法按当前表头读取。请保留原文件，由管理员核对 CSV 编码、表头和文件占用情况。",
    "LEDGER_DB_UNREADABLE": "已有台账 SQLite 不可读、版本不匹配或迁移状态不明。请停止写入并由管理员备份后处理；预检不会重建数据库。",
    "LEDGER_CSV_DRIFT": "检测到 CSV 与 SQLite 不一致。正式保存会在写文件前执行安全对账；若对账失败将回滚并显示未完成，请勿同时手工编辑台账。",
    "SUPPORT_FILE_MISSING": "共享台账支撑文件缺失。请从同版本受控模板补齐对应结构，不要用其他项目的数据字典替代。",
    "REQUIRED": "请在准备表单中补齐该必填项；预检不会把空值当成有效值。",
    "VALIDATION": "请核对该字段是否为当前版本支持的字段，以及值的格式是否正确；预检不会写入或静默丢弃未知字段。",
    "CROSS_FIELD": "请按字段提示核对日期、计数或比例关系；预检不会自动改写业务数据。",
    "READONLY_FIELD": "该字段为固定语义或只读字段，不能通过准备表单修改。",
    "SIMULATION_ONLY": "送达状态只能为“模拟计划、未实际送达”，不能在演练中改成实际送达。",
    "MAPPING": "请核对该字段在当前模板中的标签、占位符或表格列。未确认映射前不要强制写入；可由管理员补充受控映射或先人工调整模板。",
    "MANUAL_CONFIRMATION_REQUIRED": "该值在旧模板中没有明确写入位置，未视为已保存。请人工补充或调整模板后重新预检；其他已映射字段仍可保存。",
    "READ_AMBIGUOUS": "该字段在案卷中存在多个或无法可靠读取的位置。请人工核对原文和模板映射，不要把预检读到的单一位置视为完整现值。",
    "DOCUMENT_ABSENT": "该标准准备文书不存在。若本阶段必须生成它，请先使用文书生成功能；若属于旧模板差异，请人工确认是否适用。",
    "HASH_BASELINE": "请重新读取案卷以刷新完整哈希基线，再执行保存；预检本身不修改文件。",
    "PREFLIGHT_INCOMPLETE": "部分检查未能完成，不能据此认定可保存。请根据稳定错误代码排查，或由管理员查看服务端日志。",
}

CATEGORY_BY_CODE = {
    "STAGE_MISMATCH": "business_stage",
    "STAGE_READONLY": "business_stage",
    "ITEM_SET_MISMATCH": "item_set",
    "ITEM_READ_FAILED": "item_set",
    "PROJECT_CARD_MISSING": "mapping",
    "LEDGER_PROJECT_MISSING": "ledger",
    "LEDGER_PROJECT_DUPLICATE": "ledger",
    "LEDGER_READ_FAILED": "ledger",
    "LEDGER_DB_UNREADABLE": "ledger",
    "LEDGER_CSV_DRIFT": "ledger",
    "SUPPORT_FILE_MISSING": "support_files",
    "REQUIRED": "validation",
    "VALIDATION": "validation",
    "CROSS_FIELD": "validation",
    "READONLY_FIELD": "validation",
    "SIMULATION_ONLY": "validation",
    "MAPPING": "mapping",
    "MANUAL_CONFIRMATION_REQUIRED": "manual_confirmation",
    "READ_AMBIGUOUS": "manual_confirmation",
    "DOCUMENT_ABSENT": "documents",
    "HASH_BASELINE": "concurrency",
    "PREFLIGHT_INCOMPLETE": "unknown",
}


def _issue(
    code: str,
    *,
    message: str | None = None,
    field: str = "",
    file: str | None = None,
    severity: str = "blocker",
    auto_fixable: bool = False,
    details: dict[str, Any] | None = None,
    original_code: str | None = None,
) -> dict[str, Any]:
    normalized_code = code if code in ACTIONS else "MAPPING" if code in {
        "TARGET_NOT_FOUND", "MISSING_TARGET", "UNMAPPED_PLACEHOLDER",
        "AMBIGUOUS_TARGET", "DUPLICATE_TARGET", "NO_EFFECTIVE_TARGET",
        "INVALID_PLACEHOLDER", "UNSUPPORTED_PLACEHOLDER",
    } else "PREFLIGHT_INCOMPLETE"
    result = {
        "code": normalized_code if normalized_code != "MAPPING" else code,
        "original_code": original_code or (code if normalized_code != code else None),
        "category": CATEGORY_BY_CODE.get(normalized_code, "unknown"),
        "severity": severity,
        "field": field,
        "file": file,
        "message": message or ACTIONS[normalized_code],
        "action": ACTIONS[normalized_code],
        "auto_fixable": auto_fixable,
        "requires_human": not auto_fixable,
    }
    if details:
        result["details"] = details
    return result


def _support_files(root: Path) -> list[str]:
    return [
        "_系统/数据字典/类别登记.csv",
        "_系统/数据字典/辅助词表.csv",
        "_系统/资料类别编码.csv",
        "_系统/项目台账.csv",
    ]


def _check_support_files(root: Path) -> list[dict[str, Any]]:
    issues = []
    for relative in _support_files(root):
        if not (root / relative).is_file():
            issues.append(_issue(
                "SUPPORT_FILE_MISSING", file=relative,
                details={"missing_file": relative},
            ))
    return issues


def _check_project_ledger(root: Path, code: str) -> tuple[str, list[dict[str, Any]]]:
    path = root / "_系统" / "项目台账.csv"
    if not path.is_file():
        return "", [_issue("LEDGER_PROJECT_MISSING", file="_系统/项目台账.csv")]
    try:
        rows = ledger.query_project(root, code)
    except (OSError, ValueError, UnicodeError, lib.HeaderError):
        return "", [_issue("LEDGER_READ_FAILED", file="_系统/项目台账.csv")]
    if not rows:
        return "", [_issue("LEDGER_PROJECT_MISSING", file="_系统/项目台账.csv")]
    if len(rows) != 1:
        return "", [_issue(
            "LEDGER_PROJECT_DUPLICATE", file="_系统/项目台账.csv",
            details={"row_count": len(rows)},
        )]
    return str(rows[0].get("阶段") or ""), []


def _check_items(project_dir: Path, code: str) -> list[dict[str, Any]]:
    path = project_dir / "事项清单.csv"
    if not path.is_file():
        return [_issue(
            "ITEM_SET_MISMATCH", file="事项清单.csv",
            details={"actual_count": 0, "expected_count": 12},
        )]
    try:
        rows = lib.read_csv(path, lib.ITEM_HEADER)
    except (OSError, ValueError, UnicodeError, lib.HeaderError):
        return [_issue("ITEM_READ_FAILED", file="事项清单.csv")]
    ids = [str(row.get("事项编号") or "") for row in rows]
    if ids == EXPECTED_ITEM_IDS:
        return []
    return [_issue(
        "ITEM_SET_MISMATCH", field="group_leader", file="事项清单.csv",
        details={
            "actual_count": len(ids),
            "expected_count": 12,
            "unique_count": len(set(ids)),
            "standard_order": False,
        },
    )]


def _check_database(root: Path, code: str) -> list[dict[str, Any]]:
    if not _ledger_available(root / code):
        return []
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(
            f"{(root / '_系统' / '台账.db').as_uri()}?mode=ro", uri=True,
        )
        head = max((number for number, _ in db.read_scripts(db.MIGRATIONS_DIR)), default=0)
        if db.current_version(conn) != head:
            return [_issue("LEDGER_DB_UNREADABLE", file="_系统/台账.db")]
        drifted = csvstore.drift_scopes(conn, root, codes=[code])
        if drifted:
            return [_issue(
                "LEDGER_CSV_DRIFT", file="_系统/台账.db", severity="notice",
                auto_fixable=True,
                details={"scope_count": len(drifted)},
            )]
    except (sqlite3.Error, OSError, RuntimeError, ValueError):
        return [_issue("LEDGER_DB_UNREADABLE", file="_系统/台账.db")]
    finally:
        if conn is not None:
            conn.close()
    return []


def run_preflight(
    project_dir: Path,
    code: str,
    submitted: dict[str, Any] | None = None,
    *,
    current_version: int,
    base_hashes: dict[str, str | None] | None = None,
) -> dict[str, Any]:
    """执行全部只读检查；单项失败不阻止其他独立检查。"""
    root = project_dir.parent
    blockers: list[dict[str, Any]] = []
    manual: list[dict[str, Any]] = []
    notices: list[dict[str, Any]] = []
    checks: dict[str, Any] = {
        "read_only": True,
        "ledger_database_created": False,
        "files_written": False,
    }

    blockers.extend(_check_support_files(root))
    if not (project_dir / "00_项目信息.md").is_file():
        blockers.append(_issue("PROJECT_CARD_MISSING", file="00_项目信息.md"))
    ledger_stage, ledger_issues = _check_project_ledger(root, code)
    blockers.extend(ledger_issues)
    if ledger_stage and ledger_stage != "准备":
        blockers.append(_issue(
            "STAGE_MISMATCH", field="stage",
            details={"current_stage_is_preparation": False},
        ))
    blockers.extend(_check_items(project_dir, code))
    database_issues = _check_database(root, code)
    for issue in database_issues:
        (notices if issue["severity"] == "notice" else blockers).append(issue)

    try:
        current = read_preparation(project_dir, code, current_version)
    except sqlite3.Error:
        blockers.append(_issue("LEDGER_DB_UNREADABLE", file="_系统/台账.db"))
        current = {"values": {}, "warnings": [], "file_hashes": {}}
    except FileNotFoundError:
        blockers.append(_issue("PROJECT_CARD_MISSING", file="00_项目信息.md"))
        current = {"values": {}, "warnings": [], "file_hashes": {}}
    except (OSError, RuntimeError, ValueError, UnicodeError):
        blockers.append(_issue("PREFLIGHT_INCOMPLETE", details={"check": "preparation_read"}))
        current = {"values": {}, "warnings": [], "file_hashes": {}}
    try:
        _, ledger_sources, _ = read_ledger_values(project_dir, code)
        checks["ledger_project_values_read"] = bool(ledger_sources)
    except sqlite3.Error:
        blockers.append(_issue("LEDGER_DB_UNREADABLE", file="_系统/台账.db"))
    except (OSError, RuntimeError, ValueError, UnicodeError):
        blockers.append(_issue("LEDGER_READ_FAILED", file="_系统/项目台账.csv"))

    merged = {**current["values"], **(submitted or {})}
    values_valid = True
    try:
        from .fields import normalize_values
        normalized = normalize_values(merged, include_readonly=True)
        normalized["notice_delivery_status"] = "模拟计划、未实际送达"
        validation_errors = validate_required(normalized) + validate_cross_fields(normalized)
        for error in validation_errors:
            code_name = error.get("code", "REQUIRED")
            category_code = "CROSS_FIELD" if code_name not in {"REQUIRED"} else "REQUIRED"
            blockers.append(_issue(
                category_code, original_code=code_name,
                field=error.get("field", ""), message=None,
            ))
        if normalized.get("stage") != "准备" or (
            submitted and submitted.get("stage") not in (None, "", "准备")
        ):
            blockers.append(_issue("STAGE_READONLY", field="stage"))
        if submitted and "notice_delivery_status" in submitted and submitted["notice_delivery_status"] != "模拟计划、未实际送达":
            blockers.append(_issue("SIMULATION_ONLY", field="notice_delivery_status"))
    except UnknownFieldError as exc:
        blockers.append(_issue("VALIDATION", original_code="UNKNOWN_FIELD", field=getattr(exc, "field", "")))
        normalized = {}
        values_valid = False
    except FieldValidationError as exc:
        blockers.append(_issue("VALIDATION", original_code="INVALID_VALUE", field=getattr(exc, "field", "")))
        normalized = {}
        values_valid = False

    if current["values"] and values_valid:
        try:
            _, plan = build_save_plan(project_dir, code, submitted or {}, current)
            for issue in plan.issues:
                blockers.append(_issue(
                    issue.code, field=issue.field or "", file=issue.file,
                ))
            for warning in plan.warnings:
                manual.append(_issue(
                    warning.code, field=warning.field or "", file=warning.file,
                    severity="warning",
                ))
            checks["replacement_count"] = sum(
                len(file_plan.replacements) for file_plan in plan.files
            )
            checks["mapped_file_count"] = len(plan.files)
            checks["absent_documents"] = list(plan.absent_documents)
            for relative in plan.absent_documents:
                notices.append(_issue(
                    "DOCUMENT_ABSENT", file=relative, severity="notice",
                ))
        except (OSError, RuntimeError, ValueError, UnicodeError):
            blockers.append(_issue("PREFLIGHT_INCOMPLETE", details={"check": "replacement_plan"}))

    for warning in current.get("warnings", []):
        warning_code = warning.get("code", "")
        field = warning.get("field", "")
        if warning_code == "READ_AMBIGUOUS" and warning.get("error_type") == "FileNotFoundError":
            # 标准文书缺席已由 DOCUMENT_ABSENT 逐份列出；不要对每个相关字段重复报警。
            continue
        if warning_code in {"MANUAL_CONFIRMATION_REQUIRED", "READ_AMBIGUOUS"}:
            if not any(
                item["code"] == warning_code and item["field"] == field
                for item in manual
            ):
                manual.append(_issue(
                    warning_code, field=field, severity="warning",
                ))
        elif warning_code == "LEDGER_CSV_DRIFT":
            if not any(item["code"] == warning_code for item in notices):
                notices.append(_issue(warning_code, file="_系统/台账.db", severity="notice"))
        elif warning_code:
            blockers.append(_issue(
                "PREFLIGHT_INCOMPLETE", original_code=warning_code,
                field=field, details={"check": "preparation_warning"},
            ))

    if base_hashes is not None:
        actual = {
            relative: current["file_hashes"].get(relative)
            for relative in PREPARATION_HASH_PATHS
        }
        if set(base_hashes) != set(actual):
            blockers.append(_issue("HASH_BASELINE", details={"complete_hash_set": False}))
        elif any(actual[key] != base_hashes[key] for key in actual):
            blockers.append(_issue("HASH_BASELINE", details={"changed_since_baseline": True}))

    # 同一代码/字段/文件只保留一条，避免读取和规划阶段重复报警。
    def dedupe(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen = set()
        result = []
        for item in items:
            key = (item["code"], item["field"], item["file"], item["category"])
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    blockers = dedupe(blockers)
    manual = dedupe(manual)
    notices = dedupe(notices)
    blocker_count = len(blockers)
    status = "blocked" if blocker_count else (
        "ready_with_warnings" if manual else "ready_with_notices" if notices else "ready"
    )
    return {
        "mode": "read_only",
        "status": status,
        "can_save": blocker_count == 0,
        "summary": {
            "blocker_count": blocker_count,
            "manual_count": len(manual),
            "notice_count": len(notices),
            "auto_fixable_blocker_count": sum(1 for item in blockers if item["auto_fixable"]),
        },
        "checks": checks,
        "blockers": blockers,
        "manual": manual,
        "notices": notices,
        "next_action": (
            "先处理阻断项，再重新预检。" if blocker_count
            else "可返回准备表单保存；保存仍会重新校验版本、完整哈希和台账状态。"
        ),
    }
