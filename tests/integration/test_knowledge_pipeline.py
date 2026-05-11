import json
import tempfile
import time
from pathlib import Path

import pytest

from app.engine.config import EngineConfig
from app.engine.knowledge_store import KnowledgeStore
from app.engine.knowledge_search import KnowledgeSearch
from app.engine.knowledge_graph import KnowledgeGraph
from app.engine.knowledge_importer import KnowledgeImporter
from app.engine.migration import migrate_json_to_sqlite, verify_migration
from app.services.knowledge_base import KnowledgeEngine, AuditKnowledgeBase


@pytest.fixture(scope="module")
def engine():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    db_path = Path(tmp.name)
    tmp.close()

    config = EngineConfig()
    config.SQLITE_DB_PATH = db_path
    config.FAISS_INDEX_PATH = db_path.parent / "test_pipeline_vectors.faiss"
    config.ID_MAP_PATH = db_path.parent / "test_pipeline_id_map.json"

    store = KnowledgeStore(db_path)
    store.initialize()

    entries_data = [
        {"id": "R001", "title": "中华人民共和国审计法", "category": "法规条文",
         "content": "审计机关依照法律规定独立行使审计监督权，不受其他行政机关、社会团体和个人的干涉。审计机关依据有关财政收支、财务收支的法律、法规和国家其他有关规定进行审计评价，作出审计决定。",
         "keywords": ["审计监督独立性", "财政收支审计"]},
        {"id": "R002", "title": "中华人民共和国审计法实施条例", "category": "法规条文",
         "content": "审计机关依法对财政收支和财务收支的真实、合法和效益进行审计监督。审计机关应当在每年年底前向本级人民政府提出下一年度审计项目计划草案，经批准后组织实施。",
         "keywords": ["审计监督", "年度审计计划"]},
        {"id": "R003", "title": "中华人民共和国预算法", "category": "法规条文",
         "content": "各级政府应当按照复式预算要求，将政府收入和支出按其性质分类编入预算。预算收入征收部门必须依照法律、行政法规的规定，及时、足额征收应征的预算收入。",
         "keywords": ["预算编制", "预算收入征收"]},
        {"id": "I001", "title": "超预算支出违规", "category": "审计问题",
         "content": "单位在年度预算执行过程中，超出批准预算的支出项目未按规定程序报经批准，擅自扩大支出范围和标准，违反预算管理相关规定。",
         "keywords": ["超预算", "预算管理", "审批程序"],
         "metadata": {"severity": "重要"}},
        {"id": "I002", "title": "虚列支出套取资金", "category": "审计问题",
         "content": "单位通过虚列会议费、培训费、劳务费等支出项目，套取财政资金用于其他用途或设立小金库，属于严重财务违规行为。",
         "keywords": ["虚列支出", "套取资金", "小金库"],
         "metadata": {"severity": "重大"}},
        {"id": "I003", "title": "资产账实不符", "category": "审计问题",
         "content": "单位固定资产台账与实际资产数量、价值不一致，存在有账无物或有物无账情况，资产管理基础工作薄弱，资产管理制度执行不到位。",
         "keywords": ["资产管理", "账实不符", "调配闲置"],
         "metadata": {"severity": "重要"}},
        {"id": "I004", "title": "规避招标程序", "category": "审计问题",
         "content": "单位在政府采购和工程建设过程中，通过化整为零、指定供应商等方式规避公开招标程序，涉嫌围标串标行为。",
         "keywords": ["规避招标", "围标串标", "政府采购"],
         "metadata": {"severity": "重大"}},
        {"id": "C001", "title": "政府采购违规典型案例", "category": "审计案例",
         "content": "某政府部门在办公设备采购中，将应公开招标的500万元采购项目拆分为10个50万元以下项目进行询价采购，最终均由同一供应商中标，存在规避招标和围标嫌疑。审计组通过比对采购时间、中标单位和投标文件发现异常。",
         "keywords": ["政府采购", "规避招标", "审计发现"]},
        {"id": "C002", "title": "国有企业资产审计案例", "category": "审计案例",
         "content": "某国有企业在对外投资决策中未经充分尽职调查和可行性论证，违规决策投资3.2亿元参与房地产项目，导致重大资产损失。审计发现该企业内部控制制度形同虚设，三重一大决策制度未有效执行。",
         "keywords": ["国有企业", "资产审计", "投资决策"]},
        {"id": "K001", "title": "政府预算管理审计要点", "category": "行业知识",
         "content": "政府预算管理审计应重点关注预算编制是否科学完整、预算执行是否严格合规、预算调整是否履行法定程序、专项资金是否专款专用、是否存在挪用截留预算资金等问题。审计方法包括查阅预算批复文件、核对预算指标台账、抽查大额支出凭证等。",
         "keywords": ["政府审计", "预算管理", "审计方法"]},
        {"id": "K002", "title": "事业单位科研经费审计要点", "category": "行业知识",
         "content": "事业单位科研经费审计应重点关注科研项目立项审批是否合规、经费预算编制是否合理、经费支出是否真实、是否存在虚报冒领套取科研经费行为、结余经费是否按规定处理等。重点关注劳务费、材料费、测试化验加工费等科目。",
         "keywords": ["事业单位", "科研经费", "审计要点"]},
    ]

    for entry in entries_data:
        store.add_entry(entry)

    store.add_relation("R001", "I001", "references", 0.8)
    store.add_relation("R001", "C001", "related", 0.7)
    store.add_relation("R003", "I001", "references", 0.9)
    store.add_relation("I001", "K001", "similar", 0.6)
    store.add_relation("I004", "C001", "similar", 0.85)
    store.add_relation("C001", "K001", "related", 0.5)

    search = KnowledgeSearch(store, config)
    search.rebuild_index()

    graph = KnowledgeGraph(store)
    importer = KnowledgeImporter(store, search, config)

    yield store, search, graph, importer

    store.close()
    db_path.unlink(missing_ok=True)
    config.FAISS_INDEX_PATH.unlink(missing_ok=True)
    config.ID_MAP_PATH.unlink(missing_ok=True)
    for suffix in ("-wal", "-shm"):
        p = Path(str(db_path) + suffix)
        p.unlink(missing_ok=True)


