from app.engine.quality.interfaces import QualityIssue, QualityReport, FixReport


class TestQualityIssue:
    def test_create_issue(self):
        issue = QualityIssue(
            dimension="completeness",
            severity="high",
            entry_id="abc123",
            field="title",
            description="标题为空",
            suggestion="请填写标题",
            auto_fixable=False,
        )
        assert issue.dimension == "completeness"
        assert issue.severity == "high"
        assert issue.entry_id == "abc123"
        assert issue.id is not None

    def test_issue_auto_generated_id(self):
        i1 = QualityIssue(dimension="test", severity="low", entry_id="a", field="f", description="d")
        i2 = QualityIssue(dimension="test", severity="low", entry_id="a", field="f", description="d")
        assert i1.id != i2.id


class TestQualityReport:
    def test_default_report(self):
        report = QualityReport()
        assert report.scan_type == "full"
        assert report.overall_score == 0.0
        assert report.issues == []
        assert report.fixes == {"auto_fixed": 0, "pending_review": 0, "unfixable": 0}


class TestFixReport:
    def test_default_fix_report(self):
        report = FixReport()
        assert report.fixed_count == 0
        assert report.pending_count == 0
        assert report.details == []