"""
法律推荐模块单元测试
测试审计法律推荐功能
"""

import pytest
from app.ai.legal_recommender import LegalRecommender, AuditIssue, LegalReference


class TestLegalRecommender:
    """测试LegalRecommender类"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.recommender = LegalRecommender()

    def test_recommend_financial_issue(self):
        """测试财务问题法律推荐"""
        issue = AuditIssue(
            description="某公司存在套取专项资金的财务问题",
            issue_type="财务问题",
            severity="重要"
        )
        result = self.recommender.recommend(issue, top_k=3)

        assert "audit_issue" in result
        assert "recommended_laws" in result
        assert len(result["recommended_laws"]) <= 3

    def test_recommend_compliance_issue(self):
        """测试合规问题法律推荐"""
        issue = AuditIssue(
            description="某单位违反规定进行采购",
            issue_type="合规问题",
            severity="一般"
        )
        result = self.recommender.recommend(issue)

        assert result["audit_issue"]["issue_type"] == "合规问题"

    def test_recommend_integrity_issue(self):
        """测试廉政问题法律推荐"""
        issue = AuditIssue(
            description="某领导存在受贿行为",
            issue_type="廉政问题",
            severity="重大"
        )
        result = self.recommender.recommend(issue, include_penalty=True)

        assert result["audit_issue"]["severity"] == "重大"
        if result.get("penalty_guidance"):
            assert "applicable_laws" in result["penalty_guidance"]

    def test_recommend_with_monetary_amount(self):
        """测试带金额的法律推荐"""
        issue = AuditIssue(
            description="某公司骗取财政资金",
            issue_type="财务问题",
            severity="重大",
            monetary_amount=5000000.0
        )
        result = self.recommender.recommend(issue)

        assert result["audit_issue"]["monetary_amount"] == 5000000.0

    def test_recommend_batch(self):
        """测试批量推荐"""
        issues = [
            AuditIssue(description="问题1", issue_type="财务问题", severity="一般"),
            AuditIssue(description="问题2", issue_type="合规问题", severity="重要")
        ]
        results = self.recommender.recommend_batch(issues, top_k=2)

        assert len(results) == 2
        assert all("recommended_laws" in r for r in results)

    def test_category_mapping(self):
        """测试问题类型到法律的映射"""
        issue_types = ["财务问题", "合规问题", "管理问题", "廉政问题", "采购问题"]

        for issue_type in issue_types:
            issue = AuditIssue(
                description=f"测试{issue_type}",
                issue_type=issue_type,
                severity="一般"
            )
            result = self.recommender.recommend(issue)
            assert len(result["recommended_laws"]) > 0

    def test_severity_penalty_mapping(self):
        """测试严重程度与处罚的映射"""
        severities = ["重大", "重要", "一般"]

        for severity in severities:
            issue = AuditIssue(
                description="测试",
                issue_type="财务问题",
                severity=severity
            )
            result = self.recommender.recommend(issue, include_penalty=True)
            assert result["penalty_guidance"]["severity"] == severity


class TestAuditIssue:
    """测试AuditIssue数据类"""

    def test_issue_creation(self):
        """测试问题创建"""
        issue = AuditIssue(
            description="测试问题",
            issue_type="财务问题",
            severity="重要",
            involved_parties=["某公司"],
            monetary_amount=1000000.0
        )
        assert issue.description == "测试问题"
        assert issue.issue_type == "财务问题"
        assert issue.severity == "重要"
        assert issue.monetary_amount == 1000000.0

    def test_issue_defaults(self):
        """测试问题默认值"""
        issue = AuditIssue(
            description="测试",
            issue_type="其他问题",
            severity="一般"
        )
        assert issue.involved_parties == []
        assert issue.monetary_amount is None
        assert issue.industry == "general"


class TestLegalReference:
    """测试LegalReference数据类"""

    def test_reference_creation(self):
        """测试法律参考创建"""
        ref = LegalReference(
            law_name="中华人民共和国审计法",
            article="第一条",
            content="审计机关依法进行审计监督",
            category="审计法",
            similarity_score=0.85,
            keywords_matched=["审计", "监督"]
        )
        assert ref.law_name == "中华人民共和国审计法"
        assert ref.similarity_score == 0.85

    def test_reference_to_dict(self):
        """测试法律参考转字典"""
        ref = LegalReference(
            law_name="审计法",
            article="第一条",
            content="内容",
            category="审计",
            similarity_score=0.8
        )
        d = ref.to_dict()

        assert d["law_name"] == "审计法"
        assert d["similarity_score"] == 0.8
        assert round(d["similarity_score"], 4) == 0.8