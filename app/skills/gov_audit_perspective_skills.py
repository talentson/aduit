"""专家视角与顾问团技能库

基于TRAE gov-audit-advisor-*系列技能，提供时现（建设项目全流程/PPP/防未病）、
尹平（审计体制改革/免疫系统/国家治理）、郑石桥（整改闭环/责任认定/问责）、
专家顾问团（多视角综合评审/八大业务/研究型审计）四大专家视角。
"""
from __future__ import annotations

from typing import Any

from app.skills.base import (
    BaseSkill,
    SkillCategory,
    SkillContext,
    SkillPriority,
    SkillResult,
)

# ──────────────────────────────────────────────────────────
# 时现视角：建设项目审计全流程
# ──────────────────────────────────────────────────────────
SHIXIAN_FRAMEWORK: dict[str, Any] = {
    "core_philosophy": {
        "program_main_line": "程序主线：以建设程序为主线，跟踪项目从立项到运营的全生命周期",
        "three_goals": "查已病-治已病-防未病：发现问题→整改纠偏→完善制度防范风险",
        "research_approach": "把立项当课题研究：将每个审计项目作为研究课题，深入研究问题规律",
        "five_stages": "五阶段审计：立项决策→招投标→施工管理→竣工决算→运营绩效",
    },
    "five_stage_audit": {
        "initiation": {
            "name": "立项决策阶段审计",
            "focus": ["项目必要性论证", "可行性研究深度", "投资估算合理性", "概算编制准确性", "审批程序合规性"],
            "common_issues": ["形象工程/政绩工程", "可批性研究代替可行性研究", "概算编制不完整", "未批先建"],
        },
        "bidding": {
            "name": "招投标阶段审计",
            "focus": ["招标范围合规", "招标文件公平", "评标程序公正", "中标人资质能力", "合同与招标文件一致性"],
            "common_issues": ["应招未招", "围标串标", "量身定制招标条件", "阴阳合同", "违法分包转包"],
        },
        "construction": {
            "name": "施工管理阶段审计",
            "focus": ["工程质量", "进度控制", "变更签证", "安全管理", "监理履职", "资金使用"],
            "common_issues": ["虚假签证", "偷工减料", "工程变更未审批", "监理缺位", "资金挪用"],
        },
        "completion": {
            "name": "竣工决算阶段审计",
            "focus": ["工程量核实", "单价审核", "取费标准", "材料价差", "索赔费用", "财务决算"],
            "common_issues": ["虚报工程量", "高套定额", "重复计取费用", "虚增成本", "超概算未审批"],
        },
        "operation": {
            "name": "运营绩效阶段审计",
            "focus": ["运营绩效", "投资效益", "功能实现", "社会效益", "可持续性"],
            "common_issues": ["重建设轻运营", "达不到设计能力", "运营亏损", "项目闲置"],
        },
    },
    "ppp_audit_view": {
        "core": "PPP审计关键是风险转移是否真实",
        "local_soe_warning": "本地国企作为社会资本方需重点关注：是否实现了真正的风险转移，还是变相融资",
        "full_lifecycle": "五阶段二十七维度全生命周期审计，不应只关注建设期",
        "performance_focus": "绩效考核是PPP审计核心，必须关注是否实质考核、考核结果是否与付费挂钩",
    },
}

# ──────────────────────────────────────────────────────────
# 尹平视角：审计体制与国家治理
# ──────────────────────────────────────────────────────────
YINPING_FRAMEWORK: dict[str, Any] = {
    "core_philosophy": {
        "immune_system": "国家审计是国家治理的免疫系统，具有防御、自稳、监视三大功能",
        "governance_tool": "审计是国家治理的重要组成部分，是国家治理现代化的基石",
        "ten_dimensions": "十维度分析框架：战略、体制、机制、制度、政策、资金、项目、干部、风险、绩效",
        "reform_direction": "集中统一、全面覆盖、权威高效的审计监督体系",
    },
    "three_immune_functions": {
        "defense": {
            "name": "防御功能",
            "description": "预防和抵御经济社会运行中的风险和障碍",
            "mechanism": "通过审计提前预警风险，防止问题扩大蔓延",
        },
        "homeostasis": {
            "name": "自稳功能",
            "description": "维护经济社会系统的健康稳定运行",
            "mechanism": "通过发现问题、督促整改、完善制度，使系统恢复健康状态",
        },
        "surveillance": {
            "name": "监视功能",
            "description": "持续监督经济社会运行状况",
            "mechanism": "通过常态化审计监督，及时发现异常和问题",
        },
    },
    "new_audit_law_changes": [
        "加强党对审计工作的集中统一领导",
        "扩大审计监督范围（全面覆盖）",
        "强化审计整改监督检查",
        "赋予审计机关更多权限",
        "规范审计行为和程序",
        "完善审计结果运用机制",
    ],
    "institutional_risks": {
        "systemic_risks": "体制性风险：体制设计缺陷导致的系统性问题，如条块分割、权责不清",
        "institutional_risks": "制度性风险：制度缺失或冲突导致的问题，如新旧制度不衔接",
        "identification_method": "从微观问题入手，上升到宏观体制机制层面分析，找出共性的、根源性的体制性障碍和制度性缺陷",
    },
}

