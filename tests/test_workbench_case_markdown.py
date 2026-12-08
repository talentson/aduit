from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from app.workbench_case import fields as field_registry
from app.workbench_case.fields import (
    FIELD_SPECS,
    LEDGER_MAPPING,
    CardTarget,
    UnknownFieldError,
)
from app.workbench_case.markdown import (
    DRILL_STATUS_DECLARATION,
    FileChangedError,
    PlanBlockedError,
    apply_replacement_plan,
    build_replacement_plan,
    scan_preparation_acceptance,
)
from auditengine import lib


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def make_project(tmp_path: Path, card: str | None = None) -> Path:
    project = tmp_path / "TEST-001_合成项目"
    write(
        project / "00_项目信息.md",
        card
        or (
            "# 项目卡 TEST-001\n\n"
            "- 项目名称：旧合成项目\n"
            "- 被审计单位：〔待补：建设单位全称〕\n"
            "- 审计类型：政府投资审计\n"
            "- 当前阶段：准备\n"
        ),
    )
    return project


def all_values(**overrides: object) -> dict[str, object]:
    """每个字段都给合法合成值；日期/枚举按类型生成，避免测试依赖真实数据。"""
    values: dict[str, object] = {}
    for spec in FIELD_SPECS:
        if not spec.writable:
            continue
        if spec.value_type == "date":
            values[spec.key] = "2030-03-04"
        elif spec.value_type == "date_range":
            values[spec.key] = "2030-03-04 至 2030-04-05"
        elif spec.value_type == "month_range":
            values[spec.key] = "2030-03 至 2030-11"
        elif spec.value_type == "integer":
            values[spec.key] = 3
        else:
            values[spec.key] = f"合成{spec.label}"
    values.update(
        {
            "project_name": "合成项目甲",
            "audited_unit": "合成建设单位甲",
            "audit_type": "政府投资审计",
            "stage": "准备",
            "secrecy": "内部",
            "network_authorized": "是",
            "notice_plan_delivery_date": "2030-03-04",
            "notice_delivery_status": "模拟计划、未实际送达",
            "notice_cc": "",
            "signer": "演练单位负责人（模拟签字）",
            "mark": "演练单位公章位置（模拟）",
            "material_due_date": "2030-03-20",
            "commitment_sign_date": "2030-03-05",
            "coverage_rate": 0,
            "completion_rate": 0,
        }
    )
    values.update(overrides)
    return values


def test_ledger_mapping_is_central_and_unknown_fields_fail(tmp_path: Path) -> None:
    assert LEDGER_MAPPING["project_name"] == "项目名称"
    assert LEDGER_MAPPING["audited_unit"] == "被审计单位"
    assert LEDGER_MAPPING["stage"] == "阶段"
    assert set(LEDGER_MAPPING.values()) <= set(lib.PROJECT_HEADER)

    with pytest.raises(UnknownFieldError, match="not_a_field"):
        build_replacement_plan(make_project(tmp_path), {"not_a_field": "合成值"})


def test_card_updates_existing_and_adds_missing_keys_without_touching_notes(tmp_path: Path) -> None:
    before_note = "> 前置说明：保留普通解释性文字。"
    after_note = "> 尾部说明：联网授权说明只能保留，不得整行删除。"
    card = (
        "# 项目卡 TEST-001\n\n"
        f"{before_note}\n\n"
        "- 项目名称：旧合成项目\n"
        "- 被审计单位：〔待补：建设单位全称〕\n"
        "- 审计类型：政府投资审计\n"
        "- 联网授权：是（2030-01-02 合成授权说明，不得删除）\n"
        "- 当前阶段：准备\n\n"
        f"{after_note}\n"
    )
    project = make_project(tmp_path, card)
    values = {
        "project_name": "合成项目甲",
        "audited_unit": "合成建设单位甲",
        "audit_period": "2030-01 至 2030-11",
        "group_leader": "合成组长甲",
        "network_authorized": "是",
        "network_confirmation_date": "2030-02-03",
    }

    dry_run = build_replacement_plan(project, values)
    assert dry_run.ok, [issue.message for issue in dry_run.issues]
    original = (project / "00_项目信息.md").read_bytes()
    assert (project / "00_项目信息.md").read_bytes() == original
    assert dry_run.total_occurrences > 0

    plan = build_replacement_plan(project, values)
    result = apply_replacement_plan(plan)
    assert result.changed_files == ["00_项目信息.md"]

    text = (project / "00_项目信息.md").read_text(encoding="utf-8")
    assert "- 项目名称：合成项目甲" in text
    assert "- 被审计单位：合成建设单位甲" in text
    assert "- 审计期间：2030-01 至 2030-11" in text
    assert "- 审计组长：合成组长甲" in text
    assert "2030-02-03 合成授权说明，不得删除" in text
    assert before_note in text
    assert after_note in text
    assert text.index("- 审计类型") < text.index("- 审计期间") < text.index("- 联网授权")
    assert text.index("- 审计组长") < text.index("- 当前阶段")

    second = build_replacement_plan(project, values)
    assert second.total_occurrences == 0


def test_missing_network_authorization_key_is_added_with_confirmation_date(tmp_path: Path) -> None:
    project = make_project(
        tmp_path,
        "- 项目名称：旧合成项目\n- 被审计单位：旧合成单位\n"
        "- 审计类型：政府投资审计\n- 当前阶段：准备\n",
    )
    plan = build_replacement_plan(
        project,
        {
            "project_name": "合成项目甲",
            "audited_unit": "合成建设单位甲",
            "network_authorized": "是",
            "network_confirmation_date": "2030-02-03",
        },
    )
    assert plan.ok, [str(issue) for issue in plan.issues]
    apply_replacement_plan(plan)
    text = (project / "00_项目信息.md").read_text(encoding="utf-8")
    assert "- 联网授权：是；授权确认日期：2030-02-03" in text
    assert text.index("- 审计类型") < text.index("- 联网授权") < text.index("- 当前阶段")


