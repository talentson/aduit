import tempfile
from pathlib import Path
from app.engine.knowledge_store import KnowledgeStore
from app.engine.quality.quality_engine import QualityEngine


class TestQualityEngine:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.engine = QualityEngine(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_full_scan_empty(self):
        report = self.engine.full_scan()
        assert report.total_entries == 0
        assert report.overall_score == 0.0

    def test_full_scan_healthy(self):
        self.store.add_entry({
            "title": "预算管理审计", "content": "关于预算管理的审计知识内容",
            "category": "法规条文", "keywords": ["预算"], "tags": ["审计"],
        })
        report = self.engine.full_scan()
        assert report.total_entries == 1
        assert report.overall_score > 0.5

    def test_incremental_scan(self):
        eid = self.store.add_entry({
            "title": "test", "content": "test content with enough chars",
            "category": "法规条文",
        })
        issues = self.engine.incremental_scan(eid)
        assert isinstance(issues, list)

    def test_health_score(self):
        self.store.add_entry({
            "title": "test", "content": "test content", "category": "法规",
            "keywords": ["test"],
        })
        score = self.engine.get_health_score()
        assert "overall" in score
        assert 0.0 <= score["overall"] <= 1.0