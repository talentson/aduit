from typing import Dict, List, Any
from app.services.interfaces.audit_analyzer import AuditAnalyzerInterface
from app.services.legacy_audit import OptimizedAuditAnalyzer


class AuditAnalyzerService(AuditAnalyzerInterface):
    """审计分析器服务实现"""

    def __init__(self):
        self.analyzer = OptimizedAuditAnalyzer()

    def analyze(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """分析数据并返回审计问题"""
        project_name = data.get('project_name', 'Unknown Project')
        audit_target = data.get('audit_target', 'Unknown Target')
        audit_period = data.get('audit_period', 'Unknown Period')
        parsed_data = data.get('parsed_data', {})
        
        result = self.analyzer.analyze(parsed_data, project_name, audit_target, audit_period)
        return result.get('issues', [])

    def extract_key_info(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """提取关键信息"""
        from app.services._legacy_audit.analyzer import EvidenceExtractor
        
        extractor = EvidenceExtractor()
        text = data.get('text', '')
        
        key_info = {
            'amounts': extractor.extract_amounts(text),
            'dates': extractor.extract_dates(text)
        }
        
        return key_info

    def match_rules(self, extracted_info: Dict[str, Any]) -> List[Dict[str, Any]]:
        """匹配规则库"""
        from app.services._legacy_audit.analyzer import RuleMatcher, AuditRule
        
        # 初始化规则
        rules = [
            AuditRule(
                id="R001",
                category="财务违规",
                keywords=["虚列支出", "套取资金", "虚报冒领"],
                severity="重大",
                regulations=["《财政违法行为处罚处分条例》第六条"],
                suggestion="追回违规资金"
            ),
            AuditRule(
                id="R002",
                category="预算管理",
                keywords=["超预算", "无预算", "预算调整未经批准"],
                severity="重要",
                regulations=["《预算法》第五十七条"],
                suggestion="规范预算编制和调整程序"
            )
        ]
        
        matcher = RuleMatcher(rules)
        text = extracted_info.get('text', '')
        
        matches = matcher.match_keywords(text)
        result = []
        for rule, keywords in matches:
            result.append({
                'rule_id': rule.id,
                'category': rule.category,
                'keywords': keywords,
                'severity': rule.severity,
                'regulations': rule.regulations,
                'suggestion': rule.suggestion
            })
        
        return result