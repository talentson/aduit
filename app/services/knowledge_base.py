import json
from typing import List, Dict, Optional
from pathlib import Path
import re
from app.core.logger import logger

class AuditKnowledgeBase:
    """审计知识库 - 包含法规库、问题库、案例库（单例模式）"""
    
    _instance: Optional['AuditKnowledgeBase'] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        logger.info("初始化审计知识库")
        self.regulation_db = self._init_regulations()
        self.issue_db = self._init_issues()
        self.case_db = self._init_cases()
        logger.info(f"知识库加载完成: {len(self.regulation_db)}条法规, {len(self.issue_db)}条问题, {len(self.case_db)}条案例")
    
    def _init_regulations(self) -> List[Dict]:
        """初始化审计法规库"""
        return [
            {
                "id": "R001",
                "name": "中华人民共和国审计法",
                "type": "法律",
                "content": "国家审计机关依法对国务院各部门、地方各级人民政府及其各部门的财政收支，国有的金融机构和企业事业组织的财务收支，以及其他依法应当接受审计的财政收支、财务收支的真实、合法、效益进行审计监督。",
                "key_points": ["审计监督范围", "审计机关职责", "审计程序"],
                "related_issues": ["财务管理", "预算执行"]
            },
            {
                "id": "R002",
                "name": "中华人民共和国审计法实施条例",
                "type": "行政法规",
                "content": "审计机关依法对财政收支和财务收支进行审计监督，审计机关依照法律规定独立行使审计监督权。",
                "key_points": ["审计范围", "审计权限", "审计程序"],
                "related_issues": ["资产管理", "财务违规"]
            },
            {
                "id": "R003",
                "name": "财政违法行为处罚处分条例",
                "type": "行政法规",
                "content": "对财政违法行为进行处罚处分的具体规定，包括截留、挪用、骗取财政资金等违法行为的处罚。",
                "key_points": ["违规类型", "处罚标准", "处分措施"],
                "related_issues": ["虚列支出", "套取资金", "截留收入"]
            },
            {
                "id": "R004",
                "name": "中华人民共和国预算法",
                "type": "法律",
                "content": "规范预算编制、审批、执行、监督的法律，预算管理的基本法律依据。",
                "key_points": ["预算编制", "预算执行", "决算管理"],
                "related_issues": ["超预算", "无预算支出"]
            },
            {
                "id": "R005",
                "name": "中华人民共和国政府采购法",
                "type": "法律",
                "content": "规范政府采购活动的法律，包括采购方式、采购程序、供应商管理等。",
                "key_points": ["采购方式", "招标程序", "供应商管理"],
                "related_issues": ["未招标", "围标串标"]
            },
            {
                "id": "R006",
                "name": "中华人民共和国招标投标法",
                "type": "法律",
                "content": "规范招标投标活动的法律，规定必须进行招标的工程项目范围。",
                "key_points": ["招标范围", "投标程序", "中标规则"],
                "related_issues": ["规避招标", "串标"]
            },
            {
                "id": "R007",
                "name": "中央八项规定精神及实施细则",
                "type": "党内法规",
                "content": "改进工作作风、密切联系群众的具体规定，禁止违规发放津补贴、公款吃喝、公款旅游等。",
                "key_points": ["廉洁自律", "公务接待", "津补贴发放"],
                "related_issues": ["违规发放津补贴", "违规吃喝", "公款旅游"]
            },
            {
                "id": "R008",
                "name": "行政事业单位国有资产管理条例",
                "type": "行政法规",
                "content": "规范行政事业单位国有资产配置、使用、处置等管理的法规。",
                "key_points": ["资产配置", "资产使用", "资产处置"],
                "related_issues": ["资产闲置", "资产流失", "账实不符"]
            },
            {
                "id": "R009",
                "name": "现金管理暂行条例",
                "type": "行政法规",
                "content": "规范现金使用和管理的法规，规定现金使用范围和限额。",
                "key_points": ["现金使用范围", "库存现金限额", "现金管理"],
                "related_issues": ["白条入账", "现金管理不规范"]
            },
            {
                "id": "R010",
                "name": "会计法",
                "type": "法律",
                "content": "规范会计工作的基本法律，会计核算和监督的法律依据。",
                "key_points": ["会计核算", "会计监督", "会计人员"],
                "related_issues": ["会计核算不规范", "财务违规"]
            },
            {
                "id": "R011",
                "name": "中国共产党纪律处分条例",
                "type": "党内法规",
                "content": "党员违纪行为处分的具体规定，涵盖政治纪律、组织纪律、廉洁纪律等。",
                "key_points": ["六大纪律", "违纪处分", "处分档次"],
                "related_issues": ["违纪违法", "廉洁纪律"]
            },
            {
                "id": "R012",
                "name": "中华人民共和国监察法",
                "type": "法律",
                "content": "国家监察工作的基本法律，规定监察机关职责和权限。",
                "key_points": ["监察范围", "监察权限", "监察程序"],
                "related_issues": ["职务违法", "职务犯罪"]
            },
            {
                "id": "R013",
                "name": "部门预算管理暂行办法",
                "type": "部门规章",
                "content": "部门预算编制、执行、调整的具体规定。",
                "key_points": ["预算编制", "预算执行", "预算调整"],
                "related_issues": ["预算管理", "超预算"]
            },
            {
                "id": "R014",
                "name": "财政票据管理办法",
                "type": "部门规章",
                "content": "规范财政票据印制、发放、使用、管理的规定。",
                "key_points": ["票据种类", "票据使用", "票据管理"],
                "related_issues": ["白条入账", "票据违规"]
            },
            {
                "id": "R015",
                "name": "合同管理办法",
                "type": "部门规章",
                "content": "规范合同签订、履行、变更、解除的管理规定。",
                "key_points": ["合同签订", "合同履行", "合同管理"],
                "related_issues": ["合同管理", "先施工后招标"]
            }
        ]
    
    def _init_issues(self) -> List[Dict]:
        """初始化审计问题库"""
        return [
            {
                "id": "I001",
                "category": "财务违规",
                "name": "虚列支出套取资金",
                "keywords": ["虚列支出", "套取资金", "虚报冒领", "骗取财政"],
                "description": "通过虚构业务、伪造凭证等方式套取财政资金或单位资金。",
                "severity": "重大",
                "regulations": ["《财政违法行为处罚处分条例》第六条"],
                "handling": "追回违规资金，收缴财政；对相关责任人给予行政处分；涉嫌犯罪的移送司法机关。",
                "suggestion": "加强财务审核，完善支出审批程序；建立支出真实性核查机制。"
            },
            {
                "id": "I002",
                "category": "财务违规",
                "name": "截留隐瞒收入",
                "keywords": ["截留收入", "坐收坐支", "私设小金库", "隐瞒收入"],
                "description": "将应纳入单位预算管理的收入截留、隐匿或设立账外账。",
                "severity": "重大",
                "regulations": ["《财政违法行为处罚处分条例》第四条"],
                "handling": "收缴隐瞒收入；追究相关责任人责任；对单位处以罚款。",
                "suggestion": "规范收入收缴程序；实行收支两条线管理；定期开展收入核查。"
            },
            {
                "id": "I003",
                "category": "预算管理",
                "name": "超预算支出",
                "keywords": ["超预算", "无预算", "预算调整未经批准"],
                "description": "在未办理预算调整审批手续的情况下，超出预算安排支出。",
                "severity": "重要",
                "regulations": ["《预算法》第五十七条", "《部门预算管理暂行办法》"],
                "handling": "核减相关经费；完善预算调整程序；对责任人进行约谈。",
                "suggestion": "严格预算执行；确需调整的按规定程序报批；加强预算执行分析。"
            },
            {
                "id": "I004",
                "category": "资产管理",
                "name": "资产账实不符",
                "keywords": ["账实不符", "资产未入账", "资产盘亏"],
                "description": "资产未纳入财务账核算，或资产实际数量与账面不符。",
                "severity": "重要",
                "regulations": ["《行政事业单位国有资产管理条例》"],
                "handling": "补记资产入账；调整账务；对责任人进行处理。",
                "suggestion": "定期开展资产盘点；建立资产台账；规范资产入账程序。"
            },
            {
                "id": "I005",
                "category": "资产管理",
                "name": "资产闲置浪费",
                "keywords": ["资产闲置", "闲置浪费", "使用效率低"],
                "description": "国有资产长期闲置未发挥作用，或配置超标造成浪费。",
                "severity": "一般",
                "regulations": ["《行政事业单位国有资产管理条例》"],
                "handling": "调剂使用闲置资产；按规定处置超标资产。",
                "suggestion": "建立资产共享机制；合理配置资产；定期开展资产使用效率评估。"
            },
            {
                "id": "I006",
                "category": "采购违规",
                "name": "规避招标",
                "keywords": ["未招标", "拆分项目", "规避招标", "单一来源采购不合规"],
                "description": "将应公开招标的项目拆分或采用其他方式规避招标。",
                "severity": "重大",
                "regulations": ["《政府采购法》第七条", "《招标投标法》第三条"],
                "handling": "纠正采购方式；对相关责任人进行处理；纳入不良行为记录。",
                "suggestion": "严格执行招标投标制度；规范采购方式选择；加强采购监督。"
            },
            {
                "id": "I007",
                "category": "采购违规",
                "name": "围标串标",
                "keywords": ["围标", "串标", "陪标"],
                "description": "投标企业之间相互串通，抬高或压低报价，损害招标人利益。",
                "severity": "重大",
                "regulations": ["《招标投标法》第三十二条", "《政府采购法》第七十七条"],
                "handling": "取消中标资格；没收投标保证金；处以罚款；追究刑事责任。",
                "suggestion": "完善招标程序；加强投标文件比对；引入电子化招标监管。"
            },
            {
                "id": "I008",
                "category": "违反八项规定",
                "name": "违规发放津补贴",
                "keywords": ["违规发放津补贴", "乱发奖金", "违规发放福利"],
                "description": "违反规定擅自发放津补贴、奖金或福利。",
                "severity": "重大",
                "regulations": ["《中央八项规定精神及实施细则》"],
                "handling": "清退违规发放资金；对相关责任人给予党纪政务处分。",
                "suggestion": "严格执行津补贴发放规定；规范奖励性支出；接受群众监督。"
            },
            {
                "id": "I009",
                "category": "违反八项规定",
                "name": "违规公款吃喝",
                "keywords": ["违规吃喝", "超标准接待", "公款宴请"],
                "description": "违反公务接待规定，超标准接待或公款吃喝。",
                "severity": "重要",
                "regulations": ["《中央八项规定精神及实施细则》", "《党政机关国内公务接待管理规定》"],
                "handling": "追回相关费用；对相关责任人进行处理。",
                "suggestion": "严格执行接待标准；规范公务接待审批；实行接待清单制度。"
            },
            {
                "id": "I010",
                "category": "违反八项规定",
                "name": "公款旅游",
                "keywords": ["公款旅游", "变相旅游", "借培训名义旅游"],
                "description": "借学习培训、考察调研等名义公款旅游。",
                "severity": "重大",
                "regulations": ["《中央八项规定精神及实施细则》"],
                "handling": "退缴相关费用；对相关责任人给予党纪政务处分。",
                "suggestion": "规范因公出国（境）管理；严格执行培训纪律。"
            },
            {
                "id": "I011",
                "category": "财务管理",
                "name": "白条入账",
                "keywords": ["白条入账", "收据入账", "凭证不规范"],
                "description": "使用非正式发票或收据作为支出凭证入账。",
                "severity": "重要",
                "regulations": ["《会计法》第十四条", "《现金管理暂行条例》"],
                "handling": "补换正式发票；调整相关账目；对责任人进行处理。",
                "suggestion": "严格执行发票管理制度；加强票据审核；定期开展财务检查。"
            },
            {
                "id": "I012",
                "category": "财务管理",
                "name": "现金管理不规范",
                "keywords": ["现金管理不规范", "大额现金支付", "公款私存"],
                "description": "违反现金管理规定，大额使用现金或公款私存。",
                "severity": "重要",
                "regulations": ["《现金管理暂行条例》"],
                "handling": "追回相关资金；对责任人进行处理。",
                "suggestion": "推广非现金支付；严格执行现金管理限额规定；加强资金监管。"
            },
            {
                "id": "I013",
                "category": "财务管理",
                "name": "会计核算不规范",
                "keywords": ["会计核算不规范", "账务处理错误", "科目使用不当"],
                "description": "会计核算不符合会计准则，会计科目使用不当。",
                "severity": "一般",
                "regulations": ["《会计法》"],
                "handling": "调整账务处理；对财务人员进行培训。",
                "suggestion": "严格执行会计准则；加强会计基础工作；定期开展财务培训。"
            },
            {
                "id": "I014",
                "category": "合同管理",
                "name": "合同管理不规范",
                "keywords": ["合同未签订", "先施工后签合同", "合同变更未经批准"],
                "description": "未按规定签订合同或合同变更未经批准。",
                "severity": "一般",
                "regulations": ["《合同法》第十条", "《政府采购法》第四十六条"],
                "handling": "补签完善合同；对相关责任人进行批评教育。",
                "suggestion": "严格执行合同管理制度；规范合同签订程序；加强合同审核。"
            },
            {
                "id": "I015",
                "category": "项目管理",
                "name": "项目进度滞后",
                "keywords": ["项目滞后", "进度缓慢", "未按期完成"],
                "description": "重点项目或民生项目未按计划进度推进。",
                "severity": "重要",
                "regulations": ["《政府投资条例》"],
                "handling": "督促加快项目进度；调整项目计划；对责任人进行处理。",
                "suggestion": "加强项目管理；建立进度跟踪机制；定期通报项目进展。"
            },
            {
                "id": "I016",
                "category": "项目管理",
                "name": "违规改变项目用途",
                "keywords": ["改变用途", "挪用资金", "项目变更未经批准"],
                "description": "擅自改变项目实施方案或挪用项目资金。",
                "severity": "重大",
                "regulations": ["《政府投资条例》", "《财政专项资金管理办法》"],
                "handling": "追回挪用资金；调整项目计划；对责任人进行处理。",
                "suggestion": "严格执行项目计划；规范项目变更程序；加强资金监管。"
            }
        ]
    
    def _init_cases(self) -> List[Dict]:
        """初始化审计案例库"""
        return [
            {
                "id": "C001",
                "title": "某县财政局虚列支出套取财政资金案",
                "category": "财务违规",
                "case_type": "典型案例",
                "summary": "某县财政局通过虚列会议费、培训费等方式，套取财政资金用于单位开支。",
                "key_facts": [
                    "2019-2021年期间",
                    "虚列会议费、培训费共计150万元",
                    "套取资金用于发放职工福利和单位日常开支"
                ],
                "legal_basis": ["《财政违法行为处罚处分条例》第六条"],
                "handling_result": "追回全部违规资金，对局长给予行政记过处分，相关财务人员给予警告处分。",
                "lessons": "完善财务支出审核机制，加强资金使用监管"
            },
            {
                "id": "C002",
                "title": "某单位私设小金库案",
                "category": "财务管理",
                "case_type": "典型案例",
                "summary": "某单位将部分收入不入账，设立账外账，用于支付招待费和奖金。",
                "key_facts": [
                    "2018-2020年期间",
                    "截留收入80万元设立小金库",
                    "用于支付招待费50万元、发放奖金30万元"
                ],
                "legal_basis": ["《财政违法行为处罚处分条例》第四条"],
                "handling_result": "收缴全部违规资金，对单位处以罚款20万元，局长免职，相关人员给予党纪处分。",
                "lessons": "实行收支两条线，加强内部控制"
            },
            {
                "id": "C003",
                "title": "某工程项目规避招标案",
                "category": "采购违规",
                "case_type": "典型案例",
                "summary": "某单位将应公开招标的工程项目拆分为多个标段，规避招标。",
                "key_facts": [
                    "2020年",
                    "将500万元工程项目拆分为5个标段",
                    "每个标段金额均低于招标限额"
                ],
                "legal_basis": ["《招标投标法》第三条", "《政府采购法》第七条"],
                "handling_result": "重新进行公开招标，对责任人给予行政记过处分。",
                "lessons": "严格执行招标投标制度"
            },
            {
                "id": "C004",
                "title": "某单位违规发放津补贴案",
                "category": "违反八项规定",
                "case_type": "典型案例",
                "summary": "某单位违反规定，擅自发放加班费、值班费等津补贴。",
                "key_facts": [
                    "2019-2021年期间",
                    "违规发放各类津补贴共计120万元",
                    "涉及全体职工"
                ],
                "legal_basis": ["《中央八项规定精神及实施细则》"],
                "handling_result": "清退全部违规发放资金118万元，对局长给予党内警告处分。",
                "lessons": "严格执行津补贴发放规定"
            },
            {
                "id": "C005",
                "title": "某单位资产账实不符案",
                "category": "资产管理",
                "case_type": "典型案例",
                "summary": "某单位部分固定资产未入账，导致账实不符。",
                "key_facts": [
                    "2018年审计时发现",
                    "价值300万元的固定资产未入账",
                    "其中车辆3辆、办公设备一批"
                ],
                "legal_basis": ["《行政事业单位国有资产管理条例》"],
                "handling_result": "补记资产入账，调整相关账目，对财务负责人进行批评教育。",
                "lessons": "定期开展资产盘点，规范资产管理"
            }
        ]
    
    def search_regulations(self, keyword: str = "", category: str = "") -> List[Dict]:
        """搜索法规"""
        results = self.regulation_db
        
        if keyword:
            keyword_lower = keyword.lower()
            results = [
                r for r in results
                if keyword_lower in r["name"].lower()
                or keyword_lower in r["content"].lower()
                or any(keyword_lower in k.lower() for k in r.get("key_points", []))
            ]
        
        if category:
            results = [r for r in results if r.get("type") == category]
        
        return results
    
    def search_issues(self, keyword: str = "", category: str = "", severity: str = "") -> List[Dict]:
        """搜索问题库"""
        results = self.issue_db
        
        if keyword:
            keyword_lower = keyword.lower()
            results = [
                i for i in results
                if keyword_lower in i["name"].lower()
                or keyword_lower in i["description"].lower()
                or any(keyword_lower in k.lower() for k in i.get("keywords", []))
            ]
        
        if category:
            results = [i for i in results if i.get("category") == category]
        
        if severity:
            results = [i for i in results if i.get("severity") == severity]
        
        return results
    
    def search_cases(self, keyword: str = "", category: str = "") -> List[Dict]:
        """搜索案例库"""
        results = self.case_db
        
        if keyword:
            keyword_lower = keyword.lower()
            results = [
                c for c in results
                if keyword_lower in c["title"].lower()
                or keyword_lower in c["summary"].lower()
            ]
        
        if category:
            results = [c for c in results if c.get("category") == category]
        
        return results
    
    def get_issue_by_keywords(self, keywords: List[str]) -> List[Dict]:
        """根据关键词匹配问题"""
        matched_issues = []
        
        for issue in self.issue_db:
            match_count = 0
            for kw in keywords:
                if any(kw.lower() in k.lower() for k in issue.get("keywords", [])):
                    match_count += 1
            if match_count > 0:
                issue_copy = issue.copy()
                issue_copy["match_score"] = match_count
                matched_issues.append(issue_copy)
        
        matched_issues.sort(key=lambda x: x.get("match_score", 0), reverse=True)
        return matched_issues
    
    def get_regulation_by_issue(self, issue_category: str) -> List[Dict]:
        """根据问题类别查找相关法规"""
        related = []
        
        for reg in self.regulation_db:
            if issue_category in reg.get("related_issues", []):
                related.append(reg)
        
        return related
    
    def get_all_categories(self) -> Dict[str, List[str]]:
        """获取所有分类"""
        return {
            "regulation_types": list(set(r.get("type", "") for r in self.regulation_db)),
            "issue_categories": list(set(i.get("category", "") for i in self.issue_db)),
            "issue_severities": ["重大", "重要", "一般"],
            "case_categories": list(set(c.get("category", "") for c in self.case_db))
        }
    
    def export_knowledge(self, knowledge_type: str = "all") -> Dict:
        """导出知识库"""
        data = {}
        
        if knowledge_type in ["all", "regulations"]:
            data["regulations"] = self.regulation_db
        
        if knowledge_type in ["all", "issues"]:
            data["issues"] = self.issue_db
        
        if knowledge_type in ["all", "cases"]:
            data["cases"] = self.case_db
        
        if knowledge_type in ["all"]:
            data["categories"] = self.get_all_categories()
        
        return data
