"""Phase 2 Task 3 — 嵌入必须真的接线，索引坏了必须说得出为什么。

本文件的证明边界写在明面上（这是本任务的目的，不是免责声明）：

  - 本 venv **没有安装 chromadb**（`requirements-core.txt:66` 声明了它，
    `pip list` 里没有），也没有 sentence-transformers，主机上没有 Ollama。
    所以"真实 Chroma 落盘 / 真实语义模型"只能在**桩**上证明：`fake_chroma`
    用一个假 `chromadb` 模块顶掉 `initialize()` 里那句 `import chromadb`，
    把 collection 收到的 kwargs、`upsert`/`query` 的入参逐字记下来。
    桩能证明的是"本仓库把哪个向量交给 Chroma、Chroma 有没有机会回落到它自己的
    默认嵌入函数"，证不了 chromadb 自己内部的行为。
  - 反过来，"依赖坏了必须显式失败"在本环境是**真故障实测**：缺失的 chromadb
    就是那个坏依赖，不需要桩（见 `test_initialize_never_raises_but_records_the_reason`
    与 `test_broken_index_answers_503_instead_of_an_empty_list`）。
"""
from __future__ import annotations

import asyncio
import sys
import threading
import time
import types
from typing import Any

import pytest

from app.core.container import get_container
from app.infrastructure.vector.store import LazyEmbedder, VectorUnavailable

# ─── 假 chromadb ───


class FakeCollection:
    """记录 Chroma 收到的每一项入参；隐式嵌入一律视为缺陷。"""

    def __init__(self, name: str, embedding_function: Any = None) -> None:
        self.name = name
        self.embedding_function = embedding_function
        self.records: dict[str, dict[str, Any]] = {}
        self.upsert_calls: list[dict[str, Any]] = []
        self.query_calls: list[dict[str, Any]] = []

    def upsert(self, **kwargs: Any) -> None:
        self.upsert_calls.append(kwargs)
        if kwargs.get("embeddings") is None:
            raise AssertionError(
                "upsert 没有显式传 embeddings —— Chroma 会调用它自己的默认嵌入函数，"
                "那正是本任务要消灭的'仓库 embedder 是死代码'"
            )
        ids = kwargs["ids"]
        docs = kwargs["documents"]
        metas = kwargs.get("metadatas") or [{} for _ in ids]
        embs = kwargs["embeddings"]
        assert len(ids) == len(docs) == len(embs), "写入入参长度不一致"
        for i, d, m, e in zip(ids, docs, metas, embs, strict=True):
            self.records[str(i)] = {"document": d, "metadata": m, "embedding": list(e)}

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self.query_calls.append(kwargs)
        if kwargs.get("query_embeddings") is None:
            raise AssertionError(
                "query 走了 query_texts → 又回落到 Chroma 默认嵌入函数"
            )
        target = list(kwargs["query_embeddings"][0])
        n = int(kwargs.get("n_results", 10))
        hit_ids = [rid for rid, rec in self.records.items() if rec["embedding"] == target]
        picked = hit_ids[:n]
        return {
            "ids": [picked],
            "documents": [[self.records[r]["document"] for r in picked]],
            "metadatas": [[self.records[r]["metadata"] for r in picked]],
            "distances": [[0.0 for _ in picked]],
        }

    def count(self) -> int:
        return len(self.records)

    def delete(self, ids: list[str] | None = None) -> None:
        for i in ids or []:
            self.records.pop(str(i), None)


class FakeClient:
    def __init__(self) -> None:
        self.collections: dict[str, FakeCollection] = {}
        self.created_kwargs: list[dict[str, Any]] = []

    def get_or_create_collection(self, **kwargs: Any) -> FakeCollection:
        self.created_kwargs.append(kwargs)
        name = str(kwargs.get("name"))
        if name not in self.collections:
            self.collections[name] = FakeCollection(name, kwargs.get("embedding_function"))
        return self.collections[name]


@pytest.fixture
def fake_chroma(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    """把 `import chromadb` 顶成假模块（store 只在函数体内 import）。"""
    client = FakeClient()
    module = types.ModuleType("chromadb")
    module.PersistentClient = lambda *a, **kw: client  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "chromadb", module)
    return client


@pytest.fixture
def hash_provider(monkeypatch: pytest.MonkeyPatch, isolated_settings) -> Any:
    """把嵌入来源显式钉成 hash —— 确定性向量，桩上可断言。"""
    monkeypatch.setattr(isolated_settings, "embedding_provider", "hash", raising=True)
    return isolated_settings


