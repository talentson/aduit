"""准备阶段 GET/PUT 的案卷应用服务。"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from auditengine import csvstore, ledger, store as engine_store

from .fields import DOCUMENT_PATHS, FIELD_BY_KEY as FIELD_SPECS_BY_KEY, FIELD_SPECS
from .markdown import (
    ApplyResult,
    Issue,
    apply_replacement_plan,
    build_replacement_plan,
)
from .preparation_values import (
    CARD_PATH,
    LEDGER_HASH_PATHS,
    PREPARATION_HASH_PATHS,
    REQUIRED_KEYS,
    empty_group_metadata,
    hash_source,
    locate_field,
    validate_cross_fields,
)

ITEM_OWNER_RULES = (
    (1, 4, "group_leader"),
    (5, 9, "deputy_leader"),
    (10, 12, "site_leader"),
)


def _location_file(location: str) -> str:
    return location.split(" · ", 1)[0]


class PreparationConflict(RuntimeError):
    def __init__(self, code: str, message: str, *, version: int, file_hashes: dict[str, str | None]):
        super().__init__(message)
        self.code = code
        self.message = message
        self.version = version
        self.file_hashes = file_hashes


class PreparationValidation(RuntimeError):
    def __init__(self, errors: list[dict[str, str]]):
        super().__init__("准备信息校验失败")
        self.errors = errors


def sha256_file(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def current_hashes(project_dir: Path) -> dict[str, str | None]:
    return {relative: sha256_file(hash_source(project_dir, relative)) for relative in PREPARATION_HASH_PATHS}


def _ledger_available(project_dir: Path) -> bool:
    return (project_dir.parent / "_系统" / "台账.db").is_file()


def ensure_ledger(project_dir: Path, code: str) -> None:
    """只在空库时导入本案；绝不用 replace 清空既有业务行。"""
    if not _ledger_available(project_dir):
        csvstore.import_csv(project_dir.parent, only_project=code)
        return
    rows = engine_store.read_only_rows(project_dir.parent, code, "project")
    if rows is None:
        raise RuntimeError("案卷台账库不可读、结构版本不匹配或已损坏；拒绝按空库继续")
    if not any(row.get("项目编号") == code for row in rows):
        from auditengine import db
        conn = db.connect(project_dir.parent)
        try:
            count = conn.execute("SELECT COUNT(*) FROM project").fetchone()[0]
        finally:
            conn.close()
        if count == 0:
            csvstore.import_csv(project_dir.parent, only_project=code)
        else:
            raise RuntimeError(f"案卷台账库已有其他项目但缺少 {code}；拒绝整体覆盖，请先由引擎处理项目导入")


def read_ledger_values(
    project_dir: Path, code: str,
) -> tuple[dict[str, str], dict[str, list[dict]], list[dict]]:
    values: dict[str, str] = {}
    sources: dict[str, list[dict]] = {}
    warnings: list[dict] = []
    root = project_dir.parent
    use_database = False
    if _ledger_available(project_dir):
        from auditengine import csvstore, db
        conn = sqlite3.connect(
            f"{(root / '_系统' / '台账.db').as_uri()}?mode=ro", uri=True,
        )
        try:
            head = max((n for n, _ in db.read_scripts(db.MIGRATIONS_DIR)), default=0)
            if db.current_version(conn) != head:
                raise RuntimeError("台账数据库版本不匹配；拒绝把空值当作CSV现值")
            drifted = csvstore.drift_scopes(conn, root, codes=[code])
            if drifted:
                warnings.append({
                    "field": "",
                    "code": "LEDGER_CSV_DRIFT",
                    "message": "检测到外部 CSV 修改，准备信息以 CSV 为准；保存时需先安全对账",
                })
            else:
                use_database = True
        except (sqlite3.Error, OSError, RuntimeError) as exc:
            raise RuntimeError(f"项目台账只读校验失败：{type(exc).__name__}") from exc
        finally:
            conn.close()
    try:
        if use_database:
            with engine_store.enabled({"project"}):
                rows = ledger.query_project(root, code)
        else:
            rows = ledger.query_project(root, code)
    except Exception as exc:
        raise RuntimeError(f"项目台账读取失败：{type(exc).__name__}") from exc
    if len(rows) == 1:
        row = rows[0]
        for spec in FIELD_SPECS:
            if spec.ledger_column and row.get(spec.ledger_column) not in (None, ""):
                values[spec.key] = str(row[spec.ledger_column])
                sources[spec.key] = [{"kind": "ledger", "location": f"项目台账 · {spec.ledger_column}"}]
    return values, sources, warnings


def read_preparation(project_dir: Path, code: str, version: int) -> dict[str, Any]:
    values, sources, ledger_warnings = read_ledger_values(project_dir, code)
    known_values = dict(values)
    issues: list[dict] = ledger_warnings
    for spec in FIELD_SPECS:
        try:
            locations = locate_field(project_dir, spec, known_values=known_values)
        except (OSError, UnicodeError, ValueError, RuntimeError) as exc:
            locations = []
            issues.append({
                "field": spec.key, "code": "READ_AMBIGUOUS", "message": str(exc),
                "error_type": type(exc).__name__,
            })
        for location in locations:
            sources.setdefault(spec.key, []).append({
                "kind": location.kind,
                "location": location.location,
            })
        current = next((item.value for item in locations if item.value), "")
        if (
            spec.key == "network_confirmation_date"
            and not current
            and any(item.kind == "card" for item in locations)
        ):
            issues.append({
                "field": spec.key,
                "code": "MANUAL_CONFIRMATION_REQUIRED",
                "message": "旧模板联网授权行没有明确的 YYYY-MM-DD 日期位置；"
                           "确认日期未写入，请人工补充或调整模板。其他字段仍可保存。",
            })
        if spec.key not in values and current:
            values[spec.key] = current
        if values.get(spec.key):
            known_values[spec.key] = values[spec.key]
        if spec.default_value is not None and not values.get(spec.key):
            values[spec.key] = spec.default_value
        if spec.key == "notice_delivery_status":
            values[spec.key] = "模拟计划、未实际送达"
        if spec.key == "notice_actual_delivery_date":
            values[spec.key] = ""
    values.setdefault("project_code", code)
    values.setdefault("stage", "准备")
    return {
        "values": values,
        "sources": sources,
        "groups": empty_group_metadata(),
        "required_fields": sorted(REQUIRED_KEYS),
        "version": version,
        "file_hashes": current_hashes(project_dir),
        "warnings": issues,
        "suggested_values": {},
        "suggested_source": None,
    }


def load_suggestions(path: Path | str | None) -> tuple[dict[str, str], str | None, list[dict]]:
    if path is None or not str(path).strip():
        return {}, None, []
    path = Path(path)
    if not path.is_file():
        return {}, None, [{"code": "DRAFT_NOT_CONFIGURED", "message": "服务端演练初稿文件不存在；可手工填写"}]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        values = raw.get("values", raw)
        if not isinstance(values, dict):
            raise ValueError("JSON 对象或 values 对象")
        from .fields import normalize_values
        return normalize_values(values), str(path), []
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return {}, None, [{"code": "DRAFT_INVALID", "message": f"演练初稿读取失败：{type(exc).__name__}"}]


def validate_required(values: dict[str, str]) -> list[dict[str, str]]:
    errors = []
    for key in sorted(REQUIRED_KEYS):
        if not values.get(key, "").strip():
            errors.append({"field": key, "code": "REQUIRED", "message": "该字段为准备阶段必填项"})
    return errors


def validate_items(project_dir: Path, code: str) -> None:
    ensure_ledger(project_dir, code)
    from auditengine import db
    conn = db.connect(project_dir.parent)
    conn.row_factory = sqlite3.Row
    try:
        rows = [tuple(row) for row in conn.execute(
            'SELECT "事项编号" AS id, "责任人" AS owner FROM item WHERE project_code=? ORDER BY "事项编号"',
            (code,),
        ).fetchall()]
    finally:
        conn.close()
    ids = [str(row[0]) for row in rows]
    expected = [f"SX-{i:03d}" for i in range(1, 13)]
    if ids != expected:
        raise PreparationValidation([{
            "field": "group_leader",
            "code": "ITEM_SET_MISMATCH",
            "message": f"需要唯一且有序的 SX-001..SX-012 共12个事项，实际为 {len(ids)} 个；未更新责任人",
        }])


def update_items(
    project_dir: Path, code: str, values: dict[str, str],
    on_updated: Any | None = None,
) -> int:
    validate_items(project_dir, code)
    from auditengine import db
    conn = db.connect(project_dir.parent)
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(row) for row in conn.execute(
            'SELECT * FROM item WHERE project_code=? ORDER BY "事项编号"', (code,),
        ).fetchall()]
    finally:
        conn.close()
    updated = 0
    for row in rows:
        item_id = str(row["事项编号"])
        number = int(item_id.removeprefix("SX-"))
        field_key = next(key for start, end, key in ITEM_OWNER_RULES if start <= number <= end)
        owner = values[field_key]
        if row.get("责任人") != owner:
            with engine_store.enabled({"project", "item"}):
                ledger.update_item(project_dir.parent, code, item_id, {"责任人": owner})
            updated += 1
            if on_updated is not None:
                on_updated(item_id)
    return updated


def build_save_plan(
    project_dir: Path,
    code: str,
    submitted: dict[str, Any],
    current: dict[str, Any],
) -> tuple[dict[str, str], Any]:
    """构造与正式保存一致的替换计划和“无有效目标”检查，不写任何文件。"""
    from .fields import normalize_values

    merged = {**current["values"], **submitted}
    normalized = normalize_values(merged, include_readonly=True)
    normalized["notice_delivery_status"] = "模拟计划、未实际送达"

    def old_body_locations(key: str, known: dict | None = None) -> list[dict]:
        try:
            locations = locate_field(
                project_dir, FIELD_SPECS_BY_KEY[key], known_values=known or current["values"],
            )
        except (OSError, UnicodeError, ValueError, RuntimeError):
            return []
        return [
            {**asdict(location), "file": _location_file(location.location)}
            for location in locations
            if location.kind == "body"
            and location.line_index is not None
            and location.start is not None
            and location.end is not None
        ]

    previous_locations: dict[str, list[dict]] = {}
    for key in normalized:
        spec = FIELD_SPECS_BY_KEY.get(key)
        if spec is None or not current["values"].get(key):
            continue
        locations = old_body_locations(key)
        filled_locations = [
            location for location in locations
            if "待补" not in str(location.get("value", ""))
            and "待填" not in str(location.get("value", ""))
        ]
        if filled_locations:
            previous_locations[key] = filled_locations
    old_values = current["values"]
    plan = build_replacement_plan(
        project_dir, normalized, previous_locations=previous_locations,
    )
    handled_fields = {
        replacement.field
        for file_plan in plan.files
        for replacement in file_plan.replacements
    }
    for key, new_value in normalized.items():
        spec = FIELD_SPECS_BY_KEY.get(key)
        if spec is None or key not in old_values:
            continue
        old_value = old_values.get(key, "")
        if spec.default_value is not None and old_value in {"", spec.default_value}:
            continue
        changed = old_value != new_value
        if key in plan.unapplied_values:
            continue
        has_target = bool(spec.card or spec.front_matter or spec.body or spec.ledger_column)
        if changed and has_target and key not in handled_fields and not spec.ledger_column:
            plan.issues.append(Issue(
                "NO_EFFECTIVE_TARGET",
                next((loc["file"] for loc in previous_locations.get(key, [])), CARD_PATH),
                None,
                f"字段 {spec.label} 的值已变化，但没有任何已映射位置被更新；拒绝静默保存",
                field=key,
            ))
    return normalized, plan


def save_preparation(
    project_dir: Path,
    code: str,
    submitted: dict[str, Any],
    *,
    expected_version: int,
    base_hashes: dict[str, str | None],
    current_version: int,
    backup_dir: Path,
) -> dict[str, Any]:
    from .fields import FIELD_SPECS, normalize_values

    if expected_version != current_version:
        raise PreparationConflict(
            "version_conflict", "项目绑定版本已变化，请重新读取案卷",
            version=current_version, file_hashes=current_hashes(project_dir),
        )
    actual = current_hashes(project_dir)
    missing_hash = sorted(set(actual) - set(base_hashes))
    unknown_hash = sorted(set(base_hashes) - set(actual))
    if missing_hash or unknown_hash:
        raise PreparationValidation([{
            "field": "",
            "code": "INCOMPLETE_HASHES",
            "message": "保存必须提交准备文件的完整基线哈希；缺键或多键均已拒绝，请重新读取后再试",
            "missing": missing_hash,
            "unknown": unknown_hash,
        }])
    for relative in actual:
        if actual[relative] != base_hashes[relative]:
            raise PreparationConflict(
                "file_changed", f"文件已被外部修改：{relative}",
                version=current_version, file_hashes=actual,
            )

    # 以当前恢复值为底，允许表单只提交部分字段；但 PUT 的 values 通常为全量。
    current = read_preparation(project_dir, code, current_version)
    readonly_changes = []
    for key, value in submitted.items():
        spec = FIELD_SPECS_BY_KEY.get(key)
        if spec and not spec.writable and str(value or "") != current["values"].get(key, ""):
            readonly_changes.append(key)
    if readonly_changes:
        raise PreparationValidation([{
            "field": key, "code": "READONLY_FIELD", "message": "该字段为只读/固定语义，不允许修改",
        } for key in readonly_changes])
    merged = {**current["values"], **submitted}
    normalized = normalize_values(merged, include_readonly=True)
    normalized["notice_delivery_status"] = "模拟计划、未实际送达"
    errors = validate_required(normalized) + validate_cross_fields(normalized)
    if errors:
        raise PreparationValidation(errors)
    ledger_stage = ""
    if _ledger_available(project_dir):
        stage_rows = ledger.query_project(project_dir.parent, code)
        if len(stage_rows) == 1:
            ledger_stage = str(stage_rows[0].get("阶段") or "")
    if ledger_stage and ledger_stage != "准备":
        raise PreparationValidation([{
            "field": "stage",
            "code": "STAGE_MISMATCH",
            "message": f"项目台账当前阶段为{ledger_stage}，不能通过准备表单回写项目卡；请使用当前阶段工作台",
        }])
    if normalized.get("stage") != "准备" or (
        "stage" in submitted and submitted.get("stage") not in (None, "", "准备")
    ):
        raise PreparationValidation([{"field": "stage", "code": "STAGE_READONLY", "message": "准备阶段不能通过表单推进；请完成门禁后使用显式推进操作"}])
    if "notice_delivery_status" in submitted and submitted["notice_delivery_status"] != "模拟计划、未实际送达":
        raise PreparationValidation([{"field": "notice_delivery_status", "code": "SIMULATION_ONLY", "message": "不能把模拟计划状态改成实际送达"}])

    normalized, plan = build_save_plan(project_dir, code, submitted, current)
    if not plan.ok:
        raise PreparationValidation([
            {"field": issue.field or "", "code": issue.code, "message": issue.message, "file": issue.file}
            for issue in plan.issues
        ])

    ensure_ledger(project_dir, code)
    validate_items(project_dir, code)
    ledger_fields = {
        spec.ledger_column: normalized[spec.key]
        for spec in FIELD_SPECS
        if spec.ledger_column and spec.key in normalized and spec.key not in {"project_code", "stage"}
    }

    operation_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    backup = backup_dir / operation_id
    backup.mkdir(parents=True, exist_ok=False)
    for relative in [CARD_PATH, *DOCUMENT_PATHS.values(), *LEDGER_HASH_PATHS]:
        source = hash_source(project_dir, relative)
        if source.is_file():
            # 备份保留逻辑键目录，恢复时再映射回项目总台账/本案目录。
            target = backup / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    if _ledger_available(project_dir):
        # SQLite 可能有 WAL；直接 copy2 主文件不能保证备份一致。
        source_conn = sqlite3.connect(f"{(project_dir.parent / '_系统' / '台账.db').as_uri()}?mode=ro", uri=True)
        try:
            target_conn = sqlite3.connect(str(backup / "_系统" / "台账.db"))
            try:
                source_conn.backup(target_conn)
            finally:
                target_conn.close()
        finally:
            source_conn.close()
    recovery = {
        "operation_id": operation_id,
        "status": "prepared",
        "backup": str(backup),
        "project_code": code,
        "completed_files": [],
        "ledger_updated": False,
        "updated_item_ids": [],
    }
    (backup / "recovery.json").write_text(json.dumps(recovery, ensure_ascii=False, indent=2), encoding="utf-8")

    old_project_rows = ledger.query_project(project_dir.parent, code)
    old_project = old_project_rows[0] if old_project_rows else {}
    old_items: dict[str, dict] = {}
    from auditengine import db
    conn = db.connect(project_dir.parent)
    conn.row_factory = sqlite3.Row
    try:
        for row in conn.execute('SELECT * FROM item WHERE project_code=?', (code,)).fetchall():
            old_items[str(row["事项编号"])] = dict(row)
    finally:
        conn.close()

    try:
        with engine_store.enabled({"project", "item"}):
            ledger.update_project(project_dir.parent, code, "", ledger_fields)
            recovery["ledger_updated"] = True
            recovery["completed_files"].append("_系统/项目台账.csv")
            (backup / "recovery.json").write_text(json.dumps(recovery, ensure_ascii=False, indent=2), encoding="utf-8")
        def record_item(item_id: str) -> None:
            recovery["updated_item_ids"].append(item_id)
            if "_系统/事项清单.csv" not in recovery["completed_files"]:
                recovery["completed_files"].append("_系统/事项清单.csv")
            (backup / "recovery.json").write_text(
                json.dumps(recovery, ensure_ascii=False, indent=2), encoding="utf-8",
            )

        item_count = update_items(project_dir, code, normalized, on_updated=record_item)
        recovery["items_updated"] = item_count
        result: ApplyResult = apply_replacement_plan(plan)
        for relative in result.changed_files:
            if relative not in recovery["completed_files"]:
                recovery["completed_files"].append(relative)
        recovery["status"] = "complete"
        (backup / "recovery.json").write_text(json.dumps(recovery, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        # best-effort 补偿；若补偿失败，明确 inconsistent，绝不返回全部成功。
        from .markdown import ApplyError
        if isinstance(exc, ApplyError):
            for relative in exc.completed:
                if relative not in recovery["completed_files"]:
                    recovery["completed_files"].append(relative)
        failures = []
        try:
            if old_project and recovery["ledger_updated"]:
                restore = {k: old_project.get(k, "") for k in ledger_fields}
                with engine_store.enabled({"project"}):
                    ledger.update_project(project_dir.parent, code, "", restore)
            for item_id in recovery.get("updated_item_ids", []):
                old = old_items.get(item_id)
                if old is None:
                    raise RuntimeError(f"缺少事项 {item_id} 的保存前快照，无法自动补偿")
                owner = old.get("责任人", "")
                with engine_store.enabled({"item"}):
                    ledger.update_item(project_dir.parent, code, item_id, {"责任人": owner})
        except Exception as restore_exc:
            failures.append(f"ledger_restore:{type(restore_exc).__name__}")
        for relative in recovery["completed_files"]:
            if relative.startswith("_系统/"):
                continue
            try:
                source = backup / relative
                if source.is_file():
                    shutil.copy2(source, hash_source(project_dir, relative))
            except (OSError, KeyError) as restore_exc:
                failures.append(f"file_restore:{relative}:{type(restore_exc).__name__}")
        recovery["status"] = "inconsistent" if failures else "rolled_back"
        recovery["error"] = type(exc).__name__
        recovery["restore_failures"] = failures
        (backup / "recovery.json").write_text(json.dumps(recovery, ensure_ascii=False, indent=2), encoding="utf-8")
        raise RuntimeError(json.dumps({
            "message": "保存未全部完成，不能视为成功",
            "recovery": recovery,
        }, ensure_ascii=False)) from exc

    warnings = [issue.to_dict() for issue in plan.warnings]
    # PUT 回显不能直接采用提交值：没有项目卡/台账/现存文书承载的字段，
    # 规划器可能不会产生 replacement 或 unapplied_values，但重新读取仍为空。
    # 始终以保存后的案卷为准，并把“提交了非空值却无法恢复”明确告知用户。
    reread = read_preparation(project_dir, code, current_version + 1)
    saved_values = dict(reread["values"])
    for key in normalized:
        saved_values.setdefault(key, "")
    existing_notices = {
        (warning.get("code"), warning.get("field")) for warning in warnings
    }
    unpersisted_fields: list[str] = []
    for key, submitted_value in normalized.items():
        if key not in submitted or not str(submitted_value or "").strip():
            continue
        restored = str(reread["values"].get(key, "") or "")
        if restored == submitted_value:
            continue
        old_value = str(current["values"].get(key, "") or "")
        if old_value == submitted_value:
            continue
        unpersisted_fields.append(key)
    warnings.extend(
        warning for warning in reread["warnings"]
        if warning.get("code") == "MANUAL_CONFIRMATION_REQUIRED"
        and (warning.get("code"), warning.get("field")) not in existing_notices
    )
    return {
        **reread,
        "values": saved_values,
        "version": current_version + 1,
        "file_hashes": current_hashes(project_dir),
        "changed_files": result.changed_files,
        "unpersisted_fields": unpersisted_fields,
        "ledger_items_updated": item_count,
        "warnings": warnings,
        "recovery": {
            "status": "complete",
            "operation_id": operation_id,
            "completed_files": recovery["completed_files"],
        },
        "backup_dir": str(backup),
    }
