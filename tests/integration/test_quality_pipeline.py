import tempfile
from pathlib import Path
from app.engine.knowledge_store import KnowledgeStore
from app.engine.quality.quality_engine import QualityEngine
from app.engine.quality.quality_gate import QualityGate
from app.engine.quality.event_hooks import QualityEventHook


class TestQualityPipeline:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.engine = QualityEngine(self.store)
        self.gate = QualityGate(self.store)
        self.hook = QualityEventHook(self.engine)
        self.store._quality_hook = self.hook

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_gate_then_store_then_scan(self):
        item = {"title": "预算管理审计", "content": "关于预算管理的详细审计知识内容和方法指南"}
        gate_result = self.gate.check_import(item)
        assert gate_result["status"] == "pass"

        eid = self.store.add_entry({
            "title": item["title"], "content": item["content"], "category": "法规条文",
        })
        assert eid is not None

        report = self.engine.full_scan()
        assert report.total_entries == 1
        assert report.overall_score is not None

    def test_full_pipeline_with_issues(self):
        self.store.add_entry({
            "title": "", "content": "sh", "category": "",
        })
        report = self.engine.full_scan()
        assert report.total_entries == 1
        assert report.problematic_entries >= 1
        fields = {i.field for i in report.issues}
        assert "title" in fields or "category" in fields or "content" in fields

    def test_incremental_scan_after_add(self):
        eid = self.store.add_entry({
            "title": "test", "content": "valid content here ok",
            "category": "法规条文", "keywords": ["test"],
        })
        issues = self.engine.incremental_scan(eid)
        assert isinstance(issues, list)