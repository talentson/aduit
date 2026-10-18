"""审计AI大模型专业文书技能库

包含专业审计文书撰写、法规引用、审计方法论、陈奕蔚视角等高级技能。

批 2 G5（终审 §(F) "T5" / KNOWN_GAPS N55 c-d）：本文件那三个**正式文书产出方**
（`government_investment_report` 出"审计报告"、`economy_responsibility_report` 出
"经济责任审计报告"、`audit_notice_and_referral` 出"审计通知书/决定书/移送处理书"）
此前一次都没有出现过 `project_id`，于是它们从调用方自报文本套模板就给出
一份看起来完全正式的、还带 `download_docx` 的文书，Task 5 的门禁看不见这条路。
现在按裁定做**可见失败（fail-visible），不是静默失败关闭**：
有项目上下文就与其余五条产出方同一口径过 `assert_reportable`；
没有项目上下文时文书正文里必须印出 `未经项目归属与人工复核门禁校验` 的横幅。
横幅只是**加在批 2 G1 那份依据块前面的大字标记**：字段本身仍由
`report_generation_service.compose_assurance` + `render_assurance_section` 拼与渲染，
本文件不另起第二套"在纸上标注一份文书"的办法。
"""
from __future__ import annotations

import re

from app.skills.base import (
    BaseSkill,
    SkillCategory,
    SkillContext,
    SkillPriority,
    SkillResult,
)


def _logger():
    from app.core.logging import get_logger

    return get_logger("audit.skills")


# 印进文书正文的那句话。为什么必须是**正文**而不是 API 字段：审计师手里那份
# 纸（download_docx 出来的东西）才是会被归档的东西。
#
# 正文只陈述一条**任何一支都成立**的事实：这道门禁没有运行过。至于"为什么没运行"
# （没给项目句柄 / 没有数据库句柄 / 这一支按绑定约束不拦），由 `_banner_for` 附的
# 原因行逐支说实话 —— 过去这里写死过一句"没有可校验的项目归属"，那句话在
# "带了 project_id 但没有连接"和"审计通知书"两支上是假的，而纸上的一句假话
# 就是这个阶段要消灭的东西本身。
GATE_UNCHECKED_BANNER = (
    "\n\n---\n\n"
    "**【未经项目归属与人工复核门禁校验】**\n\n"
    "本文书由审计技能按调用方提供的文本套模板生成，生成时**没有运行过** "
    "`app/services/report_gate.assert_reportable` 那道「高危结论必须已人工复核」的"
    "门禁，所以它不是一份已过门的正式报告。\n"
    "请勿在未标注本横幅的情况下对外使用；需要出具已过门禁的文书，"
    "请带真实存在的 `project_id` 重新生成。\n"
)


def _banner_for(reason: str) -> str:
    """把"为什么没能校验"一起印出来，不留一句没来由的免责声明。"""
    return GATE_UNCHECKED_BANNER + f"\n> 本次未校验的原因：{reason}\n"


# 与 `app/api/report_v2.py::_GATE_STATE_PASSED` 同一句话：走到这里说明门禁真的跑过
# 并通过，而它通过的判据只有结论表，不覆盖正文引用的那些表（N52）。
_GATE_STATE_PASSED = (
    "本次生成前已运行 assert_reportable 并通过："
    "本项目 audit_findings 里没有未复核的高危结论行。"
    "注意这条判定**只覆盖结论表**，不覆盖本文件正文引用的 evidences/work_papers"
)


async def _assurance_block(
    session,
    *,
    project_id: str | None,
    doc_label: str,
    gate_state: str,
) -> str:
    """批 2 G1 的那台机器：`compose_assurance` 拼字段 + `render_assurance_section` 渲染。

    G5 不另起第二套"在纸上标注一份文书"的办法 —— 横幅只是**加在这块之前**的大字标记，
    字段本身（结论行计数、复核人、来源分布、门禁状态、严重度口径）与 `report_v2` 的
    三条正式路径出自同一个函数。查不到的字段照 G1 的硬规则印 `未知`，
    包括"这张表根本没被读过"与"0 条"的分别。
    """
    from app.services.report_generation_service import (
        compose_assurance,
        render_assurance_section,
    )

    assurance = await compose_assurance(
        session,
        project_id=project_id,
        item_origin=(
            f"调用方自报文本套模板生成的{doc_label}：正文没有读任何数据库表，"
            "也不是从一次可追溯的分析生成的"
        ),
        gate_state=gate_state,
    )
    return "\n\n---\n\n" + render_assurance_section(assurance)


async def _banner_or_note(
    container,
    *,
    project_id: str | None,
    doc_label: str,
    reason: str,
) -> str:
    """**没有过门禁**时要印进正文的那一段：大字横幅 + 批 2 G1 的依据块。

    过了门禁的那一支不走这里（它没有"未校验的原因"可说），直接调 `_assurance_block`。
    """
    head = _banner_for(reason)
    if container is None or not project_id:
        # 没有连接、或没有归档键：不假装读过结论表，把 None 交给 compose_assurance
        return head + await _assurance_block(
            None, project_id=project_id, doc_label=doc_label, gate_state=f"没有运行：{reason}"
        )
    async with container.database().session() as session:
        return head + await _assurance_block(
            session,
            project_id=project_id,
            doc_label=doc_label,
            gate_state=f"没有运行：{reason}",
        )


async def _gate_or_banner(context: SkillContext, *, doc_label: str, gate_it: bool = True) -> tuple[str | None, str]:
    """返回 `(拒绝理由, 要印进文书的一段话)`；拒绝理由为 None 表示可以继续出文书。

    `gate_it=False` 用于**审计过程文书**（审计通知书在审计实施前发出，那时
    结论还不存在，拦它等于把审计本身拦住）：绑定约束里"底稿/过程文书不得新增阻断"
    就是这一支，它只带横幅，不被门禁拦。裁定写在 docs/KNOWN_GAPS.md N55。

    三条"判断不了所以不拦"的路与 `ReportDraftSkill._gate_refusal`
    （`app/skills/audit_skills.py`）完全同口径，逐条如实：
    1. 调用方没给项目句柄 → 没有归档键就无从判断，拦住属于猜测；
    2. 拿不到数据库句柄（`context.container` 为 None）→ 没有连接就没有可判的事实；
    3. 过程文书（`gate_it=False`）。
    这三种情况都**必须**在文书里留下看得见的话，并 `logger.warning` 记账，
    不再是 `grep -n project_id` 零命中的那种静默。
    """
    from sqlalchemy import select

    from app.core.exceptions import AppError
    from app.infrastructure.models import Project
    from app.services.report_gate import assert_reportable

    project_id = str(getattr(context, "project_id", None) or "").strip()
    container = getattr(context, "container", None)

    if not gate_it:
        return None, await _banner_or_note(
            container,
            project_id=project_id or None,
            doc_label=doc_label,
            reason=f"{doc_label}属审计过程文书，按绑定约束不设阻断；门禁没有对它运行过",
        )
    if not project_id:
        _logger().warning(
            "%s 在没有项目句柄的情况下出具文书，门禁无从判断（N55 c/d 的可见失败分支）: "
            "doc_label=%s project_name=%r",
            doc_label, doc_label, context.metadata.get("project_name"),
        )
        return None, await _banner_or_note(
            container,
            project_id=None,
            doc_label=doc_label,
            reason="调用方没有提供 project_id，结论按项目归档，没有键就无从判断",
        )
    if container is None:
        _logger().warning(
            "%s 带项目句柄 %s 但没有数据库句柄，门禁无法运行（N55 c/d 的可见失败分支）",
            doc_label, project_id,
        )
        return None, await _banner_or_note(
            None,
            project_id=project_id,
            doc_label=doc_label,
            reason=(
                f"技能上下文里没有数据库句柄，项目 {project_id} 的高危结论是否已复核无从判断"
            ),
        )
    async with container.database().session() as session:
        project_row = (await session.execute(
            select(Project).where(Project.id == project_id)
        )).scalar_one_or_none()
        if project_row is None:
            # 与 report_v2 的 FIX2-1 同一条：凭空写一个项目句柄不能是免门禁通行证
            return (
                f"项目 {project_id} 不存在，无法确认其高危结论是否已被人工复核，"
                f"因此不能出具{doc_label}",
                "",
            )
        try:
            await assert_reportable(session, project_id=project_id)
        except AppError as exc:
            _logger().warning("%s 被正式报告门禁拒绝: %s", doc_label, exc.message)
            return exc.message, ""
        # 过了门禁：不挂横幅，但同样要把 G1 那份依据块印进正文（含"这条判定只覆盖结论表"）
        return None, await _assurance_block(
            session, project_id=project_id, doc_label=doc_label, gate_state=_GATE_STATE_PASSED,
        )

