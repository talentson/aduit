import tempfile
from pathlib import Path
from app.engine.knowledge_store import KnowledgeStore
from app.engine.quality.fixers.completeness_fixer import CompletenessFixer
from app.engine.quality.fixers.relation_fixer import RelationFixer
from app.engine.quality.fixers.timeliness_fixer import TimelinessFixer
from app.engine.quality.fixers.dedup_fixer import DedupFixer
from app.engine.quality.interfaces import QualityIssue


class TestCompletenessFixer:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.fixer = CompletenessFixer(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_fix_keywords(self):
        eid = self.store.add_entry({
            "title": "test", "content": "预算管理审计法律法规汇编", "category": "法规",
        })
        issue = QualityIssue(dimension="completeness", severity="low",
            entry_id=eid, field="keywords", description="关键词缺失",
            auto_fixable=True)
        assert self.fixer.can_fix(issue)
        result = self.fixer.fix(issue)
        assert result["success"]
        entry = self.store.get_entry(eid)
        assert len(entry["keywords"]) > 0

    def test_cannot_fix_other_fields(self):
        issue = QualityIssue(dimension="completeness", severity="critical",
            entry_id="x", field="title", description="标题为空")
        assert not self.fixer.can_fix(issue)


class TestRelationFixer:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.fixer = RelationFixer(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_fix_self_reference_and_duplicate(self):
        eid = self.store.add_entry({"title": "t", "content": "c", "category": "法规"})
        self.store.add_relation(eid, eid, "references")
        self.store.add_relation(eid, eid, "references")
        issue = QualityIssue(dimension="relation", severity="medium",
            entry_id=eid, field="relation", description="自引用关系和重复关系",
            auto_fixable=True)
        assert self.fixer.can_fix(issue)
        result = self.fixer.fix(issue)
        assert result["success"]

    def test_fix_self_reference(self):
        eid = self.store.add_entry({"title": "t", "content": "c", "category": "法规"})
        self.store.add_relation(eid, eid, "references")
        issue = QualityIssue(dimension="relation", severity="critical",
            entry_id=eid, field="relation", description="自引用关系",
            auto_fixable=True)
        assert self.fixer.can_fix(issue)
        result = self.fixer.fix(issue)
        assert result["success"]


class TestTimelinessFixer:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.fixer = TimelinessFixer(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_fix_abolished_regulation(self):
        eid = self.store.add_entry({"title": "test", "content": "test", "category": "法规"})
        issue = QualityIssue(dimension="timeliness", severity="critical",
            entry_id=eid, field="status",
            description="法规已废止: test",
            auto_fixable=True)
        assert self.fixer.can_fix(issue)
        result = self.fixer.fix(issue)
        assert result["success"]


class TestDedupFixer:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.fixer = DedupFixer(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_fix_duplicate(self):
        eid = self.store.add_entry({"title": "test", "content": "test", "category": "法规"})
        issue = QualityIssue(dimension="usability", severity="high",
            entry_id=eid, field="content",
            description="与条目 abc123 近似重复 (相似度=0.90)",
            auto_fixable=True)
        assert self.fixer.can_fix(issue)
        result = self.fixer.fix(issue)
        assert result["success"]