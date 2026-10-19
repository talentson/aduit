"""Phase 2 Task 4 — reindex 必须报"真的写进去几条"，不是"打算写几条"（N15 后半）。

证明边界写在这条文件的最上面，因为它决定每条断言值多少：

  - 本机 **没有安装 chromadb**（KNOWN_GAPS N64：仓库 pin `chromadb>=0.4.0,<0.5.0`
    在 cp312/Windows 上 `pip install --dry-run --only-binary :all:` 直接
    ResolutionImpossible），也没有 sentence-transformers，主机上没有 Ollama。
    所以 collection 这一侧是**桩** `StubCollection`。桩被刻意做成**会骗人**的：
      * `accepts_writes=False` → `upsert` 被调用、参数合法，但一条都没落进去
        （= "写入被接受 N 条" 与 "一条没写" 是可区分的两种状态）；
      * `reported_drift=N` → 落进去了但 `count()` 少报 N 条（= 局部段丢失）；
      * `count_raises=True` → `count()` 抛错（= 条数根本读不出来，state() 的 -1）。
    桩能证明的是"本仓库拿到什么数字、把什么数字交出去"，**证明不了**
    "真实 Chroma 落盘 3524 条"。后者是 BLOCKED（见本包 task-4-report 与 KNOWN_GAPS N15）。
  - 反过来"索引死了要显式失败"是真故障实测：缺失的 chromadb 就是那个坏依赖
    （另见 `tests/test_vector_wiring.py::test_reindex_over_a_broken_index_answers_503`）。
"""
from __future__ import annotations

import math
import sys
import types
from typing import Any

import pytest

import app.infrastructure.audit_models  # noqa: F401 - ORM registry 全量注册
from app.core.container import get_container
from app.infrastructure.database import get_session_context
from app.infrastructure.models import KnowledgeItem

# ─── 会骗人的桩 ───


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    num = sum(x * y for x, y in zip(a, b, strict=True))
    da = math.sqrt(sum(x * x for x in a))
    db = math.sqrt(sum(x * x for x in b))
    if da == 0.0 or db == 0.0:
        return 0.0
    return num / (da * db)


class StubCollection:
    """假 Chroma collection：三种"骗人"的方式都能表达（见模块 docstring）。"""

    def __init__(self, name: str) -> None:
        self.name = name
        self.records: dict[str, dict[str, Any]] = {}
        self.upsert_calls: list[dict[str, Any]] = []
        self.query_calls: list[dict[str, Any]] = []
        # 桩的"说谎开关"
        self.accepts_writes = True
        self.reported_drift = 0
        self.count_raises = False

    def upsert(self, **kwargs: Any) -> None:
        self.upsert_calls.append(kwargs)
        if kwargs.get("embeddings") is None:
            raise AssertionError(
                "upsert 没有显式传 embeddings：Chroma 会调用它自己的默认嵌入函数，"
                "于是「仓库的 embedder」与「索引里的向量空间」不是一回事"
            )
        if not self.accepts_writes:
            return  # 收下了，但一条没写 —— 曾经的静默失败形状
        ids = kwargs["ids"]
        docs = kwargs["documents"]
        metas = kwargs.get("metadatas") or [{} for _ in ids]
        embs = kwargs["embeddings"]
        assert len(ids) == len(docs) == len(embs), "写入入参长度不一致"
        for i, d, m, e in zip(ids, docs, metas, embs, strict=True):
            self.records[str(i)] = {"document": d, "metadata": m, "embedding": list(e)}

    def count(self) -> int:
        if self.count_raises:
            raise RuntimeError("chroma 段文件读不出来（模拟条数不可读）")
        return max(0, len(self.records) - self.reported_drift)

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self.query_calls.append(kwargs)
        if kwargs.get("query_embeddings") is None:
            raise AssertionError("query 走了 query_texts → 又回落到 Chroma 默认嵌入函数")
        target = list(kwargs["query_embeddings"][0])
        n = int(kwargs.get("n_results", 10))
        ranked = sorted(
            self.records.items(),
            key=lambda kv: _cosine(target, kv[1]["embedding"]),
            reverse=True,
        )[:n]
        picked = [rid for rid, _ in ranked]
        sims = [_cosine(target, self.records[r]["embedding"]) for r in picked]
        return {
            "ids": [picked],
            "documents": [[self.records[r]["document"] for r in picked]],
            "metadatas": [[self.records[r]["metadata"] for r in picked]],
            "distances": [[1.0 - s for s in sims]],
        }

    def delete(self, ids: list[str] | None = None) -> None:
        for i in ids or []:
            self.records.pop(str(i), None)


class StubClient:
    def __init__(self) -> None:
        self.collections: dict[str, StubCollection] = {}

    def get_or_create_collection(self, **kwargs: Any) -> StubCollection:
        name = str(kwargs.get("name"))
        if name not in self.collections:
            self.collections[name] = StubCollection(name)
        return self.collections[name]

    @property
    def collection(self) -> StubCollection:
        return self.collections["audit_knowledge"]


@pytest.fixture
def stub_chroma(monkeypatch: pytest.MonkeyPatch) -> StubClient:
    """把 `import chromadb` 顶成假模块（store 只在函数体内 import）。"""
    client = StubClient()
    module = types.ModuleType("chromadb")
    module.PersistentClient = lambda *a, **kw: client  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "chromadb", module)
    return client


