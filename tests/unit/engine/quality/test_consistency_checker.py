from app.engine.quality.checkers.consistency_checker import ConsistencyChecker


class TestConsistencyChecker:
    def setup_method(self):
        self.checker = ConsistencyChecker()

    def test_tag_not_in_content(self):
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "预算管理审计", "category": "法规",
            "tags": ["资产管理"],
        })
        assert any("资产管理" in i.description for i in issues)

    def test_keyword_not_in_content(self):
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "预算管理", "category": "法规",
            "keywords": ["资产管理"],
        })
        assert any("资产管理" in i.description for i in issues)

    def test_tags_in_content_no_issue(self):
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "预算管理审计内容", "category": "法规",
            "tags": ["预算管理"], "keywords": ["审计"],
        })
        assert len(issues) == 0

    def test_duplicate_regulation_different_content(self):
        entries = [
            {"id": "1", "regulation_number": "〔2024〕1号", "title": "a", "content": "内容A关于预算管理的规定", "category": "法规"},
            {"id": "2", "regulation_number": "〔2024〕1号", "title": "b", "content": "内容B关于资产管理的规定", "category": "法规"},
        ]
        issues = self.checker.check(entries)
        assert any("内容差异" in i.description for i in issues)

    def test_duplicate_regulation_same_content(self):
        entries = [
            {"id": "1", "regulation_number": "〔2024〕1号", "title": "a", "content": "相同内容", "category": "法规"},
            {"id": "2", "regulation_number": "〔2024〕1号", "title": "b", "content": "相同内容", "category": "法规"},
        ]
        issues = self.checker.check(entries)
        reg_issues = [i for i in issues if "内容差异" in i.description]
        assert len(reg_issues) == 0