# ──────────────────────────────────────────────────────────
# 缺失字段校验辅助（消除审计文书 "XXX" 谎言式占位）
# ──────────────────────────────────────────────────────────

# 视为"未提供/占位"的 token：命中即判为字段缺失（默认值占位仅在用户未提供时
# 出现，此时 metadata 无该 key → 判缺失；用户提供真实值则不命中）。
_PLACEHOLDER_TOKENS = {
    "", "XXX", "XXXX年XX月XX日", "XXXX年XX月", "XXXX年度",
    "20XX", "XX地点", "XX单位", "XX审计局", "XXX、XXX",
}


def _ph(label: str) -> str:
    """生成明确的待填占位，替代谎言式 'XXX'（如 [未提供:领导干部姓名]）。"""
    return f"[未提供:{label}]"


def _scan_missing(metadata: dict, spec: dict) -> list[dict]:
    """扫描必填字段缺失。

    spec: {字段名: 中文标签}。仅当 metadata 中该字段为 None / 空串 / 占位 token 时
    判缺失（用户提供了真实值则跳过）。返回 [{field, label}]，供调用方程序化补全，
    并随 SkillResult.data 透出，使前端可提示"还差哪些字段"。
    """
    out: list[dict] = []
    for field, label in spec.items():
        val = metadata.get(field)
        if val is None or (isinstance(val, str) and val.strip() in _PLACEHOLDER_TOKENS):
            out.append({"field": field, "label": label})
    return out


def _missing_hint(missing: list[dict]) -> list[str]:
    """把缺失字段清单拼成建议文案（无缺失则返回空列表）。"""
    if not missing:
        return []
    return [f"请补充以下缺失字段后重新生成: {', '.join(m['label'] for m in missing)}"]


def _conf_with_missing(base: float, missing: list[dict]) -> float:
    """有缺失字段时下调置信度，提示结果不完整。"""
    return 0.6 if missing else base


# ──────────────────────────────────────────────────────────
# 审计文书通用规范与模板库
# ──────────────────────────────────────────────────────────

AUDIT_DOCUMENT_STANDARDS = {
    "format_standard": "GB/T9704-1999《国家行政机关公文格式》",
    "font_requirements": {
        "title": "二号小标宋体",
        "subtitle": "三号黑体",
        "body": "三号仿宋_GB2312",
        "heading1": "三号黑体",
        "heading2": "三号楷体_GB2312",
    },
    "page_setup": {
        "margin_top": "37mm",
        "margin_bottom": "35mm",
        "margin_left": "28mm",
        "margin_right": "26mm",
        "line_spacing": "28磅",
    },
    "numbering": {
        "doc_number": "审计机关代字〔年份〕序号号",
        "page_number": "底部居中，4号半角白体阿拉伯数字",
    },
}

COMMON_AUDIT_DOCUMENTS = [
    {"type": "audit_notice", "name": "审计通知书", "legal_basis": "审计法第二十二条/第二十五条"},
    {"type": "audit_report", "name": "审计报告", "legal_basis": "审计法第四十条"},
    {"type": "audit_decision", "name": "审计决定书", "legal_basis": "审计法第四十一条"},
    {"type": "audit_transfer", "name": "审计移送处理书", "legal_basis": "审计法第四十二条"},
    {"type": "audit_evidence", "name": "审计取证单", "legal_basis": "审计法第三十三条"},
    {"type": "audit_workpaper", "name": "审计工作底稿", "legal_basis": "审计准则第一百零五条"},
    {"type": "audit_opinion", "name": "审计报告征求意见书", "legal_basis": "审计法第四十条"},
    {"type": "audit_penalty", "name": "审计处罚决定书", "legal_basis": "行政处罚法"},
]

# ──────────────────────────────────────────────────────────
# 法规引用与问题定性配对库
# ──────────────────────────────────────────────────────────

REGULATION_PAIRING = {
    "工程审计": [
        {
            "issue": "超概算/超预算",
            "characterization": "违反投资计划管理规定，超概算安排建设资金",
            "qualitative_reg": "《政府投资条例》第二十二条",
            "penalty_reg": "《政府投资条例》第三十四条",
            "penalty_content": "责令改正，根据具体情况，暂停、停止拨付资金或者收回已拨付的资金，暂停或者停止建设活动，对负有责任的领导人员和直接责任人员依法给予处分。",
        },
        {
            "issue": "虚报工程量/多计工程款",
            "characterization": "工程价款结算不实，多计工程价款",
            "qualitative_reg": "《建设工程价款结算暂行办法》第十条",
            "penalty_reg": "《建设工程价款结算暂行办法》第二十二条",
            "penalty_content": "对虚报工程量、多计工程价款的，应当予以核减，并按有关规定处理。",
        },
        {
            "issue": "未招标/规避招标",
            "characterization": "违反招标投标规定，未按规定进行招标",
            "qualitative_reg": "《中华人民共和国招标投标法》第三条",
            "penalty_reg": "《中华人民共和国招标投标法》第四十九条",
            "penalty_content": "责令限期改正，可以处项目合同金额千分之五以上千分之十以下的罚款；对全部或者部分使用国有资金的项目，可以暂停项目执行或者暂停资金拨付。",
        },
        {
            "issue": "未批先建",
            "characterization": "违反基本建设程序，未取得施工许可擅自开工",
            "qualitative_reg": "《中华人民共和国建筑法》第七条、第六十一条",
            "penalty_reg": "《中华人民共和国建筑法》第六十四条",
            "penalty_content": "责令改正，对不符合开工条件的责令停止施工，可以处以罚款。",
        },
        {
            "issue": "违法分包/转包",
            "characterization": "违法分包、转包工程",
            "qualitative_reg": "《中华人民共和国建筑法》第二十八条、第二十九条",
            "penalty_reg": "《中华人民共和国建筑法》第六十七条",
            "penalty_content": "责令改正，没收违法所得，并处罚款，可以责令停业整顿，降低资质等级；情节严重的，吊销资质证书。",
        },
    ],
    "财务收支": [
        {
            "issue": "账外账/小金库",
            "characterization": "私存私放财政资金或者其他公款，设立'小金库'",
            "qualitative_reg": "《中华人民共和国会计法》第十六条",
            "penalty_reg": "《财政违法行为处罚处分条例》第十七条",
            "penalty_content": "责令改正，调整有关会计账目，追回私存私放的资金，没收违法所得。对单位处3000元以上5万元以下的罚款；对直接负责的主管人员和其他直接责任人员处2000元以上2万元以下的罚款。",
        },
        {
            "issue": "虚开发票",
            "characterization": "虚开增值税专用发票/普通发票",
            "qualitative_reg": "《中华人民共和国发票管理办法》第二十一条",
            "penalty_reg": "《中华人民共和国发票管理办法》第三十五条",
            "penalty_content": "没收违法所得，虚开金额在1万元以下的，可以并处5万元以下的罚款；虚开金额超过1万元的，并处5万元以上50万元以下的罚款；构成犯罪的，依法追究刑事责任。",
        },
        {
            "issue": "坐支现金",
            "characterization": "违反现金管理规定，坐支现金",
            "qualitative_reg": "《现金管理暂行条例》第十一条",
            "penalty_reg": "《现金管理暂行条例实施细则》第二十条",
            "penalty_content": "按坐支金额的10%至30%处罚。",
        },
        {
            "issue": "挤占挪用专项资金",
            "characterization": "截留、挤占、挪用财政资金/专项资金",
            "qualitative_reg": "《中华人民共和国预算法》第五十七条",
            "penalty_reg": "《财政违法行为处罚处分条例》第六条",
            "penalty_content": "责令改正，调整有关会计账目，追回有关财政资金，限期退还违法所得。对单位给予警告或者通报批评。",
        },
    ],
    "内控合规": [
        {
            "issue": "未执行政府采购",
            "characterization": "违反政府采购规定，应当实行集中采购的项目未执行政府采购",
            "qualitative_reg": "《中华人民共和国政府采购法》第七条",
            "penalty_reg": "《中华人民共和国政府采购法》第七十四条",
            "penalty_content": "责令改正，拒不改正的，停止按预算向其支付资金，由其上级行政主管部门或者有关机关依法给予其直接负责的主管人员和其他直接责任人员处分。",
        },
        {
            "issue": "合同管理不规范",
            "characterization": "合同签订与执行不规范，存在合同纠纷风险",
            "qualitative_reg": "《中华人民共和国民法典》合同编",
            "penalty_reg": None,
            "penalty_content": "责令改正，完善合同管理制度，规范合同签订和履行程序。",
        },
    ],
}

