import tempfile
from pathlib import Path
from app.engine.knowledge_store import KnowledgeStore
from app.engine.quality.checkers.relation_checker import RelationChecker


class TestRelationChecker:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.checker = RelationChecker(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_no_relations(self):
        issues = self.checker.check([])
        assert len(issues) == 0

    def test_self_reference(self):
        eid = self.store.add_entry({"title": "t", "content": "c", "category": "法规"})
        self.store.add_relation(eid, eid, "references")
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert any("自引用" in i.description for i in issues)

    def test_duplicate_relation(self):
        id1 = self.store.add_entry({"title": "a", "content": "ca", "category": "法规"})
        id2 = self.store.add_entry({"title": "b", "content": "cb", "category": "案例"})
        self.store.add_relation(id1, id2, "references")
        self.store.add_relation(id1, id2, "references")
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert any("重复关系" in i.description for i in issues)

    def test_invalid_relation_type(self):
        id1 = self.store.add_entry({"title": "a", "content": "ca", "category": "法规"})
        id2 = self.store.add_entry({"title": "b", "content": "cb", "category": "案例"})
        self.store.add_relation(id1, id2, "bad_type")
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert any("无效关系类型" in i.description for i in issues)

    def test_healthy_relation(self):
        id1 = self.store.add_entry({"title": "a", "content": "ca", "category": "法规"})
        id2 = self.store.add_entry({"title": "b", "content": "cb", "category": "案例"})
        self.store.add_relation(id1, id2, "references", 0.9)
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert len(issues) == 0