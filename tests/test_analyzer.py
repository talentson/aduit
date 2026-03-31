"""
审计分析器单元测试
"""

import pytest

from app.services.unified_audit_analyzer import (
    AuditIssue,
    AuditRule,
    RuleMatcher,
    UnifiedAuditAnalyzer,
)


class TestAuditRule:
    """审计规则测试"""

    def test_audit_rule_creation(self):
        """测试审计规则创建"""
        rule = AuditRule(
            id="R001",
            category="财务违规",
            keywords=["虚列支出", "套取资金"],
            severity="重大",
            regulations=["《财政违法行为处罚处分条例》"],
            suggestion="追回违规资金",
        )

        assert rule.id == "R001"
        assert rule.category == "财务违规"
        assert len(rule.keywords) == 2
        assert rule.severity == "重大"

    def test_audit_rule_defaults(self):
        """测试审计规则默认值"""
        rule = AuditRule(
            id="R002",
            category="测试",
            keywords=["测试"],
            severity="一般",
            regulations=[],
            suggestion="",
        )

        assert rule.patterns == []
        assert rule.min_amount == 0
        assert rule.max_amount == float("inf")


class TestRuleMatcher:
    """规则匹配器测试"""

    @pytest.fixture
    def matcher(self):
        """创建规则匹配器"""
        rules = [
            AuditRule(
                id="R001",
                category="财务违规",
                keywords=["虚列支出", "套取资金"],
                patterns=[r"虚列.*?(\d+)"],
                severity="重大",
                regulations=[],
                suggestion="",
            ),
            AuditRule(
                id="R002",
                category="预算管理",
                keywords=["超预算", "无预算"],
                patterns=[r"超预算.*?(\d+)"],
                severity="重要",
                regulations=[],
                suggestion="",
            ),
        ]
        return RuleMatcher(rules)

    def test_keyword_matching(self, matcher):
        """测试关键词匹配"""
        text = "发现虚列支出问题"
        matches = matcher.match_keywords(text)

        assert len(matches) > 0
        rule, keywords = matches[0]
        assert rule.id == "R001"
        assert "虚列支出" in keywords

    def test_pattern_matching(self, matcher):
        """测试正则模式匹配"""
        text = "虚列支出100万元"
        matches = matcher.match_patterns(text)

        assert len(matches) > 0
        rule, found = matches[0]
        assert rule.id == "R001"

    def test_no_match(self, matcher):
        """测试无匹配情况"""
        text = "这是一段普通文本"
        keyword_matches = matcher.match_keywords(text)
        pattern_matches = matcher.match_patterns(text)

        assert len(keyword_matches) == 0
        assert len(pattern_matches) == 0


class TestUnifiedAuditAnalyzer:
    """统一审计分析器测试"""

    @pytest.fixture
    def analyzer(self):
        """创建分析器"""
        return UnifiedAuditAnalyzer()

    def test_analyzer_creation(self, analyzer):
        """测试分析器创建"""
        assert analyzer is not None
        assert len(analyzer.rules) > 0

    def test_analyze_empty_data(self, analyzer):
        """测试空数据分析"""
        result = analyzer.analyze(
            {"documents": [], "tables": [], "texts": []}, "测试项目", "测试单位", "2024年"
        )

        assert "issues" in result
        assert isinstance(result["issues"], list)

    def test_analyze_with_text(self, analyzer):
        """测试文本分析"""
        data = {
            "documents": [],
            "tables": [],
            "texts": [
                {"file_path": "test.txt", "text": "发现虚列支出100万元的问题，属于重大财务违规。"}
            ],
        }

        result = analyzer.analyze(data, "测试项目", "测试单位", "2024年")

        assert "issues" in result
        assert len(result["issues"]) > 0


class TestAuditIssue:
    """审计问题测试"""

    def test_audit_issue_creation(self):
        """测试审计问题创建"""
        issue = AuditIssue(
            issue_id="ISS001",
            category="财务违规",
            description="虚列支出100万元",
            severity="重大",
            evidence=["证据1", "证据2"],
            regulations=["《财政违法行为处罚处分条例》"],
            suggestion="追回违规资金",
            match_score=0.95,
        )

        assert issue.issue_id == "ISS001"
        assert issue.category == "财务违规"
        assert issue.severity == "重大"
        assert len(issue.evidence) == 2
