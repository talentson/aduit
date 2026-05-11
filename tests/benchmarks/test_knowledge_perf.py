import json
import tempfile
import time
from pathlib import Path

import pytest

from app.engine.config import EngineConfig
from app.engine.knowledge_store import KnowledgeStore
from app.engine.knowledge_search import KnowledgeSearch


PERF_SCALES = [
    pytest.param(100, id="N=100"),
    pytest.param(1000, id="N=1000"),
]


def _build_store_with_n_entries(n: int):
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    db_path = Path(tmp.name)
    tmp.close()
    store = KnowledgeStore(db_path)
    store.initialize()

    batch = []
    for i in range(n):
        batch.append({
            "title": f"测试条目{i:05d}",
            "content": f"这是第{i:05d}条审计知识内容，用于性能基准测试。包含审计相关的法律法规和案例信息。审计机关依照法律规定独立行使审计监督权，不受其他行政机关、社会团体和个人的干涉。审计机关依据有关法律法规进行审计评价，作出审计决定。各级政府应当按照预算要求编制和执行预算，加强财政资金管理监督。",
            "category": ["法规条文", "审计问题", "审计案例", "行业知识"][i % 4],
            "keywords": ["审计", "法律法规", "预算", "资产", "采购"][: i % 5 + 1],
        })
    store.bulk_insert(batch)

    return store, db_path


class TestKeywordSearchPerf:
    @pytest.mark.parametrize("n", PERF_SCALES)
    def test_keyword_search_latency(self, n):
        store, db_path = _build_store_with_n_entries(n)
        try:
            iterations = 10
            total = 0.0
            for _ in range(iterations):
                start = time.perf_counter()
                results = store.search_by_keyword("审计", limit=10)
                elapsed = (time.perf_counter() - start) * 1000
                total += elapsed
                assert isinstance(results, list)
            avg_ms = total / iterations
            assert avg_ms < 100, f"关键词检索 {n} 条: avg={avg_ms:.1f}ms（目标 <100ms）"
        finally:
            try:
                store.close()
            except Exception:
                pass
            try:
                db_path.unlink(missing_ok=True)
            except PermissionError:
                pass
            for s in ("-wal", "-shm"):
                Path(str(db_path) + s).unlink(missing_ok=True)


class TestBulkInsertPerf:
    def test_bulk_insert_100(self):
        store, db_path = _build_store_with_n_entries(0)
        try:
            batch = [
                {"title": f"bulk{i}", "content": f"批量插入测试内容{i:05d}，用于基准测试。",
                 "category": "法规条文"}
                for i in range(100)
            ]
            start = time.perf_counter()
            count = store.bulk_insert(batch)
            elapsed = time.perf_counter() - start
            assert count == 100
            assert elapsed < 5.0, f"批量插入100条: {elapsed:.2f}s（目标 <5s）"
        finally:
            store.close()
            db_path.unlink(missing_ok=True)
            for s in ("-wal", "-shm"):
                Path(str(db_path) + s).unlink(missing_ok=True)


class TestConcurrentReads:
    def test_concurrent_reads(self):
        import threading

        store, db_path = _build_store_with_n_entries(100)
        errors = []

        def reader():
            try:
                for _ in range(5):
                    entries = store.get_active_entries()
                    assert isinstance(entries, list)
            except Exception as e:
                errors.append(str(e))

        try:
            threads = [threading.Thread(target=reader) for _ in range(10)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            assert len(errors) == 0, f"并发读取错误: {errors}"
        finally:
            try:
                store.close()
            except Exception:
                pass
            try:
                db_path.unlink(missing_ok=True)
            except PermissionError:
                pass
            for s in ("-wal", "-shm"):
                try:
                    Path(str(db_path) + s).unlink(missing_ok=True)
                except PermissionError:
                    pass
