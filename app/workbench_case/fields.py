"""准备阶段字段的唯一映射来源。

同一个字段可以同时映射到项目卡（Markdown 列表）、项目台账列、文书
front-matter 和正文位置。本模块只描述“在哪里、以什么格式更新”，不写
项目台账 CSV；台账写入必须由 Task 3 调用 ``auditengine.ledger`` 的既有入口。
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from auditengine import lib

ValueType = Literal[
    "text", "date", "month", "date_range", "month_range", "integer", "percent", "enum"
]
CardStrategy = Literal["scalar", "network_enum", "network_date"]


@dataclass(frozen=True)
class CardTarget:
    key: str
    strategy: CardStrategy = "scalar"


@dataclass(frozen=True)
class FrontMatterTarget:
    document: str
    key: str
    # 仅用于“抄送：…；无则删除本行”这类整行可删的专用元数据。
    # 若同一行还有其他未登记占位，则不得删除。
    delete_when_empty: bool = False
    # 仅限平台演练语义、真实模板原本没有的两个键；其他缺失键仍阻断。
    create_if_missing: bool = False


@dataclass(frozen=True)
class BodyTarget:
    """正文位置。

    - 无 line/row/table：替换该字段的指定 alias 在文中的全部出现；
    - line_contains + occurrence：在唯一锚点行中按 alias 出现次序定位；
    - row_label：定位 Markdown 表格首列等于 row_label 的“内容”单元格；
    - table_header + column：定位表头后的第一条数据行的指定列。
    """

    document: str
    alias: int = 0
    line_contains: str | None = None
    # 可选：要求目标行包含另一结构锚点，用于区分同占位的多个段落。
    exclude_line_contains: str | None = None
    require_line_contains: str | None = None
    # 模板中不存在该可选段落时跳过，不阻断其他已支持结构。
    optional: bool = False
    # 兼容精简/重排测试模板；没有额外锚点时仍按唯一占位定位。
    line_number: int | None = None
    occurrence: int | None = None
    row_label: str | None = None
    table_header: str | None = None
    column: str | None = None
    part: Literal["start", "end"] | None = None
    # 已填值（非占位符）的显式读取/定位正则，必须含命名组 ``value``。
    # 没有 pattern 的长文本字段只允许在目标区域内按完整旧值定位，禁止全局猜短数字。
    pattern: str | None = None
    # 同一字段在同一文书有多个正文目标时，用稳定的位置键关联读取规则。
    read_key: str | None = None


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    value_type: ValueType = "text"
    writable: bool = True
    ledger_column: str | None = None
    card: CardTarget | None = None
    front_matter: tuple[FrontMatterTarget, ...] = ()
    body: tuple[BodyTarget, ...] = ()
    aliases: tuple[str, ...] = ()
    # 仅用于规格已批准的固定语义/模拟默认值；普通缺失字段不得靠默认值乱填。
    default_value: str | None = None


class UnknownFieldError(ValueError):
    """提交了注册表之外的字段。"""

    def __init__(self, field: str):
        self.field = field
        super().__init__(f"未登记的准备阶段字段：{field!r}；请使用集中字段映射中的键")


class FieldValidationError(ValueError):
    def __init__(self, field: str, message: str):
        self.field = field
        super().__init__(f"字段 {field!r}（{message}）")


DOCUMENT_PATHS: dict[str, str] = {
    "audit_notice": "02_准备/审计通知书.md",
    "implementation_plan": "02_准备/审计实施方案.md",
    "data_notice": "02_准备/提供资料通知书.md",
    "handover": "02_准备/资料交接台账.md",
    "commitment": "02_准备/被审计单位承诺书.md",
}

# 六份准备文书的公共验收清单。参照表只读验收，不在本模块自动改写。
ACCEPTANCE_DOCUMENT_PATHS: dict[str, str] = {
    **DOCUMENT_PATHS,
    "item_reference": "02_准备/审计事项参照表.md",
}

# build_replacement_plan 的受控写入范围。
WRITABLE_DOCUMENT_PATHS: dict[str, str] = DOCUMENT_PATHS

# 项目卡新增键时的顺序。未列出的既有键保持原位，不参与重排。
CARD_ORDER: tuple[str, ...] = (
    "项目名称",
    "被审计单位",
    "项目所属区域",
    "审计类型",
    "审计期间",
    "立项及概算批复日",
    "标段范围",
    "联网授权",
    "密级",
    "审计组长",
    "副组长",
    "主审",
    "现场负责人",
    "成员",
    "立项日期",
    "进点日",
    "报告日",
    "整改到期日",
    "当前阶段",
)


def _fm(
    document: str,
    key: str,
    *,
    delete_when_empty: bool = False,
    create_if_missing: bool = False,
) -> FrontMatterTarget:
    return FrontMatterTarget(
        document,
        key,
        delete_when_empty=delete_when_empty,
        create_if_missing=create_if_missing,
    )


def _body(document: str, alias: int = 0, **kwargs: Any) -> BodyTarget:
    return BodyTarget(document=document, alias=alias, **kwargs)


def _field(
    key: str,
    label: str,
    value_type: ValueType = "text",
    *,
    ledger: str | None = None,
    card: str | CardTarget | None = None,
    fm: tuple[FrontMatterTarget, ...] = (),
    body: tuple[BodyTarget, ...] = (),
    aliases: tuple[str, ...] = (),
    writable: bool = True,
    default_value: str | None = None,
) -> FieldSpec:
    if isinstance(card, str):
        card = CardTarget(card)
    return FieldSpec(
        key=key,
        label=label,
        value_type=value_type,
        writable=writable,
        ledger_column=ledger,
        card=card,
        front_matter=fm,
        body=body,
        aliases=aliases,
        default_value=default_value,
    )


PROJECT_NAME_TOKEN = "〔待补：建设项目名称〕"
UNIT_TOKEN = "〔待补：建设单位全称〕"
GENERIC_TOKEN = "〔待补〕"
YEAR_MONTH_TOKEN = "〔待补：年月〕"

FIELD_SPECS: tuple[FieldSpec, ...] = (
    _field("project_code", "项目编号", ledger="项目编号", writable=False),
    _field(
        "project_name", "项目名称", ledger="项目名称", card="项目名称",
        # 通知书与承诺书的真实模板没有项目名称元数据键，不得为填表新增。
        fm=tuple(
            _fm(doc, "项目名称") for doc in WRITABLE_DOCUMENT_PATHS
            if doc not in {"audit_notice", "commitment"}
        ),
        body=(
            _body("implementation_plan", line_contains=UNIT_TOKEN, require_line_contains=UNIT_TOKEN + PROJECT_NAME_TOKEN, read_key="combined_header_project"),
            _body("implementation_plan", read_key="project_name_plan_decision"),
            _body("implementation_plan", line_contains="全部标段", optional=True, read_key="project_name_plan_object"),
            _body("data_notice", line_contains=UNIT_TOKEN, read_key="combined_header_project"),
            _body("handover"),
            _body("handover", row_label="项目名称"),
            _body("commitment"),
            _body("audit_notice", read_key="project_name_notice"),
            _body("audit_notice", read_key="project_name_after_unit"),
        ),
        aliases=(PROJECT_NAME_TOKEN,),
    ),
    _field(
        "audited_unit", "被审计单位/建设单位", ledger="被审计单位", card="被审计单位",
        fm=(_fm("audit_notice", "主送单位"),),
        body=(
            _body("implementation_plan", line_contains=UNIT_TOKEN, require_line_contains=UNIT_TOKEN + PROJECT_NAME_TOKEN, read_key="combined_header_unit"),
            _body("implementation_plan", line_contains="对象：", optional=True, read_key="audited_unit_plan_object"),
            _body("data_notice", line_contains=UNIT_TOKEN, read_key="combined_header_unit"),
            _body("handover"),
            _body("handover", row_label="建设单位"),
            _body("commitment"),
        ),
        aliases=(UNIT_TOKEN, "〔待补：被审计单位全称〕"),
    ),
    _field(
        "region", "项目所属区域", card="项目所属区域",
        body=(_body("handover", row_label="项目所属区域"),),
        aliases=(GENERIC_TOKEN,),
    ),
    _field(
        "audit_type", "审计类型", "enum", ledger="审计类型", card="审计类型",
    ),
    _field(
        "audit_period", "审计期间", "month_range", card="审计期间",
        body=(
            _body("implementation_plan", 0, part="start"),
            _body("implementation_plan", 1, part="end"),
        ),
        aliases=("〔待补：起始年月〕", "〔待补：截止年月〕"),
    ),
    _field("approval_date", "立项及概算批复日", "date", card="立项及概算批复日"),
    _field(
        "section_scope", "标段范围", card="标段范围",
        body=(_body("implementation_plan", line_contains="标段清单", optional=True),),
        aliases=("〔待补：标段清单及合同段划分〕",),
    ),
    _field("initiation_date", "审计项目立项日期", "date", ledger="立项日期", card="立项日期"),
    _field("stage", "当前阶段", "enum", ledger="阶段", card="当前阶段"),
    _field("report_date", "报告日", "date", ledger="报告日", card="报告日"),
    _field(
        "remediation_due_date", "整改到期日", "date",
        ledger="整改到期日", card="整改到期日",
    ),
    _field("secrecy", "密级", "enum", ledger="密级", card="密级"),
    _field(
        "network_authorized", "联网授权", "enum", ledger="联网授权",
        card=CardTarget("联网授权", "network_enum"),
    ),
    _field(
        "network_confirmation_date", "联网授权确认日", "date",
        card=CardTarget("联网授权", "network_date"),
    ),
    _field(
        "group_leader", "审计组长", ledger="审计组长", card="审计组长",
        body=(
            _body("implementation_plan", 0, line_contains="组长为", occurrence=0),
            _body("implementation_plan", 1, line_contains="负责统一组织", occurrence=0),
            _body("implementation_plan", 1, line_contains="审计 1 组", occurrence=0),
            _body("audit_notice", 0, line_contains="审计组由", occurrence=0),
        ),
        aliases=(GENERIC_TOKEN, "〔待补：组长〕"),
    ),
    _field(
        "deputy_leader", "副组长", card="副组长",
        body=(
            _body("implementation_plan", 0, line_contains="审计 2 组", occurrence=0),
            _body("audit_notice", 1, line_contains="审计组由", occurrence=1),
        ),
        aliases=("〔待补：组长〕", GENERIC_TOKEN),
    ),
    _field(
        "chief_auditor", "主审", ledger="主审", card="主审",
        body=(
            _body("implementation_plan", 0, line_contains="组长为", occurrence=2),
            _body("audit_notice", 1, line_contains="审计组由", occurrence=0),
        ),
        aliases=(GENERIC_TOKEN, "〔待补：主审〕"),
    ),
    _field(
        "site_leader", "现场负责人", card="现场负责人",
        body=(
            _body("implementation_plan", 0, line_contains="组长为", occurrence=1),
            _body("implementation_plan", 1, line_contains="审计 3 组", occurrence=0),
            _body("audit_notice", 2, line_contains="审计组由", occurrence=0),
        ),
        aliases=(GENERIC_TOKEN, "〔待补：组长〕", "〔待补：现场负责人〕"),
    ),
    _field(
        "members", "成员", ledger="成员", card="成员",
        body=(_body("audit_notice", 0, line_contains="审计组由", occurrence=0),),
        aliases=("〔待补：成员〕",),
    ),
    _field(
        "approval_authority", "批准机构",
        body=(_body("implementation_plan"),),
        aliases=("〔待补：批准机构，如中共某某市委审计委员会〕",),
    ),
    _field(
        "audit_org", "审计机关/发文机关/落款单位/实施单位",
        fm=(
            _fm("audit_notice", "发文机关"),
            _fm("audit_notice", "落款单位"),
        ),
        body=(
            _body("implementation_plan"),
            _body("commitment"),
            _body("audit_notice", 0, line_contains="关于审计"),
            _body("audit_notice", 0, line_contains="中华人民共和国审计法"),
            _body("audit_notice", 0, line_contains="审计组由"),
            _body("audit_notice", 1, line_contains="审计组由"),
        ),
        aliases=("〔待补：审计机关全称〕", "〔待补：审计项目实施单位〕"),
    ),
    _field(
        "doc_number", "发文字号",
        fm=(_fm("audit_notice", "发文字号"),),
        aliases=("〔待补：发文字号〕", "〔待补：审**通〔20**〕**号〕"),
    ),
    _field(
        "plan_compile_date", "方案及交接台账编制日期", "date",
        fm=(
            _fm("implementation_plan", "编制日期"),
            _fm("handover", "编制日期"),
        ),
    ),
    _field(
        "lead_department", "牵头科室",
        body=(_body("implementation_plan"),),
        aliases=("〔待补：牵头科室〕",),
    ),
    _field(
        "supporting_department", "配合科室",
        body=(_body("implementation_plan"),),
        aliases=("〔待补：配合科室〕",),
    ),
    _field(
        "group_count", "审计小组数量", "integer",
        body=(_body("implementation_plan"),),
        aliases=("〔待补：N〕",),
    ),
    _field(
        "group_one_members", "一组组员",
        body=(_body("implementation_plan", line_contains="审计 1 组", occurrence=0),),
        aliases=(GENERIC_TOKEN,),
    ),
    _field(
        "group_two_members", "二组组员",
        body=(_body("implementation_plan", line_contains="审计 2 组", occurrence=0),),
        aliases=(GENERIC_TOKEN,),
    ),
    _field(
        "group_three_members", "三组成员",
        body=(_body("implementation_plan", line_contains="审计 3 组", occurrence=0),),
        aliases=(GENERIC_TOKEN,),
    ),
    _field(
        "group_one_scope", "一组负责事项",
        body=(_body("implementation_plan"),),
        aliases=("〔待补：对应 SX-001 至 SX-004〕",),
    ),
    _field(
        "group_two_scope", "二组负责事项",
        body=(_body("implementation_plan"),),
        aliases=("〔待补：对应 SX-005 至 SX-009〕",),
    ),
    _field(
        "group_three_scope", "三组负责事项",
        body=(_body("implementation_plan"),),
        aliases=("〔待补：对应 SX-010 至 SX-012〕",),
    ),
    _field(
        "workpaper_preparer", "底稿编制人",
        body=(_body("implementation_plan", line_contains="审计结束后", occurrence=0),),
        aliases=(GENERIC_TOKEN,),
    ),
    _field(
        "workpaper_reviewer", "底稿复核分工（不代表已复核）",
        body=(_body("implementation_plan", line_contains="审计结束后", occurrence=1),),
        aliases=(GENERIC_TOKEN,),
    ),
    _field(
        "survey_period", "审前调查及准备时间", "date_range",
        body=(_body("implementation_plan", line_contains="审前调查阶段", occurrence=0),),
        aliases=(YEAR_MONTH_TOKEN,),
    ),
    _field(
        "fieldwork_period", "现场实施时间", "date_range",
        body=(_body("implementation_plan", line_contains="审计实施阶段", occurrence=0),),
        aliases=(YEAR_MONTH_TOKEN,),
    ),
    _field(
        "report_period", "报告征求意见及审理时间", "date_range",
        body=(_body("implementation_plan", line_contains="拟定审计报告阶段", occurrence=0),),
        aliases=(YEAR_MONTH_TOKEN,),
    ),
    _field(
        "report_plan_date", "正式报告计划完成日", "date",
        body=(_body("implementation_plan", line_contains="拟定审计报告阶段", occurrence=1),),
        aliases=(YEAR_MONTH_TOKEN,),
    ),
    _field(
        "entry_date", "进点日", "date", ledger="进点日", card="进点日",
        body=(_body("audit_notice", 0, line_contains="派出审计组"),),
        aliases=("〔待补：进点日〕",),
    ),
    _field(
        "notice_issue_date", "通知书成文日期", "date",
        fm=(_fm("audit_notice", "成文日期"),),
        aliases=("〔待补：YYYY-MM-DD〕",),
    ),
    _field(
        "notice_print_date", "通知书印发日期", "date",
        fm=(_fm("audit_notice", "印发日期"),),
        aliases=("〔待补：YYYY-MM-DD〕",),
    ),
    _field(
        "notice_plan_delivery_date", "通知书模拟计划送达日", "date",
        fm=(_fm("audit_notice", "送达日期"),),
        aliases=("〔待补：送达日期〕", "〔待补：YYYY-MM-DD〕"),
    ),
    _field(
        "notice_delivery_status", "通知书送达状态（真实文书无此键，仅平台语义）",
        fm=(_fm("audit_notice", "送达状态", create_if_missing=True),),
        aliases=("〔待补：送达状态〕",),
        default_value="模拟计划、未实际送达",
    ),
    _field(
        "notice_cc", "抄送（空值且为专用占位时删除该行）",
        fm=(_fm("audit_notice", "抄送", delete_when_empty=True),),
        aliases=("〔待补：抄送单位；无则删除本行〕",),
        default_value="",
    ),
    _field(
        "audit_legal_clause", "审计法条款（固定第四十二条）",
        body=(_body("audit_notice", 0, line_contains="中华人民共和国审计法"),),
        aliases=("〔待补：条款〕",),
        default_value="第四十二条",
        writable=False,
    ),
    _field("notice_actual_delivery_date", "真实送达日期（保持空白）", "date", writable=False),
    _field(
        "material_receiver", "资料接收人",
        body=(_body("handover", row_label="资料接收人"),),
        aliases=(GENERIC_TOKEN,),
    ),
    _field(
        "material_due_date", "资料交付/接收截止日", "date",
        fm=(_fm("data_notice", "交付时限"),),
        body=(
            _body("data_notice", 1),
            _body("handover", 1, row_label="资料接收截止日"),
        ),
        aliases=(GENERIC_TOKEN, "〔待补：YYYYMMDD〕"),
    ),
    _field(
        "commitment_sign_date", "承诺书模拟签署日期（真实承诺书无此元数据键）", "date",
        fm=(_fm("commitment", "模拟签署日期", create_if_missing=True),),
        aliases=("〔待补：承诺书签署日期〕",),
    ),
    _field(
        "signer", "承诺书单位负责人模拟签字",
        fm=(_fm("commitment", "单位负责人（签字）"),),
        aliases=("〔待补：签字人〕",),
        default_value="演练单位负责人（模拟签字）",
    ),
    _field(
        "mark", "承诺书单位公章模拟位置",
        fm=(_fm("commitment", "单位（盖章）"),),
        aliases=("〔待补：盖章〕",),
        default_value="演练单位公章位置（模拟）",
    ),
    _field(
        "received_complete_count", "完整资料类别数", "integer",
        body=(_body("handover", table_header="完整类别", column="完整类别"),),
        aliases=("〔待填〕",),
    ),
    _field(
        "partial_count", "部分完整资料类别数", "integer",
        body=(_body("handover", table_header="完整类别", column="部分完整"),),
        aliases=("〔待填〕",),
    ),
    _field(
        "missing_count", "缺失资料类别数", "integer",
        body=(_body("handover", table_header="完整类别", column="缺失类别"),),
        aliases=("〔待填〕",),
    ),
    _field(
        "coverage_rate", "资料覆盖率", "percent",
        body=(_body("handover", table_header="完整类别", column="覆盖率"),),
        aliases=("〔待填〕",),
    ),
    _field(
        "completion_rate", "资料完成率", "percent",
        body=(_body("handover", table_header="完整类别", column="完成率"),),
        aliases=("〔待填〕",),
    ),
    _field(
        "high_priority_missing_count", "高优先级缺失类别数", "integer",
        body=(_body("handover", table_header="完整类别", column="高优先级缺失"),),
        aliases=("〔待填〕",),
    ),
    _field("evidence_feedback_days", "取证反馈期限（法定/模板固定为10个工作日）", writable=False, default_value="10"),
    _field("report_feedback_days", "报告征求意见反馈期限（模板固定为10日）", writable=False, default_value="10"),
)

FIELD_BY_KEY: dict[str, FieldSpec] = {spec.key: spec for spec in FIELD_SPECS}
LEDGER_MAPPING: dict[str, str] = {
    spec.key: spec.ledger_column for spec in FIELD_SPECS if spec.ledger_column
}
CARD_MAPPING: dict[str, str] = {
    spec.key: spec.card.key for spec in FIELD_SPECS if spec.card
}


@dataclass(frozen=True)
class ItemOwnerRule:
    """事项责任人不是独立输入：按事项区间从各组负责人派生。

    这里只给 Task 3/事项台账适配层提供映射；本模块不写任何 CSV。
    """

    first_item: str
    last_item: str
    source_field: str
    item_ledger_column: str = "责任人"


ITEM_OWNER_RULES: tuple[ItemOwnerRule, ...] = (
    ItemOwnerRule("SX-001", "SX-004", "group_leader"),
    ItemOwnerRule("SX-005", "SX-009", "deputy_leader"),
    ItemOwnerRule("SX-010", "SX-012", "site_leader"),
)
KNOWN_TOKENS: frozenset[str] = frozenset(
    token for spec in FIELD_SPECS for token in spec.aliases
)

# 启动即验证注册表，避免拼写错误把映射带到运行期。
assert len(FIELD_BY_KEY) == len(FIELD_SPECS), "字段 key 重复"
assert len(set(LEDGER_MAPPING.values())) == len(LEDGER_MAPPING), "台账列被重复映射"
assert set(LEDGER_MAPPING.values()) <= set(lib.PROJECT_HEADER), "映射到不存在的项目台账列"
assert all(rule.item_ledger_column in lib.ITEM_HEADER for rule in ITEM_OWNER_RULES)
assert all(rule.source_field in FIELD_BY_KEY for rule in ITEM_OWNER_RULES)
for _spec in FIELD_SPECS:
    for _target in _spec.body:
        if _target.document not in WRITABLE_DOCUMENT_PATHS:
            raise RuntimeError(f"{_spec.key}: 未知或不可自动写入的文书 {_target.document}")
        if not 0 <= _target.alias < len(_spec.aliases):
            raise RuntimeError(f"{_spec.key}: alias 下标越界")
    for _target in _spec.front_matter:
        if _target.document not in WRITABLE_DOCUMENT_PATHS:
            raise RuntimeError(f"{_spec.key}: 未知或不可自动写入的文书 {_target.document}")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def _valid_date(value: str) -> bool:
    if not _DATE_RE.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _valid_month(value: str) -> bool:
    if not _MONTH_RE.fullmatch(value):
        return False
    year, month = (int(part) for part in value.split("-"))
    return 1 <= month <= 12 and year >= 1


def _validate_range(field: str, value: str, month: bool) -> str:
    parts = [part.strip() for part in value.split("至")]
    if len(parts) != 2 or not all(parts):
        raise FieldValidationError(field, "范围必须写成 'YYYY-MM 至 YYYY-MM' 或两个完整日期")
    valid = _valid_month if month else _valid_date
    if not all(valid(part) for part in parts):
        expected = "YYYY-MM" if month else "YYYY-MM-DD"
        raise FieldValidationError(field, f"范围端点必须是 {expected} 且为真实日期")
    return f"{parts[0]} 至 {parts[1]}"


def normalize_values(values: Mapping[str, Any], *, include_readonly: bool = False) -> dict[str, str]:
    """校验并规范化输入。

    保存请求默认拒绝只读字段；规划完整表单的当前值时可设
    ``include_readonly=True``，但调用方必须另行拒绝只读字段的变更。
    """
    normalized: dict[str, str] = {}
    for key, raw in values.items():
        spec = FIELD_BY_KEY.get(key)
        if spec is None:
            raise UnknownFieldError(str(key))
        if not spec.writable and not include_readonly:
            raise FieldValidationError(key, "该字段为只读/固定语义，不允许通过本模块写入")
        if raw is None:
            raw = ""
        if spec.value_type == "text":
            if not isinstance(raw, str):
                raise FieldValidationError(key, "文本值必须是字符串")
            value = raw.strip()
            if "\n" in value or "\r" in value:
                raise FieldValidationError(key, "单行文本不得包含换行")
        elif spec.value_type in {"date", "month", "date_range", "month_range", "enum"}:
            if not isinstance(raw, str):
                raise FieldValidationError(key, "日期、月份、枚举值必须是字符串")
            value = raw.strip()
            if value:
                if spec.value_type == "date" and not _valid_date(value):
                    raise FieldValidationError(key, "日期必须是真实的 YYYY-MM-DD")
                if spec.value_type == "month" and not _valid_month(value):
                    raise FieldValidationError(key, "月份必须是 YYYY-MM")
                if spec.value_type == "date_range":
                    value = _validate_range(key, value, month=False)
                if spec.value_type == "month_range":
                    value = _validate_range(key, value, month=True)
                if spec.value_type == "enum":
                    allowed = lib.ENUMS.get(spec.ledger_column or "")
                    if allowed is not None and value not in allowed:
                        raise FieldValidationError(key, f"取值必须是 {'/'.join(allowed)}")
        elif spec.value_type == "integer":
            if isinstance(raw, bool) or not isinstance(raw, (int, str)):
                raise FieldValidationError(key, "必须是整数")
            try:
                number = int(str(raw).strip())
            except ValueError:
                raise FieldValidationError(key, "必须是整数") from None
            if number < 0 or str(number) != str(raw).strip():
                raise FieldValidationError(key, "必须是非负整数，且不接受小数或多余前导零")
            value = str(number)
        elif spec.value_type == "percent":
            if isinstance(raw, bool) or not isinstance(raw, (int, float, str, Decimal)):
                raise FieldValidationError(key, "百分比必须是 0 到 100 的数值")
            text = str(raw).strip().removesuffix("%")
            try:
                number = Decimal(text)
            except InvalidOperation:
                raise FieldValidationError(key, "百分比必须是 0 到 100 的数值") from None
            if not number.is_finite() or number < 0 or number > 100:
                raise FieldValidationError(key, "百分比必须在 0 到 100 之间")
            value = format(number.normalize(), "f")
        else:  # pragma: no cover - 注册表启动检查防止遗漏
            raise FieldValidationError(key, f"不支持的类型 {spec.value_type}")
        normalized[key] = value
    return normalized


def display_value(spec: FieldSpec, value: str, part: Literal["start", "end"] | None = None) -> str:
    """按目标位置格式化；范围端点只取起始/结束月份或日期。"""
    if part:
        pieces = [piece.strip() for piece in value.split("至")]
        if len(pieces) != 2:
            raise FieldValidationError(spec.key, "范围无法拆分")
        value = pieces[0 if part == "start" else 1]
    if spec.value_type == "percent" and value:
        value = f"{value}%"
    return value
