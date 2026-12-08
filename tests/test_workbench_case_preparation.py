"""准备字段保存与跨字段校验的合成测试。

不读取真实业务根；可选的结构模板只在测试运行时来自已忽略的演练探针，
缺失时使用测试内最小项目。所有断言使用通用合成值。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.workbench_case.fields import FIELD_SPECS, normalize_values
from app.workbench_case.preparation import (
    PreparationConflict,
    PreparationValidation,
    read_preparation,
    save_preparation,
    validate_cross_fields,
)


def synthetic_values(**overrides: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for spec in FIELD_SPECS:
        if spec.value_type == "date":
            values[spec.key] = "2030-03-04"
        elif spec.value_type == "date_range":
            values[spec.key] = "2030-03-04 至 2030-04-05"
        elif spec.value_type == "month_range":
            values[spec.key] = "2030-03 至 2030-11"
        elif spec.value_type == "integer":
            values[spec.key] = "1"
        elif spec.value_type == "percent":
            values[spec.key] = "0"
        else:
            values[spec.key] = f"合成{spec.key}"
    values.update({
        "project_code": "TEST-001",
        "project_name": "合成项目",
        "audited_unit": "合成单位",
        "audit_type": "政府投资审计",
        "stage": "准备",
        "secrecy": "内部",
        "network_authorized": "是",
        "notice_delivery_status": "模拟计划、未实际送达",
        "notice_actual_delivery_date": "",
        "notice_cc": "",
        "audit_legal_clause": "第四十二条",
        "evidence_feedback_days": "10",
        "report_feedback_days": "10",
        "approval_date": "2030-01-02",
        "initiation_date": "2030-01-03",
        "plan_compile_date": "2030-01-04",
        "notice_issue_date": "2030-01-05",
        "notice_print_date": "2030-01-06",
        "notice_plan_delivery_date": "2030-01-07",
        "entry_date": "2030-01-10",
        "survey_period": "2030-01-04 至 2030-01-09",
        "fieldwork_period": "2030-01-10 至 2030-01-20",
        "report_period": "2030-01-21 至 2030-01-30",
        "report_plan_date": "2030-02-01",
        "material_due_date": "2030-01-08",
        "commitment_sign_date": "2030-01-09",
        "received_complete_count": "0",
        "partial_count": "0",
        "missing_count": "12",
        "coverage_rate": "0",
        "completion_rate": "0",
        "high_priority_missing_count": "0",
    })
    values.update(overrides)
    return normalize_values(values, include_readonly=True)


def test_cross_field_rules_reject_invalid_dates_and_counts() -> None:
    values = synthetic_values(
        notice_plan_delivery_date="2030-01-09",
        entry_date="2030-01-10",
        received_complete_count="5",
        partial_count="5",
        missing_count="5",
        coverage_rate="50",
        completion_rate="50",
    )
    errors = validate_cross_fields(values)
    codes = {(item["field"], item["code"]) for item in errors}
    assert ("notice_plan_delivery_date", "NOTICE_TOO_LATE") in codes
    assert ("missing_count", "MATERIAL_TOTAL") in codes


def test_valid_synthetic_dates_pass() -> None:
    assert validate_cross_fields(synthetic_values()) == []


def test_load_suggestions_accepts_settings_string_path(tmp_path: Path) -> None:
    from app.workbench_case.preparation import load_suggestions

    draft = tmp_path / "draft.json"
    draft.write_text(json.dumps({"values": {"project_name": "合成建议项目"}}), encoding="utf-8")
    values, source, warnings = load_suggestions(str(draft))
    assert values["project_name"] == "合成建议项目"
    assert source == str(draft)
    assert warnings == []
    assert load_suggestions("")[:2] == ({}, None)


def test_readonly_semantics_cannot_be_changed() -> None:
    from app.workbench_case.fields import FieldValidationError, UnknownFieldError

    with pytest.raises(FieldValidationError):
        normalize_values({"notice_actual_delivery_date": "2030-01-01"})
    with pytest.raises(UnknownFieldError):
        normalize_values({"unknown_field": "x"})


def test_conflict_requires_current_file_hash(tmp_path: Path) -> None:
    project = tmp_path / "TEST-001_合成"
    project.mkdir()
    with pytest.raises(PreparationConflict) as caught:
        save_preparation(
            project, "TEST-001", {},
            expected_version=1, base_hashes={}, current_version=2,
            backup_dir=tmp_path / "backup",
        )
    assert caught.value.code == "version_conflict"


def test_read_returns_no_ledger_without_creating_database(tmp_path: Path) -> None:
    project = tmp_path / "TEST-001_合成"
    project.mkdir()
    data = read_preparation(project, "TEST-001", 1)
    assert data["values"]["project_code"] == "TEST-001"
    assert data["values"]["notice_delivery_status"] == "模拟计划、未实际送达"
    assert not (tmp_path / "_系统" / "台账.db").exists()
