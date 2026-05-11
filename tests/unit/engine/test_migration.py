import json
import tempfile
from pathlib import Path

import pytest

from app.engine.config import EngineConfig
from app.engine.knowledge_store import KnowledgeStore
from app.engine.knowledge_search import KnowledgeSearch
from app.engine.migration import migrate_json_to_sqlite, verify_migration


@pytest.fixture
def sample_index_json():
    data = {
        "audit_regulations": [
            {
                "id": "R001",
                "name": "中华人民共和国审计法",
                "version": "2021年修订",
                "category": "国家法律",
                "content": "审计机关依照法律规定独立行使审计监督权。",
                "key_points": ["审计监督独立性"],
            },
            {
                "id": "R002",
                "name": "中华人民共和国预算法",
                "version": "2018年修订",
                "category": "国家法律",
                "content": "各级政府应当按照复式预算要求编制预算。",
                "key_points": ["预算编制要求"],
            },
        ],
        "audit_issues": [
            {
                "id": "I001",
                "category": "预算管理",
                "description": "超预算支出未按规定程序审批。",
                "keywords": ["预算", "超预算"],
                "severity": "重要",
            },
        ],
        "audit_cases": [
            {
                "id": "C001",
                "title": "政府部门预算执行审计案例",
                "summary": "某部门虚列支出套取财政资金。",
                "key_facts": ["虚列支出"],
                "category": "政府审计",
                "case_type": "典型案例",
            },
        ],
    }
    return data


@pytest.fixture
def sample_graph_json():
    data = {
        "nodes": [
            {
                "id": "kg_R001",
                "name": "招标投标法实施条例",
                "type": "regulation",
                "properties": {"source": "doc/test.md", "category": "国家法律"},
                "labels": ["regulation", "国家法律"],
            },
        ],
        "links": [
            {
                "source": "kg_R001",
                "target": "R001",
                "type": "references",
                "strength": 1.0,
            },
        ],
    }
    return data


@pytest.fixture
def migration_targets(sample_index_json, sample_graph_json):
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    db_path = Path(tmp.name)
    tmp.close()

    index_path = db_path.parent / "test_knowledge_index.json"
    graph_path = db_path.parent / "test_knowledge_graph_import.json"

    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(sample_index_json, f, ensure_ascii=False)
    with open(graph_path, "w", encoding="utf-8") as f:
        json.dump(sample_graph_json, f, ensure_ascii=False)

    store = KnowledgeStore(db_path)
    store.initialize()
    config = EngineConfig()
    search = KnowledgeSearch(store, config)

    yield store, search, config, index_path, graph_path

    store.close()
    db_path.unlink(missing_ok=True)
    index_path.unlink(missing_ok=True)
    graph_path.unlink(missing_ok=True)
    for name in ("test_knowledge_id_map.json",):
        p = db_path.parent / name
        p.unlink(missing_ok=True)


class TestMigration:
    def test_migration_completes(self, migration_targets):
        store, search, config, index_path, graph_path = migration_targets
        report = migrate_json_to_sqlite(store, search, config,
                                        index_path=index_path, graph_path=graph_path)
        assert report["source_entries"] >= 5
        assert report["migrated_count"] >= 4
        assert report["elapsed_seconds"] >= 0

    def test_migration_categories(self, migration_targets):
        store, search, config, index_path, graph_path = migration_targets
        migrate_json_to_sqlite(store, search, config,
                               index_path=index_path, graph_path=graph_path)
        stats = store.get_category_stats()
        categories = stats.get("categories", {})
        assert "法规条文" in categories or "审计问题" in categories

    def test_migration_entries_active(self, migration_targets):
        store, search, config, index_path, graph_path = migration_targets
        migrate_json_to_sqlite(store, search, config,
                               index_path=index_path, graph_path=graph_path)
        entries = store.get_active_entries()
        assert len(entries) > 0

    def test_migration_relations(self, migration_targets):
        store, search, config, index_path, graph_path = migration_targets
        migrate_json_to_sqlite(store, search, config,
                               index_path=index_path, graph_path=graph_path)
        relations = store.get_relations("kg_R001", direction="both")
        assert len(relations) > 0

    def test_verify_migration(self, migration_targets):
        store, search, config, index_path, graph_path = migration_targets
        migrate_json_to_sqlite(store, search, config,
                               index_path=index_path, graph_path=graph_path)
        verification = verify_migration(store, index_path=index_path)
        assert "total_in_db" in verification
        assert "category_consistency" in verification
