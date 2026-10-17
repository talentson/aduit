"""专项审计技能库

基于TRAE gov-audit-*专项技能，覆盖PPP专项审计、大数据审计、绩效审计、
合规审计、财务审计、内控审计、制度审计、风险管理、专项审计调查九大专项领域。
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
# PPP专项审计：五阶段二十七维度
# ──────────────────────────────────────────────────────────
PPP_FIVE_PHASES: dict[str, dict[str, Any]] = {
    "identification": {
        "name": "项目识别阶段",
        "dimensions": ["项目必要性论证", "物有所值评价(VFM)", "财政承受能力论证(FEL)", "项目立项合规"],
        "key_risks": ["过度包装项目", "VFM评价流于形式", "财政承受能力测算不实", "未纳入中期财政规划"],
        "audit_focus": "审查项目入库合规性，VFM和FEL论证是否真实可靠，是否超出10%财政红线",
    },
    "preparation": {
        "name": "项目准备阶段",
        "dimensions": ["实施方案编制", "风险分配框架", "回报机制设计", "绩效考核体系"],
        "key_risks": ["风险分配不合理（政府兜底）", "固定回报承诺", "绩效考核指标缺失", "保底水量/保底量"],
        "audit_focus": "审查实施方案合理性，风险是否由最有能力控制的一方承担，是否存在隐性债务",
    },
    "procurement": {
        "name": "项目采购阶段",
        "dimensions": ["社会资本方资质", "采购程序合规", "评标过程公正", "合同条款完善"],
        "key_risks": ["本地国企虚假竞标", "围标串标", "合同与招标文件不一致", "谈判中降低条件"],
        "audit_focus": "审查采购程序合规性，本地国企作为社会资本方的真实风险转移情况",
    },
    "execution": {
        "name": "项目执行阶段",
        "dimensions": ["SPV公司治理", "资本金到位", "融资合规", "建设管理", "运营维护", "绩效付费", "中期评估"],
        "key_risks": ["资本金抽逃", "明股实债", "SPV治理缺位", "建设超概算", "运营成本虚高", "绩效考核流于形式", "政府兜底回购"],
        "audit_focus": "审查SPV财务真实性、资本金来源、绩效考核执行情况、政府付费合规性",
    },
    "transfer": {
        "name": "项目移交阶段",
        "dimensions": ["移交条件", "资产性能测试", "移交程序", "后续运营安排"],
        "key_risks": ["提前移交未补偿", "资产状况不达标", "移交程序不规范", "无移交后质量保证"],
        "audit_focus": "审查移交合规性，资产性能是否达到合同约定，是否存在提前终止的政府兜底",
    },
}

# ──────────────────────────────────────────────────────────
# 大数据审计
# ──────────────────────────────────────────────────────────
BIG_DATA_AUDIT_FRAMEWORK: dict[str, Any] = {
    "data_sources": {
        "财务数据": ["科目余额表", "明细账", "记账凭证", "银行流水", "发票数据"],
        "业务数据": ["合同台账", "工程结算书", "招投标文件", "项目审批文件"],
        "外部数据": ["工商登记", "税务数据", "社保数据", "电力数据", "水表数据"],
    },
    "analysis_methods": {
        "多源比对": "财务数据与业务数据、外部数据交叉验证",
        "异常检测": "Benford定律、孤立森林、统计异常值检测",
        "关联分析": "社会网络分析识别关联方交易、围标串标",
        "文本挖掘": "合同条款相似度分析、文档关键词提取",
        "时空分析": "GPS轨迹、时序异常检测",
    },
    "python_scripts": {
        "财务解析": "Pandas读取科目余额表/明细账，自动生成审计调整分录",
        "OCR识别": "PaddleOCR识别发票、银行回单、合同扫描件",
        "疑点筛查": "Benford定律检测、整数金额检测、连号检测、节假日交易检测",
        "关联网络": "NetworkX构建资金流向网络、关联方网络",
    },
}

# ──────────────────────────────────────────────────────────
# 绩效审计5E框架
# ──────────────────────────────────────────────────────────
PERFORMANCE_5E_FRAMEWORK: dict[str, dict[str, Any]] = {
    "economy": {
        "name": "经济性（Economy）",
        "question": "是否以最低成本获取了适当质量的资源？",
        "indicators": ["单位成本", "采购节约率", "预算执行偏差率"],
        "audit_method": "比价分析、市场调研、招标程序审查",
    },
    "efficiency": {
        "name": "效率性（Efficiency）",
        "question": "投入产出比是否最优？资源是否得到充分利用？",
        "indicators": ["工期达成率", "人均产出", "资产周转率", "产能利用率"],
        "audit_method": "标杆对比、DEA数据包络分析、流程分析",
    },
    "effectiveness": {
        "name": "效果性（Effectiveness）",
        "question": "预期目标是否实现？项目是否达到了预期效果？",
        "indicators": ["目标完成率", "受益覆盖率", "满意度", "功能达标率"],
        "audit_method": "目标对比、前后对比、有无对比",
    },
    "equity": {
        "name": "公平性（Equity）",
        "question": "公共服务是否公平分配？是否惠及目标群体？",
        "indicators": ["群体覆盖率差异", "地区差异", "可及性"],
        "audit_method": "分布分析、公平性指数、受益归属分析",
    },
    "environment": {
        "name": "环境性（Environment）",
        "question": "项目是否对环境产生了影响？是否符合环保要求？",
        "indicators": ["环评达标率", "节能减排量", "生态修复率", "环保投入比"],
        "audit_method": "环境合规审查、环境成本效益分析",
    },
}

# ──────────────────────────────────────────────────────────
# 合规审计四类合规
# ──────────────────────────────────────────────────────────
COMPLIANCE_CATEGORIES: dict[str, dict[str, Any]] = {
    "behavior": {
        "name": "行为合规",
        "definition": "相关人员行为是否符合法律法规和职业操守",
        "check_items": ["是否以权谋私", "是否收受贿赂", "是否失职渎职", "是否违反八项规定"],
        "audit_method": "举报线索核查、谈话记录审阅、银行流水比对",
    },
    "decision": {
        "name": "决策合规",
        "definition": "重大决策是否经过规定程序",
        "check_items": ["三重一大集体决策", "决策前可行性论证", "风险评估", "合法性审查"],
        "audit_method": "决策程序追溯、会议记录审查、决策事项跟踪",
    },
    "procedure": {
        "name": "程序合规",
        "definition": "业务流程是否符合法定程序",
        "check_items": ["招投标程序", "审批程序", "公示程序", "合同签订程序"],
        "audit_method": "流程穿行测试、时间节点核验、程序文档审查",
    },
    "management": {
        "name": "管理合规",
        "definition": "内部管理是否符合制度规定",
        "check_items": ["资金管理", "资产管理", "合同管理", "档案管理"],
        "audit_method": "内控测试、制度对照、实地盘点",
    },
}

# ──────────────────────────────────────────────────────────
# 财务审计要点
# ──────────────────────────────────────────────────────────
FINANCIAL_AUDIT_POINTS: dict[str, Any] = {
    "spv_financial": {
        "name": "SPV公司财务审计",
        "points": ["资本金真实性", "债务融资合规", "关联方交易", "成本费用真实性", "政府付费核算", "利润分配合规"],
        "fraud_signals": ["资本金到账后即转出", "大额咨询费无实质服务", "关联方交易价格不公允", "政府付费计入资本公积后返还"],
    },
    "accounting_quality": {
        "name": "会计信息质量",
        "points": ["收入确认", "成本核算", "资产减值", "或有负债", "关联方披露"],
        "fraud_signals": ["收入跨期确认", "成本费用资本化", "少计减值准备", "隐瞒或有负债"],
    },
    "capital_issues": {
        "name": "资本金问题",
        "patterns": ["资本金抽逃", "资本金为债务资金", "资本金延期到位", "第三方代持股份", "名股实债"],
        "audit_method": "追踪资本金从到账到流出的完整链条，核查资金来源的合规性",
    },
    "related_party": {
        "name": "关联方资金占用",
        "patterns": ["SPV向股东借款", "股东占用SPV资金", "通过关联方转移利润", "关联交易非关联化"],
        "audit_method": "工商查询关联方网络，银行流水追踪资金流向",
    },
}

# ──────────────────────────────────────────────────────────
# 内部控制审计（COSO五要素）
# ──────────────────────────────────────────────────────────
COSO_FIVE_ELEMENTS: dict[str, dict[str, Any]] = {
    "control_environment": {
        "name": "控制环境",
        "definition": "组织的治理结构、管理层理念、权责分配和人力资源政策",
        "check_items": ["治理结构健全性", "管理层诚信和价值观", "组织机构设置合理性", "权责分配清晰度", "人力资源政策"],
        "defect_signals": ["一把手独断专行", "关键岗位长期不轮岗", "内审机构不独立"],
    },
    "risk_assessment": {
        "name": "风险评估",
        "definition": "识别和分析影响目标实现的风险",
        "check_items": ["风险识别机制", "风险分析方法", "风险应对策略", "舞弊风险评估"],
        "defect_signals": ["未建立风险清单", "风险事件发生后无应对", "未识别关键风险点"],
    },
    "control_activities": {
        "name": "控制活动",
        "definition": "为确保管理层指令得以执行而制定的政策和程序",
        "check_items": ["不相容职务分离", "授权审批控制", "会计系统控制", "财产保护控制", "预算控制", "绩效考评控制"],
        "defect_signals": ["出纳兼会计", "大额支出无审批", "印章一人管理", "无定期盘点"],
    },
    "information_communication": {
        "name": "信息与沟通",
        "definition": "信息的识别、获取和沟通机制",
        "check_items": ["信息系统建设", "内部报告制度", "沟通渠道畅通", "举报机制"],
        "defect_signals": ["信息孤岛", "瞒报迟报", "举报渠道不畅"],
    },
    "monitoring": {
        "name": "内部监督",
        "definition": "评估内控有效性的过程",
        "check_items": ["日常监督", "专项监督", "缺陷报告机制", "整改跟踪"],
        "defect_signals": ["无内部审计", "发现问题不整改", "缺陷不报告"],
    },
}

# ──────────────────────────────────────────────────────────
# 制度审计五缺陷类型
# ──────────────────────────────────────────────────────────
INSTITUTION_DEFECT_TYPES: dict[str, dict[str, Any]] = {
    "gap": {
        "name": "制度空白",
        "definition": "应有制度规定但没有相关制度",
        "examples": ["新兴领域无监管制度", "新业务无操作规范", "风险领域无防控机制"],
        "improvement": "制定新制度填补空白，明确规则和责任",
    },
    "conflict": {
        "name": "制度冲突",
        "definition": "不同制度之间规定不一致甚至矛盾",
        "examples": ["上下级制度矛盾", "部门制度打架", "新旧制度未衔接"],
        "improvement": "清理冲突条款，明确优先适用规则",
    },
    "obsolete": {
        "name": "制度过时",
        "definition": "制度未随法律法规和实际情况更新",
        "examples": ["依据已废止法规", "不适应当前业务", "被新政策取代但未废止"],
        "improvement": "及时修订废止过时制度，保持制度时效性",
    },
    "inoperable": {
        "name": "制度不可操作",
        "definition": "制度规定过于原则化，缺乏具体执行标准",
        "examples": ["只说应当没有具体标准", "程序规定不明确", "责任主体模糊"],
        "improvement": "细化操作流程，明确标准和时限",
    },
    "loophole": {
        "name": "监管漏洞",
        "definition": "制度设计存在可被利用的漏洞",
        "examples": ["审批权限过于集中", "缺乏监督制衡", "处罚力度过低"],
        "improvement": "完善制衡机制，增加监督环节，提高违规成本",
    },
}

# ──────────────────────────────────────────────────────────
# 风险管理审计
# ──────────────────────────────────────────────────────────
RISK_MANAGEMENT_FRAMEWORK: dict[str, Any] = {
    "government_debt": {
        "name": "政府债务风险",
        "indicators": ["债务率", "偿债率", "逾期债务率", "利息支出率"],
        "warning_signs": ["债务率超警戒线", "大量拖欠工程款", "借新还旧", "隐性债务规模大"],
    },
    "hidden_debt": {
        "name": "隐性债务识别",
        "patterns": [
            "承诺固定回报或最低收益",
            "政府回购社会资本投资本金",
            "为企业融资提供担保",
            "以政府购买服务名义融资建设工程",
            "国企事业单位替政府举债",
            "PPP项目中政府承担了过度风险",
        ],
    },
    "ppp_risk_allocation": {
        "name": "PPP风险分配矩阵",
        "government_bears": ["法律变更风险", "政策风险", "审批风险", "土地风险", "最低需求风险（部分）"],
        "private_bears": ["建设风险", "运营风险", "技术风险", "融资风险", "完工风险"],
        "shared": ["不可抗力风险", "通货膨胀风险", "利率风险"],
        "warning": "风险应由最有能力控制的一方承担，政府兜底过多即为隐性债务",
    },
    "soe_risks": {
        "name": "国企经营风险",
        "areas": ["投资决策风险", "财务杠杆风险", "关联交易风险", "境外投资风险", "合规经营风险"],
        "warning_signs": ["资产负债率过高", "频繁大额对外担保", "主业不突出盲目多元化", "重大投资无可行性论证"],
    },
}

# ──────────────────────────────────────────────────────────
# 专项审计调查
# ──────────────────────────────────────────────────────────
SPECIAL_INVESTIGATION_FRAMEWORK: dict[str, Any] = {
    "characteristics": [
        "宏观性：从政策层面分析问题",
        "针对性：围绕特定事项深入调查",
        "建设性：提出完善政策制度的建议",
        "灵活性：不受常规审计程序限制",
    ],
    "topic_selection_methods": [
        "党委政府关注的热点难点",
        "群众反映强烈的民生问题",
        "审计中反复出现的共性问题",
        "改革发展中的体制机制障碍",
    ],
    "investigation_methods": {
        "问卷调查": "设计结构化问卷，大样本收集数据",
        "访谈座谈": "与相关人员深入交流，了解实际情况",
        "大数据分析": "跨部门数据比对发现异常",
        "实地走访": "深入一线了解真实情况",
        "跨部门协作": "联合主管部门共同调查",
        "案例解剖": "深入剖析典型案例，从个案到共性",
    },
    "report_structure": [
        "调查背景和目标",
        "调查方法和范围",
        "主要发现（事实+数据+案例）",
        "原因分析（体制/制度/机制/管理层面）",
        "对策建议（针对性+可操作性+宏观性）",
    ],
}


# ──────────────────────────────────────────────────────────
# 技能类实现
# ──────────────────────────────────────────────────────────

class PPPSpecialAuditSkill(BaseSkill):
    skill_id = "ppp_special_audit"
    name = "PPP专项审计"
    description = "PPP项目五阶段二十七维度全生命周期审计，涵盖SPV财务审计、隐性债务识别、本地国企作为社会资本方审计、景德镇案例参考"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.ANALYSIS
    keywords = ["PPP", "SPV", "政府和社会资本合作", "物有所值", "VFM", "财政承受能力", "隐性债务", "社会资本方", "PPP审计", "政府付费", "绩效考核"]
    patterns = [r"PPP.*审计", r"SPV.*问题", r"政府付费.*合规", r"PPP.*风险", r"物有所值", r"财政承受能力"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# PPP项目专项审计框架\n"]
        phase_map = {"识别": "identification", "准备": "preparation", "采购": "procurement",
                     "执行": "execution", "移交": "transfer", "建设": "execution", "运营": "execution"}
        matched_phase = None
        for kw, pid in phase_map.items():
            if kw in query:
                matched_phase = pid
                break
        if "隐债" in query or "隐性债务" in query:
            matched_phase = "execution"
            parts.append("## 隐性债务识别要点\n")
            parts.append("PPP项目中形成隐性债务的情形：")
            for flag in ["政府承诺固定回报", "承诺最低收益率", "政府回购社会资本本金", "为SPV融资提供担保",
                         "绩效考核不达标仍全额付费", "签订阴阳合同兜底", "提前终止给予高额补偿"]:
                parts.append(f"- {flag}")
        if matched_phase:
            phase = PPP_FIVE_PHASES[matched_phase]
            parts.append(f"## {phase['name']}审计要点\n")
            parts.append(f"**审计维度**：{'、'.join(phase['dimensions'])}")
            parts.append("**关键风险**：")
            for r in phase["key_risks"]:
                parts.append(f"- {r}")
            parts.append(f"\n**审计重点**：{phase['audit_focus']}")
        else:
            parts.append("## 五阶段二十七维度框架\n")
            for _pid, phase in PPP_FIVE_PHASES.items():
                parts.append(f"### {phase['name']}")
                parts.append(f"- 维度（{len(phase['dimensions'])}个）：{'、'.join(phase['dimensions'][:4])}...")
                parts.append(f"- 审计重点：{phase['audit_focus']}\n")
            parts.append("提示：输入具体阶段（识别/准备/采购/执行/移交）或\u201c隐性债务\u201d获取详细要点")
        return SkillResult.success(
            data={"phases": PPP_FIVE_PHASES, "matched_phase": matched_phase},
            response="\n".join(parts),
            confidence=0.85,
        )


class BigDataAuditSkill(BaseSkill):
    skill_id = "big_data_audit"
    name = "大数据审计"
    description = "大数据审计方法框架、Python脚本模板、PaddleOCR配置、财务数据解析、异常检测算法、多源数据比对"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.PROCESSING
    keywords = ["大数据审计", "数据分析", "Python", "OCR", "PaddleOCR", "异常检测", "Benford", "数据比对", "疑点筛查", "电子数据"]
    patterns = [r"大数据.*审计", r"数据.*分析", r"Python.*脚本", r"OCR.*识别", r"疑点.*筛查", r"异常.*检测"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 大数据审计方法框架\n"]
        if "OCR" in query.upper() or "ocr" in query or "识别" in query:
            parts.append("## OCR票据识别\n")
            parts.append("工具：PaddleOCR（中文场景最优）")
            parts.append("适用对象：发票、银行回单、合同扫描件、票据、凭证")
            parts.append("流程：图像预处理→文字识别→结构化提取→与财务数据比对")
        elif "Benford" in query or "benford" in query or "异常" in query:
            parts.append("## 异常检测方法\n")
            parts.append("1. **Benford定律**：检测首位数字分布异常，识别数据造假")
            parts.append("2. **整数金额检测**：整数大额交易（如10万、100万）需重点核查")
            parts.append("3. **连号发票检测**：连号发票报销可能为虚假报销")
            parts.append("4. **节假日交易检测**：非工作日大额交易异常")
            parts.append("5. **关联方网络分析**：NetworkX构建关联关系网络，识别围标串标")
        else:
            parts.append("## 数据源\n")
            for cat, sources in BIG_DATA_AUDIT_FRAMEWORK["data_sources"].items():
                parts.append(f"### {cat}：{'、'.join(sources)}")
            parts.append("\n## 分析方法\n")
            for m, desc in BIG_DATA_AUDIT_FRAMEWORK["analysis_methods"].items():
                parts.append(f"- **{m}**：{desc}")
            parts.append("\n## Python审计工具\n")
            for tool, desc in BIG_DATA_AUDIT_FRAMEWORK["python_scripts"].items():
                parts.append(f"- **{tool}**：{desc}")
        return SkillResult.success(
            data={"framework": BIG_DATA_AUDIT_FRAMEWORK},
            response="\n".join(parts),
            confidence=0.8,
        )


class PerformanceAuditSkill(BaseSkill):
    skill_id = "performance_audit"
    name = "绩效审计"
    description = "5E绩效审计框架（经济性/效率性/效果性/公平性/环境性）、VFM评价方法、PPP绩效考核、成本效益分析"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.ANALYSIS
    keywords = ["绩效审计", "绩效评价", "5E", "VFM", "物有所值", "经济性", "效率性", "效果性", "成本效益", "绩效考核"]
    patterns = [r"绩效.*审计", r"绩效.*评价", r"5E.*框架", r"VFM.*评价", r"成本.*效益"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        parts = ["# 绩效审计5E框架\n"]
        for _eid, info in PERFORMANCE_5E_FRAMEWORK.items():
            parts.append(f"## {info['name']}")
            parts.append(f"- **核心问题**：{info['question']}")
            parts.append(f"- **评价指标**：{'、'.join(info['indicators'])}")
            parts.append(f"- **审计方法**：{info['audit_method']}\n")
        parts.append("## VFM（物有所值）评价要点")
        parts.append("- 定性评价：全生命周期整合、风险识别与分配、绩效导向、潜在竞争程度、政府机构能力、可融资性")
        parts.append("- 定量评价：PSC值（公共部门比较值）与PPP值比较")
        parts.append("- VFM指数=（PSC值-PPP值）/PSC值，正值说明物有所值")
        return SkillResult.success(
            data={"framework_5e": PERFORMANCE_5E_FRAMEWORK},
            response="\n".join(parts),
            confidence=0.85,
        )


class ComplianceAuditSkill(BaseSkill):
    skill_id = "compliance_audit"
    name = "合规审计"
    description = "四类合规审查（行为/决策/程序/管理），合规测试方法，资本金合规、招投标程序追踪、SPV合规审查"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.ANALYSIS
    keywords = ["合规审计", "合规性", "行为合规", "决策合规", "程序合规", "管理合规", "合规审查", "违规", "合规测试"]
    patterns = [r"合规.*审计", r"是否.*合规", r"合规.*审查", r"程序.*违规", r"决策.*合规"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        parts = ["# 合规审计四类框架\n"]
        for _cid, info in COMPLIANCE_CATEGORIES.items():
            parts.append(f"## {info['name']}")
            parts.append(f"- **定义**：{info['definition']}")
            parts.append(f"- **审查事项**：{'、'.join(info['check_items'])}")
            parts.append(f"- **审计方法**：{info['audit_method']}\n")
        return SkillResult.success(
            data={"compliance_categories": COMPLIANCE_CATEGORIES},
            response="\n".join(parts),
            confidence=0.85,
        )


class FinancialAuditSkill(BaseSkill):
    skill_id = "financial_audit"
    name = "财务审计"
    description = "SPV财务审计要点、会计信息质量、财务舞弊红旗指标、资本金抽逃模式、关联方资金占用识别"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.FINANCIAL
    keywords = ["财务审计", "财务舞弊", "会计信息", "资本金", "抽逃", "关联方", "资金占用", "假账", "小金库", "账外账", "SPV财务"]
    patterns = [r"财务.*审计", r"会计.*信息", r"资本金.*问题", r"关联方.*占用", r"舞弊.*识别", r"小金库"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 财务审计要点\n"]
        if "小金库" in query or "账外" in query:
            parts.append("## \u201c小金库\u201d审计方法\n")
            parts.append("**表现形式**：违规收费、罚款及摊派设立；资产处置、出租收入设立；以会议费/劳务费等名义套取资金设立；经营收入未纳入规定账簿设立；虚列支出转出资金设立；假发票等非法票据骗取资金设立；上下级单位之间相互转移资金设立。")
            parts.append("\n**审计方法**：")
            parts.append("1. **银行账户核查**：核查被审计单位所有银行账户，对比账户清单与账面记录")
            parts.append("2. **收入完整性测试**：业务数据与财务数据比对，核实收入是否全部入账")
            parts.append("3. **支出真实性测试**：追踪大额支出去向，核实是否有真实业务背景")
            parts.append("4. **票据连号分析**：连号发票可能是虚开发票套取资金")
            parts.append("5. **关联方延伸**：延伸审计关联单位、下属单位、工会等账户")
        elif "资本金" in query or "抽逃" in query:
            parts.append("## 资本金问题审计\n")
            fi = FINANCIAL_AUDIT_POINTS["capital_issues"]
            parts.append("**常见问题**：")
            for p in fi["patterns"]:
                parts.append(f"- {p}")
            parts.append(f"\n**审计方法**：{fi['audit_method']}")
        elif "关联方" in query:
            parts.append("## 关联方资金占用审计\n")
            fi = FINANCIAL_AUDIT_POINTS["related_party"]
            parts.append("**常见模式**：")
            for p in fi["patterns"]:
                parts.append(f"- {p}")
            parts.append(f"\n**审计方法**：{fi['audit_method']}")
        else:
            for _fid, fi in FINANCIAL_AUDIT_POINTS.items():
                parts.append(f"## {fi['name']}\n")
                if "points" in fi:
                    parts.append(f"**审计要点**：{'、'.join(fi['points'])}")
                if "fraud_signals" in fi:
                    parts.append("**舞弊信号**：")
                    for s in fi["fraud_signals"]:
                        parts.append(f"- {s}")
                if "patterns" in fi:
                    parts.append(f"**常见模式**：{'、'.join(fi['patterns'])}")
                if "audit_method" in fi:
                    parts.append(f"**审计方法**：{fi['audit_method']}")
                parts.append("")
        return SkillResult.success(
            data={"financial_points": FINANCIAL_AUDIT_POINTS},
            response="\n".join(parts),
            confidence=0.85,
        )


class InternalControlAuditSkill(BaseSkill):
    skill_id = "internal_control_audit"
    name = "内部控制审计"
    description = "COSO五要素框架、内控缺陷认定标准、SPV治理内控、行政事业单位内控、资金/采购/运营管控要点"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.RISK
    keywords = ["内部控制", "内控审计", "COSO", "内控缺陷", "控制环境", "风险评估", "控制活动", "不相容职务", "内控评价", "SPV治理"]
    patterns = [r"内控.*审计", r"内部控制.*评价", r"COSO.*框架", r"内控.*缺陷", r"控制环境"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        parts = ["# 内部控制审计（COSO五要素框架）\n"]
        for _eid, info in COSO_FIVE_ELEMENTS.items():
            parts.append(f"## {info['name']}")
            parts.append(f"- **定义**：{info['definition']}")
            parts.append(f"- **审查事项**：{'、'.join(info['check_items'][:4])}...")
            parts.append(f"- **缺陷信号**：{'、'.join(info['defect_signals'])}\n")
        parts.append("## 内控缺陷认定标准")
        parts.append("- **重大缺陷**：一个或多个控制缺陷的组合，可能导致严重偏离控制目标")
        parts.append("- **重要缺陷**：严重程度和经济后果低于重大缺陷，但仍可能导致偏离控制目标")
        parts.append("- **一般缺陷**：除重大缺陷、重要缺陷之外的其他缺陷")
        return SkillResult.success(
            data={"coso_framework": COSO_FIVE_ELEMENTS},
            response="\n".join(parts),
            confidence=0.85,
        )


class InstitutionAuditSkill(BaseSkill):
    skill_id = "institution_audit"
    name = "制度审计"
    description = "制度缺陷五类型（空白/冲突/过时/不可操作/漏洞），个案到制度分析框架，防未病方法论，制度优化建议"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.ANALYSIS
    keywords = ["制度审计", "制度缺陷", "制度完善", "防未病", "制度空白", "体制机制", "制度优化", "个案到制度", "制度漏洞"]
    patterns = [r"制度.*缺陷", r"制度.*完善", r"体制.*机制", r"防未病", r"制度.*漏洞", r"个案.*制度"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        parts = ["# 制度审计框架\n"]
        parts.append("## 制度缺陷五类型\n")
        for _did, info in INSTITUTION_DEFECT_TYPES.items():
            parts.append(f"### {info['name']}")
            parts.append(f"- **定义**：{info['definition']}")
            parts.append(f"- **示例**：{'；'.join(info['examples'])}")
            parts.append(f"- **改进方向**：{info['improvement']}\n")
        parts.append("## 个案到制度分析路径")
        parts.append("1. 发现个案问题（具体问题事实）")
        parts.append("2. 横向比对（是否普遍存在）")
        parts.append("3. 追溯根源（是执行问题还是制度问题）")
        parts.append("4. 定位缺陷类型（空白/冲突/过时/不可操作/漏洞）")
        parts.append("5. 提出制度优化建议")
        parts.append("\n## 防未病方法论")
        parts.append("- 查已病：发现已发生的违规问题")
        parts.append("- 治已病：处理处罚、整改纠正")
        parts.append("- 防未病：完善制度、堵塞漏洞、防范风险")
        return SkillResult.success(
            data={"defect_types": INSTITUTION_DEFECT_TYPES},
            response="\n".join(parts),
            confidence=0.85,
        )


class RiskManagementAuditSkill(BaseSkill):
    skill_id = "risk_management_audit"
    name = "风险管理审计"
    description = "政府债务风险评估、隐性债务识别清单、PPP风险分配矩阵、国企经营风险、四维风险模型应用"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.RISK
    keywords = ["风险管理", "风险评估", "政府债务", "债务风险", "隐性债务", "风险预警", "风险分配", "风险防控", "债务率", "偿债能力"]
    patterns = [r"风险.*管理", r"债务.*风险", r"风险.*评估", r"风险.*防控", r"风险.*预警"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        parts = ["# 风险管理审计框架\n"]
        if "隐债" in query or "隐性债务" in query:
            hd = RISK_MANAGEMENT_FRAMEWORK["hidden_debt"]
            parts.append("## 隐性债务识别清单\n")
            for i, pattern in enumerate(hd["patterns"], 1):
                parts.append(f"{i}. {pattern}")
        elif "PPP" in query or "ppp" in query.lower():
            ra = RISK_MANAGEMENT_FRAMEWORK["ppp_risk_allocation"]
            parts.append("## PPP风险分配矩阵\n")
            parts.append(f"**政府方承担**：{'、'.join(ra['government_bears'])}")
            parts.append(f"**社会资本方承担**：{'、'.join(ra['private_bears'])}")
            parts.append(f"**双方共担**：{'、'.join(ra['shared'])}")
            parts.append(f"\n> {ra['warning']}")
        else:
            for _rid, ri in RISK_MANAGEMENT_FRAMEWORK.items():
                parts.append(f"## {ri['name']}\n")
                if "indicators" in ri:
                    parts.append(f"**风险指标**：{'、'.join(ri['indicators'])}")
                if "warning_signs" in ri:
                    parts.append("**预警信号**：")
                    for w in ri["warning_signs"]:
                        parts.append(f"- {w}")
                if "patterns" in ri:
                    parts.append("**识别清单**：")
                    for p in ri["patterns"]:
                        parts.append(f"- {p}")
                if "areas" in ri:
                    parts.append(f"**风险领域**：{'、'.join(ri['areas'])}")
                parts.append("")
        return SkillResult.success(
            data={"risk_framework": RISK_MANAGEMENT_FRAMEWORK},
            response="\n".join(parts),
            confidence=0.85,
        )


class SpecialInvestigationSkill(BaseSkill):
    skill_id = "special_investigation"
    name = "专项审计调查"
    description = "专项调查特点、选题方法、调查方法库（问卷/访谈/大数据/跨部门比对）、政策审计框架、审计专报撰写、宏观分析"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.ANALYSIS
    keywords = ["专项审计调查", "专项调查", "政策审计", "审计专报", "宏观分析", "跨部门比对", "问卷", "访谈", "政策跟踪", "共性问题"]
    patterns = [r"专项.*调查", r"政策.*审计", r"审计专报", r"宏观.*分析", r"跟踪审计"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        parts = ["# 专项审计调查框架\n"]
        parts.append("## 专项调查特点\n")
        for c in SPECIAL_INVESTIGATION_FRAMEWORK["characteristics"]:
            parts.append(f"- {c}")
        parts.append("\n## 选题方法\n")
        for i, m in enumerate(SPECIAL_INVESTIGATION_FRAMEWORK["topic_selection_methods"], 1):
            parts.append(f"{i}. {m}")
        parts.append("\n## 调查方法库\n")
        for method, desc in SPECIAL_INVESTIGATION_FRAMEWORK["investigation_methods"].items():
            parts.append(f"- **{method}**：{desc}")
        parts.append("\n## 报告结构\n")
        for i, s in enumerate(SPECIAL_INVESTIGATION_FRAMEWORK["report_structure"], 1):
            parts.append(f"{i}. {s}")
        return SkillResult.success(
            data={"framework": SPECIAL_INVESTIGATION_FRAMEWORK},
            response="\n".join(parts),
            confidence=0.85,
        )