def test_legacy_network_line_without_date_is_nonblocking_manual_notice(tmp_path: Path) -> None:
    original_line = "- 联网授权：是（合成历史授权说明，不追加日期）"
    project = make_project(
        tmp_path,
        "- 项目名称：旧合成项目\n- 被审计单位：旧合成单位\n"
        f"{original_line}\n- 当前阶段：准备\n",
    )
    plan = build_replacement_plan(
        project,
        {
            "project_name": "合成项目甲",
            "network_authorized": "否",
            "network_confirmation_date": "2030-02-03",
        },
    )
    assert plan.ok, [issue.to_dict() for issue in plan.issues]
    notices = [
        warning for warning in plan.warnings
        if warning.code == "MANUAL_CONFIRMATION_REQUIRED"
    ]
    assert len(notices) == 1
    assert notices[0].field == "network_confirmation_date"
    assert "未写入" in notices[0].message

    apply_replacement_plan(plan)
    text = (project / "00_项目信息.md").read_text(encoding="utf-8")
    assert "- 联网授权：否（合成历史授权说明，不追加日期）" in text
    assert "授权确认日期" not in text
    assert "2030-02-03" not in text


def test_legacy_network_exception_does_not_relax_other_missing_targets(tmp_path: Path) -> None:
    project = make_project(
        tmp_path,
        "- 项目名称：旧合成项目\n"
        "- 联网授权：是（合成历史授权说明，不追加日期）\n",
    )
    notice = project / "02_准备" / "审计通知书.md"
    notice.parent.mkdir()
    notice.write_text(
        "---\n文书类型: 审计通知书\n---\n\n# 审计通知书（合成）\n",
        encoding="utf-8",
    )
    plan = build_replacement_plan(
        project,
        {
            "project_name": "合成项目甲",
            "network_authorized": "否",
            "network_confirmation_date": "2030-02-03",
            "doc_number": "合成文号-001",
        },
    )
    assert not plan.ok
    assert ("MISSING_TARGET", "doc_number") in [
        (issue.code, issue.field) for issue in plan.issues
    ]
    assert all(issue.field != "network_confirmation_date" for issue in plan.issues)
    assert [warning.field for warning in plan.warnings] == ["network_confirmation_date"]


def test_missing_value_report_does_not_echo_existing_sensitive_scalar(tmp_path: Path) -> None:
    card = (
        "- 项目名称：〔待补：建设项目名称〕某真实项目既有备注\n"
        "- 被审计单位：合成单位\n"
    )
    project = make_project(tmp_path, card)
    plan = build_replacement_plan(project, {})
    missing = [issue for issue in plan.issues if issue.field == "project_name"]
    assert missing and missing[0].token == "〔待补：建设项目名称〕"
    assert "某真实项目既有备注" not in plan.format_report()
    assert "某真实项目既有备注" not in json.dumps(plan.to_dict(), ensure_ascii=False)


def test_unknown_card_placeholder_blocks_but_explanatory_blockquote_is_not_a_field(tmp_path: Path) -> None:
    project = make_project(
        tmp_path,
        "# 项目卡 TEST-001\n\n"
        "- 项目名称：合成项目甲\n"
        "- 未登记键：〔待补：未知卡片内容〕\n"
        "> 普通说明不含占位，应保留。\n",
    )
    plan = build_replacement_plan(project, {"project_name": "合成项目甲"})
    assert not plan.ok
    unknown = [issue for issue in plan.issues if issue.code == "UNKNOWN_PLACEHOLDER"]
    assert len(unknown) == 1
    assert unknown[0].file == "00_项目信息.md"
    assert unknown[0].line == 4
    assert "未知卡片内容" in unknown[0].token
    original = (project / "00_项目信息.md").read_bytes()
    with pytest.raises(PlanBlockedError):
        apply_replacement_plan(plan)
    assert (project / "00_项目信息.md").read_bytes() == original


def test_card_blockquote_unknown_placeholder_blocks_plan_and_acceptance_with_same_whitelist(tmp_path: Path) -> None:
    note = "> 人工说明含〔待补：引用块未知事项〕，不得忽略。"
    card = f"- 项目名称：合成项目甲\n- 被审计单位：合成单位甲\n{note}\n"
    project = make_project(tmp_path, card)
    values = {"project_name": "合成项目甲", "audited_unit": "合成单位甲"}

    plan = build_replacement_plan(project, values)
    assert not plan.ok
    assert any(
        issue.code == "UNKNOWN_PLACEHOLDER"
        and issue.file == "00_项目信息.md"
        and issue.line == 3
        and "引用块未知事项" in issue.token
        for issue in plan.issues
    )
    with pytest.raises(PlanBlockedError):
        apply_replacement_plan(plan)

    scan = scan_preparation_acceptance(project)
    assert any(issue.file == "00_项目信息.md" and issue.line == 3 for issue in scan.issues)

    whitelist = [{
        "file": "00_项目信息.md", "line_text": note,
        "token": "〔待补：引用块未知事项〕", "reason": "合成人工说明",
    }]
    accepted_plan = build_replacement_plan(project, values, whitelist=whitelist)
    assert accepted_plan.ok, [str(issue) for issue in accepted_plan.issues]
    accepted_scan = scan_preparation_acceptance(project, whitelist=whitelist)
    assert not any(issue.file == "00_项目信息.md" for issue in accepted_scan.issues)
    assert len(accepted_scan.whitelisted) == 1


