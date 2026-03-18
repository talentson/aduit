import re
import time
import threading
import concurrent.futures
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
import hashlib
from collections import defaultdict
from dataclasses import dataclass, field
import json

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
    max_amount: float = float('inf')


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
        for keyword, rules in self._keyword_index.items():
            if keyword in text_lower:
                for rule in rules:
                    if rule.id not in matched_rules:
                        matched_rules.add(rule.id)
                        found_keywords = [k for k in rule.keywords if k.lower() in text_lower]
                        matches.append((rule, found_keywords))
        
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
        evidence = {
            "keyword": keyword,
            "contexts": [],
            "positions": [],
            "count": 0
        }
        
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
            
            evidence["contexts"].append({
                "text": context,
                "position": pos,
                "highlight_start": pos - context_start,
                "highlight_end": pos - context_start + len(keyword)
            })
            evidence["positions"].append(pos)
            evidence["count"] += 1
            
            start = pos + len(keyword)
        
        return evidence
    
    def extract_amounts(self, text: str) -> List[Dict[str, Any]]:
        """提取金额信息"""
        patterns = [
            r'(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)',
            r'(¥|￥)\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)',
            r'人民币\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)?',
        ]
        
        amounts = []
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                amount_str = match.group(1).replace(',', '')
                try:
                    amount = float(amount_str)
                    if '万' in match.group(0):
                        amount *= 10000
                    elif '亿' in match.group(0):
                        amount *= 100000000
                    
                    amounts.append({
                        "original": match.group(0),
                        "amount": amount,
                        "position": match.start(),
                        "context": text[max(0, match.start()-50):match.end()+50]
                    })
                except ValueError:
                    continue
        
        return amounts
    
    def extract_dates(self, text: str) -> List[Dict[str, Any]]:
        """提取日期信息"""
        patterns = [
            r'(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?',
            r'(\d{4})[年\-/](\d{1,2})[月\-/](\d{1,2})',
            r'(\d{1,2})\s*月\s*(\d{1,2})\s*日',
        ]
        
        dates = []
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                dates.append({
                    "original": match.group(0),
                    "position": match.start(),
                    "context": text[max(0, match.start()-30):match.end()+30]
                })
        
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
                    r'虚[列报].*?(\d+(?:\.\d+)?)\s*(万元|元)',
                    r'套取.*?资金.*?(\d+(?:\.\d+)?)\s*(万元|元)',
                    r'虚假.*?发票.*?(\d+(?:,\d{3})*(?:\.\d+)?)',
                ],
                severity="重大",
                regulations=["《财政违法行为处罚处分条例》第六条", "《会计法》第九条"],
                suggestion="追回违规资金，依法依规处理相关责任人"
            ),
            AuditRule(
                id="R002",
                category="预算管理",
                keywords=["超预算", "无预算", "预算调整未经批准", "预算执行率低", "预算结余过大"],
                patterns=[
                    r'超预算.*?(\d+(?:\.\d+)?)\s*(万元|元|%)',
                    r'无预算.*?支出',
                    r'预算执行率.*?(\d+(?:\.\d+)?)%',
                ],
                severity="重要",
                regulations=["《预算法》第五十七条", "《部门预算管理暂行办法》"],
                suggestion="规范预算编制和调整程序，加强预算执行管理"
            ),
            AuditRule(
                id="R003",
                category="资产管理",
                keywords=["资产闲置", "资产流失", "未入账", "账实不符", "资产处置不规范", "国有资产流失"],
                patterns=[
                    r'资产.*?闲置.*?(\d+(?:\.\d+)?)\s*(万元|元)',
                    r'账实不符',
                    r'未入账.*?资产',
                ],
                severity="重要",
                regulations=["《行政事业单位国有资产管理条例》", "《事业单位国有资产管理暂行办法》"],
                suggestion="加强资产管理，确保账实相符，规范资产处置程序"
            ),
            AuditRule(
                id="R004",
                category="采购违规",
                keywords=["未招标", "围标", "串标", "拆分项目规避招标", "违规指定供应商", "采购程序不规范"],
                patterns=[
                    r'未[经行]?招标.*?采购',
                    r'拆分.*?项目.*?规避.*?招标',
                    r'(围标|串标)',
                ],
                severity="重大",
                regulations=["《政府采购法》第七条", "《招标投标法》第三条", "《政府采购法实施条例》"],
                suggestion="严格执行招标投标程序，规范采购行为"
            ),
            AuditRule(
                id="R005",
                category="违反八项规定",
                keywords=["违规发放津补贴", "违规吃喝", "公款旅游", "超标接待", "违规用车", "违规收送礼品"],
                patterns=[
                    r'违规.*?发放.*?津补贴',
                    r'公款.*?旅游',
                    r'超标.*?接待',
                    r'违规.*?吃喝',
                ],
                severity="重大",
                regulations=["《中央八项规定精神及实施细则》", "《党政机关厉行节约反对浪费条例》"],
                suggestion="清退违规费用，追究相关责任，严格执行八项规定"
            ),
            AuditRule(
                id="R006",
                category="财务管理",
                keywords=["白条入账", "现金管理不规范", "公款私存", "挪用公款", "私设小金库", "坐收坐支"],
                patterns=[
                    r'白条.*?入账',
                    r'公款.*?私存',
                    r'私设.*?小金库',
                    r'挪用.*?公款',
                ],
                severity="重要",
                regulations=["《现金管理暂行条例》", "《会计法》第十四条", "《财政违法行为处罚处分条例》"],
                suggestion="规范财务收支和现金管理，严肃财经纪律"
            ),
            AuditRule(
                id="R007",
                category="收入管理",
                keywords=["截留收入", "坐收坐支", "私设小金库", "隐瞒收入", "收入不入账", "违规收费"],
                patterns=[
                    r'截留.*?收入.*?(\d+(?:\.\d+)?)\s*(万元|元)',
                    r'隐瞒.*?收入',
                    r'收入.*?不入账',
                ],
                severity="重大",
                regulations=["《财政违法行为处罚处分条例》第四条", "《政府非税收入管理办法》"],
                suggestion="追缴隐瞒收入，规范收入收缴管理"
            ),
            AuditRule(
                id="R008",
                category="合同管理",
                keywords=["合同未签订", "先施工后招标", "合同变更未经批准", "合同履行不到位", "违约金未追究"],
                patterns=[
                    r'未[签订].*?合同',
                    r'先.*?施工.*?后.*?招标',
                    r'合同.*?变更.*?未经.*?批准',
                ],
                severity="一般",
                regulations=["《合同法》第十条", "《政府采购法》第四十六条"],
                suggestion="规范合同签订和变更程序，加强合同履约管理"
            ),
            AuditRule(
                id="R009",
                category="工程项目",
                keywords=["工程超概算", "工程质量问题", "工程变更不规范", "工程款支付不规范", "竣工验收不规范"],
                patterns=[
                    r'工程.*?超概算.*?(\d+(?:\.\d+)?)\s*(万元|元|%)',
                    r'工程.*?质量.*?问题',
                    r'工程.*?变更.*?不规范',
                ],
                severity="重要",
                regulations=["《建筑法》", "《建设工程质量管理条例》", "《政府投资条例》"],
                suggestion="加强工程全过程管理，规范工程变更和支付程序"
            ),
            AuditRule(
                id="R010",
                category="人事管理",
                keywords=["违规进人", "超编进人", "违规兼职", "吃空饷", "人事档案管理不规范"],
                patterns=[
                    r'违规.*?进人',
                    r'超编.*?进人',
                    r'吃空饷',
                ],
                severity="重要",
                regulations=["《公务员法》", "《事业单位人事管理条例》"],
                suggestion="规范人事管理，清理违规人员"
            ),
            # 新增规则：信息系统审计
            AuditRule(
                id="R011",
                category="信息系统审计",
                keywords=["系统安全漏洞", "数据泄露", "权限管理不当", "日志记录不全", "备份不及时"],
                patterns=[
                    r'系统.*?安全.*?漏洞',
                    r'数据.*?泄露',
                    r'权限.*?管理.*?不当',
                    r'日志.*?记录.*?不全',
                    r'备份.*?不及时',
                ],
                severity="重要",
                regulations=["《网络安全法》", "《信息系统审计准则》"],
                suggestion="加强信息系统安全管理，完善权限控制，建立健全备份机制"
            ),
            # 新增规则：内部控制审计
            AuditRule(
                id="R012",
                category="内部控制",
                keywords=["内部控制缺失", "审批流程不规范", "风险评估不到位", "内部监督失效"],
                patterns=[
                    r'内部.*?控制.*?缺失',
                    r'审批.*?流程.*?不规范',
                    r'风险.*?评估.*?不到位',
                    r'内部.*?监督.*?失效',
                ],
                severity="重要",
                regulations=["《企业内部控制基本规范》", "《行政事业单位内部控制规范》"],
                suggestion="建立健全内部控制制度，规范审批流程，加强内部监督"
            ),
            # 新增规则：专项资金审计
            AuditRule(
                id="R013",
                category="专项资金",
                keywords=["专项资金挪用", "专款不专用", "资金闲置", "配套资金不到位"],
                patterns=[
                    r'专项.*?资金.*?挪用',
                    r'专款.*?不专用',
                    r'资金.*?闲置',
                    r'配套.*?资金.*?不到位',
                ],
                severity="重大",
                regulations=["《财政违法行为处罚处分条例》第十五条", "《专项资金管理办法》"],
                suggestion="加强专项资金管理，确保专款专用，及时发挥资金效益"
            ),
            # 新增规则：绩效审计
            AuditRule(
                id="R014",
                category="绩效审计",
                keywords=["绩效目标未完成", "资金使用效益低", "项目效果不佳", "绩效评价不规范"],
                patterns=[
                    r'绩效.*?目标.*?未完成',
                    r'资金.*?使用.*?效益.*?低',
                    r'项目.*?效果.*?不佳',
                    r'绩效.*?评价.*?不规范',
                ],
                severity="重要",
                regulations=["《预算法》第五十七条", "《政府绩效评价管理暂行办法》"],
                suggestion="加强绩效目标管理，提高资金使用效益，规范绩效评价流程"
            ),
            # 新增规则：税务审计
            AuditRule(
                id="R015",
                category="税务审计",
                keywords=["偷税", "漏税", "逃税", "虚开发票", " tax evasion"],
                patterns=[
                    r'(偷税|漏税|逃税)',
                    r'虚开.*?发票',
                    r' tax evasion',
                ],
                severity="重大",
                regulations=["《中华人民共和国税收征收管理法》", "《刑法》第二百零一条"],
                suggestion="补缴税款及滞纳金，依法依规处理相关责任人"
            ),
            # 新增规则：环保审计
            AuditRule(
                id="R016",
                category="环保审计",
                keywords=["环保资金挪用", "污染治理不到位", "环保设施未运行", "环境监测数据造假"],
                patterns=[
                    r'环保.*?资金.*?挪用',
                    r'污染.*?治理.*?不到位',
                    r'环保.*?设施.*?未运行',
                    r'环境.*?监测.*?数据.*?造假',
                ],
                severity="重要",
                regulations=["《环境保护法》", "《大气污染防治法》"],
                suggestion="加强环保资金管理，确保污染治理设施正常运行，规范环境监测数据管理"
            ),
            # 新增规则：扶贫审计
            AuditRule(
                id="R017",
                category="扶贫审计",
                keywords=["扶贫资金挪用", "扶贫对象识别不准", "扶贫项目未落地", "脱贫攻坚成效不明显"],
                patterns=[
                    r'扶贫.*?资金.*?挪用',
                    r'扶贫.*?对象.*?识别.*?不准',
                    r'扶贫.*?项目.*?未落地',
                    r'脱贫.*?攻坚.*?成效.*?不明显',
                ],
                severity="重大",
                regulations=["《扶贫资金管理办法》", "《脱贫攻坚责任制实施办法》"],
                suggestion="加强扶贫资金管理，精准识别扶贫对象，确保扶贫项目落地见效"
            ),
            # 新增规则：社保审计
            AuditRule(
                id="R018",
                category="社保审计",
                keywords=["社保基金挪用", "参保数据造假", "待遇发放不规范", "基金收支不平衡"],
                patterns=[
                    r'社保.*?基金.*?挪用',
                    r'参保.*?数据.*?造假',
                    r'待遇.*?发放.*?不规范',
                    r'基金.*?收支.*?不平衡',
                ],
                severity="重大",
                regulations=["《社会保险法》", "《社会保障基金监督管理办法》"],
                suggestion="加强社保基金管理，规范参保数据管理，确保待遇按时足额发放"
            ),
        ]
    
    def set_progress_callback(self, callback):
        """设置进度回调函数"""
        self._progress_callback = callback
    
    def _report_progress(self, current: int, total: int, message: str = ""):
        """报告处理进度"""
        if self._progress_callback:
            self._progress_callback({
                "current": current,
                "total": total,
                "percent": round(current / total * 100, 1) if total > 0 else 0,
                "message": message
            })
    
    def analyze(self, parsed_data: Dict[str, Any], project_name: str, 
                audit_target: str, audit_period: str) -> Dict[str, Any]:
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
            
            issue = self._create_issue_from_keywords(
                rule, found_keywords, all_text, project_name
            )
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
            issue = self._create_issue_from_patterns(
                rule, matches, all_text, project_name
            )
            issues.append(issue)
        
        # 并行提取金额和日期
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            future_amounts = executor.submit(self.evidence_extractor.extract_amounts, all_text)
            future_dates = executor.submit(self.evidence_extractor.extract_dates, all_text)
            
            amounts = future_amounts.result()
            dates = future_dates.result()
        
        issues.sort(key=lambda x: (
            0 if x.severity == "重大" else 1 if x.severity == "重要" else 2,
            -x.match_score
        ))
        
        # 使用大模型进行深度分析（异步）
        llm_analysis = None
        try:
            # 限制文本长度，提高大模型分析速度
            truncated_text = all_text[:5000] if len(all_text) > 5000 else all_text
            llm_analysis = self._get_llm_analysis(
                issues, project_name, audit_target, audit_period, truncated_text
            )
        except Exception as e:
            print(f"LLM analysis error: {e}")
        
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
                "一般": len([i for i in issues if i.severity == "一般"])
            },
            "extracted_amounts": amounts[:20],
            "extracted_dates": dates[:20],
            "analysis_stats": {
                "text_length": len(all_text),
                "rules_matched": len(processed_rules),
                "processing_time": round(processing_time, 2),
                "parallel_processing": True
            }
        }
        
        if llm_analysis:
            result["llm_analysis"] = llm_analysis
        
        return result
    
    def _get_llm_analysis(self, issues: List[AuditIssue], project_name: str, 
                         audit_target: str, audit_period: str, all_text: str) -> str:
        """使用大模型进行深度分析"""
        # 限制问题数量，提高分析效率
        max_issues = 20
        limited_issues = issues[:max_issues]
        
        # 构建提示词
        prompt = f"""你是一名专业的审计专家，负责对审计分析结果进行深度分析和总结。

审计项目：{project_name}
审计对象：{audit_target}
审计期间：{audit_period}

请根据以下发现的审计问题，进行综合分析：

"""
        
        for i, issue in enumerate(limited_issues, 1):
            prompt += f"{i}. 类别：{issue.category} | 严重程度：{issue.severity}"
            prompt += f"\n   描述：{issue.description}"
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

