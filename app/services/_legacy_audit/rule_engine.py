import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import List, Tuple
from app.core.logger import logger
# logger migrated to app.core.logger
@dataclass
class AuditRule:
    """审计规则数据类"""

    id: str
    category: str
    keywords: List[str]
    severity: str
    regulations: List[str]
    suggestion: str
    patterns: List[str] = field(default_factory=list)
    min_amount: float = 0
    max_amount: float = float("inf")


class RuleMatcher:
    """规则匹配器 - 高效匹配审计规则"""

    def __init__(self, rules: List[AuditRule]):
        self.rules = rules
        self._keyword_index = defaultdict(list)
        self._pattern_cache = {}
        self._build_index()

    def _build_index(self):
        """构建关键词索引，提升匹配效率"""
        for rule in self.rules:
            for keyword in rule.keywords:
                self._keyword_index[keyword.lower()].append(rule)

            for pattern in rule.patterns:
                try:
                    compiled = re.compile(pattern, re.IGNORECASE)
                    self._pattern_cache[(rule.id, pattern)] = compiled
                except re.error as exc:
                    logger.warning(f"[audit.rule_engine] Unhandled Attribute(value=Name(id='re', ctx=Load()), attr='error', ctx=Load()): {exc}", exc_info=True)
                    pass

    def match_keywords(self, text: str) -> List[Tuple[AuditRule, List[str]]]:
        """关键词匹配"""
        text_lower = text.lower()
        matches = []

        matched_rules = set()
        for rule in self.rules:
            found_keywords = []
            for keyword in rule.keywords:
                if keyword.lower() in text_lower:
                    found_keywords.append(keyword)
            if found_keywords:
                if rule.id not in matched_rules:
                    matched_rules.add(rule.id)
                    matches.append((rule, found_keywords))

        if "工程" in text_lower and "金额" in text_lower:
            if "委托" in text_lower and not ("招标" in text_lower or "采购" in text_lower):
                for rule in self.rules:
                    if rule.id == "R004" and rule.id not in matched_rules:
                        matched_rules.add(rule.id)
                        matches.append((rule, ["未招标", "委托"]))

        return matches

    def match_patterns(self, text: str) -> List[Tuple[AuditRule, List[re.Match]]]:
        """正则模式匹配"""
        matches = []

        for (rule_id, pattern), compiled in self._pattern_cache.items():
            found = list(compiled.finditer(text))
            if found:
                rule = next((r for r in self.rules if r.id == rule_id), None)
                if rule:
                    matches.append((rule, found))

        return matches


