import json
import tempfile
from pathlib import Path

import pytest

from app.engine.config import EngineConfig
from app.engine.knowledge_store import KnowledgeStore


@pytest.fixture
def temp_db():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    db_path = Path(tmp.name)
    tmp.close()
    store = KnowledgeStore(db_path)
    store.initialize()
    yield store
    store.close()
    db_path.unlink(missing_ok=True)
    wal = Path(str(db_path) + "-wal")
    wal.unlink(missing_ok=True)


class TestKnowledgeStoreCRUD:
    def test_initialize_creates_tables(self, temp_db):
        store = temp_db
        row = store._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='knowledge_entries'"
        ).fetchone()
        assert row is not None

    def test_add_entry(self, temp_db):
        entry_id = temp_db.add_entry({
            "title": "测试条目",
            "content": "这是测试内容",
            "category": "法规条文",
            "tags": ["审计", "测试"],
            "keywords": ["关键词1", "关键词2"],
            "metadata": {"severity": "重要"},
        })
        assert entry_id is not None
        entry = temp_db.get_entry(entry_id)
        assert entry["title"] == "测试条目"
        assert entry["category"] == "法规条文"
        assert entry["is_active"] == 1

    def test_add_entry_dedup(self, temp_db):
        content = "去重测试内容"
        id1 = temp_db.add_entry({
            "title": "条目A", "content": content, "category": "审计问题",
        })
        id2 = temp_db.add_entry({
            "title": "条目B", "content": content, "category": "审计问题",
        })
        assert id2 == id1

    def test_get_entry_not_found(self, temp_db):
        result = temp_db.get_entry("nonexistent_id")
        assert result is None

    def test_update_entry(self, temp_db):
        entry_id = temp_db.add_entry({
            "title": "原始标题", "content": "原始内容", "category": "审计案例",
        })
        success = temp_db.update_entry(entry_id, {
            "title": "更新标题", "content": "更新内容",
        })
        assert success is True
        entry = temp_db.get_entry(entry_id)
        assert entry["title"] == "更新标题"
        assert entry["content"] == "更新内容"
        assert entry["version"] == 2

    def test_update_entry_not_found(self, temp_db):
        success = temp_db.update_entry("nonexistent", {"title": "x"})
        assert success is False

    def test_delete_entry_soft(self, temp_db):
        entry_id = temp_db.add_entry({
            "title": "待删除", "content": "内容", "category": "行业知识",
        })
        success = temp_db.delete_entry(entry_id)
        assert success is True
        entry = temp_db.get_entry(entry_id)
        assert entry is None

    def test_list_entries_by_category(self, temp_db):
        temp_db.add_entry({
            "title": "法规1", "content": "内容1", "category": "法规条文",
        })
        temp_db.add_entry({
            "title": "问题1", "content": "内容2", "category": "审计问题",
        })
        results = temp_db.list_entries(category="法规条文")
        assert len(results) == 1
        assert results[0]["title"] == "法规1"

    def test_list_entries_with_filters(self, temp_db):
        temp_db.add_entry({
            "title": "预算管理审计", "content": "内容A", "category": "法规条文",
        })
        temp_db.add_entry({
            "title": "资产管理审计", "content": "内容B", "category": "法规条文",
        })
        results = temp_db.list_entries(category="法规条文", title="预算")
        assert len(results) == 1

    def test_get_category_stats(self, temp_db):
        temp_db.add_entry({
            "title": "法规1", "content": "法规内容", "category": "法规条文",
        })
        temp_db.add_entry({
            "title": "问题1", "content": "问题内容", "category": "审计问题",
        })
        temp_db.add_entry({
            "title": "问题2", "content": "问题内容2", "category": "审计问题",
        })
        stats = temp_db.get_category_stats()
        assert stats["total_documents"] == 3
        assert stats["categories"]["法规条文"] == 1
        assert stats["categories"]["审计问题"] == 2

    def test_entry_count(self, temp_db):
        assert temp_db.get_entry_count() == 0
        temp_db.add_entry({
            "title": "t", "content": "c", "category": "法规条文",
        })
        assert temp_db.get_entry_count() == 1
        assert temp_db.get_entry_count(category="法规条文") == 1
        assert temp_db.get_entry_count(category="审计问题") == 0