# ──────────────────────────────────────────────────────────
# 郑石桥视角：审计整改与责任认定
# ──────────────────────────────────────────────────────────
ZHENGSHIQIAO_FRAMEWORK: dict[str, Any] = {
    "core_philosophy": {
        "rectification_loop": "整改闭环：发现问题→原因分析→责任追究→整改落实→制度完善→效果评估",
        "framework_first": "框架先行：审计分析和建议要有理论框架支撑，不能就事论事",
        "research_suggestions": "把建议当课题研究：审计建议不能泛泛而谈，要深入研究可操作性",
        "agency_problem": "代理问题：审计的本质是解决委托代理关系中的信息不对称和激励问题",
        "second_best": "次优问题：在信息不对称和激励约束条件下寻求次优解决方案",
    },
    "three_tier_responsibility": {
        "direct": {
            "name": "直接责任",
            "definition": "领导干部对履行经济责任过程中的下列行为应当承担直接责任",
            "conditions": [
                "直接违反法律法规和国家有关规定的",
                "授意、指使、强令、纵容、包庇下属违反规定的",
                "未经民主决策程序直接决定、批准、组织实施重大经济事项的",
                "主持相关会议讨论或在多数人不同意的情况下决定重大事项的",
            ],
        },
        "supervisory": {
            "name": "主管责任",
            "definition": "领导干部对履行经济责任过程中的下列行为应当承担主管责任",
            "conditions": [
                "除直接责任外，领导干部对其直接分管或主管的工作不履行或不正确履行职责的",
                "主持相关会议讨论或在多数人同意的情况下决定重大事项造成损失的",
            ],
        },
        "leadership": {
            "name": "领导责任",
            "definition": "除直接责任和主管责任外，领导干部对其职责范围内不履行或不正确履行经济责任的其他行为",
            "conditions": [
                "对非分管工作监管不力造成重大损失的",
                "对下属单位管理监督不到位的",
            ],
        },
    },
    "rectification_five_elements": [
        "问题整改：纠正具体问题，追回违规资金",
        "责任追究：对相关责任人进行问责处理",
        "制度完善：针对问题根源完善制度流程",
        "举一反三：开展同类问题专项排查",
        "长效机制：建立防止问题复发的长效机制",
    ],
    "accountability_design": {
        "principle": "权责对等、过罚相当",
        "factors": ["问题性质", "情节轻重", "损失大小", "主观过错", "整改态度"],
        "warning": "问责不是目的，推动整改和完善才是目标",
    },
}

# ──────────────────────────────────────────────────────────
# 专家顾问团
# ──────────────────────────────────────────────────────────
ADVISORY_BOARD_FRAMEWORK: dict[str, Any] = {
    "purpose": "多视角综合评审，汇聚不同专业背景专家智慧，对审计发现问题进行全面、客观、深入的分析评价",
    "eight_business_review": {
        "compliance": "合规审计视角：法律法规遵循性、程序合规性、实体合规性",
        "financial": "财务审计视角：会计信息质量、财务舞弊识别、资金流向追踪",
        "performance": "绩效审计视角：5E评价、VFM分析、成本效益",
        "institution": "制度审计视角：制度缺陷分析、体制机制根源、防未病建议",
        "risk": "风险审计视角：风险识别评估、风险预警、防控建议",
        "internal_control": "内控审计视角：COSO五要素、缺陷认定、内控优化",
        "economy_responsibility": "经责审计视角：责任认定、履职评价、三个区分开来",
        "special_investigation": "专项调查视角：宏观分析、政策评估、共性问题提炼",
    },
    "review_process": [
        "事实确认：确认问题事实是否清楚、证据是否充分",
        "定性分析：问题定性是否准确、法规引用是否恰当",
        "多维审视：从八个业务类型视角审视问题",
        "责任界定：责任划分是否清晰、认定是否准确",
        "处理建议：处理处罚意见是否适当、过罚相当",
        "建议可行：审计建议是否具有针对性和可操作性",
        "研究提升：是否从个案上升到体制机制层面",
    ],
    "research_audit": {
        "definition": "研究型审计：将审计项目作为课题研究，运用科学研究方法开展审计",
        "requirements": [
            "立项阶段：把立项当课题研究",
            "实施阶段：带着研究思路审计",
            "报告阶段：从研究视角撰写报告",
            "建议阶段：把建议当课题研究",
        ],
        "quality": "审计质量六标准：事实清、数据准、定性当、处理适、建议行、文字精",
    },
}


