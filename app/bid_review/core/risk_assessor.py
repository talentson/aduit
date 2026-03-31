from typing import List, Dict, Optional
from ..models import (
    RiskLevel, ComplianceReviewReport, CollusionDetectionReport,
    ReviewReport, ComplianceCheckResult, BidPairAnalysis, EvidenceLevel
)


class RiskAssessor:
    RISK_WEIGHTS = {
        "direct_evidence": 1.0,
        "indirect_evidence": 0.6,
        "auxiliary_evidence": 0.3,
        "critical_violation": 0.5
    }

    def assess_compliance_risk(self, report: ComplianceReviewReport) -> Dict[str, any]:
        if report.total_requirements == 0:
            return {"risk_level": RiskLevel.NONE, "risk_score": 0.0, "factors": []}

        risk_score = 0.0
        factors = []

        critical_violations = len(report.critical_violations)
        if critical_violations > 0:
            critical_risk = min(critical_violations * self.RISK_WEIGHTS["critical_violation"], 0.5)
            risk_score += critical_risk
            factors.append({
                "type": "critical_violations",
                "description": f"发现{critical_violations}项否决性条款违规",
                "contribution": critical_risk
            })

        non_compliant_count = report.compliance_stats.get("不符合", 0)
        if non_compliant_count > 0:
            non_compliant_risk = min(non_compliant_count * 0.05, 0.3)
            risk_score += non_compliant_risk
            factors.append({
                "type": "non_compliant",
                "description": f"发现{non_compliant_count}项不符合要求",
                "contribution": non_compliant_risk
            })

        partial_count = report.compliance_stats.get("部分符合", 0)
        if partial_count > 0:
            partial_risk = min(partial_count * 0.02, 0.2)
            risk_score += partial_risk
            factors.append({
                "type": "partial_compliance",
                "description": f"发现{partial_count}项部分符合",
                "contribution": partial_risk
            })

        risk_score = min(risk_score, 1.0)
        risk_level = self._score_to_level(risk_score)

        return {
            "risk_level": risk_level,
            "risk_score": risk_score,
            "factors": factors
        }

    def assess_collusion_risk(self, report: CollusionDetectionReport) -> Dict[str, any]:
        if report.total_pairs == 0:
            return {"risk_level": RiskLevel.NONE, "risk_score": 0.0, "factors": []}

        high_risk_pairs = report.risk_distribution.get(RiskLevel.HIGH, 0)
        medium_risk_pairs = report.risk_distribution.get(RiskLevel.MEDIUM, 0)
        low_risk_pairs = report.risk_distribution.get(RiskLevel.LOW, 0)

        risk_score = 0.0
        factors = []

        if high_risk_pairs > 0:
            high_risk_score = min(high_risk_pairs * 0.3, 0.6)
            risk_score += high_risk_score
            factors.append({
                "type": "high_risk_pairs",
                "description": f"存在{high_risk_pairs}对高风险投标",
                "contribution": high_risk_score
            })

        if medium_risk_pairs > 0:
            medium_risk_score = min(medium_risk_pairs * 0.1, 0.3)
            risk_score += medium_risk_score
            factors.append({
                "type": "medium_risk_pairs",
                "description": f"存在{medium_risk_pairs}对中风险投标",
                "contribution": medium_risk_score
            })

        total_direct_evidence = 0
        total_indirect_evidence = 0
        total_auxiliary_evidence = 0

        for pair in report.pair_analyses:
            for evidence in pair.evidences:
                if evidence.level == EvidenceLevel.DIRECT:
                    total_direct_evidence += 1
                elif evidence.level == EvidenceLevel.INDIRECT:
                    total_indirect_evidence += 1
                elif evidence.level == EvidenceLevel.AUXILIARY:
                    total_auxiliary_evidence += 1

        if total_direct_evidence > 0:
            direct_score = min(total_direct_evidence * self.RISK_WEIGHTS["direct_evidence"] * 0.1, 0.3)
            risk_score += direct_score
            factors.append({
                "type": "direct_evidence",
                "description": f"发现{total_direct_evidence}项一级证据",
                "contribution": direct_score
            })

        if total_indirect_evidence > 0:
            indirect_score = min(total_indirect_evidence * self.RISK_WEIGHTS["indirect_evidence"] * 0.05, 0.2)
            risk_score += indirect_score
            factors.append({
                "type": "indirect_evidence",
                "description": f"发现{total_indirect_evidence}项二级证据",
                "contribution": indirect_score
            })

        risk_score = min(risk_score, 1.0)
        risk_level = self._score_to_level(risk_score)

        return {
            "risk_level": risk_level,
            "risk_score": risk_score,
            "factors": factors
        }

    def assess_overall_risk(
        self,
        compliance_report: Optional[ComplianceReviewReport] = None,
        collusion_report: Optional[CollusionDetectionReport] = None
    ) -> ReviewReport:
        compliance_risk = None
        collusion_risk = None

        if compliance_report:
            compliance_risk = self.assess_compliance_risk(compliance_report)

        if collusion_report:
            collusion_risk = self.assess_collusion_risk(collusion_report)

        overall_score = 0.0
        overall_level = RiskLevel.NONE

        if compliance_risk and collusion_risk:
            overall_score = max(compliance_risk["risk_score"], collusion_risk["risk_score"])
        elif compliance_risk:
            overall_score = compliance_risk["risk_score"]
        elif collusion_risk:
            overall_score = collusion_risk["risk_score"]

        overall_level = self._score_to_level(overall_score)

        summary_parts = []
        recommendations = []

        if compliance_risk:
            if compliance_risk["risk_level"] == RiskLevel.HIGH:
                summary_parts.append(f"符合性审查发现高风险：存在否决性条款违规")
                recommendations.append("立即复核否决性条款违规项")
            elif compliance_risk["risk_level"] == RiskLevel.MEDIUM:
                summary_parts.append(f"符合性审查存在中等风险：多项要求不符合或部分符合")
                recommendations.append("建议对不符合项进行人工复核")
            else:
                summary_parts.append("符合性审查未发现重大风险")

        if collusion_risk:
            if collusion_risk["risk_level"] == RiskLevel.HIGH:
                summary_parts.append(f"串标检测发现高风险：存在{collusion_report.risk_distribution.get(RiskLevel.HIGH, 0)}对高风险投标")
                recommendations.append("建议立案调查串通投标嫌疑")
            elif collusion_risk["risk_level"] == RiskLevel.MEDIUM:
                summary_parts.append(f"串标检测存在中等风险：存在多项异常关联")
                recommendations.append("建议对异常关联进行人工核实")
            else:
                summary_parts.append("串标检测未发现明显串标迹象")

        if not summary_parts:
            summary_parts.append("未发现明显风险")

        summary = "；".join(summary_parts) + "。"

        from ..models import ReviewReport as ReviewReportModel

        return ReviewReportModel(
            compliance_report=compliance_report,
            collusion_report=collusion_report,
            overall_risk_level=overall_level,
            summary=summary,
            recommendations=recommendations
        )

    def _score_to_level(self, score: float) -> RiskLevel:
        if score >= 0.7:
            return RiskLevel.HIGH
        elif score >= 0.3:
            return RiskLevel.MEDIUM
        elif score > 0:
            return RiskLevel.LOW
        else:
            return RiskLevel.NONE

    def generate_risk_matrix(
        self,
        collusion_report: CollusionDetectionReport
    ) -> List[List[float]]:
        n = len(collusion_report.bid_files)
        matrix = [[0.0 for _ in range(n)] for _ in range(n)]

        for pair in collusion_report.pair_analyses:
            idx1 = collusion_report.bid_files.index(pair.bid_pair[0])
            idx2 = collusion_report.bid_files.index(pair.bid_pair[1])
            matrix[idx1][idx2] = pair.risk_score
            matrix[idx2][idx1] = pair.risk_score

        return matrix

    def get_risk_distribution_chart_data(
        self,
        collusion_report: CollusionDetectionReport
    ) -> Dict[str, int]:
        return collusion_report.risk_distribution