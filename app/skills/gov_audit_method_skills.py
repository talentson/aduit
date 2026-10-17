"""政府审计方法论与分类技能库

基于TRAE gov-audit-method-*系列技能，提供审计业务分类、治理审计、
建设项目审计方法、审计报告撰写、法规引用、全类型文书等专业技能。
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
# 政府审计八大业务类型
# ──────────────────────────────────────────────────────────
EIGHT_BUSINESS_TYPES: dict[str, dict[str, Any]] = {
    "compliance": {
        "name": "合规审计",
        "definition": "对被审计单位财政收支、财务收支及有关经济活动的合规性进行审查",
        "objective": "揭示违法违规问题，维护财经秩序",
        "legal_basis": "审计法第二条、第三条",
        "key_points": ["决策程序合规", "资金使用合规", "项目管理合规", "制度执行合规"],
    },
    "financial": {
        "name": "财务审计",
        "definition": "对财务报表及相关会计资料的真实性、合法性进行审计",
        "objective": "鉴证财务信息真实公允，揭露财务舞弊",
        "legal_basis": "审计法第二十二条、第三十二条",
        "key_points": ["会计信息质量", "资产负债真实", "收入支出合规", "关联方交易"],
    },
    "performance": {
        "name": "绩效审计",
        "definition": "对公共资源使用的经济性、效率性、效果性进行评价",
        "objective": "促进提高公共资金使用效益",
        "legal_basis": "审计法第二十二条、第二十六条",
        "key_points": ["经济性", "效率性", "效果性", "公平性", "环境性"],
    },
    "special_investigation": {
        "name": "专项审计调查",
        "definition": "对特定事项进行跨部门、跨领域的专项调查",
        "objective": "揭示体制机制问题，服务宏观决策",
        "legal_basis": "审计法第二十八条",
        "key_points": ["政策跟踪落实", "体制机制缺陷", "宏观风险预警", "共性问题提炼"],
    },
    "risk_management": {
        "name": "风险管理审计",
        "definition": "对政府债务、金融风险、国企经营风险等进行识别评估",
        "objective": "防范化解重大风险，维护经济安全",
        "legal_basis": "审计法第二十二条、第二十六条",
        "key_points": ["政府债务风险", "隐性债务识别", "金融风险", "国企经营风险"],
    },
    "internal_control": {
        "name": "内部控制审计",
        "definition": "对内部控制设计和运行有效性进行审查评价",
        "objective": "促进完善内控，堵塞管理漏洞",
        "legal_basis": "审计法第三十二条",
        "key_points": ["控制环境", "风险评估", "控制活动", "信息沟通", "内部监督"],
    },
    "economy_responsibility": {
        "name": "经济责任审计",
        "definition": "对领导干部任职期间经济责任履行情况进行审计",
        "objective": "评价经济责任，促进履职尽责",
        "legal_basis": "审计法第二十四条、第二十五条",
        "key_points": ["三重一大决策", "廉洁自律", "责任认定", "五个责任域"],
    },
    "institution": {
        "name": "制度审计",
        "definition": "对制度健全性、合理性、有效性进行审计评价",
        "objective": "推动制度完善，实现防未病",
        "legal_basis": "审计法第二条（维护国家财政经济秩序，提高财政资金使用效益）",
        "key_points": ["制度空白", "制度冲突", "制度过时", "制度不可操作", "监管漏洞"],
    },
}

# ──────────────────────────────────────────────────────────
# 治理审计四维风险模型
# ──────────────────────────────────────────────────────────
FOUR_DIMENSION_RISKS: dict[str, dict[str, Any]] = {
    "institutional": {
        "name": "体制性风险",
        "definition": "因体制设计缺陷导致的系统性风险",
        "characteristics": ["跨部门、跨层级普遍存在", "反复发生", "个体无法解决"],
        "examples": ["监管体制条块分割", "事权财权不匹配", "多头管理权责不清"],
        "audit_method": "横向对比不同地区/部门，纵向追溯问题根源至体制层面",
    },
    "systemic": {
        "name": "制度性风险",
        "definition": "因制度设计缺陷或缺失导致的风险",
        "characteristics": ["同一制度下反复出现", "有制度但不可操作", "制度之间冲突"],
        "examples": ["考核制度缺陷", "审批流程漏洞", "制度空白领域"],
        "audit_method": "制度健全性测试+有效性测试，对比制度预期与实际执行效果",
    },
    "mechanism": {
        "name": "机制性风险",
        "definition": "因运行机制不畅导致的风险",
        "characteristics": ["有制度但执行走样", "部门间协调失灵", "激励约束失衡"],
        "examples": ["部门协作机制缺失", "信息共享机制不畅", "奖惩机制不到位"],
        "audit_method": "流程穿行测试，追踪从决策到执行的全链条机制运行",
    },
    "management": {
        "name": "管理性风险",
        "definition": "因内部管理不善导致的风险",
        "characteristics": ["个别单位偶发", "管理疏忽导致", "可通过加强管理纠正"],
        "examples": ["财务核算不规范", "合同管理不到位", "档案管理混乱"],
        "audit_method": "内控测试+实质性测试，检查管理流程执行情况",
    },
}

THREE_DISTINCTIONS: dict[str, dict[str, str]] = {
    "mistake_vs_dereliction": {
        "name": "把干部在推进改革中因缺乏经验、先行先试出现的失误和错误，同明知故犯的违纪违法行为区分开来",
        "keywords": ["改革创新", "先行先试", "缺乏经验", "明知故犯", "违纪违法"],
        "judgment": "审查决策程序是否合规、是否谋取私利、是否及时纠偏",
    },
    "initiative_vs_abuse": {
        "name": "把上级尚无明确限制的探索性试验中的失误和错误，同上级明令禁止后依然我行我素的违纪违法行为区分开来",
        "keywords": ["探索性试验", "尚无明确限制", "明令禁止", "我行我素"],
        "judgment": "审查是否存在政策红线、是否经过集体决策、是否及时报告",
    },
    "diligence_vs_negligence": {
        "name": "把为推动发展的无意过失，同为谋取私利的违纪违法行为区分开来",
        "keywords": ["无意过失", "谋取私利", "推动发展", "以权谋私"],
        "judgment": "审查是否获取个人利益、是否造成重大损失、是否勤勉尽责",
    },
}

# ──────────────────────────────────────────────────────────
# 建设项目审计
# ──────────────────────────────────────────────────────────
BIDDING_VIOLATIONS: list[dict[str, str]] = [
    {"name": "应招未招", "pattern": "依法必须招标项目未招标", "regulation": "《招标投标法》第三条", "audit_method": "核对招标范围和规模标准，检查项目是否属于法定招标范围"},
    {"name": "化整为零规避招标", "pattern": "拆分项目至招标限额以下", "regulation": "《政府采购法》第二十八条", "audit_method": "比对同类项目标段划分，检查是否存在人为拆分"},
    {"name": "围标串标", "pattern": "投标人之间串通报价", "regulation": "《招标投标法》第三十二条", "audit_method": "分析投标文件雷同性、报价规律性、投标保证金来源"},
    {"name": "评标不公", "pattern": "评标专家倾向性打分", "regulation": "《评标委员会和评标方法暂行规定》", "audit_method": "复核评标过程，检查专家抽取程序和评分标准执行"},
    {"name": "阴阳合同", "pattern": "另行签订背离中标合同的协议", "regulation": "《招标投标法》第四十六条", "audit_method": "比对备案合同与实际执行合同条款差异"},
    {"name": "违法分包转包", "pattern": "中标人转包或违法分包工程", "regulation": "《建筑法》第二十八条、第二十九条", "audit_method": "核查实际施工单位与中标单位一致性，检查分包审批程序"},
]

EPC_AUDIT_POINTS: dict[str, list[str]] = {
    "设计阶段": ["初步设计深度审查", "概算编制准确性", "设计优化的经济性", "限额设计执行情况"],
    "采购阶段": ["EPC总承包商招标合规性", "联合体资质审查", "主要设备材料采购程序", "暂估价项目招标"],
    "施工阶段": ["施工图预算控制", "工程变更审批", "隐蔽工程验收", "进度款支付审核"],
    "结算阶段": ["工程量核对", "综合单价调整", "变更签证真实性", "索赔费用审查"],
    "绩效评价": ["项目功能实现程度", "工期目标达成", "投资控制效果", "运营准备情况"],
}

SETTLEMENT_CHECKLIST: list[str] = [
    "工程量计算是否符合计算规则",
    "综合单价是否与投标报价一致",
    "变更签证是否有完整审批手续",
    "材料价格是否按合同约定调整",
    "取费标准是否符合规定",
    "索赔费用是否有合同依据和事实证据",
    "甲供材是否正确扣除",
    "奖罚金额是否按合同约定计算",
    "工期延误责任划分是否合理",
    "竣工图纸是否与实际一致",
]

# ──────────────────────────────────────────────────────────
# 增强红旗指标
# ──────────────────────────────────────────────────────────
PPP_RED_FLAGS: list[dict[str, str]] = [
    {"name": "本地国企作为社会资本方", "issue": "地方国企充当社会资本方，未实现真正的风险转移", "regulation": "《PPP项目合同指南》"},
    {"name": "政府兜底承诺", "issue": "政府承诺固定回报或最低收益，形成隐性债务", "regulation": "财金〔2019〕10号"},
    {"name": "绩效考核流于形式", "issue": "绩效考核指标模糊或不考核即付费", "regulation": "财金〔2020〕13号"},
    {"name": "运营成本虚高", "issue": "SPV公司运营成本远超合理水平", "audit_method": "对比同类型项目运营成本"},
    {"name": "资本金不实", "issue": "资本金为债务资金或抽回", "audit_method": "追踪资本金来源和流向"},
    {"name": "明股实债", "issue": "股权投资实质为债权投资", "regulation": "财金〔2018〕23号"},
]

HIDDEN_DEBT_RED_FLAGS: list[dict[str, str]] = [
    {"name": "政府回购承诺", "pattern": "约定固定价格回购", "regulation": "国办函〔2016〕88号"},
    {"name": "固定回报承诺", "pattern": "承诺最低收益率", "regulation": "财金〔2017〕50号"},
    {"name": "政府担保", "pattern": "为项目融资提供担保", "regulation": "担保法第八条、预算法第三十五条"},
    {"name": "明股实债", "pattern": "股权回购+定期分红", "regulation": "财金〔2018〕23号"},
    {"name": "政府购买服务异化", "pattern": "以政府购买服务名义融资", "regulation": "财预〔2017〕87号"},
    {"name": "拖欠工程款", "pattern": "逾期未支付工程款形成拖欠", "regulation": "《保障中小企业款项支付条例》"},
]

# ──────────────────────────────────────────────────────────
# 审计报告六质量标准
# ──────────────────────────────────────────────────────────
SIX_QUALITY_STANDARDS: list[dict[str, Any]] = [
    {"name": "事实清", "requirement": "问题事实清楚，时间、地点、主体、情节、后果、金额六要素齐全", "check": "六要素是否完整、数字是否一致、证据是否充分"},
    {"name": "数据准", "requirement": "引用数据准确无误，来源可靠，计算正确", "check": "勾稽关系是否正确、来源标注是否清晰、统计口径是否一致"},
    {"name": "定性当", "requirement": "问题定性准确，引用法规恰当，不夸大不缩小", "check": "定性依据是否现行有效、条文章节是否准确、定性与事实是否匹配"},
    {"name": "处理适", "requirement": "处理处罚意见适当，合法合规、过罚相当", "check": "处罚是否在法定幅度内、是否考虑情节轻重、是否有追溯依据"},
    {"name": "建议行", "requirement": "审计建议可操作，针对性强，能切实解决问题", "check": "建议是否针对问题根源、是否有实施主体、是否可量化考核"},
    {"name": "文字精", "requirement": "文字精炼规范，逻辑清晰，用词准确", "check": "有无冗余表述、逻辑是否通顺、术语是否规范"},
]

SPECIAL_REPORT_THREE_JUMPS: list[dict[str, str]] = [
    {"from": "个案", "to": "共性", "method": "从单个问题发现同类问题普遍存在，归纳共性特征"},
    {"from": "共性", "to": "体制", "method": "从共性问题追溯体制机制根源，分析制度缺陷"},
    {"from": "体制", "to": "建议", "method": "针对体制根源提出可操作的完善建议，推动制度优化"},
]

# ──────────────────────────────────────────────────────────
# 九类法规库
# ──────────────────────────────────────────────────────────
NINE_CATEGORY_REGULATIONS: dict[str, list[str]] = {
    "宪法审计法": ["《中华人民共和国宪法》第九十一条、第一百零九条", "《中华人民共和国审计法》（2021年修订）", "《中华人民共和国审计法实施条例》"],
    "财政类": ["《中华人民共和国预算法》", "《中华人民共和国预算法实施条例》", "《财政违法行为处罚处分条例》"],
    "投资建设类": ["《政府投资条例》", "《中华人民共和国招标投标法》", "《中华人民共和国建筑法》", "《建设工程质量管理条例》", "《建设工程价款结算暂行办法》"],
    "国资国企类": ["《中华人民共和国企业国有资产法》", "《中华人民共和国公司法》", "《企业国有资产监督管理暂行条例》"],
    "金融类": ["《中华人民共和国商业银行法》", "《中华人民共和国银行业监督管理法》"],
    "民生类": ["《中华人民共和国社会保险法》", "《社会救助暂行办法》", "《保障农民工工资支付条例》"],
    "资源环境类": ["《中华人民共和国环境保护法》", "《中华人民共和国土地管理法》"],
    "经济责任类": ["《党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定》", "《党政领导干部选拔任用工作条例》"],
    "PPP专项": ["《政府投资条例》", "财金〔2014〕76号", "财金〔2019〕10号", "财金〔2020〕13号", "发改投资〔2019〕1098号"],
}

# ──────────────────────────────────────────────────────────
# 11种审计文书类型
# ──────────────────────────────────────────────────────────
ELEVEN_DOC_TYPES: dict[str, dict[str, Any]] = {
    "audit_notice": {"name": "审计通知书", "legal_basis": "审计法第二十二条", "elements": ["被审计单位", "审计依据", "审计范围", "审计时间", "审计组组长", "需要配合事项"]},
    "audit_plan": {"name": "审计实施方案", "legal_basis": "审计准则第五十七条", "elements": ["审计目标", "审计范围", "审计内容重点", "审计分工", "时间安排", "工作要求"]},
    "audit_evidence": {"name": "审计取证单", "legal_basis": "审计法第三十三条", "elements": ["取证事项", "取证过程", "证据内容", "证据来源", "提供者签名", "取证人员"]},
    "audit_workpaper": {"name": "审计工作底稿", "legal_basis": "审计准则第一百零五条", "elements": ["审计事项", "审计结论", "审计过程", "审计证据索引", "编制人/复核人/日期"]},
    "audit_report": {"name": "审计报告", "legal_basis": "审计法第四十条", "elements": ["审计依据", "被审计单位基本情况", "审计评价", "审计发现问题", "审计处理意见", "审计建议"]},
    "audit_decision": {"name": "审计决定书", "legal_basis": "审计法第四十一条", "elements": ["被审计单位", "问题事实", "定性依据", "处理处罚决定", "救济途径", "执行期限"]},
    "audit_transfer": {"name": "审计移送处理书", "legal_basis": "审计法第四十二条", "elements": ["移送对象", "涉嫌问题", "事实证据", "移送依据", "处理建议", "附件材料清单"]},
    "audit_special_report": {"name": "审计专报/要情", "legal_basis": "审计法第四十条", "elements": ["问题背景", "事实情况", "原因分析", "对策建议", "签批人"]},
    "audit_recommendation": {"name": "审计建议函", "legal_basis": "审计法第四十条", "elements": ["建议事项", "事实依据", "改进建议", "反馈期限"]},
    "rectification_notice": {"name": "整改通知", "legal_basis": "审计法第四十二条", "elements": ["整改事项", "整改要求", "整改期限", "反馈要求"]},
    "economy_responsibility_report": {"name": "经济责任审计报告", "legal_basis": "审计法第二十四条", "elements": ["基本情况", "履职评价", "存在问题", "责任认定", "审计建议"]},
}

FIVE_REFERRAL_CASES: list[dict[str, str]] = [
    {"name": "涉嫌职务犯罪", "condition": "贪污受贿、挪用公款、渎职等涉嫌犯罪", "transfer_to": "纪检监察机关或司法机关"},
    {"name": "涉嫌违纪", "condition": "违反党纪政纪需追究纪律责任", "transfer_to": "纪检监察机关"},
    {"name": "违规经营需处罚", "condition": "违反行业监管规定需行政处罚", "transfer_to": "有关主管部门"},
    {"name": "失职渎职", "condition": "失职渎职造成重大损失需问责", "transfer_to": "纪检监察机关或组织人事部门"},
    {"name": "其他需追究责任", "condition": "其他超出审计机关权限需追究责任", "transfer_to": "有关单位或部门"},
]

EVIDENCE_CHAIN_REQUIREMENTS: list[str] = [
    "真实性：证据必须是原件或经确认的复制件，来源可靠",
    "关联性：证据必须与审计事项有逻辑联系",
    "合法性：取证程序合法，证据形式合法",
    "充分性：证据数量足以支撑审计结论",
    "证据链闭合：事实→证据→定性→依据形成完整链条，无断裂",
]


# ──────────────────────────────────────────────────────────
# 技能类实现
# ──────────────────────────────────────────────────────────

class GovAuditClassificationSkill(BaseSkill):
    skill_id = "gov_audit_classification"
    name = "政府审计业务分类"
    description = "将审计问题自动分类到八大业务类型（合规/财务/绩效/专项调查/风险/内控/经责/制度），提供各类审计要点"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.ANALYSIS
    keywords = ["业务分类", "审计类型", "合规审计", "财务审计", "绩效审计", "专项调查", "内控审计", "经济责任", "制度审计", "八种类型"]
    patterns = [r"什么类型.*审计", r"属于.*审计", r"怎么分类", r"八[种类]业务", r"审计分类"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        matched_types = []
        for tid, info in EIGHT_BUSINESS_TYPES.items():
            for kw in info["key_points"]:
                if kw in query or info["name"] in query:
                    matched_types.append((tid, info))
                    break
        parts = ["# 政府审计八大业务类型\n"]
        if matched_types:
            parts.append("## 匹配的审计类型\n")
            for _tid, info in matched_types:
                parts.append(f"### {info['name']}")
                parts.append(f"- **定义**：{info['definition']}")
                parts.append(f"- **目标**：{info['objective']}")
                parts.append(f"- **法律依据**：{info['legal_basis']}")
                parts.append(f"- **审计重点**：{'、'.join(info['key_points'])}\n")
        parts.append("## 全部审计业务类型\n")
        for _tid, info in EIGHT_BUSINESS_TYPES.items():
            parts.append(f"- **{info['name']}**：{info['definition']}（重点：{'、'.join(info['key_points'][:3])}）")
        return SkillResult.success(
            data={"matched_types": [t[0] for t in matched_types], "all_types": EIGHT_BUSINESS_TYPES},
            response="\n".join(parts),
            confidence=0.85 if matched_types else 0.6,
        )


class GovernanceAuditSkill(BaseSkill):
    skill_id = "governance_audit"
    name = "治理审计与问题定性"
    description = "运用四维风险模型进行问题根源分析，应用三个区分开来进行容错判定，提供自由裁量基准"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.ANALYSIS
    keywords = ["四维风险", "体制性", "制度性", "机制性", "管理性", "三个区分开来", "定性", "自由裁量", "容错", "免责", "根源分析"]
    patterns = [r"什么.*风险", r"定性.*依据", r"三个区分", r"容错", r"体制.*问题", r"制度.*缺陷"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 治理审计分析框架\n"]
        dim_matched = None
        for did, info in FOUR_DIMENSION_RISKS.items():
            if info["name"] in query or any(ex in query for ex in info["examples"]):
                dim_matched = (did, info)
                break
        if dim_matched:
            did, info = dim_matched
            parts.append(f"## 匹配维度：{info['name']}\n")
            parts.append(f"**定义**：{info['definition']}")
            parts.append(f"**特征**：{'、'.join(info['characteristics'])}")
            parts.append(f"**典型表现**：{'、'.join(info['examples'])}")
            parts.append(f"**审计方法**：{info['audit_method']}\n")
        else:
            parts.append("## 四维风险分析框架\n")
            for _did, info in FOUR_DIMENSION_RISKS.items():
                parts.append(f"### {info['name']}")
                parts.append(f"- 定义：{info['definition']}")
                parts.append(f"- 特征：{'、'.join(info['characteristics'])}")
                parts.append(f"- 审计方法：{info['audit_method']}\n")
        parts.append("## 三个区分开来判定标准\n")
        for _tid, info in THREE_DISTINCTIONS.items():
            parts.append(f"### {info['name'][:30]}...")
            parts.append(f"- 判定要点：{info['judgment']}\n")
        return SkillResult.success(
            data={"four_dimensions": FOUR_DIMENSION_RISKS, "three_distinctions": THREE_DISTINCTIONS},
            response="\n".join(parts),
            confidence=0.8,
        )


class ConstructionAuditMethodSkill(BaseSkill):
    skill_id = "construction_audit_method"
    name = "建设项目审计方法"
    description = "提供建设项目招投标违规模式识别、EPC项目审计要点、工程结算审查清单等专业方法"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.ANALYSIS
    keywords = ["建设项目", "工程审计", "招投标", "EPC", "工程结算", "竣工决算", "造价", "工程量", "签证", "变更", "超概算"]
    patterns = [r"工程.*审计", r"建设项目.*方法", r"招投标.*问题", r"EPC.*审计", r"结算.*审查", r"签证.*问题"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 建设项目审计方法\n"]
        if "EPC" in query or "epc" in query.lower():
            parts.append("## EPC项目审计要点\n")
            for stage, points in EPC_AUDIT_POINTS.items():
                parts.append(f"### {stage}")
                for p in points:
                    parts.append(f"- {p}")
                parts.append("")
        elif "结算" in query or "决算" in query:
            parts.append("## 工程结算审查清单\n")
            for i, item in enumerate(SETTLEMENT_CHECKLIST, 1):
                parts.append(f"{i}. {item}")
        else:
            parts.append("## 招投标常见违规模式\n")
            for v in BIDDING_VIOLATIONS:
                parts.append(f"### {v['name']}")
                parts.append(f"- 表现：{v['pattern']}")
                parts.append(f"- 法规：{v['regulation']}")
                parts.append(f"- 审计方法：{v['audit_method']}\n")
            parts.append("## EPC项目审计要点\n")
            parts.append("（查询\u201cEPC\u201d获取详细要点）")
            parts.append("\n## 工程结算审查清单\n")
            parts.append("（查询\u201c结算\u201d获取详细清单）")
        return SkillResult.success(
            data={"bidding_violations": BIDDING_VIOLATIONS, "epc_points": EPC_AUDIT_POINTS, "settlement_checklist": SETTLEMENT_CHECKLIST},
            response="\n".join(parts),
            confidence=0.85,
        )


class AuditMethodologyEnhancedSkill(BaseSkill):
    skill_id = "audit_methodology_enhanced"
    name = "审计方法论与红旗指标"
    description = "扩充版红旗指标库，覆盖PPP、隐性债务、大数据疑点等模式，提供审计重点识别和核查方法"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.ANALYSIS
    keywords = ["红旗", "疑点", "违规模式", "PPP风险", "隐性债务", "异常", "线索", "核查", "风险点", "小金库"]
    patterns = [r"红旗.*指标", r"疑点.*筛查", r"什么.*风险点", r"PPP.*问题", r"隐性债务"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 审计红旗指标库（增强版）\n"]
        if "PPP" in query or "ppp" in query.lower() or "社会资本" in query:
            parts.append("## PPP项目审计红旗指标\n")
            for rf in PPP_RED_FLAGS:
                parts.append(f"### {rf['name']}")
                parts.append(f"- 问题：{rf['issue']}")
                if rf.get("regulation"):
                    parts.append(f"- 依据：{rf['regulation']}")
                if rf.get("audit_method"):
                    parts.append(f"- 审计方法：{rf['audit_method']}")
                parts.append("")
        elif "隐债" in query or "隐性债务" in query or "债务风险" in query:
            parts.append("## 隐性债务识别红旗指标\n")
            for rf in HIDDEN_DEBT_RED_FLAGS:
                parts.append(f"### {rf['name']}")
                parts.append(f"- 表现：{rf['pattern']}")
                parts.append(f"- 依据：{rf['regulation']}\n")
        else:
            parts.append("## PPP项目红旗指标（\u201cPPP\u201d查看详情）\n")
            parts.append("## 隐性债务红旗指标（\u201c隐性债务\u201d查看详情）\n")
            parts.append("可查询具体领域获取详细红旗指标和核查方法")
        return SkillResult.success(
            data={"ppp_red_flags": PPP_RED_FLAGS, "hidden_debt_flags": HIDDEN_DEBT_RED_FLAGS},
            response="\n".join(parts),
            confidence=0.8,
        )


class AuditReportWritingSkill(BaseSkill):
    skill_id = "audit_report_writing"
    name = "审计报告撰写指导"
    description = "依据六质量标准、三段式问题结构和专报三跳方法，指导各类审计报告和审计专报的撰写"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.GENERATION
    keywords = ["审计报告", "报告撰写", "报告结构", "质量标准", "专报", "要情", "三段式", "撰写方法", "报告修改"]
    patterns = [r"怎么写.*报告", r"报告.*结构", r"专报.*撰写", r"报告.*质量", r"修改.*报告"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 审计报告撰写指导\n"]
        if "专报" in query or "要情" in query:
            parts.append("## 审计专报\u201c三跳\u201d方法\n")
            for jump in SPECIAL_REPORT_THREE_JUMPS:
                parts.append(f"### {jump['from']} → {jump['to']}")
                parts.append(f"方法：{jump['method']}\n")
            parts.append("## 专报撰写要点")
            parts.append("1. 选题要准：抓住倾向性、苗头性问题")
            parts.append("2. 切口要小：从一个具体问题切入")
            parts.append("3. 分析要深：追溯体制机制根源")
            parts.append("4. 建议要实：提出可操作的对策")
        else:
            parts.append("## 审计报告六质量标准\n")
            for s in SIX_QUALITY_STANDARDS:
                parts.append(f"### {s['name']}")
                parts.append(f"- 要求：{s['requirement']}")
                parts.append(f"- 检查：{s['check']}\n")
            parts.append("## 三段式问题结构")
            parts.append("1. **是什么**：事实描述——是什么问题，金额多少，情节如何")
            parts.append("2. **为什么**：原因分析——为什么会发生，体制/制度/机制/管理原因")
            parts.append("3. **怎么办**：处理建议——怎么处理，怎么整改，怎么完善\n")
        return SkillResult.success(
            data={"six_standards": SIX_QUALITY_STANDARDS, "three_jumps": SPECIAL_REPORT_THREE_JUMPS},
            response="\n".join(parts),
            confidence=0.85,
        )


class AuditLawReferenceEnhancedSkill(BaseSkill):
    skill_id = "audit_law_reference_enhanced"
    name = "审计法规引用"
    description = "提供九类法规库检索和问题定性处罚配对，确保定性准确、引用规范、处罚适当"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.REGULATION
    keywords = ["法规", "法律依据", "定性", "处罚", "条例", "法规引用", "引用什么法", "适用法规", "处理依据"]
    patterns = [r"什么.*法规", r"依据.*法", r"怎么定性", r"处罚.*条款", r"适用.*条例"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 审计法规引用库\n"]
        category_map = {
            "预算": "财政类", "财政": "财政类", "投资": "投资建设类", "工程": "投资建设类",
            "招标": "投资建设类", "建筑": "投资建设类", "国有": "国资国企类", "国企": "国资国企类",
            "银行": "金融类", "社保": "民生类", "环保": "资源环境类", "土地": "资源环境类",
            "经济责任": "经济责任类", "PPP": "PPP专项", "政府和社会资本": "PPP专项",
            "审计": "宪法审计法",
        }
        matched_cats = set()
        for kw, cat in category_map.items():
            if kw in query:
                matched_cats.add(cat)
        if matched_cats:
            parts.append("## 相关法规\n")
            for cat in matched_cats:
                parts.append(f"### {cat}")
                for reg in NINE_CATEGORY_REGULATIONS.get(cat, []):
                    parts.append(f"- {reg}")
                parts.append("")
        else:
            parts.append("## 九类法规库\n")
            for cat, regs in NINE_CATEGORY_REGULATIONS.items():
                parts.append(f"### {cat}")
                for reg in regs[:3]:
                    parts.append(f"- {reg}")
                if len(regs) > 3:
                    parts.append(f"- 等共{len(regs)}部法规")
                parts.append("")
            parts.append("提示：输入具体领域关键词（如\u201c工程\u201d\u201cPPP\u201d\u201c预算\u201d）可获取对应领域法规")
        return SkillResult.success(
            data={"regulations": NINE_CATEGORY_REGULATIONS, "matched_categories": list(matched_cats)},
            response="\n".join(parts),
            confidence=0.8,
        )


class AuditDocumentFullSkill(BaseSkill):
    skill_id = "audit_document_full"
    name = "全类型审计文书生成"
    description = "覆盖11种审计文书类型（通知/方案/取证/底稿/报告/决定/移送/专报/建议函/整改/经责报告）的模板和要素"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.GENERATION
    keywords = ["审计文书", "通知书", "工作底稿", "取证单", "决定书", "文书模板", "取证", "底稿", "方案"]
    patterns = [r"什么.*文书", r"怎么写.*通知", r"取证单.*格式", r"底稿.*要素", r"需要.*文书"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        doc_type_map = {
            "通知": "audit_notice", "通知书": "audit_notice",
            "方案": "audit_plan", "实施方案": "audit_plan",
            "取证": "audit_evidence", "取证单": "audit_evidence",
            "底稿": "audit_workpaper", "工作底稿": "audit_workpaper",
            "报告": "audit_report", "审计报告": "audit_report",
            "决定": "audit_decision", "决定书": "audit_decision",
            "移送": "audit_transfer", "移送书": "audit_transfer", "移送处理书": "audit_transfer",
            "专报": "audit_special_report", "要情": "audit_special_report",
            "建议函": "audit_recommendation", "建议": "audit_recommendation",
            "整改": "rectification_notice", "整改通知": "rectification_notice",
            "经责": "economy_responsibility_report", "经济责任": "economy_responsibility_report",
        }
        matched = None
        for kw, dt in doc_type_map.items():
            if kw in query:
                matched = dt
                break
        parts = ["# 审计文书要素库\n"]
        if matched and matched in ELEVEN_DOC_TYPES:
            doc = ELEVEN_DOC_TYPES[matched]
            parts.append(f"## {doc['name']}\n")
            parts.append(f"- **法律依据**：{doc['legal_basis']}")
            parts.append("- **必备要素**：")
            for e in doc["elements"]:
                parts.append(f"  - {e}")
        else:
            parts.append("## 11种审计文书类型\n")
            for _dt, info in ELEVEN_DOC_TYPES.items():
                parts.append(f"### {info['name']}")
                parts.append(f"- 法律依据：{info['legal_basis']}")
                parts.append(f"- 要素：{'、'.join(info['elements'][:4])}...\n")
        return SkillResult.success(
            data={"doc_types": ELEVEN_DOC_TYPES, "matched_doc": matched},
            response="\n".join(parts),
            confidence=0.85,
        )


class AuditNoticeReferralEnhancedSkill(BaseSkill):
    skill_id = "audit_notice_referral_enhanced"
    name = "审计通知书/决定书/移送书"
    description = "提供四要素结构、五移送情形、证据链要求等审计通知书、决定书、移送处理书专业要素"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.GENERATION
    keywords = ["移送处理书", "审计决定书", "审计通知书", "送达", "四要素", "证据链", "移送情形", "纪检监察", "司法", "救济途径"]
    patterns = [r"移送.*条件", r"决定书.*要素", r"证据链", r"什么情况.*移送", r"送达回证"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 审计通知书/决定书/移送书\n"]
        if "移送" in query:
            parts.append("## 五移送情形\n")
            for i, case in enumerate(FIVE_REFERRAL_CASES, 1):
                parts.append(f"{i}. **{case['name']}**")
                parts.append(f"   - 条件：{case['condition']}")
                parts.append(f"   - 受理机关：{case['transfer_to']}\n")
            parts.append("## 证据链要求\n")
            for req in EVIDENCE_CHAIN_REQUIREMENTS:
                parts.append(f"- {req}")
        elif "决定" in query:
            parts.append("## 审计决定书四要素\n")
            parts.append("1. **主体**：被审计单位名称、地址、法定代表人")
            parts.append("2. **事实**：违反国家规定的财政财务收支事实（时间、金额、情节）")
            parts.append("3. **依据**：定性依据和处理处罚依据（具体法规条款）")
            parts.append("4. **结论**：处理处罚决定、执行期限、救济途径（行政复议/行政诉讼）\n")
            parts.append("## 救济途径")
            parts.append("- 对审计决定不服：可在60日内申请行政复议，或6个月内提起行政诉讼")
        else:
            parts.append("## 审计通知书要素")
            parts.append("- 被审计单位名称")
            parts.append("- 审计依据（审计法第XX条/年度审计项目计划）")
            parts.append("- 审计范围和内容")
            parts.append("- 审计起始时间")
            parts.append("- 审计组组长及成员")
            parts.append("- 需要被审计单位配合的事项\n")
            parts.append("## 五移送情形（\u201c移送\u201d查看详情）")
            parts.append("## 证据链要求（\u201c证据链\u201d查看详情）")
        return SkillResult.success(
            data={"five_referrals": FIVE_REFERRAL_CASES, "evidence_chain": EVIDENCE_CHAIN_REQUIREMENTS},
            response="\n".join(parts),
            confidence=0.85,
        )
