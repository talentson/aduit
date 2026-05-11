import tempfile
from pathlib import Path
from app.engine.knowledge_store import KnowledgeStore
from app.engine.quality.checkers.usability_checker import UsabilityChecker


class TestUsabilityChecker:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.checker = UsabilityChecker(self.store, similarity_threshold=0.85)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_isolated_entry(self):
        eid = self.store.add_entry({"title": "t", "content": "c", "category": "法规"})
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert any("孤岛" in i.description for i in issues)

    def test_connected_entry(self):
        id1 = self.store.add_entry({"title": "a", "content": "ca", "category": "法规"})
        id2 = self.store.add_entry({"title": "b", "content": "cb", "category": "案例"})
        self.store.add_relation(id1, id2, "references")
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert not any("孤岛" in i.description for i in issues)

    def test_near_duplicate(self):
        self.store.add_entry({"title": "a", "content": "预算管理审计法律法规汇编文件", "category": "法规"})
        self.store.add_entry({"title": "b", "content": "预算管理审计法律法规汇编文档", "category": "法规"})
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert any("近似重复" in i.description for i in issues)

    def test_distinct_entries(self):
        self.store.add_entry({"title": "a", "content": "预算管理审计", "category": "法规"})
        self.store.add_entry({"title": "b", "content": "xyz完全不同wqk其他内容", "category": "案例"})
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        duplicate_issues = [i for i in issues if "近似重复" in i.description]
        assert len(duplicate_issues) == 0