def get_default_rules() -> List[AuditRule]:
    """获取默认审计规则库"""
    return [
        AuditRule(
            id="R001",
            category="财务违规",
            keywords=["虚列支出", "套取资金", "虚报冒领", "骗取财政", "虚假发票", "虚构业务"],
            patterns=[
                r"虚[列报].*?(\d+(?:\.\d+)?)\s*(万元|元)",
                r"套取.*?资金.*?(\d+(?:\.\d+)?)\s*(万元|元)",
                r"虚假.*?发票.*?(\d+(?:,\d{3})*(?:\.\d+)?)",
            ],
            severity="重大",
            regulations=["《财政违法行为处罚处分条例》第六条", "《会计法》第九条"],
            suggestion="追回违规资金，依法依规处理相关责任人",
        ),
        AuditRule(
            id="R002",
            category="预算管理",
            keywords=["超预算", "无预算", "预算调整未经批准", "预算执行率低", "预算结余过大"],
            patterns=[
                r"超预算.*?(\d+(?:\.\d+)?)\s*(万元|元|%)",
                r"无预算.*?支出",
                r"预算执行率.*?(\d+(?:\.\d+)?)%",
            ],
            severity="重要",
            regulations=["《预算法》第五十七条", "《部门预算管理暂行办法》"],
            suggestion="规范预算编制和调整程序，加强预算执行管理",
        ),
        AuditRule(
            id="R003",
            category="资产管理",
            keywords=[
                "资产闲置",
                "资产流失",
                "未入账",
                "账实不符",
                "资产处置不规范",
                "国有资产流失",
            ],
            patterns=[
                r"资产.*?闲置.*?(\d+(?:\.\d+)?)\s*(万元|元)",
                r"账实不符",
                r"未入账.*?资产",
            ],
            severity="重要",
            regulations=[
                "《行政事业单位国有资产管理条例》",
                "《事业单位国有资产管理暂行办法》",
            ],
            suggestion="加强资产管理，确保账实相符，规范资产处置程序",
        ),
        AuditRule(
            id="R004",
            category="采购违规",
            keywords=[
                "未招标",
                "围标",
                "串标",
                "拆分项目规避招标",
                "违规指定供应商",
                "采购程序不规范",
            ],
            patterns=[
                r"未[经行]?招标.*?采购",
                r"拆分.*?项目.*?规避.*?招标",
                r"(围标|串标)",
            ],
            severity="重大",
            regulations=[
                "《政府采购法》第七条",
                "《招标投标法》第三条",
                "《政府采购法实施条例》",
            ],
            suggestion="严格执行招标投标程序，规范采购行为",
        ),
        AuditRule(
            id="R005",
            category="违反八项规定",
            keywords=[
                "违规发放津补贴",
                "违规吃喝",
                "公款旅游",
                "超标接待",
                "违规用车",
                "违规收送礼品",
            ],
            patterns=[
                r"违规.*?发放.*?津补贴",
                r"公款.*?旅游",
                r"超标.*?接待",
                r"违规.*?吃喝",
            ],
            severity="重大",
            regulations=["《中央八项规定精神及实施细则》", "《党政机关厉行节约反对浪费条例》"],
            suggestion="清退违规费用，追究相关责任，严格执行八项规定",
        ),
        AuditRule(
            id="R006",
            category="财务管理",
            keywords=[
                "白条入账",
                "现金管理不规范",
                "公款私存",
                "挪用公款",
                "私设小金库",
                "坐收坐支",
            ],
            patterns=[
                r"白条.*?入账",
                r"公款.*?私存",
                r"私设.*?小金库",
                r"挪用.*?公款",
            ],
            severity="重要",
            regulations=[
                "《现金管理暂行条例》",
                "《会计法》第十四条",
                "《财政违法行为处罚处分条例》",
            ],
            suggestion="规范财务收支和现金管理，严肃财经纪律",
        ),
        AuditRule(
            id="R007",
            category="收入管理",
            keywords=[
                "截留收入",
                "坐收坐支",
                "私设小金库",
                "隐瞒收入",
                "收入不入账",
                "违规收费",
            ],
            patterns=[
                r"截留.*?收入.*?(\d+(?:\.\d+)?)\s*(万元|元)",
                r"隐瞒.*?收入",
                r"收入.*?不入账",
            ],
            severity="重大",
            regulations=["《财政违法行为处罚处分条例》第四条", "《政府非税收入管理办法》"],
            suggestion="追缴隐瞒收入，规范收入收缴管理",
        ),
        AuditRule(
            id="R008",
            category="合同管理",
            keywords=[
                "合同未签订",
                "先施工后招标",
                "合同变更未经批准",
                "合同履行不到位",
                "违约金未追究",
            ],
            patterns=[
                r"未[签订].*?合同",
                r"先.*?施工.*?后.*?招标",
                r"合同.*?变更.*?未经.*?批准",
            ],
            severity="一般",
            regulations=["《合同法》第十条", "《政府采购法》第四十六条"],
            suggestion="规范合同签订和变更程序，加强合同履约管理",
        ),
        AuditRule(
            id="R009",
            category="工程项目",
            keywords=[
                "工程超概算",
                "工程质量问题",
                "工程变更不规范",
                "工程款支付不规范",
                "竣工验收不规范",
            ],
            patterns=[
                r"工程.*?超概算.*?(\d+(?:\.\d+)?)\s*(万元|元|%)",
                r"工程.*?质量.*?问题",
                r"工程.*?变更.*?不规范",
            ],
            severity="重要",
            regulations=["《建筑法》", "《建设工程质量管理条例》", "《政府投资条例》"],
            suggestion="加强工程全过程管理，规范工程变更和支付程序",
        ),
        AuditRule(
            id="R010",
            category="人事管理",
            keywords=["违规进人", "超编进人", "违规兼职", "吃空饷", "人事档案管理不规范"],
            patterns=[
                r"违规.*?进人",
                r"超编.*?进人",
                r"吃空饷",
            ],
            severity="重要",
            regulations=["《公务员法》", "《事业单位人事管理条例》"],
            suggestion="规范人事管理，清理违规人员",
        ),
        AuditRule(
            id="R011",
            category="信息系统审计",
            keywords=["系统安全漏洞", "数据泄露", "权限管理不当", "日志记录不全", "备份不及时"],
            patterns=[
                r"系统.*?安全.*?漏洞",
                r"数据.*?泄露",
                r"权限.*?管理.*?不当",
                r"日志.*?记录.*?不全",
                r"备份.*?不及时",
            ],
            severity="重要",
            regulations=["《网络安全法》", "《信息系统审计准则》"],
            suggestion="加强信息系统安全管理，完善权限控制，建立健全备份机制",
        ),
        AuditRule(
            id="R012",
            category="内部控制",
            keywords=["内部控制缺失", "审批流程不规范", "风险评估不到位", "内部监督失效"],
            patterns=[
                r"内部.*?控制.*?缺失",
                r"审批.*?流程.*?不规范",
                r"风险.*?评估.*?不到位",
                r"内部.*?监督.*?失效",
            ],
            severity="重要",
            regulations=["《企业内部控制基本规范》", "《行政事业单位内部控制规范》"],
            suggestion="建立健全内部控制制度，规范审批流程，加强内部监督",
        ),
        AuditRule(
            id="R013",
            category="专项资金",
            keywords=["专项资金挪用", "专款不专用", "资金闲置", "配套资金不到位"],
            patterns=[
                r"专项.*?资金.*?挪用",
                r"专款.*?不专用",
                r"资金.*?闲置",
                r"配套.*?资金.*?不到位",
            ],
            severity="重大",
            regulations=["《财政违法行为处罚处分条例》第十五条", "《专项资金管理办法》"],
            suggestion="加强专项资金管理，确保专款专用，及时发挥资金效益",
        ),
        AuditRule(
            id="R014",
            category="绩效审计",
            keywords=["绩效目标未完成", "资金使用效益低", "项目效果不佳", "绩效评价不规范"],
            patterns=[
                r"绩效.*?目标.*?未完成",
                r"资金.*?使用.*?效益.*?低",
                r"项目.*?效果.*?不佳",
                r"绩效.*?评价.*?不规范",
            ],
            severity="重要",
            regulations=["《预算法》第五十七条", "《政府绩效评价管理暂行办法》"],
            suggestion="加强绩效目标管理，提高资金使用效益，规范绩效评价流程",
        ),
        AuditRule(
            id="R015",
            category="税务审计",
            keywords=["偷税", "漏税", "逃税", "虚开发票", " tax evasion"],
            patterns=[
                r"(偷税|漏税|逃税)",
                r"虚开.*?发票",
                r" tax evasion",
            ],
            severity="重大",
            regulations=["《中华人民共和国税收征收管理法》", "《刑法》第二百零一条"],
            suggestion="补缴税款及滞纳金，依法依规处理相关责任人",
        ),
        AuditRule(
            id="R016",
            category="环保审计",
            keywords=["环保资金挪用", "污染治理不到位", "环保设施未运行", "环境监测数据造假"],
            patterns=[
                r"环保.*?资金.*?挪用",
                r"污染.*?治理.*?不到位",
                r"环保.*?设施.*?未运行",
                r"环境.*?监测.*?数据.*?造假",
            ],
            severity="重要",
            regulations=["《环境保护法》", "《大气污染防治法》"],
            suggestion="加强环保资金管理，确保污染治理设施正常运行，规范环境监测数据管理",
        ),
        AuditRule(
            id="R017",
            category="扶贫审计",
            keywords=[
                "扶贫资金挪用",
                "扶贫对象识别不准",
                "扶贫项目未落地",
                "脱贫攻坚成效不明显",
            ],
            patterns=[
                r"扶贫.*?资金.*?挪用",
                r"扶贫.*?对象.*?识别.*?不准",
                r"扶贫.*?项目.*?未落地",
                r"脱贫.*?攻坚.*?成效.*?不明显",
            ],
            severity="重大",
            regulations=["《扶贫资金管理办法》", "《脱贫攻坚责任制实施办法》"],
            suggestion="加强扶贫资金管理，精准识别扶贫对象，确保扶贫项目落地见效",
        ),
        AuditRule(
            id="R018",
            category="社保审计",
            keywords=[
                "社保基金挪用",
                "参保数据造假",
                "待遇发放不规范",
                "基金收支不平衡",
                "社保缴费基数不实",
                "社保待遇骗取",
            ],
            patterns=[
                r"社保.*?基金.*?挪用",
                r"参保.*?数据.*?造假",
                r"待遇.*?发放.*?不规范",
                r"基金.*?收支.*?不平衡",
                r"社保.*?缴费.*?基数.*?不实",
                r"骗取.*?社保.*?待遇",
            ],
            severity="重大",
            regulations=[
                "《社会保险法》",
                "《社会保障基金监督管理办法》",
                "《社会保险费征缴暂行条例》",
            ],
            suggestion="加强社保基金管理，规范参保数据管理，确保待遇按时足额发放，严厉打击骗取社保待遇行为",
        ),
        AuditRule(
            id="R019",
            category="合规性审计",
            keywords=["合规风险", "内部控制缺陷", "法规遵循", "制度执行不到位", "合规意识淡薄"],
            patterns=[
                r"合规.*?风险",
                r"内部.*?控制.*?缺陷",
                r"法规.*?遵循.*?不足",
                r"制度.*?执行.*?不到位",
                r"合规.*?意识.*?淡薄",
            ],
            severity="重要",
            regulations=["《企业内部控制基本规范》", "《行政事业单位内部控制规范》"],
            suggestion="建立健全合规管理体系，加强内部控制建设，提高合规意识，定期开展合规培训",
        ),
        AuditRule(
            id="R020",
            category="风险管理",
            keywords=["风险评估", "风险管控", "风险识别", "风险应对", "风险监控"],
            patterns=[
                r"风险.*?评估.*?不足",
                r"风险.*?管控.*?缺失",
                r"风险.*?识别.*?不到位",
                r"风险.*?应对.*?不当",
                r"风险.*?监控.*?缺失",
            ],
            severity="重要",
            regulations=["《企业风险管理指引》", "《行政事业单位风险管理规范》"],
            suggestion="建立健全风险管理体系，加强风险评估和监控，制定有效的风险应对措施",
        ),
        AuditRule(
            id="R021",
            category="信息系统安全",
            keywords=["信息安全", "网络安全", "数据安全", "系统漏洞", "权限管理"],
            patterns=[
                r"信息.*?安全.*?漏洞",
                r"网络.*?安全.*?风险",
                r"数据.*?泄露",
                r"系统.*?漏洞",
                r"权限.*?管理.*?不当",
            ],
            severity="重大",
            regulations=["《网络安全法》", "《数据安全法》", "《个人信息保护法》"],
            suggestion="加强信息系统安全管理，定期进行安全评估和漏洞扫描，完善权限控制，建立数据安全防护机制",
        ),
        AuditRule(
            id="R022",
            category="绿色审计",
            keywords=["环保合规", "碳减排", "绿色发展", "环保投入", "环境影响"],
            patterns=[
                r"环保.*?合规.*?问题",
                r"碳.*?减排.*?目标.*?未完成",
                r"绿色.*?发展.*?不足",
                r"环保.*?投入.*?不足",
                r"环境.*?影响.*?评估.*?不到位",
            ],
            severity="重要",
            regulations=["《环境保护法》", "《碳排放权交易管理办法》", "《绿色发展促进法》"],
            suggestion="加强环保合规管理，加大环保投入，制定碳减排计划，推动绿色发展",
        ),
        AuditRule(
            id="R023",
            category="数字化转型",
            keywords=["数字化转型", "数字治理", "数据治理", "数字化能力", "数字技术应用"],
            patterns=[
                r"数字化.*?转型.*?滞后",
                r"数字.*?治理.*?不足",
                r"数据.*?治理.*?缺失",
                r"数字化.*?能力.*?不足",
                r"数字.*?技术.*?应用.*?落后",
            ],
            severity="重要",
            regulations=["《数字中国建设整体布局规划》", "《企业数字化转型指南》"],
            suggestion="制定数字化转型战略，加强数字治理和数据治理，提升数字化能力，推动数字技术应用",
        ),
    ]