class TestKnowledgeVersioning:
    def test_version_snapshot_on_update(self, temp_db):
        entry_id = temp_db.add_entry({
            "title": "v1", "content": "content v1", "category": "法规条文",
        })
        temp_db.update_entry(entry_id, {"title": "v2", "content": "content v2"})

        versions = temp_db.get_versions(entry_id)
        assert len(versions) >= 1
        assert versions[0]["title"] == "v1"

    def test_rollback_version(self, temp_db):
        entry_id = temp_db.add_entry({
            "title": "original", "content": "original content", "category": "审计案例",
        })
        temp_db.update_entry(entry_id, {"title": "updated", "content": "updated content"})

        success = temp_db.rollback_version(entry_id, 1)
        assert success is True
        entry = temp_db.get_entry(entry_id)
        assert entry["title"] == "original"
        assert entry["content"] == "original content"

    def test_rollback_nonexistent_version(self, temp_db):
        entry_id = temp_db.add_entry({
            "title": "t", "content": "c", "category": "法规条文",
        })
        success = temp_db.rollback_version(entry_id, 999)
        assert success is False


class TestKnowledgeRelations:
    def test_add_relation(self, temp_db):
        id1 = temp_db.add_entry({
            "title": "source", "content": "source content", "category": "法规条文",
        })
        id2 = temp_db.add_entry({
            "title": "target", "content": "target content", "category": "审计问题",
        })
        rel_id = temp_db.add_relation(id1, id2, "references", 0.8)
        assert rel_id > 0

    def test_get_relations_outgoing(self, temp_db):
        id1 = temp_db.add_entry({
            "title": "src", "content": "src", "category": "法规条文",
        })
        id2 = temp_db.add_entry({
            "title": "tgt", "content": "tgt", "category": "审计问题",
        })
        temp_db.add_relation(id1, id2, "references", 1.0)

        rels = temp_db.get_relations(id1, direction="outgoing")
        assert len(rels) == 1
        assert rels[0]["source_id"] == id1
        assert rels[0]["target_id"] == id2

    def test_get_relations_incoming(self, temp_db):
        id1 = temp_db.add_entry({
            "title": "src", "content": "src", "category": "法规条文",
        })
        id2 = temp_db.add_entry({
            "title": "tgt", "content": "tgt", "category": "审计问题",
        })
        temp_db.add_relation(id1, id2, "references", 1.0)

        rels = temp_db.get_relations(id2, direction="incoming")
        assert len(rels) == 1

    def test_delete_relation(self, temp_db):
        id1 = temp_db.add_entry({
            "title": "src", "content": "src", "category": "法规条文",
        })
        id2 = temp_db.add_entry({
            "title": "tgt", "content": "tgt", "category": "审计问题",
        })
        rel_id = temp_db.add_relation(id1, id2, "references", 1.0)
        temp_db.delete_relation(rel_id)
        rels = temp_db.get_relations(id1, direction="both")
        assert len(rels) == 0


class TestKnowledgeBulkOperations:
    def test_bulk_insert(self, temp_db):
        entries = [
            {"title": f"条目{i}", "content": f"内容{i}", "category": "法规条文"}
            for i in range(10)
        ]
        count = temp_db.bulk_insert(entries)
        assert count == 10
        assert temp_db.get_entry_count() == 10

    def test_bulk_insert_with_duplicates(self, temp_db):
        entries = [
            {"title": "A", "content": "same content", "category": "法规条文"},
            {"title": "B", "content": "same content", "category": "法规条文"},
            {"title": "C", "content": "unique", "category": "法规条文"},
        ]
        count = temp_db.bulk_insert(entries)
        assert count == 3


class TestKnowledgeSearchKeyword:
    def test_search_by_keyword(self, temp_db):
        temp_db.add_entry({
            "title": "预算管理", "content": "预算编制与执行管理", "category": "法规条文",
        })
        temp_db.add_entry({
            "title": "资产管理", "content": "国有资产管理细则", "category": "法规条文",
        })
        results = temp_db.search_by_keyword("预算", category="法规条文")
        assert len(results) == 1

    def test_search_by_keyword_no_results(self, temp_db):
        results = temp_db.search_by_keyword("不存在的内容")
        assert len(results) == 0


class TestAuditLog:
    def test_log_action(self, temp_db):
        entry_id = temp_db.add_entry({
            "title": "log test", "content": "log test", "category": "法规条文",
        })
        temp_db.log_action(entry_id, "VIEW", {"page": "search"}, "admin")
        logs = temp_db._conn.execute(
            "SELECT * FROM knowledge_audit_log WHERE entry_id = ?", (entry_id,)
        ).fetchall()
        assert len(logs) >= 2  # CREATE + VIEW


class TestDBStats:
    def test_get_db_stats(self, temp_db):
        temp_db.add_entry({
            "title": "stat", "content": "stat content", "category": "法规条文",
        })
        stats = temp_db.get_db_stats()
        assert stats["active_entries"] == 1
        assert stats["db_size_bytes"] > 0