@pytest.fixture
def hash_provider(monkeypatch: pytest.MonkeyPatch, isolated_settings) -> Any:
    """嵌入来源钉成 hash —— 确定性向量，桩上可断言（非语义，见 KNOWN_GAPS N15）。"""
    monkeypatch.setattr(isolated_settings, "embedding_provider", "hash", raising=True)
    return isolated_settings


@pytest.fixture
def fresh_seed() -> None:
    """把 `knowledge_init` 的全局单例清掉，让本条用例的 lifespan 真的播种一次。

    实测到的跨用例污染：`_global_initializer._initialized` 是**进程级**旗标，
    而 conftest 的 `reset_global_state` 不清它。第二条走 `client` 的用例因此
    拿到一个**空的**临时库（`/stats` 的 `total_items == 0`）却全是绿的 ——
    本文件所有端点级数字都依赖播种真的发生过，所以这里显式复位。
    """
    from app.core.knowledge_init import reset_global_initializer

    reset_global_initializer()
    yield
    reset_global_initializer()


async def _seed_items(count: int) -> list[str]:
    ids: list[str] = []
    async with get_session_context() as session:
        for i in range(count):
            item_id = f"11111111-1111-1111-1111-11111111111{i}"
            session.add(
                KnowledgeItem(
                    id=item_id,
                    title=f"法规条目 {i}",
                    content=f"《预算法》第十四条 第 {i} 款",
                    category="regulation",
                )
            )
            ids.append(item_id)
        await session.commit()
    return ids


async def _ready_store(stub: StubClient):
    """拿到 store 并在桩上完成初始化（缺失的 chromadb 已被顶掉）。"""
    vs = get_container().vector_store()
    await vs.aclose()  # 复位旗标，让下一次 initialize() 真的走桩
    await vs.initialize()
    assert vs.state()["available"] is True, vs.state()
    return vs


# ─── Step 1/3：sync_all_vectors 交出的是真值 ───


async def test_sync_all_vectors_returns_the_four_counts(
    stub_chroma: StubClient, hash_provider: Any
) -> None:
    """契约：`dict` 且键为 {requested, written, collection_count, mismatch}。"""
    await _seed_items(2)
    vs = await _ready_store(stub_chroma)
    svc = get_container().knowledge_service()

    result = await svc.sync_all_vectors()

    assert isinstance(result, dict), (
        f"仍返回 {type(result).__name__}：报不出「真的写进去几条」"
    )
    assert set(result) >= {"requested", "written", "collection_count", "mismatch"}, result
    assert result["requested"] == 2, result
    assert result["written"] == 2, result
    assert result["mismatch"] == 0, result
    assert result["collection_count"] == vs.state()["count"] == 2, result


