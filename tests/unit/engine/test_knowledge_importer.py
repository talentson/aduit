import tempfile
from pathlib import Path

import pytest

from app.engine.config import EngineConfig
from app.engine.knowledge_store import KnowledgeStore
from app.engine.knowledge_search import KnowledgeSearch
from app.engine.knowledge_importer import KnowledgeImporter


@pytest.fixture
def importer():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    db_path = Path(tmp.name)
    tmp.close()
    store = KnowledgeStore(db_path)
    store.initialize()
    config = EngineConfig()
    search = KnowledgeSearch(store, config)
    imp = KnowledgeImporter(store, search, config)
    yield imp
    store.close()
    db_path.unlink(missing_ok=True)
    for suffix in ("-wal", "-shm", ".faiss"):
        p = Path(str(db_path).replace(".db", suffix))
        p.unlink(missing_ok=True)


class TestValidateContent:
    def test_valid_content(self, importer):
        result = importer.validate_content("这是一个有效的审计知识条目，包含足够的字符数。")
        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_empty_content(self, importer):
        result = importer.validate_content("")
        assert result["valid"] is False
        assert len(result["errors"]) > 0

    def test_short_content_warning(self, importer):
        result = importer.validate_content("短")
        assert result["valid"] is True
        assert len(result["warnings"]) > 0

    def test_long_content_truncation_warning(self, importer):
        long_text = "审" * 50001
        result = importer.validate_content(long_text)
        assert result["valid"] is True
        assert any("截断" in w for w in result["warnings"])


class TestDedupCheck:
    def test_dedup_detects_duplicate(self, importer):
        content = "审计相关测试内容"
        importer.import_content("标题", content, "法规条文")
        assert importer.dedup_check(content) is True

    def test_dedup_new_content(self, importer):
        importer.import_content("条目A", "独特的内容A", "法规条文")
        assert importer.dedup_check("完全不同的内容B") is False


class TestImportContent:
    def test_import_success(self, importer):
        result = importer.import_content(
            "测试条目", "这是测试导入的审计知识内容，包含足够字符数。",
            category="法规条文",
            tags=["审计"],
            source="test_source",
        )
        assert result["success"] is True
        assert "item_id" in result
        assert importer.imported_count == 1

    def test_import_empty_rejected(self, importer):
        result = importer.import_content("空标题", "", "法规条文")
        assert result["success"] is False

    def test_batch_import(self, importer):
        items = [
            {"title": f"批量条目{i}", "content": f"批量导入内容{i}，包含足够的字符数量。",
             "category": "法规条文"}
            for i in range(5)
        ]
        result = importer.batch_import(items)
        assert result["total"] == 5
        assert result["success"] == 5
        assert result["errors"] == 0

    def test_batch_import_with_failures(self, importer):
        items = [
            {"title": "有效条目", "content": "有效的内容，包含足够的字符数。",
             "category": "法规条文"},
            {"title": "空条目", "content": "", "category": "法规条文"},
        ]
        result = importer.batch_import(items)
        assert result["success"] == 1
        assert result["errors"] == 1