请提供专业、客观、全面的分析，使用中文回答，控制在500字以内。
"""
        
        # 尝试使用不同的模型，优先使用本地模型
        models = ["ollama-llama3", "ollama-phi3", "openai-gpt4o"]
        
        for model in models:
            try:
                # 优化提示词，减少Token使用
                messages = [
                    {
                        "role": "system",
                        "content": "你是一名专业的审计专家，精通审计法规和实务，能够提供专业的审计分析和建议。请简洁明了地回答问题。"
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
                
                # 控制生成参数，提高速度
                result = llm_manager.chat(model, messages, temperature=0.3, max_tokens=1000)
                return result
            except Exception as e:
                print(f"Model {model} error: {e}")
                continue
        
        # 如果所有模型都失败，返回默认分析
        return "AI分析暂时不可用，已使用规则引擎进行分析。"
    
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
    
    def _create_issue_from_keywords(self, rule: AuditRule, keywords: List[str], 
                                    text: str, project_name: str) -> AuditIssue:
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
            context=contexts[0]["text"] if contexts else ""
        )
    
    def _create_issue_from_patterns(self, rule: AuditRule, matches: List[re.Match],
                                    text: str, project_name: str) -> AuditIssue:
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
            context=text[max(0, matches[0].start()-100):matches[0].end()+100]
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
            "context": issue.context[:500] if issue.context else ""
        }
    
    def analyze_financial_data(self, financial_data: Dict) -> List[Dict]:
        """分析财务数据，查找异常"""
        issues = []
        
        for key, value in financial_data.items():
            if isinstance(value, dict):
                amount = value.get("sum", 0) or value.get("amount", 0)
                if amount < 0:
                    issues.append({
                        "category": "财务数据异常",
                        "description": f"{key} 出现负值: {amount}",
                        "severity": "重要",
                        "evidence": [f"金额: {amount}"]
                    })
            elif isinstance(value, (int, float)) and value < 0:
                issues.append({
                    "category": "财务数据异常",
                    "description": f"{key} 出现负值: {value}",
                    "severity": "重要",
                    "evidence": [f"金额: {value}"]
                })
        
        return issues


def create_analyzer(max_workers: int = 4) -> OptimizedAuditAnalyzer:
    """创建审计分析器实例"""
    return OptimizedAuditAnalyzer(max_workers=max_workers)