async def test_sync_all_vectors_reports_written_not_requested(
    stub_chroma: StubClient, hash_provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """旧 bug：`add_documents` 静默 no-op，`count += len(docs)` 照样往上加，
    `/reindex` 于是能理直气壮报"已索引 3524 条"而库里一条都没有。"""
    await _seed_items(3)
    vs = await _ready_store(stub_chroma)
    svc = get_container().knowledge_service()

    async def _noop(_docs: list[dict]) -> int:
        return 0

    monkeypatch.setattr(vs, "add_documents", _noop)

    result = await svc.sync_all_vectors()
    assert result["requested"] == 3, result
    assert result["written"] == 0, result
    assert result["mismatch"] == 3, result


async def test_silent_index_loss_is_a_mismatch_even_when_writes_are_accepted(
    stub_chroma: StubClient, hash_provider: Any
) -> None:
    """真实 DB（临时库）↔ 桩 collection 的核对：写入被接受 3 条、collection 只报 0 条。

    这一条不等任何 monkeypatch：`upsert` 的入参合法、调用发生了，但条数对不上 ——
    只有"读 collection 的真实条数"才能发现它。
    """
    await _seed_items(3)
    await _ready_store(stub_chroma)
    stub_chroma.collection.accepts_writes = False
    svc = get_container().knowledge_service()

    result = await svc.sync_all_vectors()
    assert result["requested"] == result["written"] == 3, result
    assert result["collection_count"] == 0, result
    assert result["mismatch"] == 3, result
    assert len(stub_chroma.collection.upsert_calls) == 1, "写入根本没发生，测的就不是核对"


async def test_partial_index_loss_is_reported_as_partial_mismatch(
    stub_chroma: StubClient, hash_provider: Any
) -> None:
    """少报 1 条就是 1，不能被"全批成功"盖过去。"""
    await _seed_items(2)
    await _ready_store(stub_chroma)
    stub_chroma.collection.reported_drift = 1
    svc = get_container().knowledge_service()

    result = await svc.sync_all_vectors()
    assert result["written"] == 2, result
    assert result["collection_count"] == 1, result
    assert result["mismatch"] == 1, result


async def test_unreadable_count_is_minus_one_not_zero(
    stub_chroma: StubClient, hash_provider: Any
) -> None:
    """`count == -1`（读不出来）与 `count == 0`（空索引）是两个答案，不许塌成一个。"""
    await _seed_items(2)
    vs = await _ready_store(stub_chroma)
    stub_chroma.collection.count_raises = True
    svc = get_container().knowledge_service()

    result = await svc.sync_all_vectors()
    assert result["collection_count"] == -1, result
    assert result["collection_count"] != result["written"], result
    assert vs.state()["available"] is True, vs.state()

    # 对照组：索引活着、collection 真的是空的 —— 那是 0，不是 -1
    stub_chroma.collection.count_raises = False
    stub_chroma.collection.accepts_writes = False
    stub_chroma.collection.records.clear()
    empty_result = await svc.sync_all_vectors()
    assert empty_result["collection_count"] == 0, empty_result


# ─── Step 3 后半：/reindex 在 mismatch > 0 时是 503，不是 200 + 漂亮数字 ───
#
# 端点级用例走 `client`：TestClient 的 lifespan 会跑 `app/core/knowledge_init.py`，
# 于是临时库里是**真实语料 3524 条**（3106 regulations + 53 cases + 178 methods +
# 187 issues）。数字因此不许写死常量 —— 一律先问 `/stats` 拿 DB 条数再断言，
# 这也顺带把"3524"这个计划里的数字变成实测值（桩上的，不是真 Chroma 上的）。


def _db_total(client, auth_headers) -> int:
    r = client.get("/api/v1/knowledge/stats", headers=auth_headers)
    assert r.status_code == 200, r.text[:300]
    return int(r.json()["data"]["total_items"])


async def test_reindex_endpoint_returns_503_on_mismatch(
    stub_chroma: StubClient, hash_provider: Any, fresh_seed: None, client, auth_headers
) -> None:
    """collection 少报条数时：503 + 真实数字，绝不 200 + `{"indexed": 3524}`。"""
    total = _db_total(client, auth_headers)
    assert total >= 3524, f"语料没有播种，这条用例就没意义了：{total}"

    vs = get_container().vector_store()
    await vs.aclose()
    await vs.initialize()
    assert vs.state()["available"] is True, vs.state()
    stub_chroma.collection.reported_drift = 7

    r = client.post("/api/v1/knowledge/reindex", headers=auth_headers)
    assert r.status_code == 503, f"索引少报 7 条却返回成功：{r.status_code} {r.text[:400]}"
    body = r.json()
    assert body["code"] == "service_unavailable", body
    data = body["data"]
    assert data["mismatch"] == 7, data
    assert data["requested"] == data["written"] == total, data
    assert data["collection_count"] == total - 7, data


async def test_reindex_endpoint_returns_counts_when_consistent(
    stub_chroma: StubClient, hash_provider: Any, fresh_seed: None, client, auth_headers
) -> None:
    """走通时 200，且 data 里就是那四个数（前端/运维能直接对着 DB 核）。"""
    total = _db_total(client, auth_headers)
    assert total >= 3524, total

    vs = get_container().vector_store()
    await vs.aclose()
    await vs.initialize()
    assert vs.state()["available"] is True, vs.state()

    r = client.post("/api/v1/knowledge/reindex", headers=auth_headers)
    assert r.status_code == 200, r.text[:400]
    data = r.json()["data"]
    assert data["requested"] == data["written"] == total, data
    assert data["collection_count"] == total, data
    assert data["mismatch"] == 0, data


# ─── Step 4 前半：DB ↔ 索引 的一致性核对（verify_vector_consistency）───


def _load_reindex_script() -> Any:
    """按路径加载 `scripts/reindex_only.py`（`scripts` 不是包）。

    模块级只有 `sys.path.insert` + `setup_logging(...)`（实测只装 StreamHandler，
    不落文件），`main()` 有 `__main__` 守卫，所以导入不会碰 `data/`。
    """
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "scripts" / "reindex_only.py"
    spec = importlib.util.spec_from_file_location("reindex_only_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_verify_consistency_reports_missing_and_sample_gaps(
    stub_chroma: StubClient, hash_provider: Any
) -> None:
    """写入被"接受"却一条没落进去：条数级（missing）和抽样级（sample_missing）都要看见。"""
    await _seed_items(3)
    await _ready_store(stub_chroma)
    stub_chroma.collection.accepts_writes = False
    svc = get_container().knowledge_service()
    await svc.sync_all_vectors()

    result = await svc.verify_vector_consistency(sample_size=3)
    assert set(result) >= {
        "db_count", "collection_count", "missing", "extra", "sampled", "sample_missing", "mismatch",
    }, result
    assert result["db_count"] == 3, result
    assert result["collection_count"] == 0, result
    assert result["missing"] == 3, result
    assert result["sampled"] == 3, result
    assert result["sample_missing"] == 3, result
    # 上界断言（旧断言只有 `> 0`，双计也照样过）：`missing` 与 `sample_missing` 覆盖
    # 的是同一批条目，加起来就是"3 行的库说出不一致 6 条"—— 大于 DB 总条数的不一致
    # 在这个任务的主题下不成立。抽样落空作为独立信号仍然单独报（`sample_missing`）。
    assert result["mismatch"] == 3, result
    assert result["mismatch"] <= result["db_count"], (
        f"mismatch 双计了：不一致 {result['mismatch']} 条 > DB {result['db_count']} 条"
    )


async def test_verify_consistency_is_clean_after_a_matching_sync(
    stub_chroma: StubClient, hash_provider: Any
) -> None:
    """核对通过时每一项都是 0 —— 这才允许 `/reindex` 说 ok。"""
    await _seed_items(3)
    await _ready_store(stub_chroma)
    svc = get_container().knowledge_service()
    counts = await svc.sync_all_vectors()
    assert counts["mismatch"] == 0, counts

    result = await svc.verify_vector_consistency(sample_size=2)
    assert result["db_count"] == result["collection_count"] == 3, result
    assert result["missing"] == 0, result
    assert result["extra"] == 0, result
    assert result["sampled"] == 2, result
    assert result["sample_missing"] == 0, result
    assert result["mismatch"] == 0, result


async def test_verify_consistency_detects_stale_index_entries(
    stub_chroma: StubClient, hash_provider: Any
) -> None:
    """索引里留着 DB 已经没有了的条目（陈旧向量）也是不一致，方向与 missing 相反。"""
    await _seed_items(2)
    vs = await _ready_store(stub_chroma)
    svc = get_container().knowledge_service()
    await svc.sync_all_vectors()

    stub_chroma.collection.records["deadbeef-0000-0000-0000-000000000000"] = {
        "document": "早就删掉的条目\n但它还在索引里",
        "metadata": {"title": "早就删掉的条目", "category": "regulation"},
        "embedding": [0.0] * 383 + [1.0],
    }
    assert vs.state()["count"] == 2, "state() 的 count 是写后的缓存值，直接改桩不该动它"

    result = await svc.verify_vector_consistency(sample_size=1)
    assert vs.state()["count"] == 3, (
        "核对必须**当场读**条数：拿缓存值核对等于没核对"
    )
    assert result["extra"] == 1, result
    assert result["missing"] == 0, result
    assert result["mismatch"] == 1, result


async def test_verify_consistency_reports_unreadable_count_as_broken(
    stub_chroma: StubClient, hash_provider: Any
) -> None:
    """`count()` 读不出来（-1）时不许把 missing 当 0：全部条目都没核对上。"""
    await _seed_items(2)
    await _ready_store(stub_chroma)
    svc = get_container().knowledge_service()
    await svc.sync_all_vectors()

    stub_chroma.collection.count_raises = True
    result = await svc.verify_vector_consistency(sample_size=1)
    assert result["collection_count"] == -1, result
    assert result["missing"] == result["db_count"] == 2, result
    assert result["mismatch"] == 2, result
    assert result["mismatch"] <= result["db_count"], result
    assert svc._last_vector_error, "核对失败必须留在 _last_vector_error 里（/stats 读得到）"


class _StateOnlyStore:
    """老式句柄：只有 `state()`，没有任何公开的"当场读条数"口。

    它故意把 `count` 报成与 DB 相同的 2 —— 如果核对允许退回缓存值，
    `missing=0/extra=0/mismatch=0` 就是一场"照缓存报一致"的假验收。
    """

    def __init__(self, ids: list[str]) -> None:
        self._ids = ids

    def is_available(self) -> bool:
        return True

    def state(self) -> dict[str, Any]:
        return {
            "available": True, "initialized": True, "embedding": "legacy",
            "count": len(self._ids), "last_error": None,
        }

    async def search(self, query: str, top_k: int = 10) -> list[dict]:
        return [{"id": i, "content": "", "metadata": {}, "score": 0.0} for i in self._ids[:top_k]]

    async def add_documents(self, documents: list[dict]) -> int:
        return len(documents)


async def test_a_store_without_a_public_count_reader_is_not_verifiable(
    isolated_settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """探不到公开读数口时的形状必须是"不可核对"，不是"照缓存报一致"（F-1）。

    旧实现用 `getattr(vs, "_refresh_count")` 探**私有**钩子，探不到就只往
    `_last_vector_error` 写一句话、数字照旧交缓存值 —— 于是 mismatch=0，
    `/reindex` 拿到 200，那句警告只有 `/stats`、`/health` 读得到。
    """
    await _seed_items(2)
    svc = get_container().knowledge_service()
    legacy = _StateOnlyStore([f"11111111-1111-1111-1111-11111111111{i}" for i in range(2)])
    monkeypatch.setattr(svc, "vector_store", legacy)

    result = await svc.verify_vector_consistency(sample_size=0)
    assert result["db_count"] == 2, result
    assert result["collection_count"] == -1, (
        f"读不出条数时不许交缓存值冒充核对过：{result}"
    )
    assert result["missing"] == result["db_count"], result
    assert result["mismatch"] > 0, f"不可核对 ≠ 一致：{result}"
    assert result["mismatch"] <= result["db_count"], result
    assert svc._last_vector_error, (
        "不可核对这件事必须同时留在 _last_vector_error 里（/stats、/health 读得到）"
    )

    counts = await svc.sync_all_vectors()
    assert counts["collection_count"] == -1, counts
    assert counts["mismatch"] > 0, (
        f"sync_all_vectors 同样不许照缓存报一致（/reindex 的 503 判据就靠它）：{counts}"
    )


async def test_sampling_reaches_the_middle_of_the_corpus(
    stub_chroma: StubClient, hash_provider: Any
) -> None:
    """抽样必须**均匀跨全库**：恒取按 id 排序的前几条时，真 3524 条里中段坏掉永远采不到。

    形状：9 条全建好（条数级完全对得上）→ 删掉**正中间**那条 + 塞一条陈旧的补上，
    让 `db_count == collection_count`、`missing == extra == 0`。
    这时候唯一还能发现问题的就是逐条自检索 —— 而它必须真的采到那一条。
    """
    await _seed_items(9)
    await _ready_store(stub_chroma)
    svc = get_container().knowledge_service()
    counts = await svc.sync_all_vectors()
    assert counts["mismatch"] == 0, counts

    ids = sorted(stub_chroma.collection.records)  # 与核对一样的顺序：按 id 排序
    assert len(ids) == 9, ids
    mid = ids[4]
    del stub_chroma.collection.records[mid]
    stub_chroma.collection.records["99999999-9999-9999-9999-999999999999"] = {
        "document": "补位的陈旧条目\nDB 里根本没有它",
        "metadata": {"title": "补位的陈旧条目", "category": "regulation"},
        "embedding": [0.0] * 383 + [1.0],
    }

    result = await svc.verify_vector_consistency(sample_size=3)
    assert result["db_count"] == result["collection_count"] == 9, result
    assert result["missing"] == 0 and result["extra"] == 0, (
        f"条数级本该看不出问题，否则测的就不是抽样：{result}"
    )
    assert result["sampled"] == 3, result
    assert result["sample_missing"] == 1, (
        f"中段那一条（id={mid}）没被采到 —— 抽样还是从头取的：{result}"
    )
    assert result["mismatch"] == 1, result


def test_reindex_only_script_exit_codes() -> None:
    """脚本与端点复用同一条核对：不一致就非零退出，不许 `exit 0` + 漂亮数字。"""
    module = _load_reindex_script()
    counts = {"requested": 3, "written": 3, "collection_count": 3, "mismatch": 0}
    verify = {
        "db_count": 3, "collection_count": 3, "missing": 0, "extra": 0,
        "sampled": 1, "sample_missing": 0, "mismatch": 0,
    }
    assert module.exit_code(counts, verify) == 0
    assert module.exit_code({**counts, "mismatch": 1}, verify) != 0
    assert module.exit_code(counts, {**verify, "missing": 1}) != 0
    assert module.exit_code(counts, {**verify, "sample_missing": 1}) != 0
    # collection 条数读不出来（-1）= 索引是坏的，不是空的 → 也要非零
    assert module.exit_code({**counts, "collection_count": -1}, verify) != 0
    assert callable(module.main), "main() 必须把退出码返回给 __main__ 的 SystemExit"


# ─── Step 5：检索必须能返回非空，且 total=0 时看得出"没匹配"还是"索引死了" ───
#
# 桩的边界：`StubCollection.query` 按余弦排序返回 top_n。哈希嵌入（384 维 ±1/√384）
# **没有语义**，相近说法不会靠近，所以这里的"非空"证明的是**接线**（写入的向量真的被
# 检索路读到、id/score 真的回到响应体），不是检索质量。为了让它不流于形式，断言落在
# **具体 id** 上：用条目自己入索引时那串文本去查，它必须被查回来。


async def test_search_returns_the_written_item_with_a_score(
    stub_chroma: StubClient, hash_provider: Any, fresh_seed: None, client, auth_headers
) -> None:
    """写入 → 检索 的完整一条路：今天没有任何一条测试断言过检索非空。"""
    title = "预算法第十四条"
    content = "专项资金不得截留挪用，第 42 条，责令退回并追究责任人责任。"
    r = client.post(
        "/api/v1/knowledge/items",
        headers=auth_headers,
        json={"title": title, "content": content, "category": "regulation"},
    )
    assert r.status_code == 200, r.text[:300]
    item_id = r.json()["data"]["id"]

    vs = get_container().vector_store()
    await vs.aclose()
    await vs.initialize()
    rr = client.post("/api/v1/knowledge/reindex", headers=auth_headers)
    assert rr.status_code == 200, f"重建没通过核对，检索用例的前提就没了：{rr.text[:400]}"

    # 入索引的文本形状是 f"{title}\n{content}"（knowledge_service.sync_all_vectors），
    # 拿同一串文本查 → 同一条向量 → 它必须排在结果里。
    q = client.get(
        "/api/v1/knowledge/search",
        headers=auth_headers,
        params={"query": f"{title}\n{content}", "top_k": 10},
    )
    assert q.status_code == 200, q.text[:400]
    data = q.json()["data"]
    assert data["total"] >= 1, data
    assert any(h["id"] == item_id for h in data["results"]), (
        f"刚写进索引的条目被自己检索不回来：{[h['id'] for h in data['results']]}"
    )
    hit = next(h for h in data["results"] if h["id"] == item_id)
    # 评审 Minor 7：`isinstance(score, (int,float))` 连 `0.0` 都算过 —— 这是新字段
    # 唯一的端点级正向断言，必须真断。这里的量纲是 RRF 融合分（`_rrf_fuse`：
    # bm25_weight/(k+rank+1) + vector_weight/(k+rank+1)），所以它是**正的小数**，
    # 既不许是 0（等于"这条没有任何依据地排在前面"），也不该超过一条权重的和。
    assert isinstance(hit["score"], (int, float)), hit
    assert 0.0 < hit["score"] <= 1.0, f"分数不在本仓库检索给得出的量纲里：{hit}"
    # 前提是一次**刚成功的 reindex**，所以 `in ("healthy","empty",...)` 这种
    # 同义反复没有意义（评审 Minor 7）：应当就是 healthy。
    assert data["index_state"] == "healthy", data
    assert data["vector_used"] is True, f"命中的是关键词一路，向量这一路没参与：{data}"


async def test_zero_results_say_whether_the_index_is_dead_or_just_empty(
    stub_chroma: StubClient, hash_provider: Any, fresh_seed: None, client, auth_headers
) -> None:
    """同一个"查不到"的查询，索引空与索引死必须给出不同的 `index_state`。

    查询串刻意用一串既不是中文也不是数字的符号：实测 `"zzqqxx-1234-phantom"` 这种
    "乱码"在 3524 条语料上 **total==10** —— jieba 把 `1234` 切成 token，而语料里有的是
    数字 token，BM25 真就命中了。"随便一个乱码查询必然为空"这个前提是假的，
    所以这里用 `※§¶©«»`：分词结果为零个 token，三路（向量/BM25/DB）都无从匹配。
    """
    query = "※§¶©«»"

    vs = get_container().vector_store()
    await vs.aclose()
    await vs.initialize()
    rr = client.post("/api/v1/knowledge/reindex", headers=auth_headers)
    assert rr.status_code == 200, f"重建没通过核对：{rr.text[:400]}"

    # 1) 索引活着、里面没有内容 → empty
    #    这里**刻意不**手动刷新条数：旧实现靠 `await vs._refresh_count()`（私有钩子）
    #    才拿到 0，而用户可见的 `index_state` 走的是 `state()` 的缓存值 ——
    #    索引被外部掏空时响应会说 healthy。条数只允许一种新鲜度（F-1）。
    stub_chroma.collection.records.clear()
    r_empty = client.get(
        "/api/v1/knowledge/search", headers=auth_headers, params={"query": query}
    )
    assert r_empty.status_code == 200, r_empty.text[:300]
    d_empty = r_empty.json()["data"]
    assert d_empty["total"] == 0, d_empty
    assert d_empty["index_state"] == "empty", (
        f"索引已被外部掏空，响应仍按写后缓存值说话：{d_empty}"
    )
    assert d_empty["vector_used"] is False, d_empty

    # /stats 是同一个数字的另一个用户可见读点，不许给出第二种说法。
    s = client.get("/api/v1/knowledge/stats", headers=auth_headers)
    assert s.status_code == 200, s.text[:300]
    assert s.json()["data"]["vector_status"] == "empty", s.json()["data"]

    # 2) 索引死了（句柄还在但可用性为 False）→ unavailable
    await vs.aclose()
    r_dead = client.get(
        "/api/v1/knowledge/search", headers=auth_headers, params={"query": query}
    )
    assert r_dead.status_code == 200, r_dead.text[:300]
    d_dead = r_dead.json()["data"]
    assert d_dead["total"] == 0, d_dead
    assert d_dead["index_state"] == "unavailable", d_dead
    assert d_dead["index_state"] != d_empty["index_state"], "空索引与死索引长成一个答案"


# ─── F-2：`vector_used` 不得跨请求假阳性 ───


async def test_empty_query_does_not_inherit_the_previous_requests_vector_hits(
    stub_chroma: StubClient, hash_provider: Any, fresh_seed: None, client, auth_headers
) -> None:
    """复位点必须在**请求入口**，不在 `_try_vector_search` 里。

    `search()` 有一条 `if not query or not query.strip(): return []` 的早退，
    而复位原来写在 `_try_vector_search` 内 —— 早退绕过它，消费点
    `app/api/knowledge.py` 又无条件把 `(svc.last_search_vector_hits() or 0) > 0`
    写进响应体，于是**空 query 的请求拿到的是上一位请求的向量命中数**。
    这个字段本轮刚从"带外轮询"升格成"每请求契约字段"，复位点必须跟着上移。
    4 个检索入口里 `/regulation/{issue_category}` 传的就是可能为空的类别串。
    """
    title = "预算法第十四条"
    content = "专项资金不得截留挪用，第 42 条，责令退回并追究责任人责任。"
    r = client.post(
        "/api/v1/knowledge/items",
        headers=auth_headers,
        json={"title": title, "content": content, "category": "regulation"},
    )
    assert r.status_code == 200, r.text[:300]

    vs = get_container().vector_store()
    await vs.aclose()
    await vs.initialize()
    rr = client.post("/api/v1/knowledge/reindex", headers=auth_headers)
    assert rr.status_code == 200, rr.text[:400]

    # 第 1 次：正常查询，向量一路确实有命中
    first = client.get(
        "/api/v1/knowledge/search",
        headers=auth_headers,
        params={"query": f"{title}\n{content}", "top_k": 10},
    )
    assert first.status_code == 200, first.text[:400]
    d1 = first.json()["data"]
    assert d1["vector_used"] is True, f"前提没了：第一次就没走向量一路 {d1}"

    # 第 2 次：空 keyword 的请求（`/regulations` 的 `keyword` 默认为空串）
    second = client.get("/api/v1/knowledge/regulations", headers=auth_headers)
    assert second.status_code == 200, second.text[:400]
    d2 = second.json()["data"]
    assert d2["total"] == 0, d2
    assert d2["vector_used"] is False, (
        f"空 query 的请求继承了上一位请求的向量命中数：{d1} → {d2}"
    )

    # 纯空白同样算空请求
    third = client.get(
        "/api/v1/knowledge/issues", headers=auth_headers, params={"keyword": "   "}
    )
    assert third.status_code == 200, third.text[:400]
    d3 = third.json()["data"]
    assert d3["total"] == 0, d3
    assert d3["vector_used"] is False, f"纯空白 query 也绕过了复位：{d1} → {d3}"


# ─── F-3：三处"说法与事实不一致"的小账 ───


def test_reindex_status_helper_stops_calling_an_empty_database_a_success() -> None:
    """空库重建：`requested == 0` 时状态必须另标，不能报 `ok`。

    今天 200 + `{requested:0, written:0, collection_count:0, mismatch:0, status:"ok"}`
    与退出码 0，配上 N66（同一进程里第二条 `client` 用例拿到空临时库）就是本轮最该
    红着的一盏灯：换机清单第①步"播种 3524 条"如果没发生，这四个 0 会被读成验收通过。

    这一条打的是 `/reindex` 与脚本**共用**的那句判定（端点里 `status` 字段就由它产生）。
    """
    from app.services.knowledge_service import reindex_status

    empty = {"requested": 0, "written": 0, "collection_count": 0, "mismatch": 0}
    assert reindex_status(empty) == "empty", reindex_status(empty)

    built = {"requested": 3524, "written": 3524, "collection_count": 3524, "mismatch": 0}
    assert reindex_status(built) == "ok", reindex_status(built)

    # 部分写成的既不是 ok 也不是 empty（0 条与"没写成"是两种说法）
    partial = {"requested": 3524, "written": 100, "collection_count": 100, "mismatch": 3424}
    assert reindex_status(partial) == "mismatch", reindex_status(partial)

    # repo 未注入的早退：-1 是"读不出"，不是"建好了"
    assert reindex_status({"requested": 0, "written": 0, "collection_count": -1,
                           "mismatch": 0}) == "unverified", "早退那一路不许报成空库成功"


async def test_reindex_endpoint_still_reports_ok_for_a_populated_database(
    stub_chroma: StubClient, hash_provider: Any, fresh_seed: None, client, auth_headers
) -> None:
    """`status` 这个新字段在正常路上仍然是 `ok`，且四个数照旧对得上 DB。"""
    total = _db_total(client, auth_headers)
    assert total >= 3524, total
    vs = get_container().vector_store()
    await vs.aclose()
    await vs.initialize()

    r = client.post("/api/v1/knowledge/reindex", headers=auth_headers)
    assert r.status_code == 200, r.text[:400]
    data = r.json()["data"]
    assert data["status"] == "ok", data
    assert data["requested"] == data["written"] == total, data


def test_reindex_script_says_when_there_was_nothing_to_build() -> None:
    """脚本侧同一件事：退出码仍 0（不是失败），但打印必须明说"库里 0 条，没东西可建"。"""
    module = _load_reindex_script()
    counts = {"requested": 0, "written": 0, "collection_count": 0, "mismatch": 0}
    verify = {
        "db_count": 0, "collection_count": 0, "missing": 0, "extra": 0,
        "sampled": 0, "sample_missing": 0, "mismatch": 0,
    }
    line = module.empty_db_note(counts)
    assert "0 条" in line and "没东西可建" in line, line
    # 这句话必须自带否定，不能让"四个 0"被单独读成验收通过
    assert ("不算" in line or "不等于" in line), f"这一行没把'不是成功'说出来：{line}"
    assert "N15" in line, f"没有与换机清单第①步闭环：{line}"
    # 库里有条目时不该出现这条（否则日志里两句真话互相打脸）
    assert module.empty_db_note({"requested": 3524, "written": 3524,
                                 "collection_count": 3524, "mismatch": 0}) == ""
    # 退出码保持 0 —— 这是"无事可做"，不是"做坏了"
    assert module.exit_code(counts, verify) == 0


def test_knowledge_init_summary_does_not_say_completed_when_it_failed() -> None:
    """`knowledge_init.py` 那一行：有 errors 时不许无条件 INFO 报"初始化完成"。"""
    import logging

    from app.core.knowledge_init import KnowledgeInitializer

    ok = {
        "seed_loaded": 3524, "vectors_built": 3524, "graph_entities": 10,
        "graph_relations": 20, "semantic_embedding": False, "errors": [],
        "vector_counts": {"requested": 3524, "written": 3524, "collection_count": 3524,
                          "mismatch": 0},
        "took_ms": 1234,
    }
    level, msg = KnowledgeInitializer._completion_log(ok)
    assert level == logging.INFO, msg
    assert "初始化完成" in msg, msg

    broken = {**ok, "errors": ["vector_build: No module named 'chromadb'"]}
    level2, msg2 = KnowledgeInitializer._completion_log(broken)
    assert level2 == logging.ERROR, f"有 errors 还按 INFO 报完成：{msg2}"
    assert "初始化完成" not in msg2, msg2
    assert "chromadb" in msg2, msg2

    drifted = {
        **ok,
        "vector_counts": {"requested": 3524, "written": 3524, "collection_count": -1,
                          "mismatch": 3524},
    }
    level3, msg3 = KnowledgeInitializer._completion_log(drifted)
    assert level3 >= logging.WARNING, f"核对不过还报完成：{msg3}"
    assert "初始化完成" not in msg3, msg3

    empty = {**ok, "seed_loaded": 0, "vectors_built": 0,
             "vector_counts": {"requested": 0, "written": 0, "collection_count": 0,
                               "mismatch": 0}}
    level4, msg4 = KnowledgeInitializer._completion_log(empty)
    assert level4 >= logging.WARNING, f"空库被读成播种完成：{msg4}"
    assert "初始化完成" not in msg4, msg4


# ─── F-4：长命 AsyncClient 必须有关停路径 ───


async def test_closing_the_store_closes_the_async_client_its_embedder_holds(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """`app/knowledge/embedder.py` 现在持有长命 `AsyncClient`，旧实现每次 `async with` 自关，
    所以这是**本 diff 新引入**的回收面：`aclose()` 在 app 代码里曾经无人调用它。

    断的是"关掉 store 之后那个 client 是 closed 状态"——回收路径接通即可，
    不动 `embed_batch` 的复用逻辑（那条已有计数型断言）。
    """
    import httpx

    from app.infrastructure.vector.store import ChromaVectorStore, LazyEmbedder
    from app.knowledge.embedder import OllamaEmbedder

    made: list[Any] = []

    class TrackingClient(httpx.AsyncClient):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            made.append(self)

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embedding": [0.25] * 16})

    monkeypatch.setattr(httpx, "AsyncClient", TrackingClient)
    emb = OllamaEmbedder(
        base_url="http://127.0.0.1:1",
        model="nomic-embed-text",
        transport=httpx.MockTransport(_handler),
    )
    monkeypatch.setattr(
        "app.knowledge.embedder.create_embedder", lambda *a, **kw: (emb, True)
    )
    lazy = LazyEmbedder("ollama")
    vs = ChromaVectorStore(persist_dir=str(tmp_path / "chroma"), embedding_fn=lazy)

    await lazy.embed("《预算法》第十四条")
    assert len(made) == 1, made
    assert made[0].is_closed is False, "刚建好就该是活的"

    await vs.aclose()
    assert made[0].is_closed is True, (
        "store 关掉了，但它持有的 embedder 的 AsyncClient 还活着：连接池泄漏"
    )
    # 回收之后 LazyEmbedder 不再假装自己还是建好的
    assert lazy.built is False, "aclose 之后不该继续把已关闭的 inner 当可用"
    assert vs._embedding_fn is lazy, "aclose 不该把接线过的嵌入器丢掉"


def test_search_response_fields_are_backward_compatible() -> None:
    """新字段必须是可选的：旧调用方只给 total/results 也不能破。"""
    from app.api.schemas import KnowledgeSearchResponse

    legacy = KnowledgeSearchResponse(total=0, results=[], query="x")
    assert legacy.model_dump()["index_state"], "缺省值必须是可读的状态值，不能是空"
    assert legacy.model_dump()["vector_used"] is False, legacy
    assert set(KnowledgeSearchResponse.model_fields) >= {
        "total", "results", "query", "mode", "took_ms", "index_state", "vector_used",
    }


# ─── 移交项 2：批量重建不许 N 倍开连接 ───


async def test_ollama_embed_batch_reuses_a_single_client(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    """`embed_batch` 逐条 `_post` 而每次 `_post` 新建一个 AsyncClient →
    3524 条重建就是 3524 次建连（Step 4 要真跑批量重建，先把它收了）。"""
    import httpx

    from app.knowledge.embedder import OllamaEmbedder

    created: list[int] = []
    requests_seen: list[str] = []

    class CountingClient(httpx.AsyncClient):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            created.append(id(self))
            super().__init__(*args, **kwargs)

    def _handler(request: httpx.Request) -> httpx.Response:
        import json

        requests_seen.append(json.loads(request.content)["prompt"])
        return httpx.Response(200, json={"embedding": [0.5] * 16})

    monkeypatch.setattr(httpx, "AsyncClient", CountingClient)
    emb = OllamaEmbedder(
        base_url="http://127.0.0.1:1", model="nomic-embed-text",
        transport=httpx.MockTransport(_handler),
    )
    texts = [f"《预算法》第十四条 第 {i} 款" for i in range(6)]
    vectors = await emb.embed_batch(texts)

    assert len(vectors) == 6 and all(len(v) == 16 for v in vectors), vectors
    assert requests_seen == texts, "批量里有文本没发出去"
    assert len(set(created)) == 1, (
        f"embed_batch 建了 {len(set(created))} 个 AsyncClient：每条目一次 TLS/连接开销"
    )
    # 同一条路再打一次仍然只该有一个（复用，而不是每次都新建）
    await emb.embed_batch(["再来一条"])
    assert len(set(created)) == 1, created
    await emb.aclose()


