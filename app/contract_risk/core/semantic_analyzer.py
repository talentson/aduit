"""
合同风险AI语义分析服务

利用大语言模型进行深度语义理解和风险识别
"""
from app.core.logger import logger
import json
import re
from typing import List, Dict, Optional, Any
from dataclasses import dataclass

from app.contract_risk.models import (
    RiskIndicator, RiskCategory, RiskLevel, ContractClause,
    ContractDocument, RiskAssessment, ClauseType
)

# logger migrated to app.core.logger
@dataclass
class SemanticAnalysisResult:
    """语义分析结果"""
    category: RiskCategory
    description: str
    severity: RiskLevel
    confidence: float
    evidence: List[str]
    legal_basis: List[str]
    suggestion: str


class ContractSemanticAnalyzer:
    """合同语义分析器"""

    # AI分析提示词模板
    RISK_ANALYSIS_PROMPT = """你是一位专业的合同风险分析专家。请分析以下合同文本，识别潜在的法律风险。

合同文本：
{contract_text}

请从以下维度分析合同风险：
1. 条款缺失风险：关键条款是否缺失
2. 条款模糊风险：条款表述是否清晰明确
3. 条款冲突风险：条款之间是否存在矛盾
4. 违法违规风险：是否违反法律法规
5. 不公平条款风险：是否存在显失公平的条款
6. 支付条款风险：支付条款是否合理
7. 违约责任风险：违约责任是否明确合理
8. 争议解决风险：争议解决机制是否完善

请以JSON格式返回分析结果，格式如下：
{{
    "risks": [
        {{
            "category": "风险类别",
            "description": "风险描述",
            "severity": "风险等级（高风险/中风险/低风险）",
            "confidence": 0.8,
            "evidence": ["证据1", "证据2"],
            "legal_basis": ["法律依据1", "法律依据2"],
            "suggestion": "修改建议"
        }}
    ]
}}
"""

    CLAUSE_ANALYSIS_PROMPT = """你是一位合同条款分析专家。请分析以下合同条款的完整性和合理性。

合同文本：
{contract_text}

已识别的条款：
{clauses_text}

请分析：
1. 是否存在缺失的重要条款
2. 现有条款是否完整
3. 条款之间是否协调一致
4. 是否存在不利于某方的不公平条款

请以JSON格式返回分析结果。
"""

    LEGAL_COMPLIANCE_PROMPT = """你是一位法律合规专家。请审查以下合同是否符合相关法律法规。

合同文本：
{contract_text}

请重点审查：
1. 是否违反《民法典》相关规定
2. 是否违反《合同法》相关规定
3. 是否违反行业监管规定
4. 是否存在无效条款

请以JSON格式返回合规审查结果。
"""

    def __init__(self, llm_client: Optional[Any] = None):
        """
        初始化语义分析器

        Args:
            llm_client: 大语言模型客户端
        """
        self.llm_client = llm_client
        self._initialize_patterns()

    def _initialize_patterns(self):
        """初始化语义分析模式"""
        # 不公平条款模式
        self.unfair_patterns = [
            r"甲方.{0,20}(有权|可以|有权要求).{0,20}乙方.{0,20}(不得|无权|必须)",
            r"乙方.{0,20}(承担|负责).{0,20}全部.{0,20}(责任|损失|费用)",
            r"(最终解释权).{0,20}(甲方|乙方)",
        ]

        # 模糊表述模式
        self.vague_patterns = [
            r"(合理|适当|及时|尽快|相应|一定)",
            r"(视情况|根据情况|协商确定)",
            r"(其他|等相关|等相应)",
        ]

        # 违法条款模式
        self.illegal_patterns = [
            r"(免除|减轻).{0,20}(人身伤害|故意|重大过失|造成对方损失)",
            r"(排除|限制).{0,20}(主要权利|法定权利)",
            r"(加重).{0,20}(责任|义务).{0,20}(超出|违反)",
        ]

    def analyze_with_llm(
        self,
        contract_text: str,
        analysis_type: str = "risk"
    ) -> Dict[str, Any]:
        """
        使用大语言模型进行分析

        Args:
            contract_text: 合同文本
            analysis_type: 分析类型 (risk/clause/compliance)

        Returns:
            分析结果字典
        """
        if not self.llm_client:
            logger.warning("LLM client not available, using rule-based analysis")
            return {"risks": []}

        try:
            # 选择提示词模板
            if analysis_type == "risk":
                prompt = self.RISK_ANALYSIS_PROMPT.format(contract_text=contract_text[:3000])
            elif analysis_type == "clause":
                prompt = self.CLAUSE_ANALYSIS_PROMPT.format(
                    contract_text=contract_text[:3000],
                    clauses_text=""
                )
            elif analysis_type == "compliance":
                prompt = self.LEGAL_COMPLIANCE_PROMPT.format(contract_text=contract_text[:3000])
            else:
                prompt = self.RISK_ANALYSIS_PROMPT.format(contract_text=contract_text[:3000])

            # 调用LLM
            response = self.llm_client.generate(prompt)

            # 解析结果
            if isinstance(response, str):
                # 尝试提取JSON
                json_match = re.search(r'\{[\s\S]*\}', response)
                if json_match:
                    result = json.loads(json_match.group())
                    return result

            return {"risks": []}

        except Exception as e:
            logger.error(f"LLM analysis failed: {e}")
            return {"risks": []}

    def analyze_unfair_clauses(
        self,
        text: str,
        clauses: List[ContractClause]
    ) -> List[SemanticAnalysisResult]:
        """分析不公平条款"""
        results = []

        for pattern in self.unfair_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                matched_text = match.group()
                context_start = max(0, match.start() - 50)
                context_end = min(len(text), match.end() + 50)
                context = text[context_start:context_end]

                affected_clauses = [
                    c.clause_id for c in clauses
                    if matched_text in c.content
                ]

                results.append(SemanticAnalysisResult(
                    category=RiskCategory.CLAUSE_UNFAIR,
                    description=f"发现不公平条款：{matched_text}",
                    severity=RiskLevel.HIGH,
                    confidence=0.8,
                    evidence=[context],
                    legal_basis=["《民法典》第四百九十六条", "《民法典》第四百九十七条"],
                    suggestion="建议修改不公平条款，确保双方权利义务对等"
                ))

        return results

    def analyze_vague_expressions(
        self,
        text: str,
        clauses: List[ContractClause]
    ) -> List[SemanticAnalysisResult]:
        """分析模糊表述"""
        results = []

        for pattern in self.vague_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                matched_text = match.group()
                context_start = max(0, match.start() - 50)
                context_end = min(len(text), match.end() + 50)
                context = text[context_start:context_end]

                affected_clauses = [
                    c.clause_id for c in clauses
                    if matched_text in c.content
                ]

                results.append(SemanticAnalysisResult(
                    category=RiskCategory.CLAUSE_VAGUE,
                    description=f"发现模糊表述：{matched_text}",
                    severity=RiskLevel.MEDIUM,
                    confidence=0.7,
                    evidence=[context],
                    legal_basis=["《民法典》第五百一十条"],
                    suggestion="建议使用明确具体的表述，避免歧义"
                ))

        return results

    def analyze_illegal_clauses(
        self,
        text: str,
        clauses: List[ContractClause]
    ) -> List[SemanticAnalysisResult]:
        """分析违法条款"""
        results = []

        for pattern in self.illegal_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                matched_text = match.group()
                context_start = max(0, match.start() - 50)
                context_end = min(len(text), match.end() + 50)
                context = text[context_start:context_end]

                affected_clauses = [
                    c.clause_id for c in clauses
                    if matched_text in c.content
                ]

                results.append(SemanticAnalysisResult(
                    category=RiskCategory.CLAUSE_ILLEGAL,
                    description=f"发现可能违法的条款：{matched_text}",
                    severity=RiskLevel.HIGH,
                    confidence=0.85,
                    evidence=[context],
                    legal_basis=["《民法典》第一百五十三条", "《民法典》第四百九十七条"],
                    suggestion="建议删除或修改违法条款，确保合同有效"
                ))

        return results

    def analyze_semantic_risks(
        self,
        contract: ContractDocument
    ) -> List[RiskIndicator]:
        """
        综合语义分析

        Args:
            contract: 合同文档

        Returns:
            风险指标列表
        """
        all_results = []
        text = contract.full_text
        clauses = contract.clauses

        # 分析不公平条款
        unfair_results = self.analyze_unfair_clauses(text, clauses)
        all_results.extend(unfair_results)

        # 分析模糊表述
        vague_results = self.analyze_vague_expressions(text, clauses)
        all_results.extend(vague_results)

        # 分析违法条款
        illegal_results = self.analyze_illegal_clauses(text, clauses)
        all_results.extend(illegal_results)

        # 转换为风险指标
        indicators = []
        for idx, result in enumerate(all_results):
            indicator = RiskIndicator(
                indicator_id=f"SEM_{idx+1:03d}",
                category=result.category,
                description=result.description,
                severity=result.severity,
                affected_clauses=[],
                legal_basis=result.legal_basis,
                suggestion=result.suggestion,
                confidence=result.confidence,
                context=result.evidence[0] if result.evidence else ""
            )
            indicators.append(indicator)

        return indicators

    def analyze_clause_completeness(
        self,
        contract: ContractDocument
    ) -> List[RiskIndicator]:
        """分析条款完整性"""
        indicators = []

        # 定义关键条款类型
        key_clause_types = {
            ClauseType.PRICE: "价格/价款条款",
            ClauseType.PAYMENT: "支付/结算条款",
            ClauseType.DELIVERY: "交付/提供条款",
            ClauseType.QUALITY: "质量/标准条款",
            ClauseType.LIABILITY: "责任/赔偿条款",
            ClauseType.BREACH: "违约责任条款",
            ClauseType.DISPUTE: "争议解决条款",
        }

        # 检查关键条款是否存在
        existing_types = {c.clause_type for c in contract.clauses}

        for clause_type, type_name in key_clause_types.items():
            if clause_type not in existing_types:
                indicators.append(RiskIndicator(
                    indicator_id=f"COMP_{len(indicators)+1:03d}",
                    category=RiskCategory.CLAUSE_MISSING,
                    description=f"缺少{type_name}",
                    severity=RiskLevel.HIGH if clause_type in [
                        ClauseType.PRICE, ClauseType.PAYMENT, ClauseType.BREACH
                    ] else RiskLevel.MEDIUM,
                    affected_clauses=[],
                    legal_basis=["《民法典》第四百七十条"],
                    suggestion=f"建议增加{type_name}，明确双方权利义务",
                    confidence=0.9,
                    context=""
                ))

        return indicators