def test_scalar_edit_only_handles_its_own_alias_on_shared_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 仅在本测试中让两个合成字段指向同一标量，直接验证别名隔离；不改真实注册表。
    changed_spec = replace(
        field_registry.FIELD_BY_KEY["audited_unit"], card=CardTarget("项目名称"),
    )
    monkeypatch.setitem(field_registry.FIELD_BY_KEY, "audited_unit", changed_spec)
    monkeypatch.setattr(
        field_registry,
        "FIELD_SPECS",
        tuple(changed_spec if item.key == "audited_unit" else item for item in FIELD_SPECS),
    )
    card = "- 项目名称：〔待补：建设项目名称〕；被审计单位：〔待补：建设单位全称〕\n"
    project = make_project(tmp_path, card)
    values = {"project_name": "合成项目甲", "audited_unit": "合成单位甲"}
    plan = build_replacement_plan(project, values)
    assert plan.ok, [str(issue) for issue in plan.issues]
    apply_replacement_plan(plan)
    text = (project / "00_项目信息.md").read_text(encoding="utf-8")
    assert "- 项目名称：合成项目甲；被审计单位：合成单位甲" in text


def test_card_scalar_with_other_field_placeholder_does_not_overwrite_line(tmp_path: Path) -> None:
    card = "- 项目名称：合成项目甲；被审计单位：〔待补：建设单位全称〕\n"
    project = make_project(tmp_path, card)
    plan = build_replacement_plan(project, {"project_name": "合成新项目", "audited_unit": "合成单位甲"})
    assert any(
        issue.code == "AMBIGUOUS_TARGET" and issue.field == "project_name"
        and issue.line == 1
        for issue in plan.issues
    )
    original = (project / "00_项目信息.md").read_bytes()
    with pytest.raises(PlanBlockedError):
        apply_replacement_plan(plan)
    assert (project / "00_项目信息.md").read_bytes() == original


def test_existing_card_value_with_parenthetical_note_requires_explicit_target(tmp_path: Path) -> None:
    original_note = "合成项目甲（2030-01-02 人工备注：不得删除）"
    project = make_project(tmp_path, f"- 项目名称：{original_note}\n- 被审计单位：合成单位甲\n")
    plan = build_replacement_plan(project, {"project_name": "合成新项目", "audited_unit": "合成单位甲"})
    ambiguous = [
        issue for issue in plan.issues
        if issue.code == "AMBIGUOUS_TARGET" and issue.field == "project_name"
    ]
    assert ambiguous
    assert "人工附加文字" in ambiguous[0].message
    original = (project / "00_项目信息.md").read_bytes()
    with pytest.raises(PlanBlockedError):
        apply_replacement_plan(plan)
    assert (project / "00_项目信息.md").read_bytes() == original


def test_second_card_save_does_not_delete_note(tmp_path: Path) -> None:
    note = "合成项目甲（2030-01-02 授权说明，不得删除）"
    project = make_project(tmp_path, f"- 项目名称：〔待补：建设项目名称〕{note}\n- 被审计单位：合成单位甲\n")
    values = {"project_name": "合成项目乙", "audited_unit": "合成单位甲"}
    first = build_replacement_plan(project, values)
    assert first.ok, [str(issue) for issue in first.issues]
    apply_replacement_plan(first)
    assert f"- 项目名称：合成项目乙{note}" in (project / "00_项目信息.md").read_text(encoding="utf-8")

    second_values = {**values, "project_name": "合成项目丙"}
    second = build_replacement_plan(project, second_values)
    assert any(issue.code == "AMBIGUOUS_TARGET" and issue.field == "project_name" for issue in second.issues)
    with pytest.raises(PlanBlockedError):
        apply_replacement_plan(second)
    assert f"- 项目名称：合成项目乙{note}" in (project / "00_项目信息.md").read_text(encoding="utf-8")


def test_stale_card_status_declaration_is_replaced_as_whole_unique_line(tmp_path: Path) -> None:
    stale = "> 【待补项】合成项目字段与进点日尚未提供，暂以〔待补〕标注。"
    ordinary = "> 说明：【待补项】仅为格式示例，保留这一解释性文字，不是过期状态声明。"
    project = make_project(
        tmp_path,
        f"# 项目卡 TEST-001\n\n{stale}\n{ordinary}\n\n"
        "- 项目名称：合成项目甲\n- 被审计单位：合成单位甲\n",
    )
    plan = build_replacement_plan(project, {"project_name": "合成项目甲", "audited_unit": "合成单位甲"})
    assert plan.ok, [str(issue) for issue in plan.issues]
    apply_replacement_plan(plan)
    text = (project / "00_项目信息.md").read_text(encoding="utf-8")
    assert stale not in text
    assert f"> {DRILL_STATUS_DECLARATION}" in text
    assert ordinary in text
    after_scan = scan_preparation_acceptance(project)
    assert not any(issue.file == "00_项目信息.md" for issue in after_scan.issues)

    replan = build_replacement_plan(project, {"project_name": "合成项目甲", "audited_unit": "合成单位甲"})
    assert replan.ok, [str(issue) for issue in replan.issues]
    assert not any(item.target.startswith("card:status") for file_plan in replan.files for item in file_plan.replacements)


def test_duplicate_stale_card_status_declaration_blocks(tmp_path: Path) -> None:
    stale = "> 【待补项】合成字段尚未提供。"
    project = make_project(
        tmp_path,
        f"{stale}\n\n{stale}\n\n- 项目名称：合成项目甲\n- 被审计单位：合成单位甲\n",
    )
    original = (project / "00_项目信息.md").read_bytes()
    plan = build_replacement_plan(project, {"project_name": "合成项目甲", "audited_unit": "合成单位甲"})
    duplicate = [issue for issue in plan.issues if issue.code == "AMBIGUOUS_TARGET" and issue.field == "drill_status_declaration"]
    assert duplicate and duplicate[0].line == 3
    with pytest.raises(PlanBlockedError):
        apply_replacement_plan(plan)
    assert (project / "00_项目信息.md").read_bytes() == original


