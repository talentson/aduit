from app.engine.quality.checkers.accuracy_checker import AccuracyChecker


class TestAccuracyChecker:
    def setup_method(self):
        self.checker = AccuracyChecker()

    def test_encoding_anomaly_replacement_char(self):
        issues = self.checker.check_single({
            "id": "1", "title": "OK", "content": "文本包含\ufffd替换字符", "category": "法规",
        })
        assert any("替换字符" in i.description for i in issues)

    def test_no_encoding_issue(self):
        issues = self.checker.check_single({
            "id": "1", "title": "OK", "content": "正常的中文文本内容", "category": "法规",
        })
        assert len(issues) == 0

    def test_regulation_number_format_normal(self):
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "test", "category": "法规",
            "regulation_number": "〔2024〕12号",
        })
        reg_issues = [i for i in issues if i.field == "regulation_number"]
        assert len(reg_issues) == 0

    def test_date_logic_error(self):
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "test", "category": "法规",
            "effective_date": "2024-01-01",
            "issue_date": "2024-06-01",
        })
        assert any("生效日期" in i.description for i in issues)