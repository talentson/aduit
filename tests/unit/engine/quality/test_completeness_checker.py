from app.engine.quality.checkers.completeness_checker import CompletenessChecker


class TestCompletenessChecker:
    def setup_method(self):
        self.checker = CompletenessChecker()

    def test_empty_title(self):
        issues = self.checker.check_single({"id": "1", "title": "", "content": "valid content", "category": "法规"})
        assert any(i.field == "title" and i.severity == "critical" for i in issues)

    def test_empty_content(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "", "category": "法规"})
        assert any(i.field == "content" and i.severity == "critical" for i in issues)

    def test_content_too_short(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "ab", "category": "法规"})
        assert any(i.field == "content" and i.severity == "medium" for i in issues)

    def test_missing_category(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "valid content here", "category": ""})
        assert any(i.field == "category" and i.severity == "high" for i in issues)

    def test_missing_keywords(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "valid content here", "category": "法规", "keywords": []})
        kw_issues = [i for i in issues if i.field == "keywords"]
        assert len(kw_issues) == 1
        assert kw_issues[0].auto_fixable is True

    def test_missing_tags(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "valid content here", "category": "法规", "tags": []})
        assert any(i.field == "tags" for i in issues)

    def test_truncation_marker(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "[截断]some text", "category": "法规"})
        assert any("截断" in i.description for i in issues)

    def test_healthy_entry(self):
        issues = self.checker.check_single({
            "id": "1", "title": "预算管理审计", "content": "这是关于预算管理的审计知识内容，包含详细的法规说明。",
            "category": "法规条文", "keywords": ["预算"], "tags": ["审计"],
        })
        assert len(issues) == 0