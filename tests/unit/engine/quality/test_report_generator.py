import tempfile
from pathlib import Path
from app.engine.quality.report_generator import ReportGenerator
from app.engine.quality.interfaces import QualityReport, QualityIssue


class TestReportGenerator:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.generator = ReportGenerator(Path(self.tmpdir))

    def test_save_report(self):
        report = QualityReport(
            total_entries=10,
            healthy_entries=8,
            problematic_entries=2,
            overall_score=0.85,
            dimension_scores={"completeness": 0.9, "accuracy": 0.8},
            issues=[
                QualityIssue(dimension="completeness", severity="critical",
                    entry_id="abc", field="title", description="标题为空"),
            ],
            fixes={"auto_fixed": 1, "pending_review": 0, "unfixable": 0},
        )
        path = self.generator.save(report)
        assert path.exists()
        assert path.suffix == ".json"
        md_path = Path(str(path).replace(".json", ".md"))
        assert md_path.exists()

    def test_load_latest(self):
        report = QualityReport(report_id="QR-TEST-001", overall_score=0.9)
        self.generator.save(report)
        loaded = self.generator.load_latest()
        assert loaded is not None
        assert loaded.report_id == "QR-TEST-001"
        assert loaded.overall_score == 0.9

    def test_load_latest_empty(self):
        loaded = self.generator.load_latest()
        assert loaded is None