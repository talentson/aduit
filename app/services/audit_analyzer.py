import re
from typing import List, Dict, Any
from datetime import datetime
import uuid

class AuditAnalyzer:
    """审计问题分析引擎 - 根据规则自动查找审计问题"""
    
    def __init__(self):
        self.issue_rules = self._init_rules()
    
    def _init_rules(self) -> List[Dict]:
        """初始化审计规则库"""
        return [
            {
                "id": "R001",
                "category": "财务违规",
                "keywords": ["虚列支出", "套取资金", "虚报冒领", "骗取财政"],
                "severity": "重大",
                "regulations": ["《财政违法行为处罚处分条例》第六条"],
                "suggestion": "追回违规资金，依法依规处理"
            },
            {
                "id": "R002",
                "category": "预算管理",
                "keywords": ["超预算", "无预算", "预算调整未经批准"],
                "severity": "重要",
                "regulations": ["《预算法》第五十七条", "《部门预算管理暂行办法》"],
                "suggestion": "规范预算编制和调整程序"
            },
            {
                "id": "R003",
                "category": "资产管理",
                "keywords": ["资产闲置", "资产流失", "未入账", "账实不符"],
                "severity": "重要",
                "regulations": ["《行政事业单位国有资产管理条例》"],
                "suggestion": "加强资产管理，确保账实相符"
            },
            {
                "id": "R004",
                "category": "采购违规",
                "keywords": ["未招标", "围标", "串标", "拆分项目规避招标"],
                "severity": "重大",
                "regulations": ["《政府采购法》第七条", "《招标投标法》第三条"],
                "suggestion": "严格执行招标投标程序"
            },
            {
                "id": "R005",
                "category": "违反八项规定",
                "keywords": ["违规发放津补贴", "违规吃喝", "公款旅游", "超标接待"],
                "severity": "重大",
                "regulations": ["《中央八项规定精神及实施细则》"],
                "suggestion": "清退违规费用，追究相关责任"
            },
            {
                "id": "R006",
                "category": "财务管理",
                "keywords": ["白条入账", "现金管理不规范", "公款私存", "挪用公款"],
                "severity": "重要",
                "regulations": ["《现金管理暂行条例》", "《会计法》第十四条"],
                "suggestion": "规范财务收支和现金管理"
            },
            {
                "id": "R007",
                "category": "收入管理",
                "keywords": ["截留收入", "坐收坐支", "私设小金库", "隐瞒收入"],
                "severity": "重大",
                "regulations": ["《财政违法行为处罚处分条例》第四条"],
                "suggestion": "追缴隐瞒收入，规范收入收缴"
            },
            {
                "id": "R008",
                "category": "合同管理",
                "keywords": ["合同未签订", "先施工后招标", "合同变更未经批准"],
                "severity": "一般",
                "regulations": ["《合同法》第十条", "《政府采购法》第四十六条"],
                "suggestion": "规范合同签订和变更程序"
            }
        ]
    
    def analyze(self, parsed_data: Dict[str, Any], project_name: str, 
                audit_target: str, audit_period: str) -> List[Dict]:
        """分析审计资料，查找问题"""
        issues = []
        all_text = self._extract_all_text(parsed_data)
        
        for rule in self.issue_rules:
            matches = self._check_rule(all_text, rule)
            if matches:
                for match in matches:
                    issue = {
                        "issue_id": f"{rule['id']}-{uuid.uuid4().hex[:6]}",
                        "category": rule["category"],
                        "description": match["description"],
                        "severity": rule["severity"],
                        "evidence": match["evidence"],
                        "regulations": rule["regulations"],
                        "suggestion": rule["suggestion"],
                        "match_score": match["score"]
                    }
                    issues.append(issue)
        
        issues.sort(key=lambda x: (
            0 if x["severity"] == "重大" else 1 if x["severity"] == "重要" else 2
        ), reverse=True)
        
        return issues
    
    def _extract_all_text(self, parsed_data: Dict) -> str:
        """提取所有文本内容"""
        texts = []
        
        for doc in parsed_data.get("documents", []):
            texts.append(doc.get("text", ""))
        
        for txt in parsed_data.get("texts", []):
            if isinstance(txt, dict):
                texts.append(txt.get("text", ""))
            else:
                texts.append(str(txt))
        
        return "\n".join(texts)
    
    def _check_rule(self, text: str, rule: Dict) -> List[Dict]:
        """检查规则匹配"""
        matches = []
        text_lower = text.lower()
        
        for keyword in rule["keywords"]:
            if keyword.lower() in text_lower:
                matches.append({
                    "description": f"发现关键词：{keyword}",
                    "evidence": [f"文本中包含'{keyword}'"],
                    "score": 1.0
                })
        
        return matches
    
    def analyze_financial_data(self, financial_data: Dict) -> List[Dict]:
        """分析财务数据，查找异常"""
        issues = []
        
        for key, value in financial_data.items():
            if isinstance(value, (int, float)) and value < 0:
                issues.append({
                    "category": "财务数据异常",
                    "description": f"{key} 出现负值: {value}",
                    "severity": "重要"
                })
        
        return issues
