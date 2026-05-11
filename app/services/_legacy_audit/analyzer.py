import concurrent.futures
import hashlib
import json
import re
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from app.core.logger import logger
from app.services.document_parser_optimized import create_parser
from app.services.llm_service import llm_manager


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


@dataclass
class AuditIssue:
    """审计问题数据类"""

    issue_id: str
    category: str
    description: str
    severity: str
    evidence: List[str]
    regulations: List[str]
    suggestion: str
    match_score: float
    location: str = ""
    amount: float = 0
    context: str = ""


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
                except re.error:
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

        # 增加对常见审计问题的模式匹配
        # 检查是否有工程、采购、资金等相关内容
        if "工程" in text_lower and "金额" in text_lower:
            # 检查是否有未招标的迹象
            if "委托" in text_lower and not ("招标" in text_lower or "采购" in text_lower):
                # 查找相关规则并匹配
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


class EvidenceExtractor:
    """证据提取器 - 自动提取相关证据"""

    CONTEXT_WINDOW = 200

    def extract_evidence(self, text: str, keyword: str, context_size: int = None) -> Dict[str, Any]:
        """提取关键词相关的证据上下文"""
        context_size = context_size or self.CONTEXT_WINDOW
        evidence = {"keyword": keyword, "contexts": [], "positions": [], "count": 0}

        text_lower = text.lower()
        keyword_lower = keyword.lower()

        start = 0
        while True:
            pos = text_lower.find(keyword_lower, start)
            if pos == -1:
                break

            context_start = max(0, pos - context_size)
            context_end = min(len(text), pos + len(keyword) + context_size)

            context = text[context_start:context_end]

            evidence["contexts"].append(
                {
                    "text": context,
                    "position": pos,
                    "highlight_start": pos - context_start,
                    "highlight_end": pos - context_start + len(keyword),
                }
            )
            evidence["positions"].append(pos)
            evidence["count"] += 1

            start = pos + len(keyword)

        return evidence

    def extract_amounts(self, text: str) -> List[Dict[str, Any]]:
        """提取金额信息"""
        patterns = [
            r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)",
            r"(¥|￥)\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)",
            r"人民币\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)?",
        ]

        amounts = []
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                amount_str = match.group(1).replace(",", "")
                try:
                    amount = float(amount_str)
                    if "万" in match.group(0):
                        amount *= 10000
                    elif "亿" in match.group(0):
                        amount *= 100000000

                    amounts.append(
                        {
                            "original": match.group(0),
                            "amount": amount,
                            "position": match.start(),
                            "context": text[max(0, match.start() - 50) : match.end() + 50],
                        }
                    )
                except ValueError:
                    continue

        return amounts

    def extract_dates(self, text: str) -> List[Dict[str, Any]]:
        """提取日期信息"""
        patterns = [
            r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?",
            r"(\d{4})[年\-/](\d{1,2})[月\-/](\d{1,2})",
            r"(\d{1,2})\s*月\s*(\d{1,2})\s*日",
        ]

        dates = []
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                dates.append(
                    {
                        "original": match.group(0),
                        "position": match.start(),
                        "context": text[max(0, match.start() - 30) : match.end() + 30],
                    }
                )

        return dates