class BoomEmbedder:
    """嵌入端点挂了的样子：只有异常，没有零向量。"""

    def __init__(self) -> None:
        self.calls = 0

    async def embed(self, text: str) -> list[float]:
        self.calls += 1
        raise RuntimeError("embedding endpoint down")

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        raise RuntimeError("embedding endpoint down")


class ZeroVectorEmbedder:
    """旧降级的形状：端点不可达时补零。批量里只坏一条也算坏。"""

    def __init__(self, zero_at: int | None = None) -> None:
        self._zero_at = zero_at

    def _vec(self, i: int) -> list[float]:
        if self._zero_at is None or self._zero_at == i:
            return [0.0] * 8
        return [0.5] * 8

    async def embed(self, text: str) -> list[float]:
        return self._vec(0)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(i) for i in range(len(texts))]


# ─── A. 接线：仓库的 embedder 必须真的在服务路径上 ───


async def test_container_injects_an_embedder_not_none(isolated_settings) -> None:
    """`embedding_fn=None # 延迟注入` 那句注释曾经的含义是"以后会接"。"""
    vs = get_container().vector_store()
    assert vs._embedding_fn is not None, "容器仍在传 None：Chroma 默认嵌入函数是实际服务方"
    assert isinstance(vs._embedding_fn, LazyEmbedder), type(vs._embedding_fn)


async def test_state_reports_the_wired_embedder_not_chroma_default(isolated_settings) -> None:
    vs = get_container().vector_store()
    await vs.initialize()
    state = vs.state()
    assert set(state) == {"available", "initialized", "embedding", "count", "last_error"}
    assert state["embedding"] != "chroma-default", state


async def test_collection_is_created_with_our_embedding_function(
    fake_chroma: FakeClient, hash_provider: Any
) -> None:
    vs = get_container().vector_store()
    await vs.initialize()
    assert vs.state()["available"] is True, vs.state()
    kwargs = fake_chroma.created_kwargs[0]
    assert kwargs.get("embedding_function") is not None, (
        "没传 embedding_function 时 Chroma 会挂上 DefaultEmbeddingFunction（下载 ONNX）"
    )


async def test_write_and_read_go_through_the_repos_embedder(
    fake_chroma: FakeClient, hash_provider: Any
) -> None:
    """写入与查询都必须用**我们自己**的向量，且检索拿得到非空结果。

    旧状态：仓库 embedder 零调用点，检索永远 []，没有任何一条测试断言过
    "检索能返回东西"。这里同时钉住非空、显式 embeddings、以及 add_documents
    的返回条数。
    """
    vs = get_container().vector_store()
    await vs.initialize()
    text = "《预算法》第十四条：经人民代表大会批准的预算，非经法定程序，不得调整。"
    written = await vs.add_documents(
        [{"id": "k1", "content": text, "metadata": {"category": "法规"}}]
    )
    assert written == 1, "add_documents 必须返回真实写入条数（Task 4 要的是真值计数）"
    upsert = fake_chroma.collections["audit_knowledge"].upsert_calls[0]
    assert upsert["embeddings"] is not None and len(upsert["embeddings"]) == 1
    first_vec = list(upsert["embeddings"][0])
    assert [x for x in first_vec if x != 0.0], "写入了零向量 = 索引里种垃圾距离"

    hits = await vs.search(text, top_k=3)
    assert len(hits) == 1, f"索引健康且有匹配却返回空：{hits}"
    assert hits[0]["id"] == "k1"
    assert vs.state()["count"] == 1, vs.state()


# ─── B. 显式失败：死的索引不能长成"没匹配上" ───