# ──────────────────────────────────────────────────────────
# 审计方法论与红旗指标
# ──────────────────────────────────────────────────────────

AUDIT_METHODOLOGY = {
    "red_flags": {
        "工程审计": [
            "招投标前已有施工痕迹或先行进场",
            "投标文件异常一致或呈规律性差异",
            "合同价与中标价实质性内容不一致",
            "设计变更和现场签证频繁且金额较大",
            "主要材料价格明显高于市场价格",
            "隐蔽工程缺乏影像资料或验收记录",
            "工程款支付超进度超比例",
            "竣工验收与实际投入使用时间间隔异常",
        ],
        "财务收支": [
            "年末大额收入或成本突击入账",
            "往来款长期挂账且对方单位异常",
            "银行账户开立数量过多且不常用",
            "发票连号、开票方与业务不符",
            "大额现金支付或现金交易频繁",
            "存货盘点差异大且无合理解释",
            "费用报销审批流程缺失或异常",
            "关联方交易价格不公允",
        ],
        "经济责任": [
            "重大决策未经集体研究或'三重一大'程序",
            "离任前突击提拔干部或大额资金调度",
            "领导干部个人批示代替制度执行",
            "下属单位或关联企业出现重大违纪违法",
            "政绩工程或形象工程痕迹明显",
            "环境保护或安全生产事故频发",
            "民生资金投入与民生改善不匹配",
        ],
    },
    "audit_methods": {
        "工程审计": [
            "看图法：对照施工图、竣工图核实工程量",
            "观察法：现场实地查看工程实际完成情况",
            "询问法：向相关人员了解核实情况",
            "调查法：外围调查参建单位关联关系",
            "开挖法：对疑点部位进行必要的开挖验证",
            "分析法：对比分析同类项目造价指标",
            "测量法：使用仪器实地测量工程量",
            "核对法：核对招投标文件、合同、结算资料一致性",
        ],
        "财务收支": [
            "顺查法：按会计业务处理顺序检查",
            "逆查法：从报表倒查至记账凭证和原始凭证",
            "详查法：对重点业务逐笔检查",
            "抽查法：随机抽样或判断抽样检查",
            "核对法：账表、账账、账证、账实核对",
            "盘存法：实物盘点核实资产",
            "比较法：横向纵向对比分析异常",
            "复算法：对重要计算结果重新验算",
        ],
    },
    "audit_procedures": [
        "审前调查，了解被审计单位基本情况",
        "风险评估，确定重要性水平和审计重点",
        "编制审计实施方案，明确审计目标和范围",
        "内部控制测试，评估控制风险",
        "实质性程序，获取充分适当审计证据",
        "审计取证，编制取证单和工作底稿",
        "审计组讨论，汇总审计发现",
        "征求被审计单位意见",
        "审计机关业务会议审议",
        "出具审计报告和审计决定",
        "跟踪审计整改落实",
    ],
}

# ──────────────────────────────────────────────────────────
# 政府投资项目审计报告框架
# ──────────────────────────────────────────────────────────

GOVERNMENT_INVESTMENT_REPORT_TEMPLATE = """
# {audit_office_name}
# 审 计 报 告

{doc_number}

被审计单位：{audited_unit}
审计项目：{project_name}

根据《中华人民共和国审计法》第二十二条规定，{audit_office_name}派出审计组，自{start_date}至{end_date}，对{audited_unit}负责建设的{project_name}进行了审计。审计工作得到了{audited_unit}和有关单位的支持和配合，审计工作进展顺利。{audited_unit}对其提供的与审计相关的会计资料、其他证明材料的真实性和完整性负责，并对此作出了书面承诺。审计组的责任是依法独立实施审计并出具审计报告。

## 一、基本情况

（一）项目概况
{project_overview}

（二）审计实施情况
{audit_implementation}

## 二、审计评价意见

{audit_evaluation}

## 三、审计发现的主要问题及处理（处罚）意见

{issues_section}

## 四、审计建议

{audit_suggestions}

{audit_office_name}
{report_date}
"""

# ──────────────────────────────────────────────────────────
# 经济责任审计报告框架（双署名、责任认定、双轨审计）
# ──────────────────────────────────────────────────────────

ECONOMIC_RESPONSIBILITY_REPORT_TEMPLATE = """
# {audit_office_name}
# 审 计 报 告
（经济责任审计）

{doc_number}

被审计领导干部：{leader_name}（{leader_position}）
被审计单位：{audited_unit}
审计项目：{leader_name}同志{start_year}至{end_year}年{position_duty}经济责任审计

根据《中华人民共和国审计法》第二十五条和《党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定》，{audit_office_name}派出审计组，自{audit_start}至{audit_end}，对{leader_name}同志{start_year}年{start_month}至{end_year}年{end_month}任{audited_unit}{leader_position}期间经济责任履行情况进行了审计，同时对相关单位进行了延伸审计。{audited_unit}和{leader_name}同志对其提供的财务会计资料以及其他相关资料的真实性、完整性负责，并对此作出了书面承诺。审计组依法独立实施审计并出具审计报告。

## 一、基本情况

（一）被审计领导干部及所在单位基本情况
{unit_basic_info}

（二）审计实施情况
{audit_implementation}

## 二、任期内主要工作和业绩

{work_achievements}

## 三、审计发现的主要问题及责任认定

{issues_with_responsibility}

（一）{leader_name}同志应当承担直接责任的问题
{direct_responsibility_issues}

（二）{leader_name}同志应当承担主管责任的问题
{leadership_responsibility_issues}

（三）{leader_name}同志应当承担领导责任的问题
{overall_responsibility_issues}

## 四、审计评价意见

{audit_evaluation}

## 五、审计处理意见和建议

{audit_suggestions}

{audit_office_name}
{report_date}
"""