class OptimizedAuditAnalyzer:
    """优化版审计分析器 - 高效发现审计问题"""

    def __init__(self, max_workers: int = 4):
        self.max_workers = max_workers
        self.rules = self._init_rules()
        self.rule_matcher = RuleMatcher(self.rules)
        self.evidence_extractor = EvidenceExtractor()
        self._progress_callback = None

    def _init_rules(self) -> List[AuditRule]:
        """初始化审计规则库"""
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
            # 新增规则：信息系统审计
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
            # 新增规则：内部控制审计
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
            # 新增规则：专项资金审计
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
            # 新增规则：绩效审计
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
            # 新增规则：税务审计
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
            # 新增规则：环保审计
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
            # 新增规则：扶贫审计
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
            # 新增规则：社保审计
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
            # 新增规则：合规性审计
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
            # 新增规则：风险管理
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
            # 新增规则：信息系统安全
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
            # 新增规则：绿色审计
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
            # 新增规则：数字化转型审计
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

    def set_progress_callback(self, callback):
        """设置进度回调函数"""
        self._progress_callback = callback

    def _report_progress(self, current: int, total: int, message: str = ""):
        """报告处理进度"""
        if self._progress_callback:
            self._progress_callback(
                {
                    "current": current,
                    "total": total,
                    "percent": round(current / total * 100, 1) if total > 0 else 0,
                    "message": message,
                }
            )

    def analyze(
        self, parsed_data: Dict[str, Any], project_name: str, audit_target: str, audit_period: str
    ) -> Dict[str, Any]:
        """分析审计资料，查找问题（优化版）"""
        start_time = time.time()

        all_text = self._extract_all_text(parsed_data)
        issues = []

        # 并行处理规则匹配
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 并行执行关键词匹配和模式匹配
            future_keyword = executor.submit(self.rule_matcher.match_keywords, all_text)
            future_pattern = executor.submit(self.rule_matcher.match_patterns, all_text)

            keyword_matches = future_keyword.result()
            pattern_matches = future_pattern.result()

        processed_rules = set()

        for rule, found_keywords in keyword_matches:
            if rule.id in processed_rules:
                continue
            processed_rules.add(rule.id)

            issue = self._create_issue_from_keywords(rule, found_keywords, all_text, project_name)
            issues.append(issue)

        for rule, matches in pattern_matches:
            if rule.id in processed_rules:
                for issue in issues:
                    if issue.issue_id.startswith(rule.id):
                        for match in matches:
                            if match.group(0) not in issue.evidence:
                                issue.evidence.append(match.group(0))
                continue

            processed_rules.add(rule.id)
            issue = self._create_issue_from_patterns(rule, matches, all_text, project_name)
            issues.append(issue)

        # 并行提取金额和日期
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            future_amounts = executor.submit(self.evidence_extractor.extract_amounts, all_text)
            future_dates = executor.submit(self.evidence_extractor.extract_dates, all_text)

            amounts = future_amounts.result()
            dates = future_dates.result()

        issues.sort(
            key=lambda x: (
                0 if x.severity == "重大" else 1 if x.severity == "重要" else 2,
                -x.match_score,
            )
        )

        # 使用大模型进行深度分析（异步）
        llm_analysis = None
        try:
            # 限制文本长度，提高大模型分析速度
            truncated_text = all_text[:5000] if len(all_text) > 5000 else all_text
            llm_analysis = self._get_llm_analysis(
                issues, project_name, audit_target, audit_period, truncated_text
            )
        except Exception as e:
            logger.error(f"LLM analysis error: {e}")

        processing_time = time.time() - start_time

        result = {
            "project_name": project_name,
            "audit_target": audit_target,
            "audit_period": audit_period,
            "issues": [self._issue_to_dict(i) for i in issues],
            "total_issues": len(issues),
            "severity_stats": {
                "重大": len([i for i in issues if i.severity == "重大"]),
                "重要": len([i for i in issues if i.severity == "重要"]),
                "一般": len([i for i in issues if i.severity == "一般"]),
            },
            "extracted_amounts": amounts[:20],
            "extracted_dates": dates[:20],
            "analysis_stats": {
                "text_length": len(all_text),
                "rules_matched": len(processed_rules),
                "processing_time": round(processing_time, 2),
                "parallel_processing": True,
            },
        }

        if llm_analysis:
            result["llm_analysis"] = llm_analysis

        return result

    def _get_llm_analysis(
        self,
        issues: List[AuditIssue],
        project_name: str,
        audit_target: str,
        audit_period: str,
        all_text: str,
    ) -> str:
        """使用大模型进行深度分析"""
        # 限制问题数量，提高分析效率
        max_issues = 20
        limited_issues = issues[:max_issues]

        # 按严重程度分组问题
        severity_groups = {"重大": [], "重要": [], "一般": []}
        for issue in limited_issues:
            if issue.severity in severity_groups:
                severity_groups[issue.severity].append(issue)

        # 构建提示词
        prompt = f"""你是一名专业的审计专家，负责对审计分析结果进行深度分析和总结。

审计项目：{project_name}
审计对象：{audit_target}
审计期间：{audit_period}

请根据以下发现的审计问题，进行综合分析：

"""

        # 按严重程度排序输出问题
        for severity in ["重大", "重要", "一般"]:
            if severity_groups[severity]:
                prompt += f"【{severity}问题】\n"
                for i, issue in enumerate(severity_groups[severity], 1):
                    prompt += f"{i}. 类别：{issue.category}"
                    prompt += f"\n   描述：{issue.description}"
                    prompt += f"\n   依据：{', '.join(issue.regulations[:2])}"
                    prompt += "\n"

        if len(issues) > max_issues:
            prompt += f"... 等共{len(issues)}个问题\n\n"

        prompt += """
请提供以下分析：
1. 综合评价：对审计发现的问题进行整体评价，分析问题的严重程度和影响范围
2. 问题关联：分析不同问题之间的关联关系，是否存在系统性问题
3. 风险评估：评估这些问题可能带来的风险和后果
4. 改进建议：基于发现的问题，提出具体的改进措施和建议
5. 优先级建议：对需要优先处理的问题进行排序
6. 合规建议：针对发现的问题，提供具体的合规建议和整改方案

请提供专业、客观、全面的分析，使用中文回答，控制在800字以内。
"""

        # 尝试使用不同的模型，优先使用本地模型
        models = ["ollama-qwen3-8b", "ollama-llama3", "ollama-phi3", "openai-gpt4o"]

        for model in models:
            try:
                # 优化提示词，减少Token使用
                messages = [
                    {
                        "role": "system",
                        "content": "你是一名专业的审计专家，精通审计法规和实务，能够提供专业的审计分析和建议。请基于审计准则和法规要求，提供详细、准确的分析报告。",
                    },
                    {"role": "user", "content": prompt},
                ]

                # 控制生成参数，提高速度和质量
                result = llm_manager.chat(model, messages, temperature=0.2, max_tokens=1500)
                return result
            except Exception as e:
                logger.error(f"Model {model} error: {e}")
                continue

        # 如果所有模型都失败，返回默认分析
        return "AI分析暂时不可用，已使用规则引擎进行分析。请检查大模型配置或网络连接。"

    def _extract_all_text(self, parsed_data: Dict) -> str:
        """提取所有文本内容"""
        texts = []
        total_length = 0
        max_total_length = 500000  # 限制总文本长度为500K字符

        def add_text(text):
            nonlocal total_length
            if total_length + len(text) <= max_total_length:
                texts.append(text)
                total_length += len(text)
                return True
            else:
                # 截取部分文本
                remaining = max_total_length - total_length
                if remaining > 0:
                    texts.append(text[:remaining])
                    total_length = max_total_length
                return False

        # 处理文档
        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            if not add_text(text):
                break

        # 处理文本
        for txt in parsed_data.get("texts", []):
            if isinstance(txt, dict):
                text = txt.get("text", "")
            else:
                text = str(txt)
            if not add_text(text):
                break

        # 处理OCR结果
        for ocr_result in parsed_data.get("ocr_results", []):
            text = ocr_result.get("text", "")
            if not add_text(text):
                break

        return "\n".join(texts)

    def _create_issue_from_keywords(
        self, rule: AuditRule, keywords: List[str], text: str, project_name: str
    ) -> AuditIssue:
        """从关键词匹配创建问题"""
        evidence = []
        contexts = []

        for keyword in keywords:
            ev = self.evidence_extractor.extract_evidence(text, keyword)
            evidence.extend([c["text"] for c in ev["contexts"][:3]])
            contexts.extend(ev["contexts"][:2])

        return AuditIssue(
            issue_id=f"{rule.id}-{hashlib.md5(str(keywords).encode()).hexdigest()[:6]}",
            category=rule.category,
            description=f"发现关键词：{', '.join(keywords[:3])}",
            severity=rule.severity,
            evidence=evidence[:5],
            regulations=rule.regulations,
            suggestion=rule.suggestion,
            match_score=len(keywords) / len(rule.keywords),
            context=contexts[0]["text"] if contexts else "",
        )

    def _create_issue_from_patterns(
        self, rule: AuditRule, matches: List[re.Match], text: str, project_name: str
    ) -> AuditIssue:
        """从模式匹配创建问题"""
        evidence = [m.group(0) for m in matches[:5]]

        return AuditIssue(
            issue_id=f"{rule.id}-{hashlib.md5(str(evidence).encode()).hexdigest()[:6]}",
            category=rule.category,
            description=f"发现匹配模式：{matches[0].group(0)[:50]}...",
            severity=rule.severity,
            evidence=evidence,
            regulations=rule.regulations,
            suggestion=rule.suggestion,
            match_score=len(matches) * 0.5,
            context=text[max(0, matches[0].start() - 100) : matches[0].end() + 100],
        )

    def _issue_to_dict(self, issue: AuditIssue) -> Dict:
        """将问题对象转换为字典"""
        return {
            "issue_id": issue.issue_id,
            "category": issue.category,
            "description": issue.description,
            "severity": issue.severity,
            "evidence": issue.evidence,
            "regulations": issue.regulations,
            "suggestion": issue.suggestion,
            "match_score": issue.match_score,
            "location": issue.location,
            "amount": issue.amount,
            "context": issue.context[:500] if issue.context else "",
        }

    def analyze_financial_data(self, financial_data: Dict) -> List[Dict]:
        """分析财务数据，查找异常"""
        issues = []

        for key, value in financial_data.items():
            if isinstance(value, dict):
                amount = value.get("sum", 0) or value.get("amount", 0)
                if amount < 0:
                    issues.append(
                        {
                            "category": "财务数据异常",
                            "description": f"{key} 出现负值: {amount}",
                            "severity": "重要",
                            "evidence": [f"金额: {amount}"],
                        }
                    )
            elif isinstance(value, (int, float)) and value < 0:
                issues.append(
                    {
                        "category": "财务数据异常",
                        "description": f"{key} 出现负值: {value}",
                        "severity": "重要",
                        "evidence": [f"金额: {value}"],
                    }
                )

        return issues