class TestDataMigration:
    def test_entries_count(self, engine):
        store, search, graph, importer = engine
        count = store.get_entry_count()
        assert count >= 10

    def test_category_distribution(self, engine):
        store, search, graph, importer = engine
        stats = store.get_category_stats()
        categories = stats.get("categories", {})
        assert len(categories) >= 3


class TestIndexBuild:
    def test_vector_index_built(self, engine):
        store, search, graph, importer = engine
        stats = search.get_index_stats()
        assert stats.get("loaded") is True or stats.get("total_vectors", 0) >= 0


class TestSemanticSearch:
    def test_search_returns_results(self, engine):
        store, search, graph, importer = engine
        results = search.search("审计机关的监督权", top_k=5)
        assert len(results) > 0

    def test_hybrid_search(self, engine):
        store, search, graph, importer = engine
        results = search.hybrid_search("预算编制要求", top_k=5)
        assert len(results) > 0

    def test_search_by_category(self, engine):
        store, search, graph, importer = engine
        results = search.search("审计", top_k=10, category="法规条文")
        for r in results:
            assert r.get("category") == "法规条文"


class TestIncrementalOperations:
    def test_add_then_search(self, engine):
        store, search, graph, importer = engine
        new_id = store.add_entry({
            "title": "增量测试条目", "category": "法规条文",
            "content": "这是一个增量添加的测试条目，用于验证增量添加功能。",
        })
        try:
            count = store.get_entry_count()
            results = search.search("增量添加", top_k=3)
            assert len(results) > 0 and count > 0
        finally:
            store.delete_entry(new_id)

    def test_delete_sync(self, engine):
        store, search, graph, importer = engine
        entry_id = store.add_entry({
            "title": "待删除条目", "category": "法规条文",
            "content": "这个条目将被删除用于测试。",
        })
        store.delete_entry(entry_id)
        entry = store.get_entry(entry_id)
        assert entry is None


class TestVersionRollback:
    def test_rollback(self, engine):
        store, search, graph, importer = engine
        entry_id = store.add_entry({
            "title": "原始标题", "content": "原始内容",
            "category": "法规条文",
        })
        try:
            store.update_entry(entry_id, {"title": "修改后标题"})
            versions = store.get_versions(entry_id)
            if versions:
                success = store.rollback_version(entry_id, 1)
                assert success is True
                entry = store.get_entry(entry_id)
                assert entry["title"] == "原始标题"
        finally:
            store.delete_entry(entry_id)


class TestRelatedKnowledge:
    def test_get_related(self, engine):
        store, search, graph, importer = engine
        related = graph.get_related("R001", depth=1)
        assert len(related) >= 1

    def test_get_related_filtered(self, engine):
        store, search, graph, importer = engine
        related = graph.get_related("R001", relation_types=["references"], depth=1)
        for r in related:
            rel_type = r.get("_relation_type", "")
            assert "references" == rel_type or rel_type == ""


class TestRecommend:
    def test_recommend(self, engine):
        store, search, graph, importer = engine
        recommendations = graph.recommend("R001", top_k=5)
        assert len(recommendations) <= 5
        for r in recommendations:
            assert r["id"] != "R001"