def test_preparation_acceptance_scans_six_documents_and_exact_whitelist(tmp_path: Path) -> None:
    project = make_project(
        tmp_path,
        "> 【待补项】合成状态尚未提供。\n- 项目名称：合成项目甲\n- 被审计单位：合成单位甲\n",
    )
    legal_line = "> 法定说明示例：〔待补：条款〕仅为引用格式示例。"
    write(project / "02_准备" / "审计事项参照表.md", legal_line)
    write(project / "02_准备" / "审计实施方案.md", "正文〔待补：未登记事项〕。\n")
    write(project / "02_准备" / "审计通知书.md", "尚无占位。\n")
    write(project / "02_准备" / "提供资料通知书.md", "尚无占位。\n")
    write(project / "02_准备" / "资料交接台账.md", "尚无占位。\n")
    write(project / "02_准备" / "被审计单位承诺书.md", "尚无占位。\n")

    report = scan_preparation_acceptance(project)
    assert report.scanned_files == [
        "02_准备/审计事项参照表.md",
        "02_准备/审计实施方案.md",
        "02_准备/审计通知书.md",
        "02_准备/提供资料通知书.md",
        "02_准备/资料交接台账.md",
        "02_准备/被审计单位承诺书.md",
    ]
    assert not report.ok
    assert {issue.file for issue in report.issues} == {
        "00_项目信息.md", "02_准备/审计实施方案.md", "02_准备/审计事项参照表.md",
    }

    whitelist = [{
        "file": "02_准备/审计事项参照表.md",
        "line_text": legal_line,
        "token": "〔待补：条款〕",
        "reason": "合成法定说明示例",
    }]
    accepted = scan_preparation_acceptance(project, whitelist=whitelist)
    assert accepted.ok is False  # 状态声明与未知正文仍在
    assert not any(issue.file == "02_准备/审计事项参照表.md" for issue in accepted.issues)
    assert len(accepted.whitelisted) == 1
    assert accepted.to_dict()["whitelisted"][0]["reason"] == "合成法定说明示例"

    wrong_line = [{**whitelist[0], "line_text": "> 另一行"}]
    rejected = scan_preparation_acceptance(project, whitelist=wrong_line)
    assert any(issue.file == "02_准备/审计事项参照表.md" for issue in rejected.issues)