class AuditEvidenceExtractor:
    """审计取证单提取器 - 从文档和表格中提取核心内容形成审计取证单"""

    def __init__(self):
        self.parser = create_parser(enable_ocr=True)

    def extract_evidence(
        self, file_paths: List[str], project_name: str, audit_target: str, audit_period: str
    ) -> Dict[str, Any]:
        """从上传文档中提取审计证据"""

        logger.info(f"开始提取审计证据: {project_name}, 文件数: {len(file_paths)}")

        parsed_data = self.parser.parse_files(file_paths)

        evidence_data = {
            "project_info": {
                "project_name": project_name,
                "audit_target": audit_target,
                "audit_period": audit_period,
                "extraction_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            },
            "financial_data": [],
            "transactions": [],
            "contracts": [],
            "budget_data": [],
            "key_events": [],
            "issues_suspected": [],
            "evidence_summary": "",
        }

        self._extract_financial_data(parsed_data, evidence_data)
        self._extract_transactions(parsed_data, evidence_data)
        self._extract_contracts(parsed_data, evidence_data)
        self._extract_budget_data(parsed_data, evidence_data)
        self._extract_key_events(parsed_data, evidence_data)

        evidence_data["evidence_summary"] = self._generate_evidence_summary(evidence_data)

        return evidence_data

    def _extract_financial_data(self, parsed_data: Dict, evidence_data: Dict):
        """提取财务数据"""
        financial_patterns = [
            (r"收入[：:\s]*(\d+[,，.\d]*[万亿元]?)", "收入"),
            (r"支出[：:\s]*(\d+[,，.\d]*[万亿元]?)", "支出"),
            (r"利润[：:\s]*(\d+[,，.\d]*[万亿元]?)", "利润"),
            (r"资产[：:\s]*(\d+[,，.\d]*[万亿元]?)", "资产"),
            (r"负债[：:\s]*(\d+[,，.\d]*[万亿元]?)", "负债"),
            (r"净资产[：:\s]*(\d+[,，.\d]*[万亿元]?)", "净资产"),
            (r"预算[：:\s]*(\d+[,，.\d]*[万亿元]?)", "预算"),
            (r"决算[：:\s]*(\d+[,，.\d]*[万亿元]?)", "决算"),
        ]

        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            for pattern, data_type in financial_patterns:
                matches = re.findall(pattern, text)
                for match in matches:
                    evidence_data["financial_data"].append(
                        {
                            "type": data_type,
                            "value": match,
                            "source": doc.get("filename", "unknown"),
                            "extracted_at": datetime.now().isoformat(),
                        }
                    )

        for table in parsed_data.get("tables", []):
            headers = table.get("headers", [])
            rows = table.get("rows", [])

            for row in rows:
                row_text = " ".join(str(v) for v in row.values() if v)
                for pattern, data_type in financial_patterns:
                    if re.search(pattern, row_text):
                        evidence_data["financial_data"].append(
                            {
                                "type": data_type,
                                "value": row_text,
                                "source": table.get("filename", "unknown"),
                                "table_data": row,
                                "extracted_at": datetime.now().isoformat(),
                            }
                        )

    def _extract_transactions(self, parsed_data: Dict, evidence_data: Dict):
        """提取交易记录"""
        transaction_patterns = [
            r"(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日]?)\s*[,，]\s*([^,，]+?)\s*[,，]\s*(\d+[,，.\d]*[元]?)",
            r"支付[了]?\s*(\d+[,，.\d]*[元]?)\s*给\s*([^\s]{2,20})",
            r"收到[了]?\s*(\d+[,，.\d]*[元]?)\s*来自\s*([^\s]{2,20})",
            r"转账[了]?\s*(\d+[,，.\d]*[元]?)\s*[,，]\s*([^\s]{2,20})",
        ]

        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            for pattern in transaction_patterns:
                matches = re.findall(pattern, text)
                for match in matches:
                    evidence_data["transactions"].append(
                        {
                            "date": match[0] if len(match) > 0 else "",
                            "description": match[1] if len(match) > 1 else "",
                            "amount": match[2] if len(match) > 2 else "",
                            "source": doc.get("filename", "unknown"),
                        }
                    )

        for table in parsed_data.get("tables", []):
            headers = table.get("headers", [])
            rows = table.get("rows", [])

            date_col = self._find_column(headers, ["日期", "时间", "transaction_date", "date"])
            amount_col = self._find_column(headers, ["金额", "数额", "amount", "money"])
            desc_col = self._find_column(headers, ["摘要", "说明", "description", "desc", "事项"])

            if date_col or amount_col:
                for row in rows:
                    transaction = {"source": table.get("filename", "unknown")}
                    if date_col and date_col in row:
                        transaction["date"] = row[date_col]
                    if amount_col and amount_col in row:
                        transaction["amount"] = row[amount_col]
                    if desc_col and desc_col in row:
                        transaction["description"] = row[desc_col]

                    if transaction.get("date") or transaction.get("amount"):
                        evidence_data["transactions"].append(transaction)

    def _extract_contracts(self, parsed_data: Dict, evidence_data: Dict):
        """提取合同信息"""
        contract_patterns = [
            r"合同[名称]?[：:\s]*([^\n]{2,50})",
            r"合同号[码]?[：:\s]*([A-Z0-9]{5,30})",
            r"签订日期[：:\s]*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日]?)",
            r"甲方[：:\s]*([^\n]{2,30})",
            r"乙方[：:\s]*([^\n]{2,30})",
            r"合同金额[：:\s]*(\d+[,，.\d]*[万亿元]?)",
        ]

        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            contract = {"source": doc.get("filename", "unknown")}

            for pattern in contract_patterns:
                match = re.search(pattern, text)
                if match:
                    key = (
                        pattern.split("[")[1]
                        .split("]")[0]
                        .replace("名称", "name")
                        .replace("码", "id")
                        .replace("日期", "date")
                        .replace("金额", "amount")
                    )
                    contract[key] = match.group(1)

            if len(contract) > 1:
                evidence_data["contracts"].append(contract)

    def _extract_budget_data(self, parsed_data: Dict, evidence_data: Dict):
        """提取预算数据"""
        for table in parsed_data.get("tables", []):
            headers = [h.lower() for h in table.get("headers", [])]

            if any("预算" in h or "budget" in h for h in headers):
                rows = table.get("rows", [])
                for row in rows:
                    budget_item = {"source": table.get("filename", "unknown"), "data": row}
                    evidence_data["budget_data"].append(budget_item)

    def _extract_key_events(self, parsed_data: Dict, evidence_data: Dict):
        """提取关键事件"""
        event_keywords = [
            "违规",
            "违法",
            "违反",
            "处罚",
            "处分",
            "问责",
            "追责",
            "挪用",
            "套取",
            "骗取",
            "截留",
            "侵占",
            "贪污",
            "受贿",
            "招标",
            "投标",
            "中标",
            "采购",
            "签订",
            "变更",
            "终止",
        ]

        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            for keyword in event_keywords:
                if keyword in text:
                    pos = text.find(keyword)
                    context = text[max(0, pos - 50) : min(len(text), pos + 100)]
                    evidence_data["key_events"].append(
                        {
                            "keyword": keyword,
                            "context": context,
                            "source": doc.get("filename", "unknown"),
                        }
                    )

    def _find_column(self, headers: List[str], candidates: List[str]) -> Optional[str]:
        """查找匹配的列名"""
        for candidate in candidates:
            for header in headers:
                if candidate.lower() in header.lower():
                    return header
        return None

    def _generate_evidence_summary(self, evidence_data: Dict) -> str:
        """生成证据摘要"""
        summary_parts = []

        if evidence_data.get("financial_data"):
            summary_parts.append(f"发现财务数据 {len(evidence_data['financial_data'])} 条")

        if evidence_data.get("transactions"):
            summary_parts.append(f"发现交易记录 {len(evidence_data['transactions'])} 条")

        if evidence_data.get("contracts"):
            summary_parts.append(f"发现合同 {len(evidence_data['contracts'])} 份")

        if evidence_data.get("budget_data"):
            summary_parts.append(f"发现预算数据 {len(evidence_data['budget_data'])} 项")

        if evidence_data.get("key_events"):
            summary_parts.append(f"发现关键事件 {len(evidence_data['key_events'])} 个")

        return "; ".join(summary_parts) if summary_parts else "未发现明显异常数据"

    def generate_evidence_document(self, evidence_data: Dict, document_type: str = "取证单") -> str:
        """生成审计取证单文档"""

        project_info = evidence_data.get("project_info", {})

        prompt = f"""请根据以下审计证据数据，生成一份规范的审计{document_type}。

## 项目信息
- 审计项目：{project_info.get('project_name', '')}
- 被审计单位：{project_info.get('audit_target', '')}
- 审计期间：{project_info.get('audit_period', '')}

## 提取的审计证据

### 财务数据
{json.dumps(evidence_data.get('financial_data', [])[:10], ensure_ascii=False, indent=2)}

### 交易记录
{json.dumps(evidence_data.get('transactions', [])[:10], ensure_ascii=False, indent=2)}

### 合同信息
{json.dumps(evidence_data.get('contracts', [])[:5], ensure_ascii=False, indent=2)}

### 关键事件
{json.dumps(evidence_data.get('key_events', [])[:10], ensure_ascii=False, indent=2)}

请生成完整的审计取证单，包括：
1. 取证单编号（自动生成：QS-年月日-序号）
2. 审计项目名称
3. 被审计单位
4. 审计期间
5. 取证事项
6. 审计证据（详细列出提取的数据）
7. 审计人员签字
8. 被审计单位签字

输出格式：完整的Word文档内容（文本格式）
"""

        try:
            result = llm_manager.generate(
                model="ollama", prompt=prompt, temperature=0.3, max_tokens=3000
            )
            return result
        except Exception as e:
            logger.error(f"生成取证单失败: {str(e)}")
            return self._generate_evidence_document_fallback(evidence_data)

    def _generate_evidence_document_fallback(self, evidence_data: Dict) -> str:
        """生成取证单（备用方法）"""
        project_info = evidence_data.get("project_info", {})

        doc = f"""
审计取证单

编号：QS-{datetime.now().strftime('%Y%m%d')}-001

一、项目信息
审计项目：{project_info.get('project_name', '')}
被审计单位：{project_info.get('audit_target', '')}
审计期间：{project_info.get('audit_period', '')}

二、审计证据汇总

"""

        if evidence_data.get("financial_data"):
            doc += "1. 财务数据\n"
            for i, data in enumerate(evidence_data["financial_data"][:10], 1):
                doc += f"   {i}. {data.get('type', '')}: {data.get('value', '')}\n"
            doc += "\n"

        if evidence_data.get("transactions"):
            doc += "2. 交易记录\n"
            for i, trans in enumerate(evidence_data["transactions"][:10], 1):
                doc += f"   {i}. {trans.get('date', '')} {trans.get('description', '')} {trans.get('amount', '')}\n"
            doc += "\n"

        if evidence_data.get("contracts"):
            doc += "3. 合同信息\n"
            for i, contract in enumerate(evidence_data["contracts"][:5], 1):
                doc += f"   {i}. {contract.get('name', '合同')}: {contract.get('amount', '')}\n"
            doc += "\n"

        doc += f"""
三、证据来源
{evidence_data.get('evidence_summary', '')}

四、审计人员：                    日期：

五、被审计单位负责人：            日期：
"""

        return doc


class AuditIssueListGenerator:
    """审计问题列表生成器"""

    def __init__(self):
        self.rectification_types = ["立行立改", "分阶段整改", "持续整改"]

    def extract_issues_from_analysis(self, analysis_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从审计分析结果中提取问题列表"""
        issues = []

        if "issues" in analysis_result:
            raw_issues = analysis_result["issues"]
            for idx, issue in enumerate(raw_issues, 1):
                processed_issue = {
                    "序号": idx,
                    "report_no": analysis_result.get("report_no", ""),
                    "title": issue.get("title", f"问题{idx}"),
                    "main_unit": issue.get("audit_unit", analysis_result.get("audit_object", "")),
                    "specific_unit": issue.get("responsible_unit", ""),
                    "detail": issue.get("description", ""),
                    "amount": issue.get("amount", ""),
                    "basis": issue.get("regulation", ""),
                    "severity": issue.get("severity", ""),
                    "responsibility": issue.get("responsibility", ""),
                    "rectification_type": self._determine_rectification_type(issue),
                    "requirement": issue.get("suggestion", ""),
                    "deadline": issue.get("deadline", ""),
                    "category": issue.get("category", ""),
                }
                issues.append(processed_issue)

        return issues

    def _determine_rectification_type(self, issue: Dict[str, Any]) -> str:
        """根据问题严重程度确定整改类型"""
        severity = issue.get("severity", "")
        if severity == "重大":
            return "立行立改"
        elif severity == "重要":
            return "分阶段整改"
        else:
            return "持续整改"

    def generate_issue_list_data(self, audit_data: Dict[str, Any]) -> Dict[str, Any]:
        """生成问题清单数据"""
        audit_object = audit_data.get("audit_object", "")
        audit_period = audit_data.get("audit_period", "")
        project_name = audit_data.get("project_name", "")

        if "analysis_result" in audit_data:
            issues = self.extract_issues_from_analysis(audit_data["analysis_result"])
        elif "issues" in audit_data:
            issues = self._process_direct_issues(audit_data["issues"])
        else:
            issues = []

        return {
            "audit_object": audit_object,
            "audit_period": audit_period,
            "project_name": project_name,
            "issues": issues,
            "total_issues": len(issues),
            "major_issues": len([i for i in issues if i.get("severity") == "重大"]),
            "important_issues": len([i for i in issues if i.get("severity") == "重要"]),
            "general_issues": len([i for i in issues if i.get("severity") == "一般"]),
        }

    def _process_direct_issues(self, issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """处理直接传入的问题列表"""
        processed = []
        for idx, issue in enumerate(issues, 1):
            processed.append(
                {
                    "序号": idx,
                    "report_no": "",
                    "title": issue.get("title", f"问题{idx}"),
                    "main_unit": issue.get("main_unit", issue.get("audit_unit", "")),
                    "specific_unit": issue.get("specific_unit", issue.get("responsible_unit", "")),
                    "detail": issue.get("detail", issue.get("description", "")),
                    "amount": issue.get("amount", ""),
                    "basis": issue.get("basis", issue.get("regulation", "")),
                    "severity": issue.get("severity", ""),
                    "responsibility": issue.get("responsibility", ""),
                    "rectification_type": issue.get(
                        "rectification_type", self._determine_rectification_type(issue)
                    ),
                    "requirement": issue.get("requirement", issue.get("suggestion", "")),
                    "deadline": issue.get("deadline", ""),
                    "category": issue.get("category", ""),
                }
            )
        return processed

    def generate_issue_summary(self, issue_list_data: Dict[str, Any]) -> str:
        """生成问题摘要"""
        issues = issue_list_data.get("issues", [])
        if not issues:
            return "本次审计未发现需要整改的问题。"

        summary = f"本次审计共发现 {len(issues)} 个问题，其中：\n"

        major = issue_list_data.get("major_issues", 0)
        important = issue_list_data.get("important_issues", 0)
        general = issue_list_data.get("general_issues", 0)

        if major > 0:
            summary += f"- 重大问题 {major} 个\n"
        if important > 0:
            summary += f"- 重要问题 {important} 个\n"
        if general > 0:
            summary += f"- 一般问题 {general} 个\n"

        category_count = {}
        for issue in issues:
            cat = issue.get("category", "其他")
            category_count[cat] = category_count.get(cat, 0) + 1

        if category_count:
            summary += "\n问题分类统计：\n"
            for cat, count in category_count.items():
                summary += f"- {cat}: {count} 个\n"

        return summary

    def group_issues_by_category(
        self, issues: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """按类别分组问题"""
        grouped = {}
        for issue in issues:
            category = issue.get("category", "其他")
            if category not in grouped:
                grouped[category] = []
            grouped[category].append(issue)
        return grouped

    def group_issues_by_rectification_type(
        self, issues: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """按整改类型分组问题"""
        grouped = {}
        for issue in issues:
            rect_type = issue.get("rectification_type", "其他")
            if rect_type not in grouped:
                grouped[rect_type] = []
            grouped[rect_type].append(issue)
        return grouped

    def get_issues_by_severity(
        self, issues: List[Dict[str, Any]], severity: str
    ) -> List[Dict[str, Any]]:
        """按严重程度筛选问题"""
        return [i for i in issues if i.get("severity") == severity]

    def calculate_total_amount(self, issues: List[Dict[str, Any]]) -> float:
        """计算问题涉及总金额"""
        total = 0.0
        for issue in issues:
            amount = issue.get("amount", 0)
            if isinstance(amount, (int, float)):
                total += amount
            elif isinstance(amount, str) and amount:
                try:
                    total += float(amount.replace(",", ""))
                except ValueError:
                    pass
        return total

    def export_to_excel_format(
        self, issue_list_data: Dict[str, Any], template_type: str = "default"
    ) -> List[Dict[str, Any]]:
        """导出为Excel格式数据"""
        issues = issue_list_data.get("issues", [])

        if template_type == "economic":
            return [
                {
                    "序号": i.get("序号", idx + 1),
                    "报告序号": i.get("report_no", ""),
                    "问题标题": i.get("title", ""),
                    "主体责任单位": i.get("main_unit", ""),
                    "具体责任单位": i.get("specific_unit", ""),
                    "问题具体表述": i.get("detail", ""),
                    "问题金额（万元）": i.get("amount", ""),
                    "定性依据": i.get("basis", ""),
                    "责任界定": i.get("responsibility", ""),
                    "整改要求": i.get("requirement", ""),
                    "整改完成时限": i.get("deadline", ""),
                }
                for idx, i in enumerate(issues)
            ]
        else:
            result = []
            for idx, i in enumerate(issues):
                rect_type = i.get("rectification_type", "")
                result.append(
                    {
                        "序号": i.get("序号", idx + 1),
                        "报告序号": i.get("report_no", ""),
                        "问题标题": i.get("title", ""),
                        "主体责任单位": i.get("main_unit", ""),
                        "具体责任单位": i.get("specific_unit", ""),
                        "问题具体表述": i.get("detail", ""),
                        "问题金额（万元）": i.get("amount", ""),
                        "定性依据": i.get("basis", ""),
                        "立行立改": "√" if "立行立改" in rect_type else "",
                        "分阶段整改": "√" if "分阶段" in rect_type else "",
                        "持续整改": "√" if "持续" in rect_type else "",
                        "整改要求": i.get("requirement", ""),
                        "整改完成时限": i.get("deadline", ""),
                    }
                )
            return result


def create_analyzer(max_workers: int = 4) -> OptimizedAuditAnalyzer:
    """创建审计分析器实例"""
    return OptimizedAuditAnalyzer(max_workers=max_workers)


def create_evidence_extractor() -> AuditEvidenceExtractor:
    """创建审计证据提取器实例"""
    return AuditEvidenceExtractor()


class AuditReportGenerator:
    """审计报告生成器"""

    def __init__(self):
        pass

    def generate_audit_report(self, analysis_result: Dict[str, Any], report_type: str = "standard") -> str:
        """生成审计报告"""
        project_name = analysis_result.get("project_name", "")
        audit_target = analysis_result.get("audit_target", "")
        audit_period = analysis_result.get("audit_period", "")
        issues = analysis_result.get("issues", [])
        severity_stats = analysis_result.get("severity_stats", {})
        llm_analysis = analysis_result.get("llm_analysis", "")

        if report_type == "detailed":
            return self._generate_detailed_report(
                project_name, audit_target, audit_period, issues, severity_stats, llm_analysis
            )
        elif report_type == "summary":
            return self._generate_summary_report(
                project_name, audit_target, audit_period, issues, severity_stats, llm_analysis
            )
        else:
            return self._generate_standard_report(
                project_name, audit_target, audit_period, issues, severity_stats, llm_analysis
            )

    def _generate_standard_report(self, project_name, audit_target, audit_period, issues, severity_stats, llm_analysis) -> str:
        """生成标准审计报告"""
        report = f"""
审计报告

一、审计项目概况
1. 审计项目：{project_name}
2. 被审计单位：{audit_target}
3. 审计期间：{audit_period}
4. 审计时间：{datetime.now().strftime('%Y年%m月%d日')}

二、审计发现问题
本次审计共发现 {len(issues)} 个问题，其中：
- 重大问题 {severity_stats.get('重大', 0)} 个
- 重要问题 {severity_stats.get('重要', 0)} 个
- 一般问题 {severity_stats.get('一般', 0)} 个

三、主要问题描述
"""

        # 按严重程度分组问题
        severity_groups = {"重大": [], "重要": [], "一般": []}
        for issue in issues:
            severity = issue.get("severity", "一般")
            if severity in severity_groups:
                severity_groups[severity].append(issue)

        # 输出问题详情
        for severity in ["重大", "重要", "一般"]:
            if severity_groups[severity]:
                report += f"\n{severity}问题：\n"
                for i, issue in enumerate(severity_groups[severity], 1):
                    report += f"{i}. 类别：{issue.get('category', '')}\n"
                    report += f"   描述：{issue.get('description', '')}\n"
                    report += f"   依据：{', '.join(issue.get('regulations', []))[:100]}...\n"
                    report += f"   建议：{issue.get('suggestion', '')[:100]}...\n"

        # 添加AI分析
        if llm_analysis:
            report += f"\n四、AI深度分析\n{llm_analysis}\n"

        report += f"\n五、审计结论与建议\n"
        report += "1. 审计结论：本次审计发现了多个问题，需要被审计单位认真整改。\n"
        report += "2. 整改建议：\n"
        report += "   - 针对重大问题，应立即采取措施进行整改\n"
        report += "   - 建立健全内部控制制度，防止类似问题再次发生\n"
        report += "   - 加强财务管理，规范财务收支行为\n"
        report += "   - 定期开展内部审计，及时发现和解决问题\n"

        report += f"\n六、审计人员\n"
        report += "审计组长：_____________\n"
        report += "审计成员：_____________\n"
        report += f"报告日期：{datetime.now().strftime('%Y年%m月%d日')}\n"

        return report

    def _generate_detailed_report(self, project_name, audit_target, audit_period, issues, severity_stats, llm_analysis) -> str:
        """生成详细审计报告"""
        report = f"""
审计报告（详细版）

审计项目：{project_name}
被审计单位：{audit_target}
审计期间：{audit_period}
审计时间：{datetime.now().strftime('%Y年%m月%d日')}

一、审计概况
1. 审计目的：对被审计单位在审计期间的财务收支、内部控制等情况进行审计，发现问题并提出整改建议。
2. 审计范围：包括财务报表、会计凭证、合同文件、预算执行等相关资料。
3. 审计方法：采用抽样审计、函证、实地调查等方法。

二、审计发现问题
本次审计共发现 {len(issues)} 个问题，具体如下：
"""

        # 按类别分组问题
        category_groups = {}
        for issue in issues:
            category = issue.get("category", "其他")
            if category not in category_groups:
                category_groups[category] = []
            category_groups[category].append(issue)

        # 输出问题详情
        for category, cat_issues in category_groups.items():
            report += f"\n{category}（共{len(cat_issues)}个问题）：\n"
            for i, issue in enumerate(cat_issues, 1):
                report += f"{i}. 问题描述：{issue.get('description', '')}\n"
                report += f"   严重程度：{issue.get('severity', '')}\n"
                report += f"   法规依据：{', '.join(issue.get('regulations', []))}\n"
                report += f"   审计证据：{'; '.join(issue.get('evidence', [])[:3])}\n"
                report += f"   整改建议：{issue.get('suggestion', '')}\n"
                report += f"   匹配度：{issue.get('match_score', 0):.2f}\n"

        # 添加AI分析
        if llm_analysis:
            report += f"\n三、AI深度分析\n{llm_analysis}\n"

        report += f"\n四、审计结论\n"
        report += "根据审计结果，被审计单位在财务管理、内部控制等方面存在一些问题，需要采取措施进行整改。\n"

        report += f"\n五、整改要求\n"
        report += "1. 对重大问题，应在30日内完成整改\n"
        report += "2. 对重要问题，应在60日内完成整改\n"
        report += "3. 对一般问题，应在90日内完成整改\n"
        report += "4. 整改完成后，应向审计部门提交整改报告\n"

        report += f"\n六、附件\n"
        report += "1. 审计工作底稿\n"
        report += "2. 审计证据清单\n"
        report += "3. 问题整改时间表\n"

        return report

    def _generate_summary_report(self, project_name, audit_target, audit_period, issues, severity_stats, llm_analysis) -> str:
        """生成审计报告摘要"""
        report = f"""
审计报告摘要

项目名称：{project_name}
被审计单位：{audit_target}
审计期间：{audit_period}
报告日期：{datetime.now().strftime('%Y年%m月%d日')}

一、审计发现
本次审计共发现 {len(issues)} 个问题：
- 重大问题：{severity_stats.get('重大', 0)} 个
- 重要问题：{severity_stats.get('重要', 0)} 个
- 一般问题：{severity_stats.get('一般', 0)} 个

二、主要问题类别
"""

        # 统计问题类别
        category_count = {}
        for issue in issues:
            category = issue.get("category", "其他")
            category_count[category] = category_count.get(category, 0) + 1

        for category, count in category_count.items():
            report += f"- {category}：{count} 个\n"

        # 添加AI分析摘要
        if llm_analysis:
            report += f"\n三、分析结论\n{llm_analysis[:500]}...\n"

        report += f"\n四、整改建议\n"
        report += "1. 加强内部控制建设\n"
        report += "2. 规范财务管理\n"
        report += "3. 强化责任意识\n"
        report += "4. 定期开展自查\n"

        return report

    def export_report_to_word(self, report_content: str, filename: str = None) -> str:
        """导出报告为Word格式"""
        if not filename:
            filename = f"审计报告_{datetime.now().strftime('%Y%m%d')}.docx"

        # 这里可以集成python-docx库来生成真正的Word文档
        # 目前返回报告内容
        return f"报告已导出为：{filename}\n\n{report_content}"


def create_issue_list_generator() -> AuditIssueListGenerator:
    """创建审计问题列表生成器实例"""
    return AuditIssueListGenerator()


def create_report_generator() -> AuditReportGenerator:
    """创建审计报告生成器实例"""
    return AuditReportGenerator()


audit_evidence_extractor = AuditEvidenceExtractor()
audit_issue_list_generator = AuditIssueListGenerator()
audit_report_generator = AuditReportGenerator()
