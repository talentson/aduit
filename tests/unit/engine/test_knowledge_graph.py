import json
import tempfile
from pathlib import Path

import pytest

from app.engine.config import EngineConfig
from app.engine.knowledge_store import KnowledgeStore
from app.engine.knowledge_graph import KnowledgeGraph


@pytest.fixture
def store_with_data():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    db_path = Path(tmp.name)
    tmp.close()
    store = KnowledgeStore(db_path)
    store.initialize()

    id1 = store.add_entry({
        "title": "审计法", "content": "审计机关独立行使审计监督权",
        "category": "法规条文", "tags": ["审计", "法律法规"],
    })
    id2 = store.add_entry({
        "title": "预算执行审计", "content": "预算执行中的常见问题",
        "category": "审计问题", "tags": ["审计", "预算"],
    })
    id3 = store.add_entry({
        "title": "政府采购违规案例", "content": "某单位规避招标案例",
        "category": "审计案例", "tags": ["采购", "违规"],
    })
    id4 = store.add_entry({
        "title": "国有资产管理", "content": "国有资产管理审计重点",
        "category": "行业知识", "tags": ["国有资产", "管理"],
    })

    store.add_relation(id1, id2, "references", 1.0)
    store.add_relation(id2, id3, "similar", 0.7)
    store.add_relation(id1, id4, "references", 0.9)

    yield store, id1, id2, id3, id4

    store.close()
    db_path.unlink(missing_ok=True)
    for suffix in ("-wal", "-shm"):
        p = Path(str(db_path) + suffix)
        p.unlink(missing_ok=True)


class TestBuildGraph:
    def test_build_graph(self, store_with_data):
        store, id1, id2, id3, id4 = store_with_data
        graph = KnowledgeGraph(store)
        result = graph.build_graph()

        assert "nodes" in result
        assert "links" in result
        assert len(result["nodes"]) == 4
        assert len(result["links"]) == 3


class TestGetRelated:
    def test_get_related_depth1(self, store_with_data):
        store, id1, id2, id3, id4 = store_with_data
        graph = KnowledgeGraph(store)
        related = graph.get_related(id1, depth=1)
        assert len(related) == 2
        related_ids = {r["id"] for r in related}
        assert id2 in related_ids
        assert id4 in related_ids

    def test_get_related_depth2(self, store_with_data):
        store, id1, id2, id3, id4 = store_with_data
        graph = KnowledgeGraph(store)
        related = graph.get_related(id1, depth=2)
        assert len(related) == 3

    def test_get_related_filter_type(self, store_with_data):
        store, id1, id2, id3, id4 = store_with_data
        graph = KnowledgeGraph(store)
        related = graph.get_related(id1, relation_types=["references"], depth=1)
        assert len(related) == 2


class TestRecommend:
    def test_recommend(self, store_with_data):
        store, id1, id2, id3, id4 = store_with_data
        graph = KnowledgeGraph(store)

        id5 = store.add_entry({
            "title": "审计准则", "content": "审计准则操作规程",
            "category": "法规条文", "tags": ["审计", "准则"],
        })
        try:
            recommendations = graph.recommend(id1, top_k=3)
            assert len(recommendations) <= 3
            for r in recommendations:
                assert r["id"] != id1
        finally:
            store.delete_entry(id5)


class TestFindPath:
    def test_find_direct_path(self, store_with_data):
        store, id1, id2, id3, id4 = store_with_data
        graph = KnowledgeGraph(store)
        path = graph.find_path(id1, id2)
        assert len(path) == 2
        assert path[0]["id"] == id1
        assert path[1]["id"] == id2

    def test_find_two_hop_path(self, store_with_data):
        store, id1, id2, id3, id4 = store_with_data
        graph = KnowledgeGraph(store)
        path = graph.find_path(id1, id3)
        assert len(path) == 3

    def test_find_path_no_connection(self, store_with_data):
        store, id1, id2, id3, id4 = store_with_data
        id5 = store.add_entry({
            "title": "孤立节点", "content": "无关联", "category": "行业知识",
        })
        graph = KnowledgeGraph(store)
        path = graph.find_path(id1, id5)
        assert len(path) == 0

    def test_find_path_self(self, store_with_data):
        store, id1, id2, id3, id4 = store_with_data
        graph = KnowledgeGraph(store)
        path = graph.find_path(id1, id1)
        assert len(path) == 1
        assert path[0]["id"] == id1


class TestSuggestRelations:
    def test_suggest_relations(self, store_with_data):
        store, id1, id2, id3, id4 = store_with_data
        graph = KnowledgeGraph(store)

        store.add_entry({
            "title": "预算法规", "content": "预算相关法规",
            "category": "法规条文", "tags": ["审计", "预算"],
        })

        suggestions = graph.suggest_relations(threshold=0.0)
        assert len(suggestions) > 0
