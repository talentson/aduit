"""
合同风险识别规则引擎

基于关键词匹配、正则表达式和语义分析识别合同风险
"""
import re
from app.core.logger import logger
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

from app.contract_risk.models import (
    RiskRule, RiskIndicator, RiskCategory, RiskLevel,
    ContractClause, ClauseType
)

# logger migrated to app.core.logger
@dataclass
class RuleMatch:
    """规则匹配结果"""
    rule: RiskRule
    matched_text: str
    position: int
    context: str
    confidence: float
    affected_clauses: List[str]


class ContractRiskRuleEngine:
    """合同风险识别规则引擎"""

    def __init__(self):
        self.rules: Dict[str, RiskRule] = {}
        self._initialize_default_rules()

    def _initialize_default_rules(self):
        """初始化默认风险识别规则"""
        default_rules = [
            # 条款缺失风险规则
            RiskRule(
                rule_id="RULE_001",
                category=RiskCategory.CLAUSE_MISSING,
                name="缺少违约责任条款",
                description="合同中未明确约定违约责任，可能导致违约后无法追责",
                keywords=["违约", "违约金", "违约责任", "赔偿责任"],
                patterns=[],
                legal_basis=["《民法典》第五百七十七条", "《民法典》第五百七十八条"],
                severity=RiskLevel.HIGH,
                suggestion_template="建议增加明确的违约责任条款，约定违约金计算方式或具体金额",
                priority=1
            ),
            RiskRule(
                rule_id="RULE_002",
                category=RiskCategory.CLAUSE_MISSING,
                name="缺少争议解决条款",
                description="合同中未约定争议解决方式，可能导致纠纷处理困难",
                keywords=["争议", "纠纷", "仲裁", "诉讼", "管辖"],
                patterns=[],
                legal_basis=["《民事诉讼法》第三十四条", "《仲裁法》第十六条"],
                severity=RiskLevel.MEDIUM,
                suggestion_template="建议增加争议解决条款，明确约定仲裁或诉讼方式及管辖法院",
                priority=2
            ),
            RiskRule(
                rule_id="RULE_003",
                category=RiskCategory.CLAUSE_MISSING,
                name="缺少保密条款",
                description="涉及商业秘密或敏感信息的合同未约定保密义务",
                keywords=["保密", "商业秘密", "机密", "保密义务", "保密期限"],
                patterns=[],
                legal_basis=["《反不正当竞争法》第九条", "《民法典》第五百零一条"],
                severity=RiskLevel.MEDIUM,
                suggestion_template="建议增加保密条款，明确保密信息范围、保密期限和违约责任",
                priority=2
            ),

            # 条款模糊风险规则
            RiskRule(
                rule_id="RULE_004",
                category=RiskCategory.CLAUSE_VAGUE,
                name="质量标准不明确",
                description="质量条款使用模糊表述，缺乏具体可执行的标准",
                keywords=["质量", "品质", "标准"],
                patterns=[
                    r"质量.{0,10}(良好|优良|合格|满意|合适|适当)",
                    r"品质.{0,10}(良好|优良|合格|满意|合适|适当)",
                ],
                legal_basis=["《民法典》第五百一十条", "《产品质量法》第二十六条"],
                severity=RiskLevel.MEDIUM,
                suggestion_template="建议明确约定具体的质量标准、检验方法和验收标准",
                priority=2
            ),
            RiskRule(
                rule_id="RULE_005",
                category=RiskCategory.CLAUSE_VAGUE,
                name="交付时间不明确",
                description="交付时间约定不具体，可能导致履行期限争议",
                keywords=["交付", "交货", "提供", "完成"],
                patterns=[
                    r"(交付|交货|提供|完成).{0,10}(及时|尽快|适当时候|方便时)",
                    r"(交付|交货|提供|完成).{0,10}(合理期限内|合理时间内)",
                ],
                legal_basis=["《民法典》第五百一十条", "《民法典》第五百一十一条"],
                severity=RiskLevel.HIGH,
                suggestion_template="建议明确约定具体的交付时间或期限，避免使用模糊表述",
                priority=1
            ),
            RiskRule(
                rule_id="RULE_006",
                category=RiskCategory.CLAUSE_VAGUE,
                name="价格条款不明确",
                description="价格约定不清晰，可能导致结算争议",
                keywords=["价格", "价款", "费用", "金额"],
                patterns=[
                    r"(价格|价款|费用).{0,10}(合理|适当|协商|面议)",
                    r"(价格|价款|费用).{0,10}(按市场价|按行情)",
                ],
                legal_basis=["《民法典》第五百一十条"],
                severity=RiskLevel.HIGH,
                suggestion_template="建议明确约定具体价格或价格计算方式",
                priority=1
            ),

            # 支付条款风险规则
            RiskRule(
                rule_id="RULE_007",
                category=RiskCategory.PAYMENT_RISK,
                name="付款条件不对等",
                description="付款条款明显偏向一方，存在不公平风险",
                keywords=["付款", "支付", "结算"],
                patterns=[
                    r"付款.{0,20}(全部|全额|一次性)",
                    r"验收.{0,10}(合格|通过).{0,10}后.{0,10}付款",
                ],
                legal_basis=["《民法典》第四百九十六条", "《民法典》第四百九十七条"],
                severity=RiskLevel.MEDIUM,
                suggestion_template="建议设置合理的付款节点和比例，平衡双方风险",
                priority=2
            ),
            RiskRule(
                rule_id="RULE_008",
                category=RiskCategory.PAYMENT_RISK,
                name="缺少付款期限约定",
                description="未明确约定付款期限，可能导致付款拖延",
                keywords=["付款", "支付", "结算"],
                patterns=[],
                legal_basis=["《民法典》第五百一十条"],
                severity=RiskLevel.MEDIUM,
                suggestion_template="建议明确约定付款期限和逾期付款的违约责任",
                priority=2
            ),

            # 违约责任风险规则
            RiskRule(
                rule_id="RULE_009",
                category=RiskCategory.BREACH_RISK,
                name="违约金约定过高",
                description="违约金约定超过合理范围，可能被法院调整",
                keywords=["违约金"],
                patterns=[
                    r"违约金.{0,10}(\d+%|\d+万|\d+元)",
                ],
                legal_basis=["《民法典》第五百八十五条"],
                severity=RiskLevel.MEDIUM,
                suggestion_template="建议违约金约定不超过实际损失的30%，避免被法院调整",
                priority=2
            ),
            RiskRule(
                rule_id="RULE_010",
                category=RiskCategory.BREACH_RISK,
                name="违约责任不对等",
                description="违约责任约定明显不对等，存在显失公平风险",
                keywords=["违约", "责任"],
                patterns=[],
                legal_basis=["《民法典》第四百九十六条", "《民法典》第四百九十七条"],
                severity=RiskLevel.HIGH,
                suggestion_template="建议平衡双方违约责任，避免显失公平",
                priority=1
            ),

            # 条款冲突风险规则
            RiskRule(
                rule_id="RULE_011",
                category=RiskCategory.CLAUSE_CONFLICT,
                name="条款内容冲突",
                description="合同条款之间存在矛盾或冲突",
                keywords=[],
                patterns=[],
                legal_basis=["《民法典》第四百六十六条"],
                severity=RiskLevel.HIGH,
                suggestion_template="建议审查并修正冲突条款，确保合同内容一致",
                priority=1
            ),

            # 合规性风险规则
            RiskRule(
                rule_id="RULE_012",
                category=RiskCategory.COMPLIANCE_RISK,
                name="违反强制性规定",
                description="合同条款可能违反法律强制性规定",
                keywords=[],
                patterns=[
                    r"免除.{0,10}(人身伤害|故意|重大过失)",
                    r"排除.{0,10}(主要责任|法定责任)",
                ],
                legal_basis=["《民法典》第一百五十三条", "《民法典》第四百九十七条"],
                severity=RiskLevel.HIGH,
                suggestion_template="建议删除或修改违反强制性规定的条款",
                priority=1
            ),

            # 知识产权风险规则
            RiskRule(
                rule_id="RULE_013",
                category=RiskCategory.INTELLECTUAL_PROPERTY,
                name="知识产权归属不明",
                description="涉及知识产权的合同未明确约定权属",
                keywords=["知识产权", "专利", "著作权", "商标", "技术成果"],
                patterns=[],
                legal_basis=["《专利法》第六条", "《著作权法》第十七条"],
                severity=RiskLevel.HIGH,
                suggestion_template="建议明确约定知识产权的归属、使用和转让条件",
                priority=1
            ),

            # 终止解除风险规则
            RiskRule(
                rule_id="RULE_014",
                category=RiskCategory.TERMINATION_RISK,
                name="解除条件不明确",
                description="合同解除条件约定不清晰，可能导致解除争议",
                keywords=["解除", "终止", "撤销"],
                patterns=[],
                legal_basis=["《民法典》第五百六十二条", "《民法典》第五百六十三条"],
                severity=RiskLevel.MEDIUM,
                suggestion_template="建议明确约定合同解除的条件、程序和后果",
                priority=2
            ),

            # 责任限制风险规则
            RiskRule(
                rule_id="RULE_015",
                category=RiskCategory.LIABILITY_UNCLEAR,
                name="责任限制条款",
                description="存在限制或免除责任的条款",
                keywords=["责任", "赔偿", "损失"],
                patterns=[
                    r"(不承担|免除|限制).{0,10}(责任|赔偿|损失)",
                    r"责任.{0,10}(限于|不超过|最高)",
                ],
                legal_basis=["《民法典》第四百九十七条", "《民法典》第五百零六条"],
                severity=RiskLevel.HIGH,
                suggestion_template="建议审查责任限制条款的合法性，避免无效条款",
                priority=1
            ),
        ]

        for rule in default_rules:
            self.rules[rule.rule_id] = rule

    def add_rule(self, rule: RiskRule):
        """添加自定义规则"""
        self.rules[rule.rule_id] = rule
        logger.info(f"Added rule: {rule.rule_id} - {rule.name}")

    def remove_rule(self, rule_id: str) -> bool:
        """移除规则"""
        if rule_id in self.rules:
            del self.rules[rule_id]
            logger.info(f"Removed rule: {rule_id}")
            return True
        return False

    def match_keywords(
        self,
        text: str,
        keywords: List[str],
        context_window: int = 100
    ) -> List[Tuple[str, int, str]]:
        """关键词匹配"""
        matches = []
        text_lower = text.lower()

        for keyword in keywords:
            keyword_lower = keyword.lower()
            start = 0
            while True:
                pos = text_lower.find(keyword_lower, start)
                if pos == -1:
                    break

                # 提取上下文
                context_start = max(0, pos - context_window)
                context_end = min(len(text), pos + len(keyword) + context_window)
                context = text[context_start:context_end]

                matches.append((keyword, pos, context))
                start = pos + 1

        return matches

    def match_patterns(
        self,
        text: str,
        patterns: List[str],
        context_window: int = 100
    ) -> List[Tuple[str, int, str]]:
        """正则表达式匹配"""
        matches = []

        for pattern in patterns:
            try:
                for match in re.finditer(pattern, text, re.IGNORECASE):
                    matched_text = match.group()
                    pos = match.start()

                    # 提取上下文
                    context_start = max(0, pos - context_window)
                    context_end = min(len(text), pos + len(matched_text) + context_window)
                    context = text[context_start:context_end]

                    matches.append((matched_text, pos, context))
            except re.error as e:
                logger.error(f"Invalid pattern {pattern}: {e}")

        return matches

    def check_clause_missing(
        self,
        text: str,
        clauses: List[ContractClause],
        rule: RiskRule
    ) -> Optional[RuleMatch]:
        """检查条款缺失"""
        # 检查关键词是否存在
        keyword_matches = self.match_keywords(text, rule.keywords)

        if not keyword_matches:
            # 关键词不存在，说明条款缺失
            return RuleMatch(
                rule=rule,
                matched_text="",
                position=-1,
                context="",
                confidence=0.9,
                affected_clauses=[]
            )

        return None

    def analyze_contract(
        self,
        text: str,
        clauses: List[ContractClause]
    ) -> List[RuleMatch]:
        """分析合同文本，识别风险"""
        matches = []

        for rule in self.rules.values():
            if not rule.enabled:
                continue

            # 条款缺失检查
            if rule.category == RiskCategory.CLAUSE_MISSING:
                missing_match = self.check_clause_missing(text, clauses, rule)
                if missing_match:
                    matches.append(missing_match)
                    continue

            # 关键词匹配
            keyword_matches = self.match_keywords(text, rule.keywords)
            if keyword_matches:
                for keyword, pos, context in keyword_matches:
                    affected = [
                        c.clause_id for c in clauses
                        if keyword in c.content
                    ]
                    matches.append(RuleMatch(
                        rule=rule,
                        matched_text=keyword,
                        position=pos,
                        context=context,
                        confidence=0.7,
                        affected_clauses=affected
                    ))

            # 正则表达式匹配
            pattern_matches = self.match_patterns(text, rule.patterns)
            if pattern_matches:
                for matched_text, pos, context in pattern_matches:
                    affected = [
                        c.clause_id for c in clauses
                        if matched_text in c.content
                    ]
                    matches.append(RuleMatch(
                        rule=rule,
                        matched_text=matched_text,
                        position=pos,
                        context=context,
                        confidence=0.85,
                        affected_clauses=affected
                    ))

        return matches

    def generate_risk_indicators(
        self,
        matches: List[RuleMatch]
    ) -> List[RiskIndicator]:
        """根据匹配结果生成风险指标"""
        indicators = []
        indicator_id = 1

        # 按规则分组
        rule_matches: Dict[str, List[RuleMatch]] = {}
        for match in matches:
            rule_id = match.rule.rule_id
            if rule_id not in rule_matches:
                rule_matches[rule_id] = []
            rule_matches[rule_id].append(match)

        # 生成风险指标
        for rule_id, rule_match_list in rule_matches.items():
            rule = rule_match_list[0].rule

            # 计算置信度
            max_confidence = max(m.confidence for m in rule_match_list)

            # 合并受影响条款
            affected_clauses = []
            for m in rule_match_list:
                affected_clauses.extend(m.affected_clauses)
            affected_clauses = list(set(affected_clauses))

            # 合并上下文
            contexts = [m.context for m in rule_match_list if m.context]
            context = "\n".join(contexts[:3]) if contexts else ""

            indicator = RiskIndicator(
                indicator_id=f"IND_{indicator_id:03d}",
                category=rule.category,
                description=rule.description,
                severity=rule.severity,
                affected_clauses=affected_clauses,
                legal_basis=rule.legal_basis,
                suggestion=rule.suggestion_template,
                confidence=max_confidence,
                context=context
            )

            indicators.append(indicator)
            indicator_id += 1

        return indicators

    def get_rules_by_category(self, category: RiskCategory) -> List[RiskRule]:
        """获取指定类别的规则"""
        return [
            rule for rule in self.rules.values()
            if rule.category == category
        ]

    def get_rules_by_severity(self, severity: RiskLevel) -> List[RiskRule]:
        """获取指定严重程度的规则"""
        return [
            rule for rule in self.rules.values()
            if rule.severity == severity
        ]