# ──────────────────────────────────────────────────────────
# 技能类实现
# ──────────────────────────────────────────────────────────

class ShiXianPerspectiveSkill(BaseSkill):
    skill_id = "shixian_perspective"
    name = "时现视角-建设项目全流程审计"
    description = "时现教授建设项目审计全流程五阶段模型：程序主线、查已病治已病防未病、PPP全生命周期审计、把立项当课题研究"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.ANALYSIS
    keywords = ["时现", "建设项目", "全流程审计", "五阶段", "PPP全生命周期", "防未病", "程序主线", "立项课题", "工程造价", "工程审计"]
    patterns = [r"时现.*视角", r"全流程.*审计", r"五阶段.*审计", r"建设项目.*全过程", r"PPP.*生命周期"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 时现视角：建设项目全流程审计\n"]
        parts.append("## 核心理念\n")
        for _k, v in SHIXIAN_FRAMEWORK["core_philosophy"].items():
            parts.append(f"- **{v.split('：')[0]}**：{v.split('：', 1)[1] if '：' in v else v}")
        stage_map = {"立项": "initiation", "招标": "bidding", "施工": "construction",
                     "竣工": "completion", "运营": "operation"}
        matched_stage = None
        for kw, sid in stage_map.items():
            if kw in query:
                matched_stage = sid
                break
        if matched_stage:
            stage = SHIXIAN_FRAMEWORK["five_stage_audit"][matched_stage]
            parts.append(f"\n## {stage['name']}\n")
            parts.append("**审计重点**：")
            for f in stage["focus"]:
                parts.append(f"- {f}")
            parts.append("\n**常见问题**：")
            for i in stage["common_issues"]:
                parts.append(f"- {i}")
        elif "PPP" in query or "ppp" in query.lower():
            pv = SHIXIAN_FRAMEWORK["ppp_audit_view"]
            parts.append("\n## PPP审计观点\n")
            parts.append(f"- **核心**：{pv['core']}")
            parts.append(f"- **本地国企警示**：{pv['local_soe_warning']}")
            parts.append(f"- **全生命周期**：{pv['full_lifecycle']}")
            parts.append(f"- **绩效核心**：{pv['performance_focus']}")
        else:
            parts.append("\n## 五阶段审计模型\n")
            for _sid, stage in SHIXIAN_FRAMEWORK["five_stage_audit"].items():
                parts.append(f"### {stage['name']}")
                parts.append(f"- 重点：{'、'.join(stage['focus'][:3])}...")
                parts.append(f"- 常见问题：{'、'.join(stage['common_issues'][:2])}...\n")
            parts.append("提示：输入具体阶段（立项/招标/施工/竣工/运营）或PPP获取详细要点")
        return SkillResult.success(
            data={"framework": SHIXIAN_FRAMEWORK, "matched_stage": matched_stage},
            response="\n".join(parts),
            confidence=0.85,
        )


class YinPingPerspectiveSkill(BaseSkill):
    skill_id = "yinping_perspective"
    name = "尹平视角-审计体制改革与国家治理"
    description = "尹平教授审计免疫系统理论：防御/自稳/监视三功能、十维度分析框架、新审计法变化、集中统一全面覆盖权威高效"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.ANALYSIS
    keywords = ["尹平", "免疫系统", "国家治理", "审计体制改革", "防御功能", "自稳功能", "监视功能", "十维度", "新审计法", "体制改革"]
    patterns = [r"尹平.*视角", r"免疫.*系统", r"国家治理", r"体制改革", r"集中统一"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 尹平视角：审计体制改革与国家治理\n"]
        parts.append("## 核心理念\n")
        for k, v in YINPING_FRAMEWORK["core_philosophy"].items():
            label = v.split("：")[0] if "：" in v else k
            content = v.split("：", 1)[1] if "：" in v else v
            parts.append(f"- **{label}**：{content}")
        parts.append("\n## 免疫系统三大功能\n")
        for _fid, func in YINPING_FRAMEWORK["three_immune_functions"].items():
            parts.append(f"### {func['name']}")
            parts.append(f"- {func['description']}")
            parts.append(f"- 实现机制：{func['mechanism']}\n")
        if "新审计法" in query or "审计法" in query:
            parts.append("## 新审计法主要变化\n")
            for i, change in enumerate(YINPING_FRAMEWORK["new_audit_law_changes"], 1):
                parts.append(f"{i}. {change}")
        if "体制" in query or "制度性" in query:
            ir = YINPING_FRAMEWORK["institutional_risks"]
            parts.append("\n## 体制性/制度性风险识别\n")
            parts.append(f"- {ir['systemic_risks']}")
            parts.append(f"- {ir['institutional_risks']}")
            parts.append(f"- **识别方法**：{ir['identification_method']}")
        return SkillResult.success(
            data={"framework": YINPING_FRAMEWORK},
            response="\n".join(parts),
            confidence=0.85,
        )


class ZhengShiqiaoPerspectiveSkill(BaseSkill):
    skill_id = "zhengshiqiao_perspective"
    name = "郑石桥视角-审计整改与责任认定"
    description = "郑石桥教授整改闭环方法论：三级责任认定（直接/主管/领导）、代理问题/次优问题、框架先行、把建议当课题研究"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.ANALYSIS
    keywords = ["郑石桥", "审计整改", "整改闭环", "责任认定", "直接责任", "主管责任", "领导责任", "问责", "三个区分开来", "代理问题"]
    patterns = [r"郑石桥.*视角", r"整改.*闭环", r"责任.*认定", r"问责.*机制", r"直接责任"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 郑石桥视角：审计整改与责任认定\n"]
        parts.append("## 核心理念\n")
        for k, v in ZHENGSHIQIAO_FRAMEWORK["core_philosophy"].items():
            label = v.split("：")[0] if "：" in v else k
            content = v.split("：", 1)[1] if "：" in v else v
            parts.append(f"- **{label}**：{content}")
        if "责任" in query or "认定" in query or "问责" in query:
            parts.append("\n## 三级责任认定\n")
            for _rid, resp in ZHENGSHIQIAO_FRAMEWORK["three_tier_responsibility"].items():
                parts.append(f"### {resp['name']}")
                parts.append(f"- {resp['definition']}")
                for c in resp["conditions"]:
                    parts.append(f"  - {c}")
                parts.append("")
        if "整改" in query:
            parts.append("## 整改闭环五要素\n")
            for i, elem in enumerate(ZHENGSHIQIAO_FRAMEWORK["rectification_five_elements"], 1):
                parts.append(f"{i}. {elem}")
            ad = ZHENGSHIQIAO_FRAMEWORK["accountability_design"]
            parts.append("\n## 问责机制设计\n")
            parts.append(f"- **原则**：{ad['principle']}")
            parts.append(f"- **考量因素**：{'、'.join(ad['factors'])}")
            parts.append(f"- {ad['warning']}")
        if not ("责任" in query or "整改" in query or "认定" in query or "问责" in query):
            parts.append("\n## 三级责任认定（输入\u201c责任\u201d查看详情）")
            parts.append("## 整改闭环五要素（输入\u201c整改\u201d查看详情）")
        return SkillResult.success(
            data={"framework": ZHENGSHIQIAO_FRAMEWORK},
            response="\n".join(parts),
            confidence=0.85,
        )


class AdvisoryBoardSkill(BaseSkill):
    skill_id = "advisory_board"
    name = "专家顾问团-多视角综合评审"
    description = "八大业务类型全覆盖综合评审框架，研究型审计质量要求，多视角问题分析和建议论证"
    version = "1.0.0"
    priority = SkillPriority.P2
    category = SkillCategory.ANALYSIS
    keywords = ["专家评审", "顾问团", "多视角", "综合评审", "研究型审计", "八大业务", "专家会诊", "评审会"]
    patterns = [r"专家.*评审", r"顾问团", r"多视角.*分析", r"会诊", r"研究型审计"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        parts = ["# 专家顾问团多视角综合评审\n"]
        parts.append(f"**定位**：{ADVISORY_BOARD_FRAMEWORK['purpose']}\n")
        parts.append("## 八大业务类型评审视角\n")
        for _biz, desc in ADVISORY_BOARD_FRAMEWORK["eight_business_review"].items():
            parts.append(f"- {desc}")
        parts.append("\n## 综合评审流程\n")
        for i, step in enumerate(ADVISORY_BOARD_FRAMEWORK["review_process"], 1):
            parts.append(f"{i}. {step}")
        ra = ADVISORY_BOARD_FRAMEWORK["research_audit"]
        parts.append("\n## 研究型审计要求\n")
        parts.append(f"**定义**：{ra['definition']}")
        parts.append("**实施要求**：")
        for req in ra["requirements"]:
            parts.append(f"- {req}")
        parts.append(f"**质量标准**：{ra['quality']}")
        return SkillResult.success(
            data={"framework": ADVISORY_BOARD_FRAMEWORK},
            response="\n".join(parts),
            confidence=0.85,
        )
