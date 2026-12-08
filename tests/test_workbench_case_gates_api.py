"""Task 4 准备门禁 API：真实引擎调用、快照恢复与 WARN 指纹接受。"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path

import pytest
from test_workbench_case_preparation_api import PROJECT_CODE, preparation_env  # noqa: F401

from auditengine import gates, store

API = "/api/v1/workbench-cases"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_finding(
    level: str = "WARN",
    code: str = "SYNTH_WARN",
    message: str = "合成门禁提醒",
    ref: str = "合成位置",
    fix: str = "合成修复建议",
) -> gates.Finding:
    return gates.Finding(level, code, message, ref, fix)


def expected_fingerprint(level: str, code: str, message: str, ref: str, fix: str) -> str:
    payload = {
        "project_code": PROJECT_CODE,
        "stage": "准备",
        "level": level,
        "code": code,
        "message": message,
        "ref": ref,
        "fix": fix,
    }
    stable = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()


@pytest.fixture
def gate_env(preparation_env):  # noqa: F811
    env = preparation_env
    try:
        from app.workbench_case.gates_api import router as gates_router
    except ModuleNotFoundError:
        gates_router = None
    if gates_router is not None:
        env["client"].app.include_router(gates_router, prefix=API)
    return env


def gate_url(env, suffix: str) -> str:
    return f"{API}/{env['project_id']}/prepare/{suffix}"


def run_gates(env):
    return env["client"].post(gate_url(env, "gates/run"), headers=env["headers"], json={})


def latest_gate(env):
    return env["client"].get(gate_url(env, "gates/latest"), headers=env["headers"])


def accept_warning(env, fingerprint: str, reason: str = "已核对该合成提醒，同意暂缓处置"):
    return env["client"].post(
        gate_url(env, "warnings/accept"),
        headers=env["headers"],
        json={"fingerprint": fingerprint, "reason": reason},
    )


def operation_rows(env, action: str) -> list[dict]:
    raw = env["settings"].database_url.removeprefix("sqlite+aiosqlite:///")
    with sqlite3.connect(raw) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT actor, action, result, metadata_json FROM workbench_case_operations "
            "WHERE project_id=? AND action=? ORDER BY created_at, id",
            (env["project_id"], action),
        ).fetchall()
    return [
        {**dict(row), "metadata": json.loads(row["metadata_json"])}
        for row in rows
    ]


def patch_findings(monkeypatch, findings):
    monkeypatch.setattr(gates, "run_stage_gates", lambda root, code, stage: list(findings))
    monkeypatch.setattr(gates, "build_index", lambda root, code: "# 合成索引\n")


def test_latest_without_operation_is_not_a_passing_gate(gate_env):
    response = latest_gate(gate_env)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["executed"] is False
    assert data["can_advance"] is False
    assert data["errors"] == data["warnings"] == 0
    assert data["findings"] == [] and data["acceptances"] == []
    assert data["exit_code"] is None
    assert data["report_path"] is None and data["report_sha256"] is None
    assert data["index_sha256"] is None
    assert data["scope"] == {"project_code": PROJECT_CODE, "stage": "准备", "source": "db"}


def test_run_maps_findings_writes_report_and_index_and_restores_env(gate_env, monkeypatch):
    env = gate_env
    monkeypatch.setenv("AUDIT_GATES_SOURCE", "disk")
    warning = make_finding()
    error = make_finding("ERROR", "SYNTH_ERROR", "合成阻断", "合成错误位置", "先修复")
    patch_findings(monkeypatch, [warning, error])

    response = run_gates(env)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["executed"] is True and data["fresh"] is True
    assert data["errors"] == 1 and data["warnings"] == 1
    assert data["exit_code"] == 2 and data["can_advance"] is False
    assert [item["level"] for item in data["findings"]] == ["WARN", "ERROR"]
    for item in data["findings"]:
        assert item["project"] == PROJECT_CODE
        assert len(item["fingerprint"]) == 64
    assert data["findings"][0]["fingerprint"] == expected_fingerprint(
        "WARN", "SYNTH_WARN", "合成门禁提醒", "合成位置", "合成修复建议",
    )

    report = env["root"] / data["report_path"]
    index = env["project_dir"] / "索引.md"
    assert report.is_file() and report.stat().st_size > 0
    assert index.is_file() and index.read_text(encoding="utf-8") == "# 合成索引\n"
    assert data["report_sha256"] == sha256(report)
    assert data["index_sha256"] == sha256(index)
    assert os.environ["AUDIT_GATES_SOURCE"] == "disk"

    rows = operation_rows(env, "prepare.gates.run")
    assert len(rows) == 1
    assert rows[0]["result"] == "error"
    metadata = rows[0]["metadata"]
    assert metadata["exit_code"] == 2
    assert metadata["errors"] == 1 and metadata["warnings"] == 1
    assert metadata["report_path"] == data["report_path"]
    assert metadata["report_sha256"] == data["report_sha256"]
    assert metadata["index_sha256"] == data["index_sha256"]
    assert len(metadata["findings"]) == 2


def test_zero_findings_with_verified_artifacts_can_advance(gate_env, monkeypatch):
    env = gate_env
    patch_findings(monkeypatch, [])
    response = run_gates(env)
    assert response.status_code == 200, response.text
    gate = response.json()["data"]
    assert gate["errors"] == gate["warnings"] == 0
    assert gate["exit_code"] == 0 and gate["can_advance"] is True
    assert gate["report_sha256"] and gate["index_sha256"]
    assert operation_rows(env, "prepare.gates.run")[0]["result"] == "success"


def test_many_and_long_findings_are_not_truncated_from_snapshot(gate_env, monkeypatch):
    env = gate_env
    long_message = "合成说明" * 100
    findings = [make_finding(code=f"SYNTH_WARN_{number:02d}", message=long_message) for number in range(51)]
    patch_findings(monkeypatch, findings)
    response = run_gates(env)
    assert response.status_code == 200, response.text
    assert len(response.json()["data"]["findings"]) == 51
    restored = latest_gate(env)
    assert restored.status_code == 200, restored.text
    gate = restored.json()["data"]
    assert len(gate["findings"]) == 51
    assert gate["warnings"] == 51
    assert gate["findings"][0]["message"] == long_message


def test_warn_acceptance_is_bound_to_fingerprint_and_recovered_by_latest(gate_env, monkeypatch):
    env = gate_env
    warning = make_finding()
    patch_findings(monkeypatch, [warning])
    first = run_gates(env).json()["data"]
    fingerprint = first["findings"][0]["fingerprint"]
    assert first["exit_code"] == 1 and first["can_advance"] is False

    response = accept_warning(env, fingerprint)
    assert response.status_code == 200, response.text
    body = response.json()["data"]
    acceptance = body["acceptance"]
    assert acceptance["fingerprint"] == fingerprint
    assert acceptance["code"] == "SYNTH_WARN"
    assert acceptance["reason"] == "已核对该合成提醒，同意暂缓处置"
    assert acceptance["actor"] == env["owner_id"]
    assert acceptance["accepted_at"]
    gate = body["gate"]
    assert gate["can_advance"] is True and gate["errors"] == 0 and gate["warnings"] == 1
    assert gate["acceptances"] == [acceptance]

    rows = operation_rows(env, "prepare.warning.accept")
    assert len(rows) == 1 and rows[0]["result"] == "success"
    metadata = rows[0]["metadata"]
    assert set(metadata) == {"fingerprint", "code", "ref", "reason", "accepted_at"}
    assert "message" not in metadata and "fix" not in metadata

    restored = latest_gate(env)
    assert restored.status_code == 200, restored.text
    latest = restored.json()["data"]
    assert latest["executed"] is True and latest["fresh"] is True
    assert latest["can_advance"] is True
    assert latest["report_sha256"] == first["report_sha256"]
    assert latest["acceptances"] == [acceptance]


def test_external_preparation_change_invalidates_old_acceptance(gate_env, monkeypatch):
    env = gate_env
    warning = make_finding()
    patch_findings(monkeypatch, [warning])
    first = run_gates(env).json()["data"]
    fingerprint = first["findings"][0]["fingerprint"]
    accepted = accept_warning(env, fingerprint)
    assert accepted.status_code == 200, accepted.text

    card = env["project_dir"] / "00_项目信息.md"
    card.parent.mkdir(parents=True, exist_ok=True)
    with card.open("a", encoding="utf-8") as handle:
        handle.write("\n<!-- 外部核对后新增的准备说明 -->\n")

    latest = latest_gate(env)
    assert latest.status_code == 200, latest.text
    gate = latest.json()["data"]
    assert gate["fresh"] is False
    assert gate["can_advance"] is False
    assert "重新执行门禁" in gate["stale_reason"]

    rejected = accept_warning(env, fingerprint)
    assert rejected.status_code == 409, rejected.text
    assert rejected.json()["data"]["code"] == "gate_stale"
    assert len(operation_rows(env, "prepare.warning.accept")) == 1

    changed = make_finding(message="外部修改后仍需重新核对的新提醒")
    patch_findings(monkeypatch, [changed])
    rerun = run_gates(env)
    assert rerun.status_code == 200, rerun.text
    new_gate = rerun.json()["data"]
    assert new_gate["fresh"] is True and new_gate["can_advance"] is False
    assert new_gate["findings"][0]["fingerprint"] != fingerprint
    assert new_gate["acceptances"] == []


def test_unknown_error_non_warn_and_stale_fingerprints_cannot_be_accepted(gate_env, monkeypatch):
    env = gate_env
    warning = make_finding()
    error = make_finding("ERROR", "SYNTH_ERROR", "合成阻断", "错误位置", "先修复")
    patch_findings(monkeypatch, [warning, error])
    first = run_gates(env).json()["data"]
    warn_fp, error_fp = (item["fingerprint"] for item in first["findings"])

    unknown = accept_warning(env, "0" * 64)
    assert unknown.status_code == 422, unknown.text
    on_error = accept_warning(env, error_fp)
    assert on_error.status_code == 422, on_error.text
    short_reason = accept_warning(env, warn_fp, "短")
    assert short_reason.status_code == 422, short_reason.text
    assert operation_rows(env, "prepare.warning.accept") == []

    changed = make_finding(message="文书变化后的新提醒")
    patch_findings(monkeypatch, [changed])
    second = run_gates(env)
    assert second.status_code == 200, second.text
    stale = accept_warning(env, warn_fp)
    assert stale.status_code in {409, 422}, stale.text
    assert stale.json()["data"]["code"]
    assert operation_rows(env, "prepare.warning.accept") == []


@pytest.mark.parametrize("mode", ["exception", "missing_report"])
def test_execution_and_missing_report_return_503_and_failed_operation(gate_env, monkeypatch, mode):
    env = gate_env
    if mode == "exception":
        def explode(root, code, stage):
            raise RuntimeError("synthetic engine explosion")

        monkeypatch.setattr(gates, "run_stage_gates", explode)
    else:
        patch_findings(monkeypatch, [])
        monkeypatch.setattr(
            gates, "_write_report",
            lambda root, target, findings, stage=None, projects=None: root / "_系统" / "日志" / "missing.md",
        )
        monkeypatch.setattr(
            gates, "build_index",
            lambda root, code: pytest.fail("报告缺失时不得继续生成索引或显示通过"),
        )

    response = run_gates(env)
    assert response.status_code == 503, response.text
    data = response.json()["data"]
    assert data["code"] == "gate_execution_failed"
    assert data["exit_code"] is None

    rows = operation_rows(env, "prepare.gates.run")
    assert len(rows) == 1 and rows[0]["result"] == "failed"
    assert rows[0]["metadata"]["exit_code"] is None
    assert latest_gate(env).status_code == 503


def test_real_engine_preparation_call_uses_project_stage_and_db_store(gate_env, monkeypatch):
    env = gate_env
    calls = []
    real_run = gates.run_stage_gates

    def spy(root, code, stage):
        calls.append({
            "root": Path(root),
            "code": code,
            "stage": stage,
            "source": os.environ.get("AUDIT_GATES_SOURCE"),
            "project_store": store.is_switched("project"),
            "item_store": store.is_switched("item"),
            "issue_store": store.is_switched("issue"),
            "evidence_store": store.is_switched("evidence"),
        })
        return real_run(root, code, stage)

    monkeypatch.setattr(gates, "run_stage_gates", spy)
    monkeypatch.setattr(gates, "build_index", lambda root, code: "# 真实引擎合成索引\n")
    monkeypatch.setenv("AUDIT_GATES_SOURCE", "disk")

    response = run_gates(env)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["errors"] > 0
    assert any(item["code"] == "NOTICE_MISSING" for item in data["findings"])
    assert calls == [{
        "root": env["root"],
        "code": PROJECT_CODE,
        "stage": "准备",
        "source": "db",
        "project_store": True,
        "item_store": True,
        "issue_store": True,
        "evidence_store": True,
    }]
    assert os.environ["AUDIT_GATES_SOURCE"] == "disk"

    previous = os.environ.get("AUDIT_GATES_SOURCE")
    os.environ["AUDIT_GATES_SOURCE"] = "db"
    try:
        with store.enabled({"project", "item", "issue", "evidence"}):
            expected = real_run(env["root"], PROJECT_CODE, "准备")
    finally:
        if previous is None:
            os.environ.pop("AUDIT_GATES_SOURCE", None)
        else:
            os.environ["AUDIT_GATES_SOURCE"] = previous
    actual_keys = [
        (item["level"], item["code"], item["message"], item["ref"], item["fix"])
        for item in data["findings"]
    ]
    expected_keys = [(f.level, f.code, f.message, f.ref, f.fix) for f in expected]
    assert actual_keys == expected_keys
    assert data["errors"] == sum(1 for f in expected if f.level == "ERROR")
    assert data["warnings"] == sum(1 for f in expected if f.level == "WARN")