def test_notice_front_matter_is_targeted_and_unknown_metadata_preserved(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    notice = write(
        project / "02_准备" / "审计通知书.md",
        "---\n"
        "文书类型: 审计通知书\n"
        "发文机关: 〔待补：审计机关全称〕\n"
        "发文字号: 〔待补：审**通〔20**〕**号〕\n"
        "主送单位: 〔待补：被审计单位全称〕\n"
        "落款单位: 〔待补：审计机关全称〕\n"
        "成文日期: 〔待补：YYYY-MM-DD〕\n"
        "送达日期: 〔待补：YYYY-MM-DD〕\n"
        "抄送: 〔待补：抄送单位；无则删除本行〕\n"
        "印发日期: 〔待补：YYYY-MM-DD〕\n"
        "未知元数据: 保留原值\n"
        "---\n\n"
        "# 〔待补：审计机关全称〕关于审计〔待补：建设项目名称〕的通知\n\n"
        "根据《中华人民共和国审计法》第〔待补：条款〕条的规定，"
        "〔待补：审计机关全称〕派出审计组，自〔待补：进点日〕起，"
        "对你单位〔待补：建设项目名称〕进行审计；法定保留文字不得改写。\n\n"
        "审计组由〔待补：审计项目实施单位〕人员组成，审计组组长由〔待补〕担任，"
        "副组长由〔待补〕担任，成员包括〔待补：现场负责人〕、〔待补：主审〕、〔待补：成员〕。\n",
    )
    values = all_values(
        audit_org="合成审计机关甲",
        group_leader="合成组长甲",
        deputy_leader="合成副组长甲",
        chief_auditor="合成主审甲",
        site_leader="合成现场负责人甲",
        members="合成成员甲、合成成员乙",
    )
    plan = build_replacement_plan(project, values)
    assert plan.ok, [str(issue) for issue in plan.issues]
    apply_replacement_plan(plan)
    text = notice.read_text(encoding="utf-8")
    assert "发文字号: 合成发文字号" in text
    assert "主送单位: 合成建设单位甲" in text
    assert "成文日期: 2030-03-04" in text
    assert "送达日期: 2030-03-04" in text
    assert "送达状态: 模拟计划、未实际送达" in text
    assert "印发日期: 2030-03-04" in text
    assert "抄送:" not in text
    assert "未知元数据: 保留原值" in text
    assert "第四十二条" in text
    assert "自2030-03-04起" in text
    assert "审计组由合成审计机关甲人员组成" in text
    assert "组长由合成组长甲担任，副组长由合成副组长甲担任" in text
    assert "成员包括合成现场负责人甲、合成主审甲、合成成员" in text
    assert "法定保留文字不得改写" in text
    assert "〔待补" not in text

    replan = build_replacement_plan(project, values)
    assert replan.ok, [str(issue) for issue in replan.issues]


def test_implementation_plan_contextual_placeholders_and_unknown_body_preserved(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    plan_md = project / "02_准备" / "审计实施方案.md"
    lines = [
        "---",
        "文书类型: 审计实施方案",
        "项目名称: 〔待补：建设项目名称〕",
        "编制日期: 2030-01-01",
        "---",
        "〔待补：建设单位全称〕〔待补：建设项目名称〕",
        "经〔待补：批准机构，如中共某某市委审计委员会〕批准，〔待补：审计机关全称〕决定对〔待补：建设项目名称〕审计。",
        "聚焦〔待补：建设项目名称〕。",
        "对象：〔待补：建设单位全称〕实施的〔待补：建设项目名称〕，包括〔待补：标段清单及合同段划分〕。",
        "时间：〔待补：起始年月〕至〔待补：截止年月〕。",
        "由〔待补：牵头科室〕牵头，〔待补：配合科室〕配合；组长为〔待补〕，现场负责人为〔待补〕，主审为〔待补〕。",
        "〔待补：组长〕负责统一组织；设〔待补：N〕个小组。",
        "1. 审计 1 组：〔待补：组长〕任组长，组员为〔待补〕。负责〔待补：对应 SX-001 至 SX-004〕。",
        "2. 审计 2 组：〔待补：组长〕任组长，组员为〔待补〕。负责〔待补：对应 SX-005 至 SX-009〕。",
        "3. 审计 3 组：〔待补：组长〕任组长，组员为〔待补〕。负责〔待补：对应 SX-010 至 SX-012〕。",
        "审计结束后，由〔待补〕编制底稿，授权〔待补〕复核。",
        "1. 审前调查阶段：〔待补：年月〕。",
        "2. 审计实施阶段：〔待补：年月〕。",
        "3. 拟定审计报告阶段：〔待补：年月〕形成初稿；〔待补：年月〕形成正式报告。",
        "保留段落：未知正文和法定文字不得改写。",
    ]
    write(plan_md, "\n".join(lines) + "\n")

    values = all_values(
        approval_authority="合成批准机构甲",
        audit_org="合成审计机关甲",
        section_scope="合成 DL-01 标段",
        audit_period="2030-01 至 2030-11",
        lead_department="合成牵头科",
        supporting_department="合成配合科",
        group_leader="合成组长甲",
        site_leader="合成现场负责人甲",
        chief_auditor="合成主审甲",
        deputy_leader="合成副组长甲",
        group_one_members="合成成员甲",
        group_two_members="合成成员乙",
        group_three_members="合成主审甲",
        group_one_scope="合成事项一至四",
        group_two_scope="合成事项五至九",
        group_three_scope="合成事项十至十二",
        workpaper_preparer="合成主审甲",
        workpaper_reviewer="合成组长甲",
        group_count=3,
        survey_period="2030-02-01 至 2030-02-20",
        fieldwork_period="2030-03-04 至 2030-04-05",
        report_period="2030-04-06 至 2030-04-20",
        report_plan_date="2030-04-21",
    )
    plan = build_replacement_plan(project, values)
    assert plan.ok, [f"{issue.file}:{issue.line} {issue.token} {issue.message}" for issue in plan.issues]
    body_count = sum(
        item.count
        for file_plan in plan.files
        for item in file_plan.replacements
        if item.target.startswith("body:")
    )
    assert body_count == 33

    apply_replacement_plan(plan)
    text = plan_md.read_text(encoding="utf-8")
    assert "起始年月" not in text
    assert "〔待补" not in text
    assert "组长为合成组长甲，现场负责人为合成现场负责人甲，主审为合成主审甲" in text
    assert "审计 2 组：合成副组长甲任组长，组员为合成成员乙" in text
    assert "审计 3 组：合成现场负责人甲任组长，组员为合成主审甲" in text
    assert "由合成主审甲编制底稿，授权合成组长甲复核" in text
    assert "2030-01至2030-11" in text
    assert "保留段落：未知正文和法定文字不得改写。" in text

    replan = build_replacement_plan(project, values)
    assert replan.ok, [str(issue) for issue in replan.issues]
    assert replan.total_occurrences == 0

    # 真实联合句“由牵头科牵头，配合科配合”必须分别恢复，不能把牵头科读成配合科。
    from app.workbench_case.preparation_values import locate_field

    known = {"audited_unit": values["audited_unit"], "project_name": values["project_name"]}
    lead_locations = locate_field(project, field_registry.FIELD_BY_KEY["lead_department"], known_values=known)
    support_locations = locate_field(project, field_registry.FIELD_BY_KEY["supporting_department"], known_values=known)
    assert [item.value for item in lead_locations if item.kind == "body"] == ["合成牵头科"]
    assert [item.value for item in support_locations if item.kind == "body"] == ["合成配合科"]


def test_data_notice_handover_and_commitment_placeholders(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    data_notice = write(
        project / "02_准备" / "提供资料通知书.md",
        "---\n项目名称: 〔待补：建设项目名称〕\n交付时限: 进点后〔待补〕日内\n保留键: 保留\n---\n"
        "〔待补：建设单位全称〕〔待补：建设项目名称〕\n"
        "请于〔待补：YYYYMMDD〕前补齐。\n",
    )
    handover = write(
        project / "02_准备" / "资料交接台账.md",
        "---\n项目名称: 〔待补：建设项目名称〕\n编制日期: 2030-01-02\n---\n"
        "| 项目所属区域 | 〔待补〕 |\n"
        "| 项目名称 | 〔待补：建设项目名称〕 |\n"
        "| 建设单位 | 〔待补：建设单位全称〕 |\n"
        "| 资料接收截止日 | 〔待补：YYYYMMDD〕 |\n"
        "| 资料接收人 | 〔待补〕 |\n"
        "| 完整类别 | 部分完整 | 缺失类别 | 覆盖率 | 完成率 | 高优先级缺失 |\n"
        "|---|---|---|---|---|---|\n"
        "| 〔待填〕 | 〔待填〕 | 〔待填〕 | 〔待填〕% | 〔待填〕% | 〔待填〕 |\n",
    )
    commitment = write(
        project / "02_准备" / "被审计单位承诺书.md",
        "---\n文书类型: 被审计单位承诺书\n"
        "单位负责人（签字）: 〔待补：签字人〕\n"
        "单位（盖章）: 〔待补：盖章〕\n---\n"
        "致：〔待补：审计机关全称〕\n"
        "〔待补：建设单位全称〕承诺。\n"
        "单位负责人（签字）：保留的正文签署说明\n单位（盖章）：保留的正文盖章说明\n",
    )

    values = all_values(
        region="合成演练区",
        material_receiver="合成接收人甲",
        material_due_date="2030-03-20",
        commitment_sign_date="2030-03-05",
        audit_org="合成审计机关甲",
        received_complete_count=0,
        partial_count=0,
        missing_count=12,
        coverage_rate=0,
        completion_rate=0,
        high_priority_missing_count=10,
    )
    plan = build_replacement_plan(project, values)
    assert plan.ok, [f"{issue.file}:{issue.line} {issue.token}" for issue in plan.issues]
    apply_replacement_plan(plan)

    notice_text = data_notice.read_text(encoding="utf-8")
    assert "交付时限: 2030-03-20" in notice_text
    assert "请于2030-03-20前补齐" in notice_text
    assert "保留键: 保留" in notice_text

    handover_text = handover.read_text(encoding="utf-8")
    assert "编制日期: 2030-03-04" in handover_text
    assert "| 项目所属区域 | 合成演练区 |" in handover_text
    assert "| 资料接收人 | 合成接收人甲 |" in handover_text
    assert "| 0 | 0 | 12 | 0% | 0% | 10 |" in handover_text

    commitment_text = commitment.read_text(encoding="utf-8")
    assert "单位负责人（签字）: 演练单位负责人（模拟签字）" in commitment_text
    assert "单位（盖章）: 演练单位公章位置（模拟）" in commitment_text
    assert "模拟签署日期: 2030-03-05" in commitment_text
    assert "致：合成审计机关甲" in commitment_text
    assert "单位负责人（签字）：保留的正文签署说明" in commitment_text
    assert "单位（盖章）：保留的正文盖章说明" in commitment_text
    assert "模拟签署日期: 2030-03-05" in commitment_text
    assert not re.search(r"(?m)^签署日期\s*:", commitment_text)


def test_notice_cc_nonempty_replaces_scalar_and_empty_deletes_only_cc_line(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    notice = write(
        project / "02_准备" / "审计通知书.md",
        "---\n文书类型: 审计通知书\n发文机关: 旧合成机关\n发文字号: 旧合成文号\n"
        "主送单位: 旧合成单位\n落款单位: 旧合成机关\n成文日期: 2030-01-01\n"
        "送达日期: 2030-01-01\n抄送: 〔待补：抄送单位；无则删除本行〕\n"
        "印发日期: 2030-01-02\n---\n"
        "根据《中华人民共和国审计法》第〔待补：条款〕条规定。法定正文保留。\n",
    )
    values = {"notice_cc": "合成抄送单位甲", "audited_unit": "合成单位甲"}
    plan = build_replacement_plan(project, values)
    assert plan.ok, [str(issue) for issue in plan.issues]
    apply_replacement_plan(plan)
    text = notice.read_text(encoding="utf-8")
    assert "抄送: 合成抄送单位甲" in text
    assert "印发日期: 2030-01-02" in text

    empty_plan = build_replacement_plan(
        project, {"notice_cc": "", "audited_unit": "合成单位甲"},
    )
    assert empty_plan.ok, [str(issue) for issue in empty_plan.issues]
    apply_replacement_plan(empty_plan)
    deleted = notice.read_text(encoding="utf-8")
    assert "抄送" not in deleted
    assert "印发日期: 2030-01-02" in deleted
    assert "法定正文保留。" in deleted


def test_drill_signature_defaults_only_fill_placeholders_not_existing_people(tmp_path: Path) -> None:
    project = make_project(
        tmp_path,
        "- 项目名称：合成项目甲\n- 被审计单位：合成单位甲\n",
    )
    commitment = write(
        project / "02_准备" / "被审计单位承诺书.md",
        "---\n文书类型: 被审计单位承诺书\n"
        "单位负责人（签字）: 既有合成负责人\n"
        "单位（盖章）: 既有合成印章位置\n---\n正文保留。\n",
    )
    plan = build_replacement_plan(project, {"project_name": "合成项目甲", "audited_unit": "合成单位甲"})
    assert plan.ok, [str(issue) for issue in plan.issues]
    apply_replacement_plan(plan)
    text = commitment.read_text(encoding="utf-8")
    assert "单位负责人（签字）: 既有合成负责人" in text
    assert "单位（盖章）: 既有合成印章位置" in text
    assert "演练单位负责人" not in text
    assert "演练单位公章" not in text


def test_notice_missing_personnel_line_blocks_instead_of_guessing(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    write(
        project / "02_准备" / "审计通知书.md",
        "---\n文书类型: 审计通知书\n---\n通知正文没有人员行。\n",
    )
    plan = build_replacement_plan(project, all_values())
    missing = [issue for issue in plan.issues if issue.code == "MISSING_TARGET"]
    assert any(issue.field == "group_leader" and "审计组由" in issue.message for issue in missing)


def test_notice_missing_unique_personnel_anchor_blocks_without_guessing(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    original = (
        "---\n文书类型: 审计通知书\n---\n"
        "审计组由〔待补：审计项目实施单位〕人员组成，"
        "组长由〔待补〕担任，副组长由〔待补〕担任，"
        "成员包括〔待补：现场负责人〕、〔待补：主审〕、〔待补：成员〕。\n"
    )
    notice = write(project / "02_准备" / "审计通知书.md", original)
    values = all_values()
    values.pop("site_leader")
    plan = build_replacement_plan(project, values)
    missing = [issue for issue in plan.issues if issue.field == "site_leader"]
    assert missing and missing[0].code == "MISSING_VALUE"
    assert any(issue.code == "MISSING_VALUE" and issue.field == "site_leader" for issue in plan.issues)

    with pytest.raises(PlanBlockedError):
        apply_replacement_plan(plan)
    assert notice.read_text(encoding="utf-8") == original


def test_specified_missing_status_and_simulated_date_keys_are_added_but_other_fm_keys_are_not(tmp_path: Path) -> None:
    project = make_project(
        tmp_path,
        "- 项目名称：合成项目甲\n- 被审计单位：合成单位甲\n",
    )
    notice = write(
        project / "02_准备" / "审计通知书.md",
        "---\n文书类型: 审计通知书\n主送单位: 合成单位甲\n---\n"
        "根据《中华人民共和国审计法》第〔待补：条款〕条。\n",
    )
    commitment = write(
        project / "02_准备" / "被审计单位承诺书.md",
        "---\n文书类型: 被审计单位承诺书\n"
        "单位负责人（签字）: 已有模拟签字\n单位（盖章）: 已有模拟盖章\n---\n正文。\n",
    )
    values = {
        "project_name": "合成项目甲",
        "audited_unit": "合成单位甲",
        "notice_delivery_status": "模拟计划、未实际送达",
        "commitment_sign_date": "2030-03-05",
    }
    plan = build_replacement_plan(project, values)
    # 其他已提交字段没有目标，但本用例只提交上述字段；因此应无额外缺键阻断。
    assert plan.ok, [str(issue) for issue in plan.issues]
    apply_replacement_plan(plan)
    notice_text = notice.read_text(encoding="utf-8")
    commitment_text = commitment.read_text(encoding="utf-8")
    assert "送达状态: 模拟计划、未实际送达" in notice_text
    assert "模拟签署日期: 2030-03-05" in commitment_text
    assert "项目名称:" not in notice_text
    assert "项目名称:" not in commitment_text

    replan = build_replacement_plan(project, values)
    assert replan.ok, [str(issue) for issue in replan.issues]
    assert replan.total_occurrences == 0
    assert all(item.planned_bytes == item.original_bytes for item in replan.files)

    # 未获准新增的 FM 键仍然阻断，而不是自动插入。
    implementation = write(
        project / "02_准备" / "审计实施方案.md",
        "---\n文书类型: 审计实施方案\n---\n正文。\n",
    )
    blocked = build_replacement_plan(
        project,
        {**values, "plan_compile_date": "2030-03-04"},
    )
    assert any(issue.code == "MISSING_TARGET" and issue.field == "plan_compile_date" for issue in blocked.issues)
    assert implementation.read_text(encoding="utf-8") == "---\n文书类型: 审计实施方案\n---\n正文。\n"


def test_optional_simulated_fm_additions_respect_default_empty_and_missing_yaml_block(tmp_path: Path) -> None:
    project = make_project(
        tmp_path,
        "- 项目名称：合成项目甲\n- 被审计单位：合成单位甲\n",
    )
    write(
        project / "02_准备" / "审计通知书.md",
        "---\n文书类型: 审计通知书\n主送单位: 合成单位甲\n---\n"
        "根据《中华人民共和国审计法》第〔待补：条款〕条。\n",
    )
    commitment = write(
        project / "02_准备" / "被审计单位承诺书.md",
        "---\n文书类型: 被审计单位承诺书\n"
        "单位负责人（签字）: 已有模拟签字\n单位（盖章）: 已有模拟盖章\n---\n正文。\n",
    )
    values = {"project_name": "合成项目甲", "audited_unit": "合成单位甲"}
    # 通知书状态有固定演练默认值；承诺书日期无值时不得编造。
    plan = build_replacement_plan(project, values)
    assert plan.ok, [str(issue) for issue in plan.issues]
    status_add = [
        item for file_plan in plan.files for item in file_plan.replacements
        if item.field == "notice_delivery_status" and item.target.endswith(":create")
    ]
    assert len(status_add) == 1
    assert not any(
        item.field == "commitment_sign_date"
        for file_plan in plan.files for item in file_plan.replacements
    )

    no_yaml = write(
        project / "02_准备" / "审计通知书.md",
        "# 无 front-matter 的合成通知书\n",
    )
    blocked = build_replacement_plan(project, values)
    assert any(
        issue.code == "MISSING_TARGET" and issue.field == "notice_delivery_status"
        for issue in blocked.issues
    )
    assert no_yaml.read_text(encoding="utf-8") == "# 无 front-matter 的合成通知书\n"
    assert commitment.read_text(encoding="utf-8").startswith("---\n")


def test_unknown_and_ambiguous_placeholders_report_location_and_block_every_write(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    target = write(
        project / "02_准备" / "审计实施方案.md",
        "---\n项目名称: 合成项目甲\n---\n"
        "已知〔待补：建设项目名称〕\n"
        "未知〔待补：未登记事项〕\n"
        "裸日期 YYYYMMDD\n",
    )
    other = write(project / "02_准备" / "提供资料通知书.md", "保持不变\n")
    plan = build_replacement_plan(project, all_values())
    assert not plan.ok
    codes = {issue.code for issue in plan.issues}
    assert "UNKNOWN_PLACEHOLDER" in codes
    unknown = [issue for issue in plan.issues if "未登记事项" in issue.token][0]
    assert unknown.file == "02_准备/审计实施方案.md"
    assert unknown.line == 5
    assert unknown.column > 0
    assert plan.to_dict()["unresolved"]
    report = plan.format_report()
    assert "未解决" in report
    assert "02_准备/审计实施方案.md" in report
    assert "UNKNOWN_PLACEHOLDER" in report
    assert "〔待补：未登记事项〕" in report
    json.dumps(plan.to_dict(), ensure_ascii=False)

    original = target.read_bytes()
    other_before = other.read_bytes()
    with pytest.raises(PlanBlockedError):
        apply_replacement_plan(plan)
    assert target.read_bytes() == original
    assert other.read_bytes() == other_before


def test_missing_value_is_unresolved_not_guessed(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    write(
        project / "02_准备" / "提供资料通知书.md",
        "请于〔待补：YYYYMMDD〕前提供。\n",
    )
    plan = build_replacement_plan(
        project, {"project_name": "合成项目甲", "audited_unit": "合成建设单位甲"},
    )
    missing = [issue for issue in plan.issues if issue.code == "MISSING_VALUE"]
    assert missing and missing[0].field == "material_due_date"
    assert "YYYYMMDD" in missing[0].token


def test_missing_contextual_occurrence_is_reported_instead_of_silently_skipped(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    write(
        project / "02_准备" / "审计实施方案.md",
        "组长为〔待补〕。\n",
    )
    plan = build_replacement_plan(project, all_values())
    target_missing = [
        issue for issue in plan.issues
        if issue.code == "MISSING_TARGET" and issue.field == "chief_auditor"
    ]
    assert target_missing, [str(issue) for issue in plan.issues]
    assert "第 3 个" in target_missing[0].message


def test_apply_detects_external_change_before_writing(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    card = project / "00_项目信息.md"
    plan = build_replacement_plan(
        project, {"project_name": "合成新项目", "audited_unit": "合成建设单位甲"},
    )
    with card.open("a", encoding="utf-8") as handle:
        handle.write("\n> 外部新增说明，不得覆盖。\n")
    with pytest.raises(FileChangedError, match="00_项目信息.md"):
        apply_replacement_plan(plan)
    assert "外部新增说明，不得覆盖" in card.read_text(encoding="utf-8")


def test_apply_never_writes_project_ledger_csv(tmp_path: Path) -> None:
    root = tmp_path
    project = make_project(root)
    ledger_path = root / "_系统" / "项目台账.csv"
    row = dict.fromkeys(lib.PROJECT_HEADER, "")
    row.update({"项目编号": "TEST-001", "项目名称": "旧合成项目", "被审计单位": "旧合成单位"})
    lib.write_csv(ledger_path, [row], lib.PROJECT_HEADER)
    before = ledger_path.read_bytes()

    plan = build_replacement_plan(
        project,
        {"project_name": "合成项目甲", "audited_unit": "合成建设单位甲"},
    )
    apply_replacement_plan(plan)
    assert ledger_path.read_bytes() == before
    assert all(not item.file.endswith("项目台账.csv") for file_plan in plan.files for item in file_plan.replacements)


def test_unknown_placeholder_inside_known_card_value_is_not_erased(tmp_path: Path) -> None:
    card = (
        "# 项目卡 TEST-001\n\n"
        "- 项目名称：〔待补：建设项目名称〕；另有〔待补：未知附加项〕\n"
    )
    project = make_project(tmp_path, card)
    plan = build_replacement_plan(project, {"project_name": "合成项目甲"})
    unknown = [issue for issue in plan.issues if issue.code == "UNKNOWN_PLACEHOLDER"]
    assert len(unknown) == 1
    assert "未知附加项" in unknown[0].token
    with pytest.raises(PlanBlockedError):
        apply_replacement_plan(plan)


def test_missing_known_value_does_not_hide_unknown_placeholder_in_same_scalar(tmp_path: Path) -> None:
    card = (
        "- 项目名称：〔待补：建设项目名称〕；〔待补：未知附加项〕\n"
        "- 被审计单位：合成单位\n"
    )
    project = make_project(tmp_path, card)
    plan = build_replacement_plan(project, {"audited_unit": "合成单位"})
    assert any(issue.code == "MISSING_VALUE" and issue.field == "project_name" for issue in plan.issues)
    unknown = [issue for issue in plan.issues if issue.code == "UNKNOWN_PLACEHOLDER"]
    assert len(unknown) == 1 and "未知附加项" in unknown[0].token


def test_crlf_and_bom_file_with_no_actual_edit_is_reported_unchanged(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    card = project / "00_项目信息.md"
    original = card.read_text(encoding="utf-8").replace("\n", "\r\n").encode("utf-8")
    original = b"\xef\xbb\xbf" + original
    # 先把合成单位改成与提交值一致，本用例只验证 CRLF+BOM 下“无实际修改”。
    card.write_bytes(original.replace("〔待补：建设单位全称〕".encode(), "旧合成单位".encode()))
    plan = build_replacement_plan(
        project, {"project_name": "旧合成项目", "audited_unit": "旧合成单位"},
    )
    assert plan.ok, [str(issue) for issue in plan.issues]
    result = apply_replacement_plan(plan)
    assert result.changed_files == []
    assert "00_项目信息.md" in result.unchanged_files
    assert card.read_bytes().startswith(b"\xef\xbb\xbf# ")  # 原 BOM 保留
    assert card.read_bytes() == original.replace(
        "〔待补：建设单位全称〕".encode(), "旧合成单位".encode(),
    )
    assert b"\r\n" in card.read_bytes()


def test_invalid_scalar_type_is_rejected_with_field_name(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="entry_date"):
        build_replacement_plan(make_project(tmp_path), {"entry_date": "2030/03/04"})
    with pytest.raises(ValueError, match="project_name"):
        build_replacement_plan(make_project(tmp_path), {"project_name": "合成\n换行"})
