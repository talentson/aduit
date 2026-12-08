"""准备字段的恢复与已填正文定位。

项目卡、front-matter 和表格复用集中字段定义；长正文只处理可唯一识别的
目标。无法恢复时返回空值和问题，绝不凭短数字或全局名称猜测。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .fields import (
    DOCUMENT_PATHS,
    FIELD_SPECS,
    FieldSpec,
)
from .markdown import (
    _cell_spans,
    _front_matter_bounds,
    _parse_card,
    _parse_front_matter,
    _table_data_cell,
    _table_row,
)

CARD_PATH = "00_项目信息.md"
PROJECT_LEDGER_HASH = "_系统/项目台账.csv"
ITEM_LEDGER_HASH = "_系统/事项清单.csv"
LEDGER_HASH_PATHS = (PROJECT_LEDGER_HASH, ITEM_LEDGER_HASH)
PREPARATION_HASH_PATHS = (CARD_PATH, *DOCUMENT_PATHS.values(), *LEDGER_HASH_PATHS)


def hash_source(project_dir: Path, relative: str) -> Path:
    """把稳定的逻辑哈希键解析到真实文件；不接受调用方拼接任意路径。"""
    if relative == PROJECT_LEDGER_HASH:
        return project_dir.parent / "_系统" / "项目台账.csv"
    if relative == ITEM_LEDGER_HASH:
        return project_dir / "事项清单.csv"
    if relative in {CARD_PATH, *DOCUMENT_PATHS.values()}:
        return project_dir / relative
    raise KeyError(relative)

# 正文长句的唯一锚点和值边界。pattern 必须含 value 命名组。
BODY_PATTERNS: dict[str, dict[str, str]] = {
    "approval_authority": {
        "implementation_plan": r"经(?P<value>[^，。\n]+)批准",
    },
    "audit_org": {
        "implementation_plan": r"(?P<value>[^，。\n]+)决定对",
        "audit_notice": r"(?P<value>[^，。\n]+)派出审计组",
        "commitment": r"^(?:审计机关|单位)[:：]\s*(?P<value>[^\n]+)$",
    },
    "section_scope": {
        "implementation_plan": r"包括(?P<value>[^。\n]+)。延伸审计",
    },
    "project_name_after_unit": {
        "audit_notice": r"对你单位(?P<value>[^\n]+?)进行审计",
    },
    "project_name_plan_decision": {
        "implementation_plan": r"决定对(?P<value>[^，。\n]+)建设项目工程管理情况进行审计",
    },
    "project_name_plan_object": {
        "implementation_plan": r"作为项目法人组织实施的(?P<value>[^，。\n]+)全部标段",
    },
    "audited_unit_plan_object": {
        "implementation_plan": r"项目对象：(?P<value>[^，。\n]+)作为项目法人",
    },
    "project_name_notice": {
        "audit_notice": r"关于审计(?P<value>[^\n]+?)的通知",
    },
    "audited_unit_notice": {
        "audit_notice": r"对你单位(?P<value>[^\n]+?)进行审计",
    },
    "combined_header_project": {
        "implementation_plan": r"^__AUDITED_UNIT__(?P<value>.+)$",
        "data_notice": r"^__AUDITED_UNIT__(?P<value>.+)$",
    },
    "combined_header_unit": {
        "implementation_plan": r"^(?P<value>.+?)__PROJECT_NAME__$",
        "data_notice": r"^(?P<value>.+?)__PROJECT_NAME__$",
    },
    "lead_department": {
        "implementation_plan": r"(?:本次审计)?由(?P<value>[^，。\n]+)牵头",
    },
    "supporting_department": {
        # 已填句为“本次审计由牵头科牵头，配合科配合”，不能从第一个“由”跨逗号匹配。
        "implementation_plan": r"(?:本次审计由[^，。\n]+牵头，\s*)?由?(?P<value>[^，。\n]+)配合",
    },
    "group_leader": {
        "implementation_plan": r"组长为(?P<value>[^，。\n]+)，现场负责人",
    },
    "chief_auditor": {
        "implementation_plan": r"主审为(?P<value>[^，。\n。]+)",
    },
    "site_leader": {
        "implementation_plan": r"现场负责人为(?P<value>[^，。\n]+)，主审",
    },
    "deputy_leader": {
        "implementation_plan": r"审计\s*2\s*组：(?P<value>[^，。\n]+)任组长",
    },
    "group_count": {
        "implementation_plan": r"审计组设(?P<value>\d+)个审计小组",
    },
    "group_one_members": {
        "implementation_plan": r"审计\s*1\s*组：[^\n]*?组员为(?P<value>[^。\n]+)。",
    },
    "group_two_members": {
        "implementation_plan": r"审计\s*2\s*组：[^\n]*?组员为(?P<value>[^。\n]+)。",
    },
    "group_three_members": {
        "implementation_plan": r"审计\s*3\s*组：[^\n]*?组员为(?P<value>[^。\n]+)。",
    },
    "group_one_scope": {
        "implementation_plan": r"审计\s*1\s*组：[^\n]*?负责(?P<value>SX-\d+\s*至\s*SX-\d+)",
    },
    "group_two_scope": {
        "implementation_plan": r"审计\s*2\s*组：[^\n]*?负责(?P<value>SX-\d+\s*至\s*SX-\d+)",
    },
    "group_three_scope": {
        "implementation_plan": r"审计\s*3\s*组：[^\n]*?负责(?P<value>SX-\d+\s*至\s*SX-\d+)",
    },
    "workpaper_preparer": {
        "implementation_plan": r"由(?P<value>[^，。\n]+)负责编制审计工作底稿",
    },
    "workpaper_reviewer": {
        "implementation_plan": r"授权(?P<value>[^，。\n]+)审核签署审计工作底稿",
    },
    "survey_period": {
        "implementation_plan": r"审前调查阶段：(?P<value>\d{4}-\d{2}-\d{2}\s*至\s*\d{4}-\d{2}-\d{2})",
    },
    "fieldwork_period": {
        "implementation_plan": r"审计实施阶段：(?P<value>\d{4}-\d{2}-\d{2}\s*至\s*\d{4}-\d{2}-\d{2})",
    },
    "report_period": {
        "implementation_plan": r"拟定审计报告阶段：(?P<value>\d{4}-\d{2}-\d{2}\s*至\s*\d{4}-\d{2}-\d{2})",
    },
    "report_plan_date": {
        "implementation_plan": r"；(?P<value>\d{4}-\d{2}-\d{2})形成正式审计报告",
    },
    "entry_date": {
        "audit_notice": r"自(?P<value>\d{4}-\d{2}-\d{2})起",
    },
    "project_name": {
        "audit_notice": r"关于审计(?P<value>[^\n]+?)的通知",
    },
    "audited_unit": {
        "audit_notice": r"对你单位(?P<value>[^\n]+?)进行审计",
    },
    "material_due_date": {
        "data_notice": r"于(?P<value>\d{4}-\d{2}-\d{2})前",
    },
}

ANCHOR_PATTERNS: dict[str, str] = {
    "group_one_members": "审计 1 组",
    "group_two_members": "审计 2 组",
    "group_three_members": "审计 3 组",
    "group_one_scope": "审计 1 组",
    "group_two_scope": "审计 2 组",
    "group_three_scope": "审计 3 组",
    "survey_period": "审前调查阶段",
    "fieldwork_period": "审计实施阶段",
    "report_period": "拟定审计报告阶段",
    "report_plan_date": "拟定审计报告阶段",
    "workpaper_preparer": "审计结束后",
    "workpaper_reviewer": "审计结束后",
    "chief_auditor": "组长为",
    "site_leader": "组长为",
    "group_leader": "组长为",
}


@dataclass
class LocatedValue:
    value: str
    kind: str
    location: str
    line_index: int | None = None
    start: int | None = None
    end: int | None = None


def read_document(project_dir: Path, relative: str) -> tuple[list[str], str]:
    path = project_dir / relative
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    return text.splitlines(), "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"


def _clean(value: str, spec: FieldSpec | None = None) -> str:
    cleaned = value.strip().strip("*").strip()
    if spec and spec.value_type == "percent":
        cleaned = cleaned.removesuffix("%")
    return cleaned


def _from_scalar(scalar: Any) -> str:
    value = _clean(scalar.value)
    value = re.sub(r"^〔[^〕]*〕$", "", value).strip()
    return "" if "待补" in value or "【待补项】" in value else value


def locate_field(
    project_dir: Path,
    spec: FieldSpec,
    *,
    documents: dict[str, tuple[list[str], str]] | None = None,
    known_values: dict[str, str] | None = None,
) -> list[LocatedValue]:
    """返回字段所有可明确定位的当前值；调用方决定优先级与歧义。"""
    found: list[LocatedValue] = []
    if spec.card:
        lines, _ = read_document(project_dir, CARD_PATH)
        scalars = _parse_card(lines).get(spec.card.key, [])
        for index, scalar in enumerate(scalars):
            value = _from_scalar(scalar)
            if spec.card.strategy == "network_enum":
                match = re.match(r"^(是|否)", value)
                value = match.group(1) if match else ""
            elif spec.card.strategy == "network_date":
                match = re.search(r"\d{4}-\d{2}-\d{2}", value)
                value = match.group(0) if match else ""
            if value or index == 0:
                found.append(LocatedValue(
                    value, "card", f"{CARD_PATH} · {spec.card.key}",
                    scalar.line_index, scalar.value_start, len(lines[scalar.line_index]),
                ))
    for target in spec.front_matter:
        relative = DOCUMENT_PATHS[target.document]
        if documents and relative in documents:
            lines, _ = documents[relative]
        else:
            lines, _ = read_document(project_dir, relative)
        bounds = _front_matter_bounds(lines)
        scalars = _parse_front_matter(lines, bounds).get(target.key, [])
        for scalar in scalars:
            found.append(LocatedValue(
                _from_scalar(scalar), "front_matter", f"{relative} · {target.key}",
                scalar.line_index, scalar.value_start, len(lines[scalar.line_index]),
            ))
    for target in spec.body:
        relative = DOCUMENT_PATHS[target.document]
        if documents and relative in documents:
            lines, _ = documents[relative]
        else:
            lines, _ = read_document(project_dir, relative)
        if target.row_label:
            try:
                row = _table_row(lines, target.row_label)
            except Exception:
                row = None
            if row is not None:
                cells = _cell_spans(lines[row])
                if len(cells) >= 2:
                    start, end, value = cells[1]
                    # _cell_spans 的边界包含两侧管道/空白；编辑区间只取单元格内容。
                    raw_cell = lines[row][start:end]
                    leading = len(raw_cell) - len(raw_cell.lstrip())
                    trailing = len(raw_cell) - len(raw_cell.rstrip())
                    value_start = start + leading
                    value_end = end - trailing
                    found.append(LocatedValue(
                        _clean(value, spec), "body", f"{relative} · {target.row_label}",
                        row, value_start, value_end,
                    ))
        elif target.table_header:
            cell = _table_data_cell(lines, target.table_header, target.column or "")
            if cell is not None:
                row, start, end = cell
                raw_cell = lines[row][start:end]
                leading = len(raw_cell) - len(raw_cell.lstrip())
                trailing = len(raw_cell) - len(raw_cell.rstrip())
                found.append(LocatedValue(
                    _clean(raw_cell, spec), "body",
                    f"{relative} · {target.column}", row,
                    start + leading, end - trailing,
                ))
        pattern_key = target.read_key or spec.key
        pattern = target.pattern or BODY_PATTERNS.get(pattern_key, {}).get(target.document)
        if pattern and known_values:
            pattern = pattern.replace(
                "__AUDITED_UNIT__", re.escape(known_values.get("audited_unit", "")),
            ).replace(
                "__PROJECT_NAME__", re.escape(known_values.get("project_name", "")),
            )
        if pattern and ("__AUDITED_UNIT__" in pattern or "__PROJECT_NAME__" in pattern):
            pattern = None
        if pattern:
            if target.line_number is not None:
                if target.line_number > len(lines):
                    pattern = None
                text_for_match = lines[target.line_number - 1] if pattern is not None else ""
            else:
                text_for_match = "\n".join(lines)
            flags = re.MULTILINE if "\n" in pattern or pattern.startswith("^") else 0
            matches = list(re.finditer(pattern, text_for_match, flags)) if pattern else []
            if len(matches) == 1:
                match = matches[0]
                start = match.start("value")
                if target.line_number is not None:
                    line_index = target.line_number - 1
                    line_start = 0
                else:
                    line_index = "\n".join(lines).count("\n", 0, start)
                    line_start = "\n".join(lines).rfind("\n", 0, start) + 1
                found.append(LocatedValue(
                    _clean(match.group("value"), spec), "body",
                    f"{relative} · {ANCHOR_PATTERNS.get(spec.key, spec.label)}",
                    line_index, start - line_start, match.end("value") - line_start,
                ))
        elif target.line_number is not None and spec.value_type in {"month", "date", "month_range", "date_range"}:
            # 固定行的起止期间没有命名正则；仅当该行恰有一个可识别日期时恢复，
            # 多个日期仍视为歧义，绝不按位置猜测。
            if 1 <= target.line_number <= len(lines):
                line_index = target.line_number - 1
                text = lines[line_index]
                date_pattern = r"\d{4}-\d{2}(?:-\d{2})?"
                matches = list(re.finditer(date_pattern, text))
                if len(matches) == 1:
                    match = matches[0]
                    found.append(LocatedValue(
                        _clean(match.group(0), spec), "body",
                        f"{relative} · 第{target.line_number}行日期",
                        line_index, match.start(), match.end(),
                    ))
    return found


def preferred_value(spec: FieldSpec, locations: list[LocatedValue]) -> tuple[str, list[str], list[dict]]:
    """台账优先，其次项目卡/元数据，最后唯一正文值。"""
    issues: list[dict] = []
    sources = [f"{item.kind}:{item.location}" for item in locations]
    nonempty = [item for item in locations if item.value]
    if nonempty:
        # 同一标量在多个位置重复出现时，正文只作补充；不要求所有副本逐字一致，
        # 保存计划会对已映射位置执行相同更新。
        return nonempty[0].value, sources, issues
    if spec.default_value is not None:
        return spec.default_value, sources, issues
    body = [item for item in locations if item.kind == "body" and item.value]
    if len(body) > 1:
        issues.append({"field": spec.key, "code": "AMBIGUOUS_READ", "message": "正文存在多个无法唯一选择的值"})
    return "", sources, issues


def empty_group_metadata() -> list[dict[str, Any]]:
    groups = [
        ("basic", "项目与审计范围", "项目标识、单位、期间和基本组织信息"),
        ("team", "审计组织与分工", "人员、小组和底稿分工；不代表已复核"),
        ("schedule", "准备与实施日程", "日期和模拟计划；不代表真实送达"),
        ("materials", "资料接收与完整度", "十二类资料统计和接收信息"),
        ("commitment", "承诺与模拟签章", "仅演练位置，不产生真实签署或盖章"),
    ]
    keys = {
        "basic": {"project_code", "project_name", "audited_unit", "region", "audit_type", "audit_period", "approval_date", "section_scope", "initiation_date", "stage", "report_date", "remediation_due_date", "secrecy", "network_authorized", "network_confirmation_date", "approval_authority", "audit_org", "doc_number", "audit_legal_clause"},
        "team": {"group_leader", "deputy_leader", "chief_auditor", "site_leader", "members", "lead_department", "supporting_department", "group_count", "group_one_members", "group_two_members", "group_three_members", "group_one_scope", "group_two_scope", "group_three_scope", "workpaper_preparer", "workpaper_reviewer"},
        "schedule": {"plan_compile_date", "entry_date", "notice_issue_date", "notice_print_date", "notice_plan_delivery_date", "notice_delivery_status", "notice_actual_delivery_date", "notice_cc", "survey_period", "fieldwork_period", "report_period", "report_plan_date", "evidence_feedback_days", "report_feedback_days"},
        "materials": {"material_receiver", "material_due_date", "received_complete_count", "partial_count", "missing_count", "coverage_rate", "completion_rate", "high_priority_missing_count"},
        "commitment": {"commitment_sign_date", "signer", "mark"},
    }
    result = []
    for key, label, description in groups:
        fields = []
        for spec in FIELD_SPECS:
            if spec.key not in keys[key]:
                continue
            readonly = not spec.writable or spec.key in {"stage", "notice_delivery_status"}
            field = {
                "key": spec.key,
                "label": spec.label,
                "value_type": spec.value_type,
                "required": spec.key in REQUIRED_KEYS,
                "readonly": readonly,
            }
            if spec.value_type == "enum":
                from auditengine import lib
                field["options"] = list(lib.ENUMS.get(spec.ledger_column or "", ()))
            if spec.key == "notice_plan_delivery_date":
                field["label"] = "通知书模拟计划送达日（门禁输入，非实际送达）"
            if spec.key == "notice_delivery_status":
                field["label"] = "送达状态（固定：模拟计划、未实际送达）"
            fields.append(field)
        result.append({"key": key, "label": label, "description": description, "fields": fields})
    return result


REQUIRED_KEYS = {
    "project_code", "project_name", "audited_unit", "region", "audit_type", "audit_period",
    "approval_date", "initiation_date", "group_leader", "chief_auditor", "site_leader",
    "audit_org", "plan_compile_date", "entry_date", "notice_issue_date", "notice_print_date",
    "notice_plan_delivery_date", "material_due_date", "commitment_sign_date",
    "received_complete_count", "partial_count", "missing_count", "coverage_rate",
    "completion_rate", "high_priority_missing_count",
}


def validate_cross_fields(values: dict[str, str]) -> list[dict[str, str]]:
    """已批准的跨字段规则；空必填项由调用方按 REQUIRED_KEYS 处理。"""
    from datetime import date

    errors: list[dict[str, str]] = []

    def parse(key: str) -> date | None:
        raw = values.get(key, "")
        if not raw:
            return None
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return None

    def compare(left: str, right: str, message: str) -> None:
        a, b = parse(left), parse(right)
        if a and b and a > b:
            errors.append({"field": left, "code": "DATE_ORDER", "message": message})

    compare("approval_date", "initiation_date", "立项及概算批复日不得晚于审计项目立项日期")
    compare("initiation_date", "plan_compile_date", "审计立项日期不得晚于方案编制日期")
    compare("notice_issue_date", "notice_print_date", "通知书成文日期不得晚于印发日期")
    compare("notice_print_date", "notice_plan_delivery_date", "印发日期不得晚于模拟计划送达日")
    compare("notice_plan_delivery_date", "entry_date", "模拟计划送达日不得晚于进点日；应至少提前3日")
    delivery, entry = parse("notice_plan_delivery_date"), parse("entry_date")
    if delivery and entry and (entry - delivery).days < 3:
        errors.append({"field": "notice_plan_delivery_date", "code": "NOTICE_TOO_LATE", "message": "模拟计划送达日应至少在进点前3日；这只是计划输入，不代表实际送达"})
    survey = values.get("survey_period", "")
    fieldwork = values.get("fieldwork_period", "")
    report = values.get("report_period", "")

    def range_start(raw: str) -> date | None:
        try:
            return date.fromisoformat(raw.split("至")[0].strip())
        except (IndexError, ValueError):
            return None

    def range_end(raw: str) -> date | None:
        try:
            return date.fromisoformat(raw.split("至")[1].strip())
        except (IndexError, ValueError):
            return None

    survey_end, field_start = range_end(survey), range_start(fieldwork)
    field_end, report_start = range_end(fieldwork), range_start(report)
    if survey_end and field_start and survey_end >= field_start:
        errors.append({"field": "fieldwork_period", "code": "DATE_ORDER", "message": "现场实施开始日应晚于审前调查结束日"})
    if field_end and report_start and field_end >= report_start:
        errors.append({"field": "report_period", "code": "DATE_ORDER", "message": "报告征求意见开始日应晚于现场实施结束日"})
    report_plan = parse("report_plan_date")
    if report_plan and report_start and report_plan < report_start:
        errors.append({"field": "report_plan_date", "code": "DATE_ORDER", "message": "正式报告计划完成日不得早于征求意见开始日"})
    report_date, remediation = parse("report_date"), parse("remediation_due_date")
    if report_date and remediation and report_date > remediation:
        errors.append({"field": "remediation_due_date", "code": "DATE_ORDER", "message": "整改到期日不得早于报告日"})

    def integer(key: str) -> int | None:
        try:
            return int(values.get(key, ""))
        except (TypeError, ValueError):
            return None

    complete, partial, missing = integer("received_complete_count"), integer("partial_count"), integer("missing_count")
    if None not in (complete, partial, missing) and complete + partial + missing != 12:  # type: ignore[operator]
        errors.append({"field": "missing_count", "code": "MATERIAL_TOTAL", "message": "完整、部分完整、缺失类别数之和必须为12"})
    if complete is not None and partial is not None:
        expected_coverage = (complete + partial) / 12 * 100
        expected_completion = (complete + partial * 0.5) / 12 * 100
        for key, expected, label in (("coverage_rate", expected_coverage, "覆盖率"), ("completion_rate", expected_completion, "完成率")):
            raw = values.get(key, "").removesuffix("%")
            try:
                actual = float(raw)
            except ValueError:
                continue
            if abs(actual - expected) > 0.011:
                errors.append({"field": key, "code": "RATE_MISMATCH", "message": f"{label}与十二类资料计数不一致，应为 {expected:g}%"})
    high, missing_count = integer("high_priority_missing_count"), missing
    if high is not None and missing_count is not None and high > missing_count:
        errors.append({"field": "high_priority_missing_count", "code": "COUNT_MISMATCH", "message": "高优先级缺失类别数不得大于缺失类别总数"})
    return errors
