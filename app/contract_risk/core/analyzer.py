"""
合同风险分析核心服务

整合规则引擎和语义分析，提供完整的合同风险分析能力
"""
from app.core.logger import logger
import uuid
from datetime import datetime
from typing import List, Dict, Optional, Any

from app.contract_risk.models import (
    ContractDocument, ContractMetadata, ContractClause,
    RiskAssessment, RiskIndicator, RiskLevel, RiskCategory,
    RiskAnalysisReport, BatchAnalysisResult
)
from app.contract_risk.core.rule_engine import (
    ContractRiskRuleEngine, RuleMatch
)
from app.contract_risk.core.semantic_analyzer import (
    ContractSemanticAnalyzer
)

# logger migrated to app.core.logger
class ContractRiskAnalyzer:
    """合同风险分析器"""

    # 风险权重配置
    RISK_WEIGHTS = {
        RiskLevel.HIGH: 1.0,
        RiskLevel.MEDIUM: 0.6,
        RiskLevel.LOW: 0.3,
        RiskLevel.NONE: 0.0
    }

    # 类别权重配置
    CATEGORY_WEIGHTS = {
        RiskCategory.CLAUSE_MISSING: 0.9,
        RiskCategory.CLAUSE_ILLEGAL: 1.0,
        RiskCategory.CLAUSE_CONFLICT: 0.9,
        RiskCategory.CLAUSE_UNFAIR: 0.8,
        RiskCategory.BREACH_RISK: 0.8,
        RiskCategory.PAYMENT_RISK: 0.7,
        RiskCategory.CLAUSE_VAGUE: 0.6,
        RiskCategory.LIABILITY_UNCLEAR: 0.7,
        RiskCategory.DISPUTE_RISK: 0.6,
        RiskCategory.INTELLECTUAL_PROPERTY: 0.7,
        RiskCategory.CONFIDENTIALITY: 0.5,
        RiskCategory.TERMINATION_RISK: 0.6,
        RiskCategory.WARRANTY_RISK: 0.5,
        RiskCategory.COMPLIANCE_RISK: 0.8,
    }

    def __init__(self, llm_client: Optional[Any] = None):
        """
        初始化合同风险分析器

        Args:
            llm_client: 大语言模型客户端
        """
        self.rule_engine = ContractRiskRuleEngine()
        self.semantic_analyzer = ContractSemanticAnalyzer(llm_client)

    def analyze_contract(
        self,
        contract: ContractDocument,
        enable_semantic_analysis: bool = True,
        enable_llm_analysis: bool = False
    ) -> RiskAnalysisReport:
        """
        分析合同风险

        Args:
            contract: 合同文档
            enable_semantic_analysis: 是否启用语义分析
            enable_llm_analysis: 是否启用LLM分析

        Returns:
            风险分析报告
        """
        logger.info(f"Starting risk analysis for contract: {contract.metadata.contract_id}")

        # 规则引擎分析
        rule_matches = self.rule_engine.analyze_contract(
            contract.full_text,
            contract.clauses
        )
        rule_indicators = self.rule_engine.generate_risk_indicators(rule_matches)

        all_indicators = list(rule_indicators)

        # 语义分析
        if enable_semantic_analysis:
            semantic_indicators = self.semantic_analyzer.analyze_semantic_risks(contract)
            completeness_indicators = self.semantic_analyzer.analyze_clause_completeness(contract)
            all_indicators.extend(semantic_indicators)
            all_indicators.extend(completeness_indicators)

        # LLM分析
        if enable_llm_analysis and self.semantic_analyzer.llm_client:
            llm_results = self.semantic_analyzer.analyze_with_llm(
                contract.full_text,
                "risk"
            )
            if "risks" in llm_results:
                for idx, risk in enumerate(llm_results["risks"]):
                    try:
                        indicator = RiskIndicator(
                            indicator_id=f"LLM_{idx+1:03d}",
                            category=RiskCategory(risk.get("category", "条款缺失风险")),
                            description=risk.get("description", ""),
                            severity=RiskLevel(risk.get("severity", "中风险")),
                            affected_clauses=[],
                            legal_basis=risk.get("legal_basis", []),
                            suggestion=risk.get("suggestion", ""),
                            confidence=risk.get("confidence", 0.7),
                            context=""
                        )
                        all_indicators.append(indicator)
                    except Exception as e:
                        logger.error(f"Failed to parse LLM result: {e}")

        # 去重和合并
        unique_indicators = self._deduplicate_indicators(all_indicators)

        # 计算风险评分
        risk_score = self._calculate_risk_score(unique_indicators)
        risk_level = self._score_to_level(risk_score)

        # 生成报告
        report = self._generate_report(
            contract,
            unique_indicators,
            risk_score,
            risk_level
        )

        logger.info(f"Risk analysis completed. Risk level: {risk_level}, Score: {risk_score}")

        return report

    def _deduplicate_indicators(
        self,
        indicators: List[RiskIndicator]
    ) -> List[RiskIndicator]:
        """去重和合并风险指标"""
        # 按类别分组
        category_indicators: Dict[str, List[RiskIndicator]] = {}
        for indicator in indicators:
            category = indicator.category.value
            if category not in category_indicators:
                category_indicators[category] = []
            category_indicators[category].append(indicator)

        # 每个类别保留置信度最高的
        unique_indicators = []
        for category, inds in category_indicators.items():
            # 按置信度排序
            sorted_inds = sorted(inds, key=lambda x: x.confidence, reverse=True)
            # 保留前3个
            unique_indicators.extend(sorted_inds[:3])

        return unique_indicators

    def _calculate_risk_score(
        self,
        indicators: List[RiskIndicator]
    ) -> float:
        """计算综合风险评分"""
        if not indicators:
            return 0.0

        total_score = 0.0
        max_score = 0.0

        for indicator in indicators:
            # 基础分数
            base_score = self.RISK_WEIGHTS[indicator.severity]

            # 类别权重
            category_weight = self.CATEGORY_WEIGHTS.get(indicator.category, 0.5)

            # 置信度
            confidence = indicator.confidence

            # 综合分数
            indicator_score = base_score * category_weight * confidence
            total_score += indicator_score
            max_score = max(max_score, indicator_score)

        # 综合评分 = 加权平均 + 最大风险贡献
        final_score = (total_score / len(indicators) + max_score) / 2

        return min(final_score, 1.0)

    def _score_to_level(self, score: float) -> RiskLevel:
        """分数转风险等级"""
        if score >= 0.7:
            return RiskLevel.HIGH
        elif score >= 0.4:
            return RiskLevel.MEDIUM
        elif score > 0:
            return RiskLevel.LOW
        else:
            return RiskLevel.NONE

    def _generate_report(
        self,
        contract: ContractDocument,
        indicators: List[RiskIndicator],
        risk_score: float,
        risk_level: RiskLevel
    ) -> RiskAnalysisReport:
        """生成风险分析报告"""
        # 风险分布
        risk_distribution: Dict[RiskLevel, int] = {
            RiskLevel.HIGH: 0,
            RiskLevel.MEDIUM: 0,
            RiskLevel.LOW: 0,
            RiskLevel.NONE: 0
        }
        for indicator in indicators:
            risk_distribution[indicator.severity] += 1

        # 关键发现
        key_findings = []
        high_risks = [i for i in indicators if i.severity == RiskLevel.HIGH]
        for indicator in high_risks[:5]:
            key_findings.append(f"【高风险】{indicator.description}")

        # 建议
        recommendations = []
        seen_suggestions = set()
        for indicator in indicators:
            if indicator.suggestion and indicator.suggestion not in seen_suggestions:
                recommendations.append(indicator.suggestion)
                seen_suggestions.add(indicator.suggestion)

        # 法律依据
        legal_references = []
        for indicator in indicators:
            legal_references.extend(indicator.legal_basis)
        legal_references = list(set(legal_references))

        # 详细分析
        detailed_analysis = {
            "total_indicators": len(indicators),
            "category_distribution": {
                cat.value: len([i for i in indicators if i.category == cat])
                for cat in RiskCategory
            },
            "top_risks": [
                {
                    "category": i.category.value,
                    "description": i.description,
                    "severity": i.severity.value,
                    "confidence": i.confidence
                }
                for i in sorted(indicators, key=lambda x: x.confidence, reverse=True)[:10]
            ]
        }

        report = RiskAnalysisReport(
            report_id=str(uuid.uuid4()),
            contract_id=contract.metadata.contract_id,
            contract_name=contract.metadata.contract_name,
            analysis_time=datetime.now(),
            risk_level=risk_level,
            risk_score=risk_score,
            risk_distribution=risk_distribution,
            risk_indicators=indicators,
            key_findings=key_findings,
            recommendations=recommendations,
            legal_references=legal_references,
            detailed_analysis=detailed_analysis,
            status="completed"
        )

        return report

    def batch_analyze(
        self,
        contracts: List[ContractDocument],
        enable_semantic_analysis: bool = True,
        enable_llm_analysis: bool = False
    ) -> BatchAnalysisResult:
        """
        批量分析合同

        Args:
            contracts: 合同文档列表
            enable_semantic_analysis: 是否启用语义分析
            enable_llm_analysis: 是否启用LLM分析

        Returns:
            批量分析结果
        """
        import time
        start_time = time.time()

        results = []
        failed_count = 0

        for contract in contracts:
            try:
                report = self.analyze_contract(
                    contract,
                    enable_semantic_analysis,
                    enable_llm_analysis
                )
                results.append(report)
            except Exception as e:
                logger.error(f"Failed to analyze contract {contract.metadata.contract_id}: {e}")
                failed_count += 1

        analysis_time = time.time() - start_time

        # 汇总统计
        risk_distribution = {
            RiskLevel.HIGH: 0,
            RiskLevel.MEDIUM: 0,
            RiskLevel.LOW: 0,
            RiskLevel.NONE: 0
        }
        for report in results:
            risk_distribution[report.risk_level] += 1

        summary = {
            "total_contracts": len(contracts),
            "analyzed_contracts": len(results),
            "failed_contracts": failed_count,
            "analysis_time": analysis_time,
            "risk_distribution": {k.value: v for k, v in risk_distribution.items()},
            "average_risk_score": sum(r.risk_score for r in results) / len(results) if results else 0
        }

        batch_result = BatchAnalysisResult(
            batch_id=str(uuid.uuid4()),
            total_contracts=len(contracts),
            analyzed_contracts=len(results),
            failed_contracts=failed_count,
            analysis_time=analysis_time,
            results=results,
            summary=summary,
            status="completed"
        )

        return batch_result

    def get_risk_summary(
        self,
        report: RiskAnalysisReport
    ) -> Dict[str, Any]:
        """获取风险摘要"""
        return {
            "contract_id": report.contract_id,
            "contract_name": report.contract_name,
            "risk_level": report.risk_level.value,
            "risk_score": report.risk_score,
            "total_risks": len(report.risk_indicators),
            "high_risks": report.risk_distribution.get(RiskLevel.HIGH, 0),
            "medium_risks": report.risk_distribution.get(RiskLevel.MEDIUM, 0),
            "low_risks": report.risk_distribution.get(RiskLevel.LOW, 0),
            "key_findings": report.key_findings[:3],
            "top_recommendations": report.recommendations[:3]
        }
