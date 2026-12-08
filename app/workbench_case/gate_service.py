"""准备阶段门禁执行、快照恢复与 WARN 指纹接受。

平台操作表只保存可审计的规则结果和受控元数据；案卷报告与索引仍是实际产物。
所有业务路径均来自已验证的绑定目录，不接收浏览器提交的文件路径。
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import CaseOperation
from app.workbench_case.audit import record_operation
from app.workbench_case.preparation import current_hashes
from auditengine import gates, store

STAGE = "准备"
SOURCE = "db"
RUN_ACTION = "prepare.gates.run"
ACCEPT_ACTION = "prepare.warning.accept"
STORE_TABLES = {"project", "item", "issue", "evidence"}

# AUDIT_GATES_SOURCE 是进程级环境变量；同一进程的并发门禁必须串行恢复，
# 否则一个请求的 finally 可能恢复另一个请求临时设置的值。
_GATE_ENV_LOCK = threading.Lock()


class GateServiceError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 503,
        code: str = "gate_execution_failed",
        data: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.data = data or {}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def compute_fingerprint(
    project_code: str,
    *,
    level: str,
    code: str,
    message: str,
    ref: str,
    fix: str,
) -> str:
    """覆盖项目、阶段及规则定位/说明；任一变化都要求重新处置 WARN。"""
    payload = {
        "project_code": project_code,
        "stage": STAGE,
        "level": level,
        "code": code,
        "message": message,
        "ref": ref,
        "fix": fix,
    }
    stable = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()


def _normalize_findings(raw_findings: Any, project_code: str) -> list[dict[str, Any]]:
    if not isinstance(raw_findings, (list, tuple)):
        raise GateServiceError("门禁返回了无效结果，不能视为通过")
    findings: list[dict[str, Any]] = []
    for raw in raw_findings:
        level = _text(getattr(raw, "level", ""))
        if level not in gates.LEVELS:
            raise GateServiceError("门禁返回了未知级别，不能视为通过")
        raw.project = project_code
        item = {
            "level": level,
            "code": _text(getattr(raw, "code", "")),
            "message": _text(getattr(raw, "message", "")),
            "ref": _text(getattr(raw, "ref", "")),
            "fix": _text(getattr(raw, "fix", "")),
            "project": project_code,
        }
        item["fingerprint"] = compute_fingerprint(
            project_code,
            level=item["level"],
            code=item["code"],
            message=item["message"],
            ref=item["ref"],
            fix=item["fix"],
        )
        findings.append(item)
    return findings


def _ensure_within(path: Path, base: Path) -> Path:
    try:
        resolved = path.resolve(strict=False)
        resolved.relative_to(base)
    except (OSError, RuntimeError, ValueError) as exc:
        raise GateServiceError("门禁产物路径逃逸出绑定案卷，已拒绝", code="gate_path_invalid") from exc
    return resolved


def _report_relative_path(root: Path, raw_path: Any) -> tuple[Path, str]:
    if not isinstance(raw_path, (str, os.PathLike)) or not str(raw_path).strip():
        raise GateServiceError("门禁未返回有效报告路径")
    path = Path(raw_path)
    if not path.is_absolute():
        path = root / path
    report = _ensure_within(path, root)
    if not report.is_file():
        raise GateServiceError(
            "门禁报告未实际落盘，不能视为通过",
            data={"exit_code": None},
        )
    return report, report.relative_to(root).as_posix()


def execute_gate_run(root: Path, project_dir: Path, project_code: str) -> dict[str, Any]:
    """同步执行真实引擎并写报告/索引；调用方负责放入工作线程。"""
    root = root.resolve(strict=True)
    project_dir = project_dir.resolve(strict=True)
    _ensure_within(project_dir, root)
    # 防止既有 _系统/日志/索引链接把产物写出允许根；不存在时 resolve 仍停留在根内。
    _ensure_within(root / "_系统", root)
    _ensure_within(root / "_系统" / "日志", root)
    _ensure_within(project_dir / "索引.md", project_dir)

    try:
        with _GATE_ENV_LOCK:
            previous_source = os.environ.get("AUDIT_GATES_SOURCE")
            os.environ["AUDIT_GATES_SOURCE"] = SOURCE
            try:
                with store.enabled(STORE_TABLES):
                    raw_findings = gates.run_stage_gates(root, project_code, STAGE)
                    findings = _normalize_findings(raw_findings, project_code)
                    report_path = gates._write_report(
                        root,
                        project_code,
                        raw_findings,
                        stage=STAGE,
                        projects=[project_code],
                    )
                    report, report_relative = _report_relative_path(root, report_path)
                    index_text = gates.build_index(root, project_code)
                    if not isinstance(index_text, str) or not index_text.strip():
                        raise GateServiceError("门禁索引未生成有效内容")
                    index_path = project_dir / "索引.md"
                    _ensure_within(index_path, project_dir)
                    index_path.write_text(index_text, encoding="utf-8")
            finally:
                if previous_source is None:
                    os.environ.pop("AUDIT_GATES_SOURCE", None)
                else:
                    os.environ["AUDIT_GATES_SOURCE"] = previous_source
    except GateServiceError:
        raise
    except Exception as exc:
        raise GateServiceError(
            "门禁执行异常，未形成可确认的通过结果",
            data={"exit_code": None, "error_type": type(exc).__name__},
        ) from exc

    errors = sum(1 for item in findings if item["level"] == "ERROR")
    warnings = sum(1 for item in findings if item["level"] == "WARN")
    exit_code = gates.exit_code(raw_findings)
    if exit_code not in {0, 1, 2}:
        raise GateServiceError("门禁返回了未知退出码，不能视为通过", data={"exit_code": None})
    input_sha256 = gate_input_fingerprint(root, project_dir, project_code)
    return {
        "findings": findings,
        "errors": errors,
        "warnings": warnings,
        "exit_code": exit_code,
        "report_path": report_relative,
        "report_sha256": sha256_file(report),
        "index_sha256": sha256_file(index_path),
        "input_sha256": input_sha256,
    }


def gate_input_fingerprint(root: Path, project_dir: Path, project_code: str) -> str:
    """准备规则的输入快照；数据库行规范化后哈希，避免 WAL/文件字节噪声。"""
    database: dict[str, Any] = {}
    try:
        with store.enabled(STORE_TABLES):
            for table in sorted(STORE_TABLES):
                rows = store.load_rows(root, project_code, table)
                database[table] = sorted(rows, key=lambda row: json.dumps(
                    row, ensure_ascii=False, sort_keys=True, default=str,
                ))
        # open_conn 可能在发现外部 CSV 漂移后对账并渲染；文件哈希必须在其后采集。
        files = current_hashes(project_dir)
    except Exception as exc:
        raise GateServiceError(
            "无法读取门禁数据库输入，不能确认最近结果仍有效",
            code="gate_input_unavailable",
        ) from exc
    payload = {"files": files, "database": database}
    stable = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()


def empty_gate(project_code: str) -> dict[str, Any]:
    return {
        "executed": False,
        "fresh": False,
        "stale_reason": "尚未执行准备门禁",
        "input_sha256": None,
        "scope": {"project_code": project_code, "stage": STAGE, "source": SOURCE},
        "errors": 0,
        "warnings": 0,
        "findings": [],
        "report_path": None,
        "report_sha256": None,
        "index_sha256": None,
        "exit_code": None,
        "can_advance": False,
        "acceptances": [],
    }


def _metadata(operation: CaseOperation) -> dict[str, Any]:
    try:
        value = json.loads(operation.metadata_json or "{}")
    except (TypeError, json.JSONDecodeError) as exc:
        raise GateServiceError("最近门禁操作记录无法解析，不能视为通过", code="gate_result_unavailable") from exc
    if not isinstance(value, dict):
        raise GateServiceError("最近门禁操作记录格式无效，不能视为通过", code="gate_result_unavailable")
    return value


async def latest_run_operation(db: AsyncSession, project_id: str) -> CaseOperation | None:
    result = await db.scalars(
        select(CaseOperation)
        .where(
            CaseOperation.project_id == project_id,
            CaseOperation.action == RUN_ACTION,
        )
        .order_by(CaseOperation.created_at.desc(), CaseOperation.id.desc())
        .limit(1)
    )
    return result.first()


async def acceptance_operations(db: AsyncSession, project_id: str) -> list[CaseOperation]:
    result = await db.scalars(
        select(CaseOperation)
        .where(
            CaseOperation.project_id == project_id,
            CaseOperation.action == ACCEPT_ACTION,
            CaseOperation.result == "success",
        )
        .order_by(CaseOperation.created_at.asc(), CaseOperation.id.asc())
    )
    return list(result.all())


def _acceptance_from_operation(operation: CaseOperation) -> dict[str, Any] | None:
    try:
        metadata = _metadata(operation)
    except GateServiceError:
        return None
    required = ("fingerprint", "code", "ref", "reason", "accepted_at")
    if any(not isinstance(metadata.get(key), str) or not metadata[key] for key in required):
        return None
    return {
        "fingerprint": metadata["fingerprint"],
        "code": metadata["code"],
        "reason": metadata["reason"],
        "actor": operation.actor,
        "accepted_at": metadata["accepted_at"],
        # ref 仅用于内部一致性校验，不进入前端 WarningAcceptance 契约。
        "ref": metadata["ref"],
    }


def _artifact_paths(root: Path, project_dir: Path, report_relative: Any) -> tuple[Path, Path]:
    if not isinstance(report_relative, str) or not report_relative:
        raise GateServiceError("最近门禁记录缺少报告路径", code="gate_result_unavailable")
    normalized = report_relative.replace("\\", "/")
    pure = PurePosixPath(normalized)
    if pure.is_absolute() or ".." in pure.parts:
        raise GateServiceError("最近门禁报告路径无效", code="gate_result_unavailable")
    report = _ensure_within(root / Path(*pure.parts), root)
    index = _ensure_within(project_dir / "索引.md", project_dir)
    return report, index


def snapshot_from_operation(
    operation: CaseOperation,
    acceptance_rows: list[CaseOperation],
    *,
    root: Path,
    project_dir: Path,
    project_code: str,
    fresh: bool | None = None,
) -> dict[str, Any]:
    if operation.result == "failed":
        raise GateServiceError(
            "最近一次门禁执行失败，没有可视为通过的结果",
            data={"exit_code": None},
        )
    if operation.result not in {"success", "warn", "error"}:
        raise GateServiceError("最近门禁结果状态未知，不能视为通过", code="gate_result_unavailable")
    metadata = _metadata(operation)
    raw_findings = metadata.get("findings")
    if not isinstance(raw_findings, list):
        raise GateServiceError("最近门禁记录缺少 findings，不能视为通过", code="gate_result_unavailable")

    findings: list[dict[str, Any]] = []
    for saved in raw_findings:
        if not isinstance(saved, dict):
            raise GateServiceError("最近门禁 finding 格式无效", code="gate_result_unavailable")
        level = saved.get("level")
        if level not in gates.LEVELS:
            raise GateServiceError("最近门禁 finding 级别未知", code="gate_result_unavailable")
        item = {
            "level": level,
            "code": _text(saved.get("code")),
            "message": _text(saved.get("message")),
            "ref": _text(saved.get("ref")),
            "fix": _text(saved.get("fix")),
            "project": project_code,
            "fingerprint": _text(saved.get("fingerprint")),
        }
        expected = compute_fingerprint(
            project_code,
            level=item["level"],
            code=item["code"],
            message=item["message"],
            ref=item["ref"],
            fix=item["fix"],
        )
        # 操作记录由服务端生成；若元数据被截断/改写导致无法重算，则 fail-closed。
        if not item["fingerprint"] or item["fingerprint"] != expected:
            raise GateServiceError("最近门禁指纹无法复核，不能视为通过", code="gate_result_unavailable")
        findings.append(item)

    errors = sum(1 for item in findings if item["level"] == "ERROR")
    warnings = sum(1 for item in findings if item["level"] == "WARN")
    expected_exit = 2 if errors else 1 if warnings else 0
    if (
        metadata.get("errors") != errors
        or metadata.get("warnings") != warnings
        or metadata.get("exit_code") != expected_exit
    ):
        raise GateServiceError("最近门禁计数或退出码不一致，不能视为通过", code="gate_result_unavailable")

    report, index = _artifact_paths(root, project_dir, metadata.get("report_path"))
    if not report.is_file() or not index.is_file():
        raise GateServiceError("最近门禁报告或索引缺失，不能视为通过", data={"exit_code": None})
    if metadata.get("report_sha256") != sha256_file(report):
        raise GateServiceError("最近门禁报告哈希不一致，请重新执行检查", code="gate_artifact_changed")
    if metadata.get("index_sha256") != sha256_file(index):
        raise GateServiceError("最近门禁索引哈希不一致，请重新执行检查", code="gate_artifact_changed")

    latest_acceptance: dict[str, dict[str, Any]] = {}
    for row in acceptance_rows:
        accepted = _acceptance_from_operation(row)
        if accepted is not None:
            latest_acceptance[accepted["fingerprint"]] = accepted

    acceptances: list[dict[str, Any]] = []
    for finding in findings:
        if finding["level"] != "WARN":
            continue
        accepted = latest_acceptance.get(finding["fingerprint"])
        if accepted is None:
            continue
        if accepted["code"] != finding["code"] or accepted["ref"] != finding["ref"]:
            continue
        public = {key: value for key, value in accepted.items() if key != "ref"}
        if public not in acceptances:
            acceptances.append(public)

    saved_input = metadata.get("input_sha256")
    if fresh is None:
        current_input = gate_input_fingerprint(root, project_dir, project_code)
        fresh = isinstance(saved_input, str) and saved_input == current_input
    elif fresh and not isinstance(saved_input, str):
        raise GateServiceError("最近门禁缺少输入快照，不能视为当前结果", code="gate_stale")

    accepted_fingerprints = {item["fingerprint"] for item in acceptances}
    warnings_accepted = all(
        item["fingerprint"] in accepted_fingerprints
        for item in findings
        if item["level"] == "WARN"
    )
    can_advance = bool(fresh) and errors == 0 and warnings_accepted
    return {
        "executed": True,
        "fresh": fresh,
        "stale_reason": None if fresh else "准备文件或案卷台账已变化，请重新执行门禁",
        "scope": {"project_code": project_code, "stage": STAGE, "source": SOURCE},
        "errors": errors,
        "warnings": warnings,
        "findings": findings,
        "report_path": metadata["report_path"],
        "report_sha256": metadata["report_sha256"],
        "index_sha256": metadata["index_sha256"],
        "input_sha256": saved_input,
        "exit_code": expected_exit,
        "can_advance": can_advance,
        "acceptances": acceptances,
    }


async def load_latest_gate(
    db: AsyncSession,
    *,
    project_id: str,
    root: Path,
    project_dir: Path,
    project_code: str,
    fresh: bool | None = None,
) -> dict[str, Any]:
    operation = await latest_run_operation(db, project_id)
    if operation is None:
        return empty_gate(project_code)
    rows = await acceptance_operations(db, project_id)
    return snapshot_from_operation(
        operation,
        rows,
        root=root,
        project_dir=project_dir,
        project_code=project_code,
        fresh=fresh,
    )


async def record_failed_run(
    db: AsyncSession,
    *,
    project_id: str,
    actor: str,
    error_type: str,
) -> None:
    await record_operation(
        db,
        project_id=project_id,
        actor=actor,
        action=RUN_ACTION,
        result="failed",
        metadata={"exit_code": None, "error_type": error_type},
    )
    await db.commit()


async def record_successful_run(
    db: AsyncSession,
    *,
    project_id: str,
    actor: str,
    result: dict[str, Any],
) -> None:
    if result["errors"]:
        outcome = "error"
    elif result["warnings"]:
        outcome = "warn"
    else:
        outcome = "success"
    row = await record_operation(
        db,
        project_id=project_id,
        actor=actor,
        action=RUN_ACTION,
        result=outcome,
        metadata={
            "report_path": result["report_path"],
            "report_sha256": result["report_sha256"],
            "index_sha256": result["index_sha256"],
            "input_sha256": result["input_sha256"],
            "errors": result["errors"],
            "warnings": result["warnings"],
            "exit_code": result["exit_code"],
            # findings 是固定白名单规则结果，不能按普通审计正文截断；
            # 超过 50 项或 300 字会导致 latest 无法复算指纹。
            "findings": [],
        },
    )
    stored = json.loads(row.metadata_json)
    stored["findings"] = result["findings"]
    row.metadata_json = json.dumps(
        stored, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    await db.commit()


async def accept_current_warning(
    db: AsyncSession,
    *,
    project_id: str,
    actor: str,
    fingerprint: str,
    reason: str,
    root: Path,
    project_dir: Path,
    project_code: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    normalized_fp = fingerprint.strip().lower()
    if len(normalized_fp) != 64 or any(char not in "0123456789abcdef" for char in normalized_fp):
        raise GateServiceError("fingerprint 必须是当前 finding 的 64 位 SHA-256", status_code=422, code="invalid_fingerprint")
    clean_reason = reason.strip()
    if len(clean_reason) < 5 or len(clean_reason) > 300:
        raise GateServiceError(
            "接受理由去除首尾空白后须为 5–300 个字符",
            status_code=422,
            code="invalid_acceptance_reason",
        )

    operation = await latest_run_operation(db, project_id)
    if operation is None:
        raise GateServiceError("尚未执行门禁，不能接受 WARN", status_code=409, code="gate_not_run")
    prior_rows = await acceptance_operations(db, project_id)
    gate = snapshot_from_operation(
        operation,
        prior_rows,
        root=root,
        project_dir=project_dir,
        project_code=project_code,
    )
    if not gate["fresh"]:
        raise GateServiceError(
            "准备输入已变化，旧 WARN 指纹不能继续接受；请重新执行门禁",
            status_code=409,
            code="gate_stale",
        )
    current = next((item for item in gate["findings"] if item["fingerprint"] == normalized_fp), None)
    if current is None:
        raise GateServiceError(
            "该指纹不在最近一次门禁结果中，可能已过期；请重新运行并核对当前 WARN",
            status_code=422,
            code="fingerprint_not_current",
        )
    if current["level"] != "WARN":
        raise GateServiceError("只有当前 WARN 可以接受；ERROR 不得接受或绕过", status_code=422, code="warning_not_acceptable")

    accepted_at = datetime.now(UTC).isoformat()
    await record_operation(
        db,
        project_id=project_id,
        actor=actor,
        action=ACCEPT_ACTION,
        result="success",
        metadata={
            "fingerprint": normalized_fp,
            "code": current["code"],
            "ref": current["ref"],
            "reason": clean_reason,
            "accepted_at": accepted_at,
        },
    )
    await db.commit()

    acceptance = {
        "fingerprint": normalized_fp,
        "code": current["code"],
        "reason": clean_reason,
        "actor": actor,
        "accepted_at": accepted_at,
    }
    rows = await acceptance_operations(db, project_id)
    gate = snapshot_from_operation(
        operation,
        rows,
        root=root,
        project_dir=project_dir,
        project_code=project_code,
        fresh=True,
    )
    return acceptance, gate