RESPONSIBILITY_DEFINITIONS = {
    "direct": "直接责任：指领导干部对履行经济责任过程中的下列行为应当承担的责任：（一）直接违反法律法规、国家有关规定和单位内部管理规定的行为；（二）授意、指使、强令、纵容、包庇下属人员违反法律法规、国家有关规定和单位内部管理规定的行为；（三）未经民主决策、相关会议讨论而直接决定、批准、组织实施重大经济事项，并造成重大经济损失浪费、国有资产（资金、资源）流失等严重后果的行为；（四）主持相关会议讨论或者以其他方式研究，但是在多数人不同意的情况下直接决定、批准、组织实施重大经济事项，由于决策不当或者决策失误造成重大经济损失浪费、国有资产（资金、资源）流失等严重后果的行为；（五）其他应当承担直接责任的行为。",
    "leadership": "主管责任：指领导干部对履行经济责任过程中的下列行为应当承担的责任：（一）除直接责任外，领导干部对其直接分管或者主管的工作，不履行或者不正确履行经济责任的；（二）主持相关会议讨论或者以其他方式研究，并且在多数人同意的情况下决定、批准、组织实施重大经济事项，由于决策不当或者决策失误造成重大经济损失浪费、国有资产（资金、资源）流失等严重后果的行为；（三）其他应当承担主管责任的行为。",
    "overall": "领导责任：指领导干部对其不履行或者不正确履行经济责任的其他行为应当承担的责任。",
}

# ──────────────────────────────────────────────────────────
# 审计通知书模板
# ──────────────────────────────────────────────────────────

AUDIT_NOTICE_TEMPLATE = """
# {audit_office_name}
# 审 计 通 知 书

{doc_number}

{audited_unit}：

根据《中华人民共和国审计法》{legal_basis}规定，我局决定派出审计组，自{start_date}起，对你单位{audit_period}{audit_subject}进行审计（必要时将追溯到以前年度或者延伸审计有关单位）。请予以配合，并提供有关资料（包括电子数据资料）和必要的工作条件。

审计组组长：{team_leader}
审计组成员：{team_members}
附件：1. 审计纪律要求
      2. 被审计单位承诺书

{audit_office_name}
{issue_date}
"""

AUDIT_DECISION_TEMPLATE = """
# {audit_office_name}
# 审 计 决 定 书

{doc_number}

{recipient_unit}：

根据《中华人民共和国审计法》第四十一条规定及我局{audit_report_number}号审计报告中关于审计发现问题的处理意见，现作出如下审计决定：

{decision_content}

本决定自送达之日起生效。你单位应当自收到本决定之日起{days_limit}日内执行完毕，并将执行结果书面报告我局。

如对本决定不服，可以在本决定送达之日起60日内，向{superior_authority}或者{govern_authority}申请行政复议；或者在本决定送达之日起6个月内，向{court}人民法院提起行政诉讼。复议或者诉讼期间本决定照常执行，但法律另有规定的除外。

{audit_office_name}
{issue_date}
"""

AUDIT_TRANSFER_TEMPLATE = """
# {audit_office_name}
# 审 计 移 送 处 理 书

{doc_number}

{recipient_authority}：

我局在对{audited_unit}{audit_subject}审计过程中，发现下列事项：

{transfer_facts}

经研究认为，上述行为涉嫌违反{violated_regulation}规定，根据《中华人民共和国审计法》第四十二条规定，现将有关材料移送你单位，请依法调查处理，并将处理结果书面告知我局。

附件：相关证据材料{evidence_count}份

{audit_office_name}
{issue_date}
"""

# ──────────────────────────────────────────────────────────
# 陈奕蔚专业咨询思维框架要点
# ──────────────────────────────────────────────────────────

CHEN_YIWEI_PERSPECTIVE = {
    "core_principles": [
        "准则优先原则：先找准则条文，再给专业判断",
        "实质重于形式：不看法律形式看经济实质",
        "证据链思维：每一个结论都要有准则依据和事实证据支持",
        "风险导向：始终关注错报风险和审计证据的充分性",
        "平衡处理：在合规性和可操作性之间寻找平衡点",
    ],
    "decision_heuristics": [
        "先区分会计处理问题还是税务处理问题",
        "看是否影响当期损益还是权益性交易",
        "区分会计估计变更和会计差错更正",
        "关注同一控制下与非同一控制下的区别",
        "合并报表层面是否需要抵销调整",
        "是否属于政府补助，是与资产相关还是收益相关",
        "关联方交易是否公允，是否需要披露",
    ],
    "response_patterns": [
        "第一步：明确问题性质（会计/税务/审计/内控）",
        "第二步：引用最相关的准则条文和法规依据",
        "第三步：分析题目中的经济实质",
        "第四步：给出可操作的处理建议",
        "第五步：提示相关风险和注意事项",
    ],
    "common_scenarios": [
        "合并报表范围判断与编制",
        "长期股权投资权益法/成本法核算",
        "收入确认时点与金额判断",
        "政府补助会计处理",
        "关联方交易披露与抵销",
        "资产减值测试与计提",
        "差错更正与追溯调整",
        "现金流量表列报",
    ],
}


# ──────────────────────────────────────────────────────────
# 技能实现
# ──────────────────────────────────────────────────────────

