"""审计文书 DOCX 生成器 - 生成排版规范的审计文书。

支持的文书类型:
  - 审计通知书
  - 审计报告
  - 审计决定书
  - 审计取证单
  - 审计工作底稿
  - 审计摘要
  - 审计实施方案

排版规范:
  - 标题: 黑体/宋体, 二号/小三, 居中
  - 正文: 仿宋_GB2312, 三号/小三, 首行缩进2字符
  - 行距: 固定值28磅
  - 页边距: 上3.7cm, 下3.5cm, 左2.8cm, 右2.6cm (符合党政机关公文格式)
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.core.logging import get_logger

logger = get_logger("audit.doc_gen")


def _set_font(run, name_cn: str = "仿宋_GB2312", name_en: str = "Times New Roman", size: int = 16, bold: bool = False):
    """设置 run 的字体（兼容不同 python-docx 版本）。"""
    run.font.name = name_en
    run.font.size = Pt(size)
    run.font.bold = bold
    try:
        from docx.oxml.ns import qn
        run._element.rPr.rFonts.set(qn('w:eastAsia'), name_cn)
    except Exception:
        pass


def Pt(half_points: int):
    from docx.shared import Pt as _Pt
    return _Pt(half_points)


def Cm(cm: float):
    from docx.shared import Cm as _Cm
    return _Cm(cm)


def generate_docx(template_type: str, variables: dict, output_path: str | Path) -> Path:
    """生成 DOCX 格式审计文书。

    Args:
        template_type: 模板类型 (audit_notice/audit_report/audit_decision/audit_evidence/audit_worksheet/audit_summary)
        variables: 模板变量
        output_path: 输出路径

    Returns:
        生成文件的 Path
    """
    from docx import Document
    from docx.shared import Cm as DCm, Pt as DPt

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()

    for section in doc.sections:
        section.top_margin = DCm(3.7)
        section.bottom_margin = DCm(3.5)
        section.left_margin = DCm(2.8)
        section.right_margin = DCm(2.6)

    style = doc.styles['Normal']
    style.font.name = 'Times New Roman'
    style.font.size = DPt(16)
    try:
        from docx.oxml.ns import qn
        style.element.rPr.rFonts.set(qn('w:eastAsia'), '仿宋_GB2312')
    except Exception:
        pass

    now = datetime.now()
    project_name = variables.get("project_name", variables.get("project", ""))
    project_id = variables.get("project_id", "")
    audited_unit = variables.get("audited_unit", variables.get("unit", ""))
    audit_period = variables.get("audit_period", variables.get("period", ""))
    audit_team = variables.get("audit_team", variables.get("team", "审计组"))
    team_leader = variables.get("team_leader", variables.get("leader", ""))
    findings = variables.get("findings", [])
    content = variables.get("content", "")

    if template_type == "audit_notice":
        _gen_audit_notice(doc, project_name, audited_unit, audit_period, audit_team, team_leader, now, project_id, content)
    elif template_type == "audit_report":
        _gen_audit_report(doc, project_name, audited_unit, audit_period, findings, now, project_id)
    elif template_type == "audit_decision":
        _gen_audit_decision(doc, project_name, audited_unit, findings, now, project_id)
    elif template_type == "audit_evidence":
        _gen_audit_evidence(doc, project_name, audited_unit, variables, now, project_id)
    elif template_type == "audit_worksheet":
        _gen_audit_worksheet(doc, project_name, audited_unit, variables, now, project_id)
    elif template_type == "audit_summary":
        _gen_audit_summary(doc, project_name, audited_unit, audit_period, findings, now, project_id)
    elif template_type == "audit_implementation_plan":
        _gen_audit_implementation_plan(doc, variables, now, project_id)
    else:
        _gen_audit_notice(doc, project_name, audited_unit, audit_period, audit_team, team_leader, now, project_id, content)

    doc.save(str(output_path))
    logger.info("DOCX 文书已生成: %s (type=%s)", output_path, template_type)
    return output_path


def _add_title(doc, text: str, font_cn: str = "方正小标宋简体", size: int = 22, space_after: int = 20):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt as DPt
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = DPt(space_after)
    p.paragraph_format.space_before = DPt(0)
    run = p.add_run(text)
    _set_font(run, font_cn, "Times New Roman", size, bold=True)
    return p


def _add_subtitle(doc, text: str, font_cn: str = "黑体", size: int = 16, align=None):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt as DPt
    p = doc.add_paragraph()
    p.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = DPt(6)
    p.paragraph_format.space_after = DPt(6)
    p.paragraph_format.line_spacing = DPt(28)
    run = p.add_run(text)
    _set_font(run, font_cn, "Times New Roman", size, bold=True)
    return p


def _add_body(doc, text: str, indent: bool = True, bold: bool = False, font_cn: str = "仿宋_GB2312", size: int = 16):
    from docx.shared import Pt as DPt
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = DPt(28)
    p.paragraph_format.space_before = DPt(0)
    p.paragraph_format.space_after = DPt(0)
    if indent:
        p.paragraph_format.first_line_indent = DPt(size * 2)
    run = p.add_run(text)
    _set_font(run, font_cn, "Times New Roman", size, bold=bold)
    return p


def _add_signoff(doc, lines: list[str]):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt as DPt
    for _ in range(2):
        doc.add_paragraph()
    for line in lines:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p.paragraph_format.line_spacing = DPt(28)
        run = p.add_run(line)
        _set_font(run, "仿宋_GB2312", "Times New Roman", 16)


# ─── 各类文书生成函数 ───

def _gen_audit_notice(doc, project_name, unit, period, team, leader, now, project_id, content=""):
    _add_title(doc, "审 计 通 知 书", size=22)
    _add_body(doc, f"{unit}：", indent=False, bold=True)
    if content and content.strip():
        for line in content.strip().split('\n'):
            line = line.strip()
            if line:
                _add_body(doc, line)
    else:
        _add_body(doc, f"根据《中华人民共和国审计法》的规定和年度审计工作计划安排，决定派出审计组，自{now.strftime('%Y年%m月%d日')}起，对你单位{project_name or '相关事项'}进行审计（审计期间：{period or '以实际为准'}）。请予以积极配合，并提供必要的工作条件和有关资料。")
        _add_body(doc, "审计组组长：" + (leader or "（另行通知）"))
        _add_body(doc, f"审计组成员：{team}成员（另行通知）")
        _add_body(doc, '审计纪律：审计人员将严格遵守审计“四严禁”工作要求和“八不准”工作纪律。')
    if project_id:
        _add_body(doc, f"（项目编号：{project_id}）", indent=False)
    _add_signoff(doc, [
        "审计机关（盖章）",
        now.strftime("%Y年%m月%d日"),
    ])


def _gen_audit_report(doc, project_name, unit, period, findings, now, project_id):
    _add_title(doc, (project_name or "审计项目") + "审计报告", size=22)

    _add_subtitle(doc, "一、审计概况")
    _add_body(doc, f"受派出，审计组于{period or now.strftime('%Y年')}期间对{unit or '被审计单位'}{project_name or '相关事项'}进行了审计。审计工作严格按照《中华人民共和国国家审计准则》及相关审计规范执行。")

    _add_subtitle(doc, "二、审计依据")
    _add_body(doc, "本次审计依据《中华人民共和国审计法》《中华人民共和国国家审计准则》等法律法规，以及相关审计准则和规范性文件开展。")

    _add_subtitle(doc, "三、被审计单位基本情况")
    _add_body(doc, f"{unit or '被审计单位'}基本情况概述（待补充）。")

    _add_subtitle(doc, "四、审计评价意见")
    _add_body(doc, "经审计，被审计单位在相关领域基本能够遵守财经法规，财务管理较为规范，但也发现了一些问题需要纠正和改进。")

    _add_subtitle(doc, "五、审计发现的主要问题")
    if findings:
        for i, f in enumerate(findings, 1):
            desc = f.get("description", f.get("title", "")) if isinstance(f, dict) else str(f)
            amount = f.get("amount", 0) if isinstance(f, dict) else 0
            _add_body(doc, f"（{i}）{desc}" + (f"，涉及金额{amount:,.2f}元。" if amount else "。"))
    else:
        _add_body(doc, "本次审计发现的问题将在后续工作中详细记录。")

    _add_subtitle(doc, "六、审计处理意见及建议")
    _add_body(doc, "针对上述审计发现的问题，建议被审计单位认真整改，完善制度，加强管理，堵塞漏洞，确保各项经济活动合法合规。")

    _add_signoff(doc, [
        "审计组组长（签字）：",
        now.strftime("%Y年%m月%d日"),
    ])


def _gen_audit_decision(doc, project_name, unit, findings, now, project_id):
    _add_title(doc, "审 计 决 定 书", size=22)
    _add_body(doc, f"被审计单位：{unit or '（待填写）'}")
    _add_body(doc, f"审计项目：{project_name or '（待填写）'}")
    _add_body(doc, "")
    _add_body(doc, "根据审计结果，依据《中华人民共和国审计法》及有关法律法规，作出如下审计决定：")
    _add_body(doc, "")
    if findings:
        for i, f in enumerate(findings, 1):
            desc = f.get("description", f.get("title", "")) if isinstance(f, dict) else str(f)
            _add_body(doc, f"一、关于{desc}问题的处理决定" if i == 1 else f"二、关于{desc}问题的处理决定" if i == 2 else f"{i}、关于{desc}问题的处理决定")
    else:
        _add_body(doc, "一、针对审计发现的问题，依法依规作出处理（待补充）。")
    _add_body(doc, "")
    _add_body(doc, "本决定自送达之日起生效。如对本决定不服，可以在收到本决定之日起60日内，依法申请行政复议或者提起行政诉讼。复议和诉讼期间本决定照常执行。")
    _add_signoff(doc, [
        "审计机关（盖章）",
        now.strftime("%Y年%m月%d日"),
    ])


def _gen_audit_evidence(doc, project_name, unit, vars, now, project_id):

    _add_title(doc, "审 计 取 证 单", size=22)

    info_items = [
        ("被审计单位", unit or "（待填写）"),
        ("取证事项", vars.get("matter", "")),
        ("取证日期", now.strftime("%Y年%m月%d日")),
    ]
    table = doc.add_table(rows=len(info_items), cols=2)
    table.style = 'Table Grid'
    for i, (label, value) in enumerate(info_items):
        cells = table.rows[i].cells
        cells[0].width = Cm(4)
        cells[1].width = Cm(12)
        for cell, text, bold in [(cells[0], label, True), (cells[1], value, False)]:
            p = cell.paragraphs[0]
            run = p.add_run(text)
            _set_font(run, "黑体" if bold else "仿宋_GB2312", "Times New Roman", 14, bold=bold)

    doc.add_paragraph()
    _add_subtitle(doc, "取证内容：", size=14)
    content = vars.get("content", vars.get("description", "（此处记录审计证据的具体内容，包括事实描述、数据支撑、法规依据等）"))
    for para in str(content).split("\n"):
        if para.strip():
            _add_body(doc, para.strip())

    doc.add_paragraph()
    _add_body(doc, "审计人员（签字）：_________________", indent=False)
    _add_body(doc, "被审计单位意见：", indent=False)
    _add_body(doc, "被审计单位人员（签字）：_________________", indent=False)
    if project_id:
        _add_body(doc, f"项目编号：{project_id}", indent=False, size=12)


def _gen_audit_worksheet(doc, project_name, unit, vars, now, project_id):
    _add_title(doc, "审 计 工 作 底 稿", size=22)

    info_items = [
        ("被审计单位", unit or "（待填写）"),
        ("审计事项", vars.get("matter", project_name or "")),
        ("审计日期", now.strftime("%Y年%m月%d日")),
    ]
    table = doc.add_table(rows=len(info_items), cols=4)
    table.style = 'Table Grid'
    for i, (label, value) in enumerate(info_items):
        cells = table.rows[i].cells
        for cell, text, bold in [(cells[0], label, True), (cells[1], value, False)]:
            p = cell.paragraphs[0]
            run = p.add_run(text)
            _set_font(run, "黑体" if bold else "仿宋_GB2312", "Times New Roman", 14, bold=bold)
        cells[2].merge(cells[3])

    doc.add_paragraph()
    _add_subtitle(doc, "一、审计过程记录", size=14)
    _add_body(doc, vars.get("process", "（此处记录审计实施的具体步骤、检查的资料范围、采用的审计方法等）"))

    _add_subtitle(doc, "二、审计结论或者审计查出问题摘要", size=14)
    _add_body(doc, vars.get("conclusion", vars.get("finding_summary", "（此处记录审计结论或发现问题的摘要，包括问题定性、金额、法规依据等）")))

    _add_subtitle(doc, "三、审计意见及建议", size=14)
    _add_body(doc, vars.get("opinion", "（此处记录针对发现问题提出的处理意见及改进建议）"))

    doc.add_paragraph()
    _add_body(doc, "审计人员（签字）：_________________", indent=False)
    _add_body(doc, "复核人员（签字）：_________________", indent=False)
    if project_id:
        _add_body(doc, f"项目编号：{project_id}", indent=False, size=12)


def _gen_audit_summary(doc, project_name, unit, period, findings, now, project_id):
    _add_title(doc, "审 计 工 作 摘 要", size=22)

    _add_body(doc, f"项目名称：{project_name or '（待填写）'}", indent=False, bold=True)
    _add_body(doc, f"被审计单位：{unit or '（待填写）'}", indent=False)
    _add_body(doc, f"审计期间：{period or '（待填写）'}", indent=False)
    _add_body(doc, "")

    _add_subtitle(doc, "主要发现摘要：")
    if findings:
        for i, f in enumerate(findings, 1):
            desc = f.get("description", f.get("title", "")) if isinstance(f, dict) else str(f)
            severity = f.get("severity", "") if isinstance(f, dict) else ""
            _add_body(doc, f"{i}. [{severity}] {desc}" if severity else f"{i}. {desc}")
    else:
        _add_body(doc, "（待补充审计发现）")

    _add_subtitle(doc, "审计结论：")
    _add_body(doc, "（待补充审计结论）")

    _add_signoff(doc, [
        "审计组组长：",
        now.strftime("%Y年%m月%d日"),
    ])


def _gen_audit_implementation_plan(doc, variables: dict, now, project_id):
    """生成审计实施方案 DOCX 内容。

    结构符合党政机关公文格式，包含：
    标题、审计目标、被审计单位基本情况、审计范围和内容、
    审计时间安排、审计组成员及分工、审计方法和技术手段、
    风险评估和应对措施、审计纪律要求、落款。
    """

    # 从 variables 提取变量
    project_name = variables.get("project_name", variables.get("project", ""))
    audited_unit = variables.get("audited_unit", variables.get("unit", ""))
    audit_period = variables.get("audit_period", variables.get("period", ""))
    audit_type = variables.get("audit_type", "")
    audit_content = variables.get("audit_content", "")
    team_leader = variables.get("team_leader", variables.get("leader", ""))
    team_members = variables.get("team_members", variables.get("team", ""))
    start_date = variables.get("start_date", "")
    end_date = variables.get("end_date", "")

    # 根据审计类型加载预设模板
    from app.services.plan_templates import get_plan_template
    plan_template = get_plan_template(audit_type) if audit_type else None

    # 预设内容优先，可被 variables 覆盖
    if plan_template:
        tpl_content = plan_template["content"]
        objectives = variables.get("objectives", tpl_content["objectives"])
        scope_list = variables.get("scope", tpl_content["scope"])
        methods_list = variables.get("methods", tpl_content["methods"])
    else:
        objectives = variables.get("objectives", f"对{audited_unit or '被审计单位'}{audit_period or '相关期间'}有关事项进行审计")
        scope_list = variables.get("scope", ["财务收支", "内部控制", "预算管理", "资产管理", "专项资金"])
        methods_list = variables.get("methods", ["查阅法", "复核法", "分析法", "抽查法", "函证法"])

    # ── 1. 标题 ──
    _add_title(doc, "审 计 实 施 方 案", font_cn="方正小标宋简体", size=22)

    # ── 2. 一、审计目标 ──
    _add_subtitle(doc, "一、审计目标")
    _add_body(doc, objectives)
    _add_body(doc, f"本次审计项目名称为{project_name or '（待填写）'}，"
                   f"被审计单位为{audited_unit or '（待填写）'}，"
                   f"审计期间为{audit_period or '（待填写）'}。")

    # ── 3. 二、被审计单位基本情况 ──
    _add_subtitle(doc, "二、被审计单位基本情况")
    unit_brief = variables.get("unit_brief", f"{audited_unit or '被审计单位'}基本情况（待补充）。")
    _add_body(doc, unit_brief)

    # ── 4. 三、审计范围和内容 ──
    _add_subtitle(doc, "三、审计范围和内容")
    _add_body(doc, f"审计范围：{audited_unit or '被审计单位'}{audit_period or '相关期间'}的{audit_content or '相关经济活动'}。")
    _add_body(doc, "主要审计事项：")
    for i, item in enumerate(scope_list, 1):
        _add_body(doc, f"（{i}）{item}")

    # ── 5. 四、审计时间安排 ──
    _add_subtitle(doc, "四、审计时间安排")
    _add_body(doc, f"审计实施时间：{start_date or now.strftime('%Y年%m月%d日')}至{end_date or '（待确定）'}。")

    # 时间安排表格
    schedule_rows = [
        ("审计准备阶段", "了解被审计单位基本情况，收集相关资料，编制审计实施方案", start_date or "（待确定）"),
        ("审计实施阶段", "现场审计，获取审计证据，编制审计工作底稿", "（待确定）"),
        ("审计报告阶段", "汇总审计结果，撰写审计报告，征求被审计单位意见", "（待确定）"),
        ("审计终结阶段", "出具审计报告和审计决定，整理审计档案", "（待确定）"),
    ]
    table = doc.add_table(rows=len(schedule_rows) + 1, cols=3)
    table.style = 'Table Grid'
    # 表头
    for j, header in enumerate(["阶段", "工作内容", "时间安排"]):
        p = table.rows[0].cells[j].paragraphs[0]
        p.alignment = 1  # 居中
        run = p.add_run(header)
        _set_font(run, "黑体", "Times New Roman", 14, bold=True)
    # 表体
    for i, (phase, content, time_range) in enumerate(schedule_rows, 1):
        for j, text in enumerate([phase, content, time_range]):
            p = table.rows[i].cells[j].paragraphs[0]
            run = p.add_run(text)
            _set_font(run, "仿宋_GB2312", "Times New Roman", 14)

    doc.add_paragraph()  # 表后空行

    # ── 6. 五、审计组成员及分工 ──
    _add_subtitle(doc, "五、审计组成员及分工")
    _add_body(doc, f"审计组组长：{team_leader or '（待确定）'}，负责审计项目的组织实施和重大事项的决策。")
    if team_members:
        _add_body(doc, f"审计组成员：{team_members}。")
    else:
        _add_body(doc, "审计组成员：（待确定）。")
    _add_body(doc, "各成员具体分工根据审计事项另行安排。")

    # ── 7. 六、审计方法和技术手段 ──
    _add_subtitle(doc, "六、审计方法和技术手段")
    _add_body(doc, "本次审计主要采用以下方法和技术手段：")
    for i, method in enumerate(methods_list, 1):
        _add_body(doc, f"（{i}）{method}。")

    # ── 8. 七、风险评估和应对措施 ──
    _add_subtitle(doc, "七、风险评估和应对措施")
    _add_body(doc, "审计组在实施审计过程中应关注以下风险并采取相应应对措施：")
    _add_body(doc, "（1）被审计单位提供资料不完整或不真实的风险。应对措施：加强资料审核，对关键数据进行独立核实。")
    _add_body(doc, "（2）审计人员专业能力不足的风险。应对措施：合理配置审计组成员，必要时聘请外部专家提供专业支持。")
    _add_body(doc, "（3）审计取证不充分的风险。应对措施：严格按照审计准则要求获取审计证据，确保审计结论有据可依。")
    _add_body(doc, "（4）审计进度延误的风险。应对措施：加强审计进度管理，定期召开审计组会议，及时调整审计方案。")

    # ── 9. 八、审计纪律要求 ──
    _add_subtitle(doc, "八、审计纪律要求")
    _add_body(doc, "审计组全体成员应严格遵守以下纪律要求：")
    _add_body(doc, '（1）严格遵守审计"四严禁"工作要求，不得超越审计职权范围。')
    _add_body(doc, '（2）严格执行审计"八不准"工作纪律，保持审计独立性。')
    _add_body(doc, "（3）保守国家秘密和被审计单位的商业秘密，不得泄露审计中知悉的敏感信息。")
    _add_body(doc, "（4）廉洁自律，不得接受被审计单位的宴请、礼品或其他不正当利益。")
    _add_body(doc, "（5）客观公正，实事求是，不得徇私舞弊、玩忽职守。")

    # ── 10. 落款 ──
    if project_id:
        _add_body(doc, f"（项目编号：{project_id}）", indent=False)
    _add_signoff(doc, [
        "审计机关（盖章）",
        now.strftime("%Y年%m月%d日"),
    ])


__all__ = ["generate_docx"]