async def test_embedder_failure_is_loud_not_zero_vector(
    fake_chroma: FakeClient, hash_provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """embedder.py 曾经的 `[0.0] * dim` 降级：静默写进索引，之后每条检索的距离
    都"看着像结果"。现在必须炸在调用点上。"""
    vs = get_container().vector_store()
    await vs.initialize()
    boom = BoomEmbedder()
    monkeypatch.setattr(vs, "_embedding_fn", boom)
    with pytest.raises(VectorUnavailable):
        await vs.add_documents([{"id": "1", "content": "《预算法》第十四条", "metadata": {}}])
    assert boom.calls == 1
    # 零向量绝不能进索引
    assert fake_chroma.collections["audit_knowledge"].records == {}
    assert vs.state()["last_error"], "失败必须留在 state 里读得到"


async def test_zero_vector_from_an_embedder_is_refused(
    fake_chroma: FakeClient, hash_provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """即使某个 embedder 自己退回零向量，store 也不能照单全收。"""
    vs = get_container().vector_store()
    await vs.initialize()
    monkeypatch.setattr(vs, "_embedding_fn", ZeroVectorEmbedder())
    with pytest.raises(VectorUnavailable):
        await vs.add_documents([{"id": "z", "content": "任何内容", "metadata": {}}])
    assert fake_chroma.collections["audit_knowledge"].records == {}


async def test_one_zero_vector_in_a_batch_is_refused(
    fake_chroma: FakeClient, hash_provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """批量里只有一条补零（旧降级的真实形状）也不能进索引 —— 垃圾距离不挑数量。"""
    vs = get_container().vector_store()
    await vs.initialize()
    monkeypatch.setattr(vs, "_embedding_fn", ZeroVectorEmbedder(zero_at=1))
    with pytest.raises(VectorUnavailable, match="零向量"):
        await vs.add_documents(
            [
                {"id": "a", "content": "第一条", "metadata": {}},
                {"id": "b", "content": "第二条", "metadata": {}},
            ]
        )
    assert fake_chroma.collections["audit_knowledge"].records == {}


async def test_search_on_dead_index_raises_instead_of_empty(isolated_settings) -> None:
    """`total=0` 必须能分清"没匹配"和"索引死了"。"""
    vs = get_container().vector_store()
    await vs.initialize()
    vs._available = False
    with pytest.raises(VectorUnavailable):
        await vs.search("预算法 第十四条", top_k=3)


async def test_empty_index_and_broken_index_are_different_answers(
    fake_chroma: FakeClient, hash_provider: Any
) -> None:
    """空索引：`available=True, count=0`，检索回 []（确实没匹配）。
    坏索引：`available=False`，检索抛 503。两者不许共用一个答案。"""
    vs = get_container().vector_store()
    await vs.initialize()
    # 嵌入器还没被调用过，所以标签是 unbuilt:hash —— 但它绝不是 "chroma-default"。
    assert vs.state() == {
        "available": True,
        "initialized": True,
        "embedding": "unbuilt:hash",
        "count": 0,
        "last_error": None,
    }
    assert await vs.search("没有任何条目的查询词", top_k=3) == []
    # 检索走过后，标签变成实际服务的嵌入器
    assert vs.state()["embedding"] == "hash-384", vs.state()

    vs._available = False
    with pytest.raises(VectorUnavailable):
        await vs.search("没有任何条目的查询词", top_k=3)


async def test_initialize_never_raises_but_records_the_reason(isolated_settings) -> None:
    """真故障实测：本 venv 未安装 chromadb，初始化必须"活着但说清楚为什么不可用"。

    启动不能因为索引挂掉而死；但"降级"不等于"看不出来"。
    """
    if importlib_available("chromadb"):
        pytest.skip("本机装了 chromadb，缺失依赖这条路径不适用")
    vs = get_container().vector_store()
    await vs.initialize()  # 不抛
    state = vs.state()
    assert state["available"] is False, state
    assert state["initialized"] is True, state
    assert state["count"] == -1, f"读不到的条数必须是 -1（坏），不是 0（空）：{state}"
    assert state["last_error"] and "chromadb" in state["last_error"], state


async def test_add_documents_on_dead_index_raises_instead_of_no_op(isolated_settings) -> None:
    """旧行为：静默 return None —— 调用方以为这条知识"已经进了索引"。"""
    vs = get_container().vector_store()
    await vs.initialize()
    with pytest.raises(VectorUnavailable):
        await vs.add_documents([{"id": "1", "content": "x", "metadata": {}}])


async def test_reindex_over_a_broken_index_answers_503(client, auth_headers) -> None:
    """端点级实测（无桩）：chromadb 缺失时 /knowledge/reindex 必须 503。

    旧响应：`{"indexed": 0, "status": "ok"}` —— 管理员看到"重建完成 0 条"，
    新响应：503 + code=service_unavailable + 可读的 last_error。
    """
    r = client.post("/api/v1/knowledge/reindex", headers=auth_headers)
    assert r.status_code == 503, f"索引死了却返回成功：{r.status_code} {r.text[:300]}"
    body = r.json()
    assert body["code"] == "service_unavailable", body
    assert "向量" in body["message"], body


async def test_stats_vector_status_is_derived_from_state(client, auth_headers) -> None:
    """/stats 的 vector_status 不再由 `_initialized` 决定。"""
    r = client.get("/api/v1/knowledge/stats", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()["data"]
    vs = get_container().vector_store()
    state = vs.state()
    if state["available"]:
        assert data["vector_status"] in ("healthy", "empty"), data
    else:
        assert data["vector_status"] == "unavailable", data
        assert data["vector_detail"]["last_error"], data
    assert data["vector_detail"]["embedding"] == state["embedding"], data
    assert data["embedding"] == state["embedding"], data
    assert data["vector_count"] == state["count"], data


# ─── C. 嵌入层：降级必须是显式选择 ───


def test_create_embedder_auto_raises_instead_of_hash_fallback(monkeypatch) -> None:
    """embedder.py:263-265 的 `except Exception: pass` + 返回 HashEmbedding：
    语义嵌入没起来，调用方却拿到一个"看起来能用"的哈希向量，索引里从此是垃圾。"""
    from app.knowledge.embedder import HashEmbedding, create_embedder

    monkeypatch.setattr(
        "app.knowledge.embedder.SentenceTransformerEmbedder._ensure_loaded",
        lambda self: (_ for _ in ()).throw(RuntimeError("模型下载失败")),
    )
    with pytest.raises(RuntimeError, match="语义嵌入"):
        create_embedder(provider="auto")
    # 显式 hash 才是允许降级的路径
    embedder, is_semantic = create_embedder(provider="hash")
    assert isinstance(embedder, HashEmbedding)
    assert is_semantic is False


def test_create_embedder_rejects_an_unknown_provider() -> None:
    from app.knowledge.embedder import create_embedder

    with pytest.raises(ValueError, match="embedding_provider"):
        create_embedder(provider="bert-base")


def test_config_has_an_explicit_embedding_provider_field() -> None:
    from app.core.config import Settings

    fields = set(Settings.model_fields)
    assert "embedding_provider" in fields
    assert Settings.model_fields["embedding_provider"].default == "auto"


async def test_cached_embedder_propagates_failure_instead_of_zero_vector() -> None:
    from app.knowledge.embedder import CachedEmbedder

    ce = CachedEmbedder(BoomEmbedder())  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="embedding endpoint down"):
        await ce.embed("审计法")
    with pytest.raises(RuntimeError, match="embedding endpoint down"):
        await ce.embed_batch(["审计法", "预算法"])


async def test_lazy_embedder_builds_once_and_labels_itself(monkeypatch) -> None:
    from app.knowledge.embedder import HashEmbedding

    builds = {"n": 0}

    def _fake_create(model_name: str | None = None, *, provider: str | None = None):
        builds["n"] += 1
        assert provider == "hash"
        return HashEmbedding(8), False

    monkeypatch.setattr("app.knowledge.embedder.create_embedder", _fake_create)
    lazy = LazyEmbedder("hash")
    assert lazy.built is False
    assert lazy.provider_label == "unbuilt:hash", lazy.provider_label
    vec = await lazy.embed("预算法")
    assert len(vec) == 8
    assert lazy.built is True
    assert lazy.provider_label == "hash-8", lazy.provider_label
    await lazy.embed("预算法")
    assert builds["n"] == 1, "首次之后不得反复重建（模型加载是秒级 IO）"


async def test_lazy_embedder_failure_is_loud_and_bounded(monkeypatch) -> None:
    """构建失败：抛 VectorUnavailable（不是悄悄换个模型），且冷却窗口内不再重试。"""
    attempts = {"n": 0}

    def _boom(model_name: str | None = None, *, provider: str | None = None):
        attempts["n"] += 1
        raise RuntimeError("模型下不动")

    monkeypatch.setattr("app.knowledge.embedder.create_embedder", _boom)
    lazy = LazyEmbedder("auto")
    with pytest.raises(VectorUnavailable, match="模型下不动"):
        await lazy.embed("审计法")
    assert lazy.last_error and "模型下不动" in lazy.last_error
    with pytest.raises(VectorUnavailable):
        await lazy.embed("审计法")
    assert attempts["n"] == 1, f"冷却期内不应重复触发秒级模型加载：{attempts['n']} 次"


async def test_ollama_embedder_surfaces_http_500(tmp_path) -> None:
    """provider=ollama 时用的是 httpx 真调用；HTTP 500 必须抛可读的 RuntimeError。

    注：这里用 `httpx.MockTransport` 桩掉传输层（不是新依赖，requirements 里
    已有 httpx），主机上并没有 Ollama 可打。

    F-2：旧断言是 `pytest.raises(Exception)` + `assert not isinstance(exc.value,
    IndexError)` —— 任何异常都能通过，连它注释里声称要防的"解析出零向量"都不归它管
    （那种假成功根本不抛异常，`raises` 会直接判失败）。这里按实现改成真断言：
    `OllamaEmbedder.embed` 把 `raise_for_status()` 的失败统一包成 `RuntimeError`
    （`app/knowledge/embedder.py:331-341`），消息形如
    `Ollama 嵌入请求失败（{base_url} model={model}）：{内层异常类型名}: {内层消息}`，
    所以定位信息只有状态码/URL/模型名这几样 —— 响应体文本不在里面（`raise_for_status`
    不带 body），断言只写实现真给得出的东西。
    """
    import httpx

    from app.knowledge.embedder import OllamaEmbedder

    seen: list[dict[str, Any]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        import json as _json

        seen.append(_json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"embedding": [0.5, -0.25, 0.125]})

    emb = OllamaEmbedder(
        base_url="http://127.0.0.1:1",
        model="nomic-embed-text",
        transport=httpx.MockTransport(_handler),
    )
    vec = await emb.embed("预算法 第十四条")
    assert vec == [0.5, -0.25, 0.125]
    assert seen and seen[0]["model"] == "nomic-embed-text"
    assert emb.provider_label == "ollama:nomic-embed-text"

    def _down(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="model not found")

    emb2 = OllamaEmbedder(
        base_url="http://127.0.0.1:1",
        model="nomic-embed-text",
        transport=httpx.MockTransport(_down),
    )
    with pytest.raises(RuntimeError) as exc:
        await emb2.embed("预算法")
    message = str(exc.value)
    # 不是裸 RuntimeError(...)：包装层要能指出是哪条嵌入请求、哪个端点、哪个模型挂了
    assert message.startswith("Ollama 嵌入请求失败（"), message
    assert "http://127.0.0.1:1" in message, message
    assert "nomic-embed-text" in message, message
    assert "500" in message, message
    assert "HTTPStatusError" in message, message
    # 旧降级的形状（补零向量继续用）不许以任何形式回到这条路径上
    assert emb2.dimension == 0, "失败之后不得把维度记成'已经拿到过向量'"


async def test_ollama_embedder_reports_unreachable_endpoint(
    fake_chroma: FakeClient, hash_provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-2 新增：真的"端点不可达"（`httpx.ConnectError`），不是 HTTP 500。

    这条才是"索引死了读得见"的正题：不可达 → `OllamaEmbedder` 上抛可读 `RuntimeError`
    → `store._embed` 把任意嵌入故障变成 503 并把原因写进 `state()["last_error"]`，
    检索**不会**长成 `[]`（"没匹配上"）。
    """
    import httpx

    from app.knowledge.embedder import OllamaEmbedder

    def _refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    def _make_ollama_transport_embedder() -> OllamaEmbedder:
        return OllamaEmbedder(
            base_url="http://127.0.0.1:1",
            model="nomic-embed-text",
            transport=httpx.MockTransport(_refuse),
        )

    # 1) 直接打嵌入器：失败上抛，原因里带端点与模型，读得出来是哪条依赖挂了
    emb = _make_ollama_transport_embedder()
    with pytest.raises(RuntimeError) as exc:
        await emb.embed("预算法 第十四条")
    message = str(exc.value)
    assert "ConnectError" in message, message
    assert "connection refused" in message, message
    assert "http://127.0.0.1:1" in message, message
    assert "nomic-embed-text" in message, message

    # 2) 走完整链路：LazyEmbedder 接线 + store，原因必须落到 state() 里可读
    monkeypatch.setattr(
        "app.knowledge.embedder.create_embedder",
        lambda model_name=None, *, provider=None: (_make_ollama_transport_embedder(), True),
    )
    vs = get_container().vector_store()
    await vs.initialize()
    assert vs.state()["available"] is True, vs.state()
    lazy = LazyEmbedder("ollama")
    monkeypatch.setattr(vs, "_embedding_fn", lazy)

    with pytest.raises(VectorUnavailable):
        await vs.search("预算法 第十四条", top_k=3)

    state = vs.state()
    assert "connection refused" in (state["last_error"] or ""), state
    assert "ConnectError" in (state["last_error"] or ""), state
    # 挂了的是哪个嵌入器也要读得出来（不是 "chroma-default"、不是 "unknown"）
    assert state["embedding"] == "ollama:nomic-embed-text", state
    assert lazy.built is True, "端点不可达 ≠ 构建失败：模型没下载、连接才失败"


# ─── D. 健康检查读真值 ───


class _StubStore:
    def __init__(self, state: dict[str, Any]) -> None:
        self._state = state

    def state(self) -> dict[str, Any]:
        return self._state


class _StubContainer:
    def __init__(self, vs: Any) -> None:
        self._vs = vs

    def has(self, name: str) -> bool:
        return True

    def vector_store(self) -> Any:
        return self._vs


def test_health_embedding_check_uses_state_not_initialized_flag() -> None:
    from app.core.health import HealthChecker

    broken = _StubContainer(
        _StubStore(
            {
                "available": False,
                "initialized": True,
                "embedding": "unbuilt:auto",
                "count": -1,
                "last_error": "No module named 'chromadb'",
            }
        )
    )
    s = HealthChecker(container=broken)._check_embedding()
    assert s.status == "unavailable", "旧实现从 _initialized 判 ready —— 索引死了也报绿"
    assert s.details["count"] == -1
    assert "chromadb" in (s.message or "")

    healthy = _StubContainer(
        _StubStore(
            {
                "available": True,
                "initialized": True,
                "embedding": "ollama:nomic-embed-text",
                "count": 3524,
                "last_error": None,
            }
        )
    )
    st2 = HealthChecker(container=healthy)._check_embedding()
    assert st2.status == "ready"
    assert st2.details["count"] == 3524


async def test_no_residual_health_reader_can_claim_ready_for_a_dead_index() -> None:
    """F-1：`app/api/deps.py` 的 `get_embedding_health()` 是本仓库**最后一处**
    会谎报向量健康状态的读点（`health.py` 在 Task 3 已改读 `state()`）。

    它的两条谎：
      - `_initialized=True` 只说明"试过"，试过且失败同样是 True → 死索引报 ready；
      - `getattr(vs, "_backend", "unknown")`：`ChromaVectorStore` 根本没有这个属性，
        所以 backend 永远是 "unknown"（R1 同族：读一个不存在的真值来源）。

    收口 = 删掉整个函数。留着它，形状上就等于"向量健康有两条路可读"，Task 4 与
    后续实现者会有一条不需要接线 `state()` 的退路 —— 这与 Task 3 删
    `_HashEmbeddingFunction` 同规（计划里写明了"留着会被读成有两条路"）。
    """
    from app.api import deps as deps_module
    from app.core.health import HealthChecker
    from app.infrastructure.vector.store import ChromaVectorStore

    assert getattr(deps_module, "get_embedding_health", None) is None, (
        "deps 里仍暴露 get_embedding_health：那条 `_initialized → ready` 的谎还没消"
    )
    assert "get_embedding_health" not in deps_module.__all__, (
        "__all__ 仍在对外承诺一个不该存在的健康读点"
    )
    # `_backend` 没有真值来源 —— 把这条误用永久钉死在类型上，而不只在注释里。
    assert not hasattr(ChromaVectorStore, "_backend"), ChromaVectorStore.__dict__.keys()

    # 唯一的向量健康读点必须把 available=False 说成不可用，而不是 ready/unknown。
    dead = _StubContainer(
        _StubStore(
            {
                "available": False,
                "initialized": True,
                "embedding": "unbuilt:auto",
                "count": -1,
                "last_error": "boom",
            }
        )
    )
    st = HealthChecker(container=dead)._check_embedding()
    assert st.status == "unavailable", st
    assert st.details["last_error"] == "boom", st.details
    assert "ready" not in {st.status, *(v for v in st.details.values() if isinstance(v, str))}
    assert "unknown" not in {v for v in st.details.values() if isinstance(v, str)}, st.details


# ─── E. 交接：文本知识必须真能走到向量库 ───


async def test_text_knowledge_reaches_the_vector_store(
    fake_chroma: FakeClient, hash_provider: Any, client, auth_headers
) -> None:
    """chunker.py:417 曾对 LoadedItem 取 `.text`（LoadedItem 只有 `.content`）
    → 真实文本知识导入在 main 上逐文件失败；该缺陷已由 `bb71e15` 修复。
    这里走完整链路：上传 .txt → 解析 → 入库 → 同步向量 → collection.upsert。

    参数顺序是刻意的：`fake_chroma`/`hash_provider` 必须排在 `client` 之前，
    否则 app 启动时 `_vector()` 已经按默认 provider 建好了嵌入器。
    """
    vs = get_container().vector_store()
    await vs.aclose()  # 让下一次调用在 fake_chroma 上重新 initialize

    body = "专项资金不得截留挪用。违规须追责，责令退回并追究相关责任人责任。"
    r = client.post(
        "/api/v1/knowledge/upload",
        headers=auth_headers,
        files=[("files", ("规定.txt", body.encode("utf-8"), "text/plain"))],
    )
    assert r.status_code == 200, r.text[:300]
    items = r.json()["data"]["items"]
    assert items and items[0]["status"] == "created", items

    col = fake_chroma.collections["audit_knowledge"]
    assert col.records, "知识条目入库成功却没有任何向量写入：向量侧仍在静默失败"
    written_text = " ".join(rec["document"] for rec in col.records.values())
    assert "截留挪用" in written_text, written_text[:200]


def importlib_available(name: str) -> bool:
    """真依赖是否存在（决定这条测试是否适用）。"""
    import importlib.util

    return importlib.util.find_spec(name) is not None


# ─── F. 悬挂的嵌入后端必须变成 503（Phase 2 收口轮工作项 2，整枝 Important #1）───
#
# 被修的缺陷有三处同形：`store.py:_ensure` 与 `embedder.py` 的两处 encode 都是
# `loop.run_in_executor(None, …)` —— 借事件循环的**默认 executor**（Task 1 明确要
# 隔离掉的那个共享池），而且**没有超时**。后果：嵌入端点挂起 = 请求挂起，
# 没有 503、没有可读的失败原因；`LazyEmbedder` 那 30s 冷却只在失败**之后**生效，
# 悬挂时根本不触发。验收脚本只探"已就绪的服务"，结构上看不见这条路。
#
# 下面每条都自带一个 5 秒（或 20 秒）的墙钟护栏：**改前的形状是"挂住"，
# 护栏就是把"挂住"变成红**（TimeoutError / 线程还活着），而不是让用例自己也挂死。


class _HangingEncodeModel:
    """语义模型挂死的形状：`encode()` 同步阻塞且不返回。

    用 `threading.Event` 而不是 `sleep`：不拖时间，且线程一定在 `finally` 里被放行。
    """

    def __init__(self, release: threading.Event) -> None:
        self._release = release
        self.entered = threading.Event()

    def encode(self, texts: Any, normalize_embeddings: bool = True) -> list[list[float]]:
        self.entered.set()
        self._release.wait(30)
        return [[0.0] * 8 for _ in texts]

    def get_sentence_embedding_dimension(self) -> int:
        return 8


async def test_hanging_encode_times_out_into_a_503(monkeypatch: pytest.MonkeyPatch) -> None:
    """`SentenceTransformerEmbedder.embed`（原 embedder.py:264）：挂起必须翻成 503。"""
    from app.core.exceptions import ServiceUnavailableError
    from app.knowledge import embedder as embedder_module
    from app.knowledge.embedder import SentenceTransformerEmbedder

    release = threading.Event()
    st = SentenceTransformerEmbedder()
    st._model = _HangingEncodeModel(release)
    st._dim = 8
    # 预算调小只为把"有预算"这件事测成秒级；语义与生产值一致（raising=False：
    # 改前的代码根本没有这个常数，用例照样要在改前红，而不是红在 AttributeError 上）。
    monkeypatch.setattr(embedder_module, "EMBED_SINGLE_TIMEOUT_SECONDS", 0.2, raising=False)

    started = time.perf_counter()
    try:
        with pytest.raises(ServiceUnavailableError) as info:
            await asyncio.wait_for(st.embed("审计法"), timeout=5.0)
    finally:
        release.set()
    elapsed = time.perf_counter() - started
    assert elapsed < 5.0, f"没有超时预算：调用挂了 {elapsed:.1f}s 才脱身"
    assert "超时" in info.value.message, info.value.message
    # 故障归属跟着调用点走：嵌入的 503 不许冒充 document_parse。
    assert info.value.details.get("service") == embedder_module.EMBEDDING_SERVICE, info.value.details
    assert "文档解析" not in info.value.message, info.value.message


async def test_hanging_encode_batch_times_out_with_a_linear_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`embed_batch`（原 embedder.py:271）：批量同样有上限，且预算按条数线性给。"""
    from app.core.exceptions import ServiceUnavailableError
    from app.knowledge import embedder as embedder_module
    from app.knowledge.embedder import SentenceTransformerEmbedder

    release = threading.Event()
    st = SentenceTransformerEmbedder()
    st._model = _HangingEncodeModel(release)
    st._dim = 8
    monkeypatch.setattr(embedder_module, "EMBED_BATCH_TIMEOUT_MIN_SECONDS", 0.2, raising=False)
    monkeypatch.setattr(embedder_module, "EMBED_BATCH_TIMEOUT_PER_ITEM_SECONDS", 0.2, raising=False)

    started = time.perf_counter()
    try:
        with pytest.raises(ServiceUnavailableError) as info:
            await asyncio.wait_for(st.embed_batch(["审计法", "预算法", "政府采购法"]), timeout=5.0)
    finally:
        release.set()
    assert time.perf_counter() - started < 5.0
    assert "超时" in info.value.message and info.value.details.get("label")


async def test_hanging_model_build_becomes_503_not_a_hung_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`LazyEmbedder._ensure`（原 store.py:172）：第一次建模也必须有界。"""
    from app.infrastructure.vector import store as store_module

    release = threading.Event()
    entered = threading.Event()

    def _hang(model_name: str | None = None, *, provider: str | None = None) -> Any:
        entered.set()
        release.wait(30)
        raise AssertionError("构建被超时打断后不该才返回；这条只用于暴露失控的阻塞")

    monkeypatch.setattr("app.knowledge.embedder.create_embedder", _hang)
    monkeypatch.setattr(store_module, "EMBEDDER_BUILD_TIMEOUT_SECONDS", 0.2, raising=False)

    lazy = LazyEmbedder("auto")
    started = time.perf_counter()
    try:
        with pytest.raises(VectorUnavailable) as info:
            await asyncio.wait_for(lazy.embed("审计法"), timeout=5.0)
    finally:
        release.set()
    assert entered.is_set(), "构建根本没被调用（用例没打到那一步）"
    assert time.perf_counter() - started < 5.0, "模型加载挂起时请求跟着挂起"
    assert "超时" in info.value.message, info.value.message
    assert lazy.built is False and lazy.last_error, "超时后必须留下可读的失败原因"


async def test_run_blocking_attributes_the_failure_to_the_call_site() -> None:
    """`run_blocking` 的 service/what 必须跟着调用点，不再一律 document_parse。"""
    from app.core.exceptions import ServiceUnavailableError
    from app.core.offload import run_blocking

    def _boom() -> None:
        raise RuntimeError("后端无响应")

    with pytest.raises(ServiceUnavailableError) as info:
        await run_blocking(
            _boom,
            timeout=5,
            label="embed.one.test",
            service="embedding",
            what="嵌入计算",
            remedy="请检查嵌入后端。",
        )
    assert "嵌入计算失败" in info.value.message, info.value.message
    assert "文档解析" not in info.value.message, info.value.message
    assert info.value.details.get("service") == "embedding", info.value.details

    # 默认值仍是"文档解析"那一族：既有调用方与既有断言一字不动。
    with pytest.raises(ServiceUnavailableError) as default_info:
        await run_blocking(_boom, label="parse.only")
    assert "文档解析失败" in default_info.value.message, default_info.value.message
    assert default_info.value.details.get("service") == "document_parse", default_info.value.details


def test_reindex_with_a_hanging_embed_backend_answers_503(
    fake_chroma: FakeClient,
    hash_provider: Any,
    client,
    auth_headers,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """端点级实测：嵌入后端挂死时 `/knowledge/reindex` 按时给 503，而不是把请求挂住。

    先按正常 hash provider 灌一条知识（`test_text_knowledge_reaches_the_vector_store`
    同一个形状），再把建模型换成"永不返回"，最后打端点。
    请求发在**另一个线程**并只等 20 秒：改前的形状是"挂住"，
    那样这条用例会红在"线程还活着"上，而不是把整个套件拖死。
    """
    from app.infrastructure.vector import store as store_module

    vs = get_container().vector_store()
    body = "专项资金不得截留挪用。违规须追责，责令退回并追究相关责任人责任。"
    r0 = client.post(
        "/api/v1/knowledge/upload",
        headers=auth_headers,
        files=[("files", ("挂起验证.txt", body.encode("utf-8"), "text/plain"))],
    )
    assert r0.status_code == 200, r0.text[:300]

    release = threading.Event()
    entered = threading.Event()

    def _hang(model_name: str | None = None, *, provider: str | None = None) -> Any:
        entered.set()
        release.wait(30)
        raise AssertionError("构建被超时打断后不该才返回")

    monkeypatch.setattr("app.knowledge.embedder.create_embedder", _hang)
    monkeypatch.setattr(store_module, "EMBEDDER_BUILD_TIMEOUT_SECONDS", 0.5, raising=False)
    # 让下一次嵌入重新走"建模型"那一步：只归零嵌入器（`_embedding_fn` 这个私有一致的
    # 用法本文件早有先例），不动 store —— 动了就变成"索引不可用"的另一种 503，测不到目标路径。
    inner_embedder = vs._embedding_fn
    assert inner_embedder is not None, "容器没把嵌入器接到向量库上：这条用例打不到要修的路径"
    asyncio.run(inner_embedder.aclose())
    holder: dict[str, Any] = {}

    def _call() -> None:
        holder["r"] = client.post("/api/v1/knowledge/reindex", headers=auth_headers)

    started = time.perf_counter()
    worker = threading.Thread(target=_call, daemon=True)
    worker.start()
    try:
        worker.join(20)
        assert not worker.is_alive(), (
            f"请求挂住：{time.perf_counter() - started:.1f}s 仍无响应"
            "（嵌入后端挂起 = 请求挂起，没有 503）"
        )
    finally:
        release.set()

    response = holder.get("r")
    assert response is not None, "端点调用没产出响应"
    assert entered.is_set(), "重建根本没走建模型这一步：用例没打到要修的路径"
    assert response.status_code == 503, f"{response.status_code} :: {response.text[:400]}"
    assert "超时" in response.text, response.text[:400]
