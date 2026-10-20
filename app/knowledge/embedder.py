"""Embedding 抽象层 - Round 33 + 知识库升级增强。

特性:
  - LRU 缓存(进程内)
  - 批量 embedding 接口
  - 与 LLM provider 解耦
  - SentenceTransformerEmbedder: 本地语义嵌入模型
  - OllamaEmbedder: 本机 Ollama 嵌入端点
  - HashEmbedding: **显式选择**的非语义嵌入

Phase 2 Task 3 (2026-10-19) 改掉的两个谎:
  1. `create_embedder()` 曾经 `except Exception: pass` 然后返回 `HashEmbedding(384)`
     —— 语义嵌入没起来，调用方拿到的是"看起来能用"的哈希向量，索引里从此是垃圾距离，
     而没有任何一处能看出来。现在：`auto` 失败即抛，只有显式
     `EMBEDDING_PROVIDER=hash` 才允许哈希路径（并 WARNING 说明检索质量受限）。
  2. 嵌入端点不可达时 `[0.0] * dim` 的零向量降级（`CachedEmbedder.embed` /
     `embed_batch`）。零向量进了索引之后距离计算全是垃圾，却和真结果长成一样。
     现在原样上抛，由调用侧（`app/infrastructure/vector/store.py`）变成显式 503。
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import math
from collections import OrderedDict
from collections.abc import Sequence
from threading import Lock
from typing import Any, Protocol

from app.core.offload import run_blocking

logger = logging.getLogger(__name__)

# ─── 嵌入侧的超时预算（Phase 2 收口轮工作项 2；整条账见 docs/KNOWN_GAPS.md N77）───
# 为什么要有这几个数：`SentenceTransformerEmbedder` 的两处 encode 以前是
# `loop.run_in_executor(None, lambda: self._model.encode(...))` —— 借事件循环的
# **默认 executor**（Task 1 明确要隔离掉的那个共享池），而且**完全没有超时**。
# 后果写在这里：嵌入后端挂起 = 请求挂起，没有 503、没有可读的失败原因，
# `LazyEmbedder` 那 30s 冷却只在失败**之后**生效，悬挂时根本不触发。
#
# 数值理由：
#   - 载入 180s：本地语义模型冷启动"可能上百秒"（store.py 里原来的那句注释），
#     180s 是上百秒 + 一倍余量；再久就当故障处理。与 `store.EMBEDDER_BUILD_TIMEOUT_SECONDS`
#     同一个预算，两个口子必须给同一个数，否则先红的那个才是真上限。
#   - 单条 60s：CPU 上编一条 384 维的实测尺度在毫秒级，60s 已经是"这台机出问题了"；
#     同时它必须 **小于** `store.VECTOR_OP_TIMEOUT_SECONDS`(60s) 之外请求侧的总预算，
#     否则调用方先超时、这里还在跑，故障归属又会错位。
#   - 批量：按条数线性给（1s/条），下限 60s。线性是因为批量重建（Task 4 的 3524 条）
#     本来就应该是 O(n) 时间；给一个固定小值会把正常的大批量重建判成超时，
#     给"无穷"就是本次要修的缺陷。
EMBED_LOAD_TIMEOUT_SECONDS: float = 180.0
EMBED_SINGLE_TIMEOUT_SECONDS: float = 60.0
EMBED_BATCH_TIMEOUT_PER_ITEM_SECONDS: float = 1.0
EMBED_BATCH_TIMEOUT_MIN_SECONDS: float = 60.0
#: 503 错误体里的故障归属：嵌入就是嵌入，不再冒充 `document_parse`。
EMBEDDING_SERVICE: str = "embedding"


def _batch_embed_timeout(count: int) -> float:
    """批量嵌入的超时预算：线性 + 下限（理由见上面那组常数）。"""
    return max(EMBED_BATCH_TIMEOUT_MIN_SECONDS, EMBED_BATCH_TIMEOUT_PER_ITEM_SECONDS * max(1, count))


def _encode_sync(model: Any, texts: Sequence[str]) -> Any:
    """同步核心：真的调模型编码。交给 `run_blocking` 在线程里跑。"""
    return model.encode(list(texts), normalize_embeddings=True)


class Embedder(Protocol):
    """Embedding 协议 - 任意实现者只需提供 embed/embed_batch。

    `provider_label` 是 Task 3 加的身份要求：状态上报（`ChromaVectorStore.state()`、
    `/health`、`/knowledge/stats`）要说得出"现在到底是哪个嵌入器在服务"，
    实现者不声明时由 `_embedder_label()` 退回类型名。
    """

    async def embed(self, text: str) -> list[float]: ...
    async def embed_batch(self, texts: list[str]) -> list[list[float]]: ...
    @property
    def dimension(self) -> int: ...


class CachedEmbedder:
    """带 LRU 缓存的 Embedding 包装器。

    R14: M-3 - All access to the internal _cache dict is guarded by
    threading.Lock to prevent race conditions in concurrent access.
    """

    def __init__(self, embedder: Embedder, max_size: int = 1024, default_dimension: int = 384):
        self._embedder = embedder
        self._max_size = max_size
        self._default_dimension = default_dimension
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = Lock()  # R14: M-3 - thread-safe access to internal dict
        self.hits = 0
        self.misses = 0
        # R14: H-13 - register for coordinated cache invalidation
        try:
            from app.infrastructure.cache import register_cache

            register_cache(self)
        except Exception as e:  # noqa: BLE001 - 缓存注册失败不影响嵌入本身
            logger.warning("嵌入缓存未能登记到全局缓存失效器（不影响嵌入，仅影响统一清理）: %s", e)

    def _key(self, text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]

    async def embed(self, text: str) -> list[float]:
        key = self._key(text)
        # R14: M-3 - all dict access guarded by self._lock
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                self.hits += 1
                return self._cache[key]
        # 不在锁内 await - 避免长时间持有
        # Task 3: 失败**原样上抛**。旧实现补 `[0.0] * dim` 并缓存起来，于是嵌入端点
        # 挂过一次之后，这个文本在全进程范围内都带着一条零向量，检索距离全是垃圾。
        vec = await self._embedder.embed(text)
        with self._lock:
            if key not in self._cache:
                if len(self._cache) >= self._max_size:
                    self._cache.popitem(last=False)
                self._cache[key] = vec
            self.misses += 1
        return vec

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float]] = []
        # 先命中缓存的部分
        to_compute: list[tuple[int, str]] = []
        # R14: M-3 - all dict access guarded by self._lock
        with self._lock:
            for i, t in enumerate(texts):
                key = self._key(t)
                if key in self._cache:
                    self._cache.move_to_end(key)
                    results.append(self._cache[key])
                    self.hits += 1
                else:
                    results.append([])  # 占位
                    to_compute.append((i, t))
        # 计算缺失部分
        if to_compute:
            try:
                computed = await self._embedder.embed_batch([t for _, t in to_compute])
            except Exception as e:
                logger.warning("批量Embedding生成失败，改为逐条生成: %s", e, exc_info=True)
                # 失败 → 逐个重试；**任何一条仍然失败就上抛**（旧实现补零向量）。
                computed = []
                for i, t in to_compute:
                    try:
                        computed.append(await self._embedder.embed(t))
                    except Exception as e2:
                        logger.error(
                            "单条Embedding生成失败(index=%d)，上抛而不是补零向量: %s", i, e2
                        )
                        raise
            with self._lock:
                for (i, t), vec in zip(to_compute, computed, strict=False):
                    results[i] = vec
                    key = self._key(t)
                    if key not in self._cache:
                        if len(self._cache) >= self._max_size:
                            self._cache.popitem(last=False)
                        self._cache[key] = vec
                    self.misses += 1
        return results

    @property
    def dimension(self) -> int:
        return getattr(self._embedder, "dimension", self._default_dimension)

    @property
    def provider_label(self) -> str:
        inner = getattr(self._embedder, "provider_label", None)
        if isinstance(inner, str) and inner:
            return f"cached({inner})"
        return f"cached({type(self._embedder).__name__})"

    def stats(self) -> dict[str, int]:
        # R14: M-3 - all dict access guarded by self._lock
        with self._lock:
            return {
                "size": len(self._cache),
                "max_size": self._max_size,
                "hits": self.hits,
                "misses": self.misses,
            }

    def clear(self) -> None:
        # R14: M-3 - all dict access guarded by self._lock
        with self._lock:
            self._cache.clear()
        self.hits = 0
        self.misses = 0


class HashEmbedding:
    """基于 SHA256 哈希的伪嵌入 —— **显式选择**的非语义嵌入。

    维度一致、无需依赖，但没有语义：相近说法不会靠近。它只能由
    `EMBEDDING_PROVIDER=hash` 明确选中（`create_embedder` 会 WARNING 提示
    "检索质量受限、索引需重建"），不再作为语义嵌入失败后的静默兜底 ——
    那条路会让索引里的距离看起来像结果，实际是垃圾。
    """

    def __init__(self, dim: int = 384):
        self._dim = dim

    @property
    def provider_label(self) -> str:
        return f"hash-{self._dim}"

    async def embed(self, text: str) -> list[float]:
        return self._hash_vector(text)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self._hash_vector(t) for t in texts]

    def _hash_vector(self, text: str) -> list[float]:
        h = hashlib.sha256(text.encode("utf-8")).digest()
        vec: list[float] = []
        for i in range(self._dim):
            byte_val = h[i % len(h)]
            bit_pos = (i // len(h)) % 8
            bit = (byte_val >> bit_pos) & 1
            vec.append(1.0 if bit else -1.0)
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        return vec

    @property
    def dimension(self) -> int:
        return self._dim


class SentenceTransformerEmbedder:
    """基于 sentence-transformers 的本地语义嵌入。

    使用 paraphrase-multilingual-MiniLM-L12-v2 模型(384维,多语言支持)。
    首次使用时自动加载模型,失败时**抛出** —— 上层据此把索引标成不可用，
    不存在"换个嵌入器继续跑"的静默路径（Phase 2 Task 3 / N15）。
    """

    def __init__(self, model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"):
        self._model_name = model_name
        self._model: Any = None
        self._load_lock = Lock()
        self._dim = 384
        self._load_attempted = False

    @property
    def provider_label(self) -> str:
        return f"sentence-transformers:{self._model_name}"

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        if self._load_attempted:
            raise RuntimeError("模型已尝试加载且失败,跳过重试")
        with self._load_lock:
            if self._model is not None:
                return
            self._load_attempted = True
            try:
                import os
                os.environ.setdefault("HF_HUB_OFFLINE", "1")
                os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
                os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(
                    self._model_name,
                    device="cpu",
                    trust_remote_code=False,
                )
                self._dim = self._model.get_sentence_embedding_dimension() or 384
                logger.info("SentenceTransformer 模型加载成功: %s (dim=%d)", self._model_name, self._dim)
            except ImportError:
                logger.warning("sentence-transformers 未安装,语义嵌入不可用,请 pip install sentence-transformers")
                raise
            except Exception as e:
                err_msg = str(e)
                if "connect" in err_msg.lower() or "timeout" in err_msg.lower() or "max retries" in err_msg.lower() or "offline" in err_msg.lower():
                    logger.error(
                        "SentenceTransformer 模型不可用(网络/离线)：%s —— 语义嵌入就此失败，"
                        "不会降级到 HashEmbedding（索引会被标为不可用）", e
                    )
                else:
                    logger.warning("SentenceTransformer 模型加载失败: %s", e)
                raise

    async def _ensure_loaded_async(self) -> None:
        """第一次建模也走出事件循环（同步核心 `_ensure_loaded()` 一个字不改）。

        为什么需要这个包装：`_ensure_loaded()` 是**同步**的，`create_embedder()`
        与 `is_available` 这些同步调用点必须继续能直接用它（它们在哪个线程用就用
        `self._load_lock` 守），而服务路径上的第一次加载必须由事件循环让开、
        并带超时 —— 所以异步侧一律走这里，不在同步核心里塞 asyncio。
        """
        if self._model is not None:
            return
        await run_blocking(
            self._ensure_loaded,
            timeout=EMBED_LOAD_TIMEOUT_SECONDS,
            label=f"embed.model_load.{self._model_name}",
            service=EMBEDDING_SERVICE,
            what="嵌入模型加载",
            remedy=(
                "请确认模型文件在本地可读（本仓库设了 HF_HUB_OFFLINE=1，"
                "不会现场下载）；服务本身仍在运行。"
            ),
        )

    async def embed(self, text: str) -> list[float]:
        await self._ensure_loaded_async()
        vec = await run_blocking(
            _encode_sync,
            self._model,
            [text],
            timeout=EMBED_SINGLE_TIMEOUT_SECONDS,
            label=f"embed.one.{self._model_name}",
            service=EMBEDDING_SERVICE,
            what="嵌入计算",
            remedy="请检查嵌入后端是否还在响应；单条向量的上限是 60 秒。",
        )
        first = vec[0] if len(vec) else vec
        return first.tolist() if hasattr(first, "tolist") else list(first)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        await self._ensure_loaded_async()
        vecs = await run_blocking(
            _encode_sync,
            self._model,
            list(texts),
            timeout=_batch_embed_timeout(len(texts)),
            label=f"embed.batch.{self._model_name}",
            service=EMBEDDING_SERVICE,
            what="嵌入计算",
            remedy=(
                f"批量嵌入的预算是每条 {EMBED_BATCH_TIMEOUT_PER_ITEM_SECONDS:g} 秒"
                f"（下限 {EMBED_BATCH_TIMEOUT_MIN_SECONDS:g} 秒）；"
                "请检查嵌入后端或把批次拆小。"
            ),
        )
        return [v.tolist() if hasattr(v, "tolist") else list(v) for v in vecs]


    @property
    def dimension(self) -> int:
        return self._dim

    @property
    def is_available(self) -> bool:
        try:
            self._ensure_loaded()
            return self._model is not None
        except Exception as e:  # noqa: BLE001 - 可用性查询本身不能抛
            logger.warning("SentenceTransformer 不可用: %s: %s", type(e).__name__, e)
            return False


class OllamaEmbedder:
    """走本机 Ollama 的 `/api/embeddings`（`settings.ollama_base_url`）。

    与 `app/infrastructure/llm/provider.py:638` 的 `OllamaProvider.embed` 同一个
    端点、同一份模型配置（`ollama_embed_model`），但**不依赖 LLM 管理器**：
    嵌入与聊天是两条独立的依赖，容器里把它们搅在一起是 Task 3 之前
    "延迟注入"从未落地的原因之一。

    失败语义：端点不可达 / 非 2xx / 响应缺 `embedding` → 一律抛 `RuntimeError`。
    这里没有"返回零向量"的分支，也没有静默换嵌入器；错误文本会进到
    `ChromaVectorStore.state()["last_error"]`，`/health` 与 `/knowledge/stats` 读得到。
    """

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "nomic-embed-text",
        *,
        timeout_seconds: float = 30.0,
        transport: Any = None,
    ) -> None:
        self._base_url = (base_url or "").rstrip("/")
        self._model = model
        self._timeout = float(timeout_seconds)
        self._transport = transport  # 仅测试注入（httpx.MockTransport）
        self._dim = 0
        # Phase 2 Task 4：一批嵌入复用**同一个** AsyncClient。
        # `httpx.AsyncClient` 的 connection pool 是活的资源，`embed_batch` 在
        # 3524 条的重建里每条建一个 client = 几千次建连/拆连（且旧实现的 `aclose()`
        # 是空操作，没有任何东西被回收）。client 绑定在它创建时的事件循环上，
        # 所以复用的前提是"还是同一个循环"，循环换了必须重建 —— 那是真故障，
        # 不是优化点，所以这里显式判断而不是无脑缓存。
        self._client: Any = None
        self._client_loop: Any = None

    @property
    def provider_label(self) -> str:
        return f"ollama:{self._model}"

    @property
    def dimension(self) -> int:
        return self._dim

    async def _get_client(self) -> Any:
        import httpx

        loop = asyncio.get_running_loop()
        if self._client is not None and (
            self._client.is_closed or self._client_loop is not loop
        ):
            await self.aclose()
        if self._client is None:
            kwargs: dict[str, Any] = {"timeout": self._timeout}
            if self._transport is not None:
                kwargs["transport"] = self._transport
            self._client = httpx.AsyncClient(**kwargs)
            self._client_loop = loop
        return self._client

    async def _post(self, payload: dict[str, Any], *, client: Any = None) -> Any:
        """POST `/api/embeddings`。`client` 传入时复用同一连接池（批量路径）。"""
        http = client if client is not None else await self._get_client()
        return await http.post(f"{self._base_url}/api/embeddings", json=payload)

    async def embed(self, text: str) -> list[float]:
        return await self._embed_one(text, client=await self._get_client())

    async def _embed_one(self, text: str, *, client: Any) -> list[float]:
        payload = {"model": self._model, "prompt": text}
        try:
            response = await self._post(payload, client=client)
            response.raise_for_status()
            body = response.json()
        except Exception as e:  # noqa: BLE001 - 统一成一条可读的嵌入失败
            raise RuntimeError(
                f"Ollama 嵌入请求失败（{self._base_url} model={self._model}）："
                f"{type(e).__name__}: {e}"
            ) from e
        vec = body.get("embedding") if isinstance(body, dict) else None
        if not isinstance(vec, list) or not vec:
            raise RuntimeError(
                f"Ollama 嵌入响应没有可用向量（{self._base_url} model={self._model}）："
                f"{str(body)[:200]}"
            )
        self._dim = len(vec)
        return [float(x) for x in vec]

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """一次批量重建走一条连接：client 建一次传下去，逐条 prompt。

        `/api/embeddings` 一次一条 prompt，所以这里必须是 N 次请求；但**不必**是
        N 次建连。任何一条失败就上抛（不补零向量）。
        """
        if not texts:
            return []
        client = await self._get_client()
        return [await self._embed_one(t, client=client) for t in texts]

    async def aclose(self) -> None:
        """释放复用的 AsyncClient（下一次 `_get_client` 会按当前循环重建）。"""
        client, self._client = self._client, None
        self._client_loop = None
        if client is not None and not client.is_closed:
            await client.aclose()


#: `embedding_provider` 的合法取值 —— 写在代码里，配置校验与错误提示共用。
EMBEDDING_PROVIDERS: tuple[str, ...] = ("auto", "ollama", "hash")


def create_embedder(
    model_name: str | None = None,
    *,
    provider: str | None = None,
) -> tuple[Any, bool]:
    """按 `settings.embedding_provider` 建嵌入器。失败**上抛**，不再静默换嵌入器。

    Args:
        model_name: 仅对语义路径（sentence-transformers）有意义的模型名。
        provider: `auto` | `ollama` | `hash`；None 时取 settings.embedding_provider。

    Returns:
        (embedder, is_semantic)

    Raises:
        ValueError: provider 不在 `EMBEDDING_PROVIDERS` 里（写错配置不许"顺手降级"）。
        RuntimeError: 语义路径建不起来（模型缺失/下载不了/端点不可用）。
    """
    resolved = (provider or _configured_provider() or "auto").strip().lower()
    if resolved not in EMBEDDING_PROVIDERS:
        raise ValueError(
            f"embedding_provider={resolved!r} 不是可用取值，可选 {EMBEDDING_PROVIDERS}。"
            "拼错的配置不会被当成降级许可。"
        )

    if resolved == "hash":
        logger.warning(
            "正在使用哈希嵌入（非语义），检索质量受限，索引需重建"
            "（embedding_provider=hash；语义嵌入不可用时请勿依赖此项）"
        )
        return HashEmbedding(384), False

    if resolved == "ollama":
        from app.core.config import get_settings

        s = get_settings()
        return (
            OllamaEmbedder(base_url=s.ollama_base_url, model=s.ollama_embed_model),
            True,
        )

    # auto：尝试语义嵌入，失败即报错（Phase 2 Task 3 起不再静默退回哈希）。
    try:
        st = SentenceTransformerEmbedder(model_name) if model_name else SentenceTransformerEmbedder()
        st._ensure_loaded()
        return st, True
    except Exception as e:
        raise RuntimeError(
            f"语义嵌入不可用（embedding_provider=auto, model={model_name or '默认多语言模型'}）："
            f"{type(e).__name__}: {e}。"
            "已取消『静默退回哈希嵌入』，因为那会让索引里的距离伪装成结果而无人可见。"
            "可选：安装 sentence-transformers 或提供模型；或 EMBEDDING_PROVIDER=ollama"
            "（需本机 Ollama 与 ollama_embed_model）；或明确接受非语义检索时设 "
            "EMBEDDING_PROVIDER=hash 并重建索引。"
        ) from e


def _configured_provider() -> str:
    """读 settings.embedding_provider —— 只能在**调用时**读，模块导入期取值会把
    配置故障带进 `import app.main`（offload.py 的同类坑，见 commit a08d336）。"""
    from app.core.config import get_settings

    return str(getattr(get_settings(), "embedding_provider", "auto") or "auto")


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """计算余弦相似度。"""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b, strict=False):
        dot += x * y
        na += x * x
        nb += y * y
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (math.sqrt(na) * math.sqrt(nb))


__all__ = [
    "EMBEDDING_PROVIDERS",
    "Embedder",
    "CachedEmbedder",
    "HashEmbedding",
    "OllamaEmbedder",
    "SentenceTransformerEmbedder",
    "create_embedder",
    "cosine_similarity",
]