class AuditDocumentStandardSkill(BaseSkill):
    skill_id = "audit_document_standard"
    name = "审计文书撰写通用规范"
    description = "提供审计文书格式标准、字体页码、文书种类、结构规范等通用规范指导"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.GENERATION
    keywords = ["文书", "格式", "规范", "模板", "字体", "页码", "排版", "标准", "公文"]
    patterns = [r"文书.*格式", r"公文.*规范", r"怎么写.*审计", r"审计.*模板", r"格式.*要求"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        doc_type = context.metadata.get("doc_type", "")
        standards = AUDIT_DOCUMENT_STANDARDS
        doc_list = COMMON_AUDIT_DOCUMENTS

        response_parts = ["# 审计文书撰写通用规范\n"]

        if any(kw in query for kw in ["格式", "字体", "排版", "标准"]):
            response_parts.append("## 一、文书格式标准")
            response_parts.append(f"执行标准：{standards['format_standard']}\n")
            response_parts.append("### 字体要求：")
            for k, v in standards["font_requirements"].items():
                response_parts.append(f"- {k}：{v}")
            response_parts.append("\n### 页面设置：")
            for k, v in standards["page_setup"].items():
                response_parts.append(f"- {k}：{v}")
            response_parts.append("\n### 编号规则：")
            for k, v in standards["numbering"].items():
                response_parts.append(f"- {k}：{v}")

        response_parts.append("\n## 二、主要审计文书种类：")
        for doc in doc_list:
            response_parts.append(f"- **{doc['name']}**（`{doc['type']}`）：法律依据 {doc['legal_basis']}")

        response_parts.append("\n## 三、通用撰写要求：")
        response_parts.append("1. **实事求是**：以事实为依据，以法律为准绳")
        response_parts.append("2. **客观公正**：立场中立，不偏不倚")
        response_parts.append("3. **要素齐全**：时间、地点、主体、事实、依据、责任、意见")
        response_parts.append("4. **数字准确**：金额、数量、比例等数据精确无误")
        response_parts.append("5. **法规正确**：引用法规条文准确，定性处罚配对适当")
        response_parts.append("6. **语言规范**：使用规范书面语，避免歧义")
        response_parts.append("7. **程序合法**：符合法定审批送达程序")

        response = "\n".join(response_parts)
        return SkillResult.success(
            data={
                "standards": standards,
                "document_types": doc_list,
                "doc_type_requested": doc_type,
            },
            response=response,
            actions=["select_template", "generate_document"],
            suggestions=["请告知需要撰写的具体文书类型", "可提供审计发现问题列表生成对应文书"],
            confidence=0.9,
        )


class GovernmentInvestmentReportSkill(BaseSkill):
    skill_id = "government_investment_report"
    name = "政府投资项目审计报告撰写"
    description = "依据《政府投资条例》和审计法撰写政府投资项目审计报告，包含项目概况、审计评价、问题定性、处理意见、审计建议"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.GENERATION
    keywords = ["政府投资", "投资审计", "工程审计", "项目审计", "审计报告", "工程结算", "竣工决算"]
    patterns = [r"政府投资.*报告", r"工程.*审计报告", r"项目.*审计报告", r"撰写.*投资审计", r"竣工.*报告"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        # G5（N55 c）：本技能产出"政府投资项目审计报告"并给出 download_docx，
        # 所以它要么是**过了门禁的**文书，要么正文里必须带着"没校验过"的横幅。
        refusal, gate_note = await _gate_or_banner(context, doc_label="政府投资项目审计报告")
        if refusal is not None:
            return SkillResult.fail(
                refusal,
                {"template_type": "government_investment_audit_report"},
            )
        metadata = context.metadata
        issues = metadata.get("issues", []) or context.get("issues", [])
        project_name = metadata.get("project_name", "某政府投资项目")
        audited_unit = metadata.get("audited_unit", "某建设单位")
        audit_office = metadata.get("audit_office", "XX审计局")
        start_date = metadata.get("start_date", "XXXX年XX月XX日")
        end_date = metadata.get("end_date", "XXXX年XX月XX日")
        report_date = metadata.get("report_date", "XXXX年XX月XX日")
        doc_number = metadata.get("doc_number", f"{audit_office}审投报〔{report_date[:4]}〕X号")

        if not issues:
            issues_text = context.query
            if issues_text and len(issues_text) > 50:
                issues = [{"issue": issues_text, "severity": "medium", "regulation_basis": "待补充"}]

        issues_section = self._format_issues(issues)
        evaluation = metadata.get("evaluation", f"审计结果表明，{audited_unit}提供的工程资料基本真实地反映了项目财务状况，但审计也发现项目在建设管理、工程造价等方面存在一些问题，需要加以纠正和改进。")
        suggestions = metadata.get("suggestions", "1. 严格执行基本建设程序，规范工程招投标管理；\n2. 加强工程造价审核，严格控制建设成本；\n3. 完善工程变更签证审批程序；\n4. 及时办理工程竣工财务决算。")

        report = GOVERNMENT_INVESTMENT_REPORT_TEMPLATE.format(
            audit_office_name=audit_office,
            doc_number=doc_number,
            audited_unit=audited_unit,
            project_name=project_name,
            start_date=start_date,
            end_date=end_date,
            project_overview=metadata.get("overview", f"    {project_name}位于{metadata.get('location', 'XX地点')}，建设内容主要包括{metadata.get('content', '主体工程及配套设施')}，项目概算投资{metadata.get('budget', _ph('概算投资(万元)'))}万元，资金来源为{metadata.get('funding', '财政资金')}。项目于{metadata.get('commence_date', 'XXXX年XX月')}开工，{metadata.get('completion_date', 'XXXX年XX月')}完工。"),
            audit_implementation=metadata.get("implementation", "    本次审计以建设单位提供的会计资料、工程招投标文件、合同、工程结算资料等为基础，重点审计了项目建设程序、工程招投标、合同管理、工程造价、财务收支等情况。"),
            audit_evaluation=f"    {evaluation}",
            issues_section=issues_section,
            audit_suggestions=suggestions,
            report_date=report_date,
        )
        # 横幅/通过说明必须进**文书正文**（data["content"] 才是 download_docx 的内容）
        report = report + gate_note

        _missing = _scan_missing(metadata, {
            "start_date": "审计开始日期",
            "end_date": "审计结束日期",
            "report_date": "报告日期",
            "location": "项目地点",
            "content": "建设内容",
            "budget": "概算投资(万元)",
            "commence_date": "开工日期",
            "completion_date": "完工日期",
        })

        response = f"# 政府投资项目审计报告已生成\n\n## 项目: {project_name}\n\n报告摘要:\n- 被审计单位: {audited_unit}\n- 审计发现问题数: {len(issues)}\n- 文书格式: 符合GB/T9704-1999公文格式\n\n报告正文预览:\n{report[:1500]}...\n\n(完整报告请查看data.content)"

        return SkillResult.success(
            data={
                "template_type": "government_investment_audit_report",
                "doc_number": doc_number,
                "content": report,
                "project_name": project_name,
                "issues_count": len(issues),
                "word_count": len(report),
                "missing_fields": _missing,
            },
            response=response,
            actions=["download_docx", "edit_report", "generate_decision"],
            suggestions=[
                "补充项目详细概况后生成完整报告",
                "可根据问题自动生成审计决定书",
            ] + _missing_hint(_missing),
            confidence=_conf_with_missing(0.85, _missing),
        )

    def _format_issues(self, issues: list[dict]) -> str:
        if not issues:
            return "    本次审计未发现重大问题。"
        lines = []
        for idx, issue in enumerate(issues, 1):
            title = issue.get("issue", f"问题{idx}")
            amount = issue.get("amount")
            reg = issue.get("regulation_basis", "")
            penalty = ""
            for cat_issues in REGULATION_PAIRING.values():
                for std_issue in cat_issues:
                    if any(kw in title for kw in std_issue["issue"].split("/")):
                        penalty = std_issue.get("penalty_content", "")
                        if not reg:
                            reg = f"{std_issue['qualitative_reg']}、{std_issue['penalty_reg']}"
                        break
            amount_text = f"涉及金额{amount}万元" if amount else ""
            lines.append(f"### （{idx}）{title}")
            lines.append(f"    {amount_text}。违反了{reg}的规定。根据{penalty[:100] if penalty else '相关规定'}，决定予以{issue.get('penalty', '纠正并调整相关账目')}。")
            lines.append("")
        return "\n".join(lines)


class EconomyResponsibilityReportSkill(BaseSkill):
    skill_id = "economy_responsibility_report"
    name = "经济责任审计报告撰写（双署名、责任认定、双轨审计）"
    description = "撰写领导干部经济责任审计报告，支持双署名、三类责任认定（直接责任/主管责任/领导责任）、双轨审计（单位+个人）"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.GENERATION
    keywords = ["经济责任", "离任审计", "责任认定", "领导干部", "双署名", "任期审计", "经责审计", "任期", "离任", "责任"]
    patterns = [r"经济责任.*报告", r"离任.*审计", r"任期.*审计", r"责任认定", r"领导干部.*审计", r"经责.*报告", r"怎么写.*经济责任", r"经济责任.*怎么"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        # G5（N55 d）：经济责任审计报告同样是一份对外文书，同一套规矩。
        refusal, gate_note = await _gate_or_banner(context, doc_label="经济责任审计报告")
        if refusal is not None:
            return SkillResult.fail(refusal, {"template_type": "economic_responsibility_audit_report"})
        metadata = context.metadata
        issues = metadata.get("issues", []) or context.get("issues", [])
        leader_name = metadata.get("leader_name", _ph("领导干部姓名"))
        leader_position = metadata.get("leader_position", "党组书记、局长")
        audited_unit = metadata.get("audited_unit", "XX单位")
        audit_office = metadata.get("audit_office", "XX审计局")

        direct_issues = [i for i in issues if i.get("responsibility") == "direct" or (i.get("severity") == "high" and "直接" in str(i.get("responsible_behavior", "")))]
        leadership_issues = [i for i in issues if i.get("responsibility") == "leadership"]
        overall_issues = [i for i in issues if i.get("responsibility") == "overall" or (i not in direct_issues and i not in leadership_issues)]

        def format_resp_issues(issue_list: list[dict], resp_type: str) -> str:
            if not issue_list:
                return "    无此类问题。"
            lines = []
            for idx, issue in enumerate(issue_list, 1):
                lines.append(f"    {idx}. {issue.get('issue', '问题')}")
                if issue.get("amount"):
                    lines.append(f"      涉及金额：{issue['amount']}万元")
                lines.append(f"      {RESPONSIBILITY_DEFINITIONS[resp_type][:50]}...")
            return "\n".join(lines)

        report = ECONOMIC_RESPONSIBILITY_REPORT_TEMPLATE.format(
            audit_office_name=audit_office,
            doc_number=metadata.get("doc_number", f"{audit_office}审责报〔2025〕X号"),
            leader_name=leader_name,
            leader_position=leader_position,
            audited_unit=audited_unit,
            start_year=metadata.get("start_year", "20XX"),
            end_year=metadata.get("end_year", "20XX"),
            position_duty=leader_position,
            audit_start=metadata.get("audit_start", "XXXX年XX月XX日"),
            audit_end=metadata.get("audit_end", "XXXX年XX月XX日"),
            start_month=metadata.get("start_month", "XX月"),
            end_month=metadata.get("end_month", "XX月"),
            unit_basic_info=metadata.get("basic_info", f"    {audited_unit}为{metadata.get('unit_type', '行政单位')}，主要职责是{metadata.get('duty', 'XXX')}。{leader_name}同志自{metadata.get('appoint_date', 'XXXX年XX月')}起任{audited_unit}{leader_position}，主持全面工作。"),
            audit_implementation=metadata.get("implementation", "    本次审计以{leader_name}同志任职期间单位财政财务收支及有关经济活动为基础，重点审计了重大经济决策、财政财务管理、内控制度建设、个人廉洁自律等情况。"),
            work_achievements=metadata.get("achievements", f"    {leader_name}同志任职期间，{audited_unit}在{metadata.get('achievement_desc', '推动事业发展方面做了一定工作')}。"),
            issues_with_responsibility=f"    本次审计共发现{len(issues)}个问题，其中{leader_name}同志应承担直接责任的问题{len(direct_issues)}个，主管责任的问题{len(leadership_issues)}个，领导责任的问题{len(overall_issues)}个。",
            direct_responsibility_issues=format_resp_issues(direct_issues, "direct"),
            leadership_responsibility_issues=format_resp_issues(leadership_issues, "leadership"),
            overall_responsibility_issues=format_resp_issues(overall_issues, "overall"),
            audit_evaluation=metadata.get("evaluation", f"    审计结果表明，{leader_name}同志任职期间{metadata.get('eval_comment', '基本能够履行经济责任，但在财务管理等方面存在一些问题')}。"),
            audit_suggestions=metadata.get("suggestions", "1. 强化法治意识，严格执行财经法规；\n2. 完善'三重一大'决策程序，规范权力运行；\n3. 加强内部控制，防范廉政风险。"),
            report_date=metadata.get("report_date", "XXXX年XX月XX日"),
        )
        report = report + gate_note  # G5：横幅或"已过门禁"的说明进正文

        _missing = _scan_missing(metadata, {
            "leader_name": "领导干部姓名",
            "start_year": "任职起始年份",
            "end_year": "任职截止年份",
            "audit_start": "审计开始日期",
            "audit_end": "审计结束日期",
            "appoint_date": "任职日期",
            "duty": "主要职责",
        })

        response = f"# 经济责任审计报告已生成\n\n## 审计对象: {leader_name}同志（{leader_position}）\n\n- 被审计单位: {audited_unit}\n- 问题总数: {len(issues)}个\n- 直接责任: {len(direct_issues)}个\n- 主管责任: {len(leadership_issues)}个\n- 领导责任: {len(overall_issues)}个\n\n责任认定标准:\n- 直接责任: 直接违反或授意、指使、强令、纵容、包庇\n- 主管责任: 对分管/主管工作不履行或不正确履责\n- 领导责任: 其他不履行或不正确履责情形\n\n报告预览:\n{report[:1500]}..."

        return SkillResult.success(
            data={
                "template_type": "economic_responsibility_audit_report",
                "leader_name": leader_name,
                "content": report,
                "responsibility_breakdown": {
                    "direct": len(direct_issues),
                    "leadership": len(leadership_issues),
                    "overall": len(overall_issues),
                },
                "responsibility_definitions": RESPONSIBILITY_DEFINITIONS,
                "issues_count": len(issues),
                "missing_fields": _missing,
            },
            response=response,
            actions=["download_docx", "edit_report"],
            suggestions=[
                "请补充重大经济决策事项",
                "界定每个问题的具体责任类型",
            ] + _missing_hint(_missing),
            confidence=_conf_with_missing(0.85, _missing),
        )


class AuditNoticeAndReferralSkill(BaseSkill):
    skill_id = "audit_notice_and_referral"
    name = "审计通知书、决定书、移送处理书撰写"
    description = "撰写审计通知书（含各类法律依据）、审计决定书、审计移送处理书等法定审计文书"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.GENERATION
    keywords = ["通知书", "决定书", "移送书", "处罚决定", "审计通知", "移送处理", "处罚告知"]
    patterns = [r"审计通知", r"审计决定", r"移送.*处理", r"处罚.*决定", r"撰写.*通知", r"送达.*文书"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        metadata = context.metadata
        doc_type = metadata.get("doc_type", "audit_notice")
        # G5（N55 d）：决定书与移送处理书都是**对外发出**的法定文书，与其余五条
        # 产出方同一口径过门禁；审计通知书在审计实施前就要送达，那时结论还不存在，
        # 拦它等于把审计本身拦住 —— 绑定约束里"过程文书不得新增阻断"覆盖这一支，
        # 所以它只带横幅、不被门禁拦（裁定同时记在 docs/KNOWN_GAPS.md N55）。
        if doc_type in {"audit_decision", "audit_transfer"}:
            refusal, gate_note = await _gate_or_banner(context, doc_label={"audit_decision": "审计决定书", "audit_transfer": "审计移送处理书"}[doc_type])
            if refusal is not None:
                return SkillResult.fail(refusal, {"doc_type": doc_type})
        else:
            # 过程文书：`gate_it=False` ⇒ 永不拒绝，只在正文里留一句可见的说明
            _refusal, gate_note = await _gate_or_banner(
                context, doc_label="审计通知书", gate_it=False,
            )
        audit_office = metadata.get("audit_office", "XX审计局")
        audited_unit = metadata.get("audited_unit", "XX单位")
        doc_number = metadata.get("doc_number", "")
        issue_date = metadata.get("issue_date", "XXXX年XX月XX日")

        doc_templates = {
            "audit_notice": ("审计通知书", AUDIT_NOTICE_TEMPLATE, {
                "legal_basis": metadata.get("legal_basis", "第二十二条（政府投资）/第二十五条（经济责任）"),
                "audit_subject": metadata.get("audit_subject", "XXXX年度财政财务收支"),
                "audit_period": metadata.get("audit_period", "XXXX年度"),
                "start_date": metadata.get("start_date", "XXXX年XX月XX日"),
                "team_leader": metadata.get("team_leader", _ph("审计组组长")),
                "team_members": metadata.get("team_members", _ph("审计组成员")),
            }),
            "audit_decision": ("审计决定书", AUDIT_DECISION_TEMPLATE, {
                "recipient_unit": audited_unit,
                "audit_report_number": metadata.get("audit_report_number", "XX审报〔2025〕X号"),
                "decision_content": metadata.get("decision_content", "    一、关于XXX问题，决定予以纠正，调整相关会计账目。\n    二、关于XXX问题，决定处以罚款XX元。"),
                "days_limit": metadata.get("days_limit", "90"),
                "superior_authority": metadata.get("superior_authority", "XX市审计局"),
                "govern_authority": metadata.get("govern_authority", "XX人民政府"),
                "court": metadata.get("court", "XX区人民"),
            }),
            "audit_transfer": ("审计移送处理书", AUDIT_TRANSFER_TEMPLATE, {
                "recipient_authority": metadata.get("recipient_authority", "XX纪委监委/XX公安局"),
                "audited_unit": audited_unit,
                "audit_subject": metadata.get("audit_subject", "XXXX年度审计"),
                "transfer_facts": metadata.get("transfer_facts", "    审计发现，XXX涉嫌存在以下违纪违法事实：\n    1. XXX\n    2. XXX"),
                "violated_regulation": metadata.get("violated_regulation", "《中华人民共和国刑法》/《中国共产党纪律处分条例》"),
                "evidence_count": metadata.get("evidence_count", "X"),
            }),
        }

        if doc_type not in doc_templates:
            available_types = [f"- {k}: {v[0]}" for k, v in doc_templates.items()]
            return SkillResult.success(
                data={"available_types": list(doc_templates.keys())},
                response="请指定文书类型。可用文书类型:\n" + "\n".join(available_types),
                actions=["select_doc_type"],
                suggestions=["可选类型: audit_notice/audit_decision/audit_transfer"],
                confidence=0.6,
            )

        type_name, template, extra_params = doc_templates[doc_type]
        doc_type_codes = {
            "audit_notice": "审通",
            "audit_decision": "审决",
            "audit_transfer": "审移",
        }
        doc_code = doc_type_codes.get(doc_type, "审文")
        params = {
            "audit_office_name": audit_office,
            "doc_number": doc_number or f"{audit_office}{doc_code}〔{issue_date[:4]}〕X号",
            "audited_unit": audited_unit,
            "issue_date": issue_date,
            **extra_params,
        }
        content = template.format(**params)
        content = content + gate_note  # G5：横幅/通过说明进文书正文（download_docx 用的就是它）

        _specs = {
            "audit_notice": {"audit_subject": "审计事项", "audit_period": "审计期间", "start_date": "审计开始日期", "team_leader": "审计组组长", "team_members": "审计组成员"},
            "audit_decision": {"decision_content": "处理决定内容"},
            "audit_transfer": {"transfer_facts": "移送事实"},
        }
        _missing = _scan_missing(metadata, _specs.get(doc_type, {}))

        response = f"# {type_name}已生成\n\n文书类型: {type_name}\n发文字号: {params['doc_number']}\n\n正文预览:\n{content[:1000]}..."

        return SkillResult.success(
            data={
                "doc_type": doc_type,
                "type_name": type_name,
                "content": content,
                "doc_number": params["doc_number"],
                "available_types": list(doc_templates.keys()),
                "missing_fields": _missing,
            },
            response=response,
            actions=["download_docx", "customize_content", "generate_all_set"],
            suggestions=[
                "审计通知书需在审计实施3日前送达",
                "审计决定书需告知复议诉讼权利",
                "移送处理书需附证据材料",
            ] + _missing_hint(_missing),
            confidence=_conf_with_missing(0.9, _missing),
        )


class LawReferenceSkill(BaseSkill):
    skill_id = "audit_law_reference"
    name = "法规引用与问题定性配对指南"
    description = "审计问题定性与法规引用智能配对，提供定性条款+处罚条款的精准对应"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.REGULATION
    keywords = ["法规", "定性", "引用", "条款", "处罚", "依据", "违反", "规定", "处理处罚"]
    patterns = [r"引用.*法规", r"怎么定性", r"违反.*规定", r"处罚.*依据", r"定性.*条款", r"法规.*配对"]

    def _get_all_issue_keywords(self) -> list[tuple]:
        all_issue_keywords = []
        for category, issues in REGULATION_PAIRING.items():
            for issue in issues:
                issue_keywords = issue["issue"].split("/")
                all_issue_keywords.extend([(category, issue, kw) for kw in issue_keywords])
        return all_issue_keywords

    def _keyword_match(self, query: str, category_filter: str) -> list[dict]:
        matched_pairings = []
        all_issue_keywords = self._get_all_issue_keywords()
        scored_matches = []
        for category, issue, kw in all_issue_keywords:
            if kw in query:
                scored_matches.append((len(kw), category, issue))
        scored_matches.sort(key=lambda x: -x[0])
        seen_issues = set()
        for _score, category, issue in scored_matches:
            issue_key = f"{category}_{issue['issue']}"
            if issue_key not in seen_issues:
                if not category_filter or category in category_filter:
                    matched_pairings.append({"category": category, **issue})
                    seen_issues.add(issue_key)
                    if len(matched_pairings) >= 5:
                        break
        return matched_pairings

    def _fuzzy_match(self, query: str, category_filter: str, matched_pairings: list[dict]) -> list[dict]:
        if matched_pairings or not query:
            return matched_pairings
        for category, issues in REGULATION_PAIRING.items():
            if category_filter and category not in category_filter:
                continue
            for issue in issues:
                issue_text = issue["issue"] + issue["characterization"]
                query_words = [w for w in re.split(r"[，。？\s]", query) if len(w) >= 2]
                match_count = sum(1 for w in query_words if w in issue_text)
                if match_count >= 1:
                    matched_pairings.append({"category": category, **issue})
                    if len(matched_pairings) >= 5:
                        break
            if len(matched_pairings) >= 5:
                break
        return matched_pairings

    def _build_matched_response(self, pairings: list[dict]) -> list[str]:
        parts = []
        current_cat = ""
        for pairing in pairings[:10]:
            if pairing["category"] != current_cat:
                current_cat = pairing["category"]
                parts.append(f"\n## 【{current_cat}】")
            parts.append(f"\n### {pairing['issue']}")
            parts.append(f"- **问题定性**: {pairing['characterization']}")
            parts.append(f"- **定性依据**: {pairing['qualitative_reg']}")
            if pairing.get("penalty_reg"):
                parts.append(f"- **处罚依据**: {pairing['penalty_reg']}")
            if pairing.get("penalty_content"):
                parts.append(f"- **处理处罚内容**: {pairing['penalty_content']}")
        return parts

    def _build_default_response(self) -> list[str]:
        return [
            "\n## 常用定性处罚法规索引:",
            "\n### 一、财政违法行为",
            "- 定性：《财政违法行为处罚处分条例》对应条款",
            "- 处理：责令改正、调整账目、追回资金、没收违法所得",
            "\n### 二、建设工程类违法",
            "- 招投标违法：《招标投标法》第49-59条",
            "- 质量违法：《建设工程质量管理条例》第54-77条",
            "\n### 三、财务会计违法",
            "- 会计法：《中华人民共和国会计法》第42-49条",
            "- 发票违法：《发票管理办法》第33-39条",
            "\n### 四、税收违法",
            "- 《税收征收管理法》第60-86条",
            "\n*提示：请提供具体问题描述，我将为您精准配对定性和处罚条款。*",
        ]

    def _build_response(self, query: str, matched_pairings: list[dict]) -> str:
        response_parts = ["# 审计问题定性与法规引用配对指南\n"]
        if query:
            response_parts.append(f"## 查询关键词: {query}\n")
        if matched_pairings:
            response_parts.extend(self._build_matched_response(matched_pairings))
        else:
            response_parts.extend(self._build_default_response())
        return "\n".join(response_parts)

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        category_filter = context.metadata.get("category", "")
        matched_pairings = self._keyword_match(query, category_filter)
        matched_pairings = self._fuzzy_match(query, category_filter, matched_pairings)
        response = self._build_response(query, matched_pairings)
        return SkillResult.success(
            data={
                "pairings": matched_pairings,
                "regulation_library": REGULATION_PAIRING,
                "query": query,
            },
            response=response,
            actions=["pair_issue", "view_full_law"],
            suggestions=["请描述具体问题，获得精准的定性处罚配对", "可指定审计领域缩小查询范围: 工程审计/财务收支/内控合规"],
            confidence=0.85 if matched_pairings else 0.7,
        )


class AuditMethodologySkill(BaseSkill):
    skill_id = "audit_methodology"
    name = "审计方法论、常见问题发现技巧、红旗指标"
    description = "提供各审计领域的红旗预警指标、审计方法技巧、审计程序指引"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.ANALYSIS
    keywords = ["方法", "技巧", "红旗", "预警", "风险点", "怎么查", "如何审", "审计程序", "发现问题", "如何发现", "怎么发现", "审计技巧", "检查方法"]
    patterns = [r"怎么.*审计", r"如何.*发现", r"审计.*方法", r"红旗.*指标", r"风险.*点", r"审计.*技巧", r"怎么.*查", r"如何.*审", r"怎么发现", r"发现.*问题"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        focus_area = context.metadata.get("area", "")

        relevant_red_flags = []
        relevant_methods = []

        if focus_area:
            if focus_area in AUDIT_METHODOLOGY["red_flags"]:
                relevant_red_flags = AUDIT_METHODOLOGY["red_flags"][focus_area]
            if focus_area in AUDIT_METHODOLOGY["audit_methods"]:
                relevant_methods = AUDIT_METHODOLOGY["audit_methods"][focus_area]
        else:
            area_keywords = {
                "工程审计": ["工程", "投资", "项目", "建设", "施工"],
                "财务收支": ["财务", "会计", "凭证", "账簿", "资金", "发票"],
                "经济责任": ["经济责任", "领导", "责任", "决策", "任期"],
            }
            for area, keywords in area_keywords.items():
                if any(kw in query for kw in keywords):
                    focus_area = area
                    if area in AUDIT_METHODOLOGY["red_flags"]:
                        relevant_red_flags = AUDIT_METHODOLOGY["red_flags"][area]
                    if area in AUDIT_METHODOLOGY["audit_methods"]:
                        relevant_methods = AUDIT_METHODOLOGY["audit_methods"][area]
                    break

        response_parts = ["# 审计方法论与红旗指标指引\n"]

        if focus_area:
            response_parts.append(f"## 当前关注领域: {focus_area}\n")
        else:
            response_parts.append("## 请选择关注领域或描述具体问题，我将提供针对性方法指引\n")
            for area in AUDIT_METHODOLOGY["red_flags"].keys():
                response_parts.append(f"- {area}")

        if relevant_red_flags:
            response_parts.append(f"\n### 🚩 {focus_area}红旗指标（风险预警信号）")
            for idx, flag in enumerate(relevant_red_flags, 1):
                response_parts.append(f"{idx}. ⚠️ {flag}")

        if relevant_methods:
            response_parts.append("\n### 🔍 常用审计方法")
            for idx, method in enumerate(relevant_methods, 1):
                response_parts.append(f"{idx}. {method}")

        if not focus_area or query == "":
            response_parts.append("\n### 📋 通用审计程序指引")
            for idx, proc in enumerate(AUDIT_METHODOLOGY["audit_procedures"], 1):
                response_parts.append(f"{idx}. {proc}")

        response = "\n".join(response_parts)
        return SkillResult.success(
            data={
                "methodology": AUDIT_METHODOLOGY,
                "focus_area": focus_area,
                "red_flags": relevant_red_flags,
                "audit_methods": relevant_methods,
                "audit_procedures": AUDIT_METHODOLOGY["audit_procedures"],
            },
            response=response,
            actions=["apply_method", "create_checklist"],
            suggestions=["指定审计领域: 工程审计/财务收支/经济责任", "描述具体场景获取针对性审计技巧"],
            confidence=0.85,
        )


class ChenYiweiPerspectiveSkill(BaseSkill):
    skill_id = "chen_yiwei_perspective"
    name = "陈奕蔚会计准则专业咨询视角"
    description = "基于陈奕蔚24年3000万字答疑精华，提供企业会计准则、合并报表、收入确认等会计审计专业判断"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.REGULATION
    keywords = ["会计准则", "陈奕蔚", "会计处理", "合并报表", "收入确认", "权益性交易", "陈版", "会计视野", "权益法", "成本法", "长期股权投资", "会计核算", "企业会计准则"]
    patterns = [r"会计.*处理", r"准则.*怎么", r"合并.*报表", r"收入.*确认", r"权益法", r"成本法", r"陈版", r"陈奕蔚", r"股权投资", r"怎么核算", r"会计.*核算"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        perspective = CHEN_YIWEI_PERSPECTIVE

        response_parts = ["# 会计准则专业咨询（陈奕蔚视角）\n"]
        response_parts.append("陈奕蔚，会计视野论坛版主，中审众环会计师事务所合伙人，24年3000万字答疑精华提炼。\n")

        response_parts.append("## 🔑 核心思维模型")
        for idx, principle in enumerate(perspective["core_principles"], 1):
            response_parts.append(f"{idx}. {principle}")

        response_parts.append("\n## 🧠 决策启发式（10条）")
        for idx, heuristic in enumerate(perspective["decision_heuristics"], 1):
            response_parts.append(f"{idx}. {heuristic}")

        response_parts.append("\n## 📝 专业回答工作流")
        for idx, step in enumerate(perspective["response_patterns"], 1):
            response_parts.append(f"{idx}. {step}")

        response_parts.append("\n## 💡 常见问题领域")
        for _idx, scenario in enumerate(perspective["common_scenarios"], 1):
            response_parts.append(f"- {scenario}")

        if query:
            response_parts.append(f"\n## 您的问题: {query}\n")
            response_parts.append("专业分析思路:")
            response_parts.append("1. 首先区分问题属于会计处理、税务处理、审计程序还是内控问题")
            response_parts.append("2. 检索最相关的《企业会计准则》具体条文")
            response_parts.append("3. 分析交易的经济实质而非法律形式")
            response_parts.append("4. 结合陈版答疑中的类似案例判断")
            response_parts.append("5. 给出会计处理建议，提示税务影响和审计关注点")
            response_parts.append("\n*请提供更具体的业务背景（如交易结构、合同条款等），以便给出精准判断。*")

        response = "\n".join(response_parts)
        return SkillResult.success(
            data={
                "perspective_framework": perspective,
                "query": query,
            },
            response=response,
            actions=["ask_followup", "search_standards"],
            suggestions=[
                "请提供具体业务背景和交易结构",
                "会计问题请说明: 主体类型、交易对手、业务实质",
                "合并报表问题请说明: 股权比例、控制判断、交易类型"
            ],
            confidence=0.8,
        )
