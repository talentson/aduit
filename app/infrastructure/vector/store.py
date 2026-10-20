"""Vector store - consolidated.

R9 重构 (2026-06-23):
  - 新增 delete_documents / update_documents,修复陈旧嵌入(P0)
  - search 时使用自定义 embedding_fn(若存在),修复向量空间不一致(P1)
  - asyncio.Lock 保护 initialize,防止并发重复初始化(P1)
  - 新增 aclose(),修复资源泄漏(P1)
  - add_documents 改用 upsert,避免 ID 冲突

Phase 2 Task 3 (2026-10-19) —— "接线"与"不许说谎":
  此前的状态：`container.py` 传的是 `embedding_fn=None`，那句"延迟注入"没有实现，
  于是 collection 用的是 **Chroma 自带的默认嵌入函数**，仓库里那个 embedder 一次
  都没被调用过；同时 `search()` 在 `not self._available` 时 `return []`、
  `add_documents()` 静默 return —— 调用方分不清"没匹配上""索引是空的""索引死了"。
  现在：
  - 嵌入器由 `LazyEmbedder` 注入（容器构造不加载模型，见该类 docstring）；
  - 读写两侧都**显式**传 embeddings/query_embeddings，Chroma 的默认嵌入函数
    没有机会被调用（`_ExplicitEmbeddingsOnly` 会在被调用时抛 503，而不是下载 ONNX）；
  - 索引不可用 → `VectorUnavailable`(HTTP 503)，不再是空列表、不再是静默跳过；
  - `initialize()` 仍然永不抛（启动不该因为索引挂掉而失败），但失败原因必须
    留在 `state()["last_error"]` 里读得到；
  - `add_documents()` 返回真实写入条数（Task 4 要的是真值计数，不是"尝试了几次"）。
"""

from __future__ import annotations

import asyncio
import functools
import os
from collections.abc import Callable, Sequence
from typing import Any

# R1: NumPy 2.0 compatibility - chromadb 0.4.x uses np.float_ which was removed.
# Add alias before importing chromadb so it can import successfully.
try:
    import numpy as _np

    if not hasattr(_np, "float_"):
        _np.float_ = _np.float64
    if not hasattr(_np, "int_"):
        _np.int_ = _np.int64
except ImportError:  # pragma: no cover - numpy 未安装时保持原样
    pass

from app.core.exceptions import ServiceError, ServiceUnavailableError
from app.core.logging import get_logger
from app.core.offload import run_blocking

logger = get_logger("audit.vector")

COLLECTION_NAME = "audit_knowledge"
# 单次 Chroma 调用/嵌入调用的上限。
VECTOR_OP_TIMEOUT_SECONDS: float = 60.0
# 第一次"建模型"的预算（Phase 2 收口轮工作项 2）。
# 为什么是 180s：本仓库自己的记录是"嵌入模型冷启动可能上百秒"（原来那句注释写的），
# 180s = 上百秒的冷启动再加一倍余量；超过它就是真挂了 —— 以前这一步走
# `run_in_executor(None, …)` 且**没有任何超时**，所以"嵌入端点挂了"在 API 上
# 长成"请求一直转圈"，而不是 503（`build_retry_cooldown` 那 30s 只在失败**之后**生效）。
# 走 run_blocking 之后：有界池 + 超时 + 统一错误形状，Task 1 立的规矩补齐了这处漏网。
EMBEDDER_BUILD_TIMEOUT_SECONDS: float = 180.0
# "仓库没有接线"时 Chroma 的实际服务方，state() 用它作为可读的字面值。
CHROMA_DEFAULT_EMBEDDING = "chroma-default"
# 503 错误体里的故障归属（收口轮工作项 2：归属必须跟着调用点走，
# 不再由 `run_blocking` 默认成 document_parse、也不再由各调用点自己重述文案）。
VECTOR_STORE_SERVICE = "vector_store"
EMBEDDING_SERVICE = "embedding"



class ChromaDBPool:
    """Simple ChromaDB connection pool."""

    def __init__(self):
        self._healthy = False

    def is_healthy(self) -> bool:
        return self._healthy

    def mark_healthy(self):
        self._healthy = True

    def mark_unhealthy(self):
        self._healthy = False


chromadb_pool = ChromaDBPool()


class VectorUnavailable(ServiceUnavailableError):
    """向量索引不可用 —— 显式 503。

    为什么单独一个类型：`search()` 曾经 `return []`、`add_documents()` 曾经静默
    `return`，于是"索引死了"在 API 上长成"没有匹配""已写入"两种假象。审计产品里
    这属于说谎，所以这里选择**显式失败**。

    503 而不是 500：这是依赖不可用（缺 chromadb / 嵌入端点挂了 / 持久目录坏了），
    运维修好依赖就恢复；真正的代码 bug 仍走 `service_error(...)`（500）。
    继承 `ServiceUnavailableError`（→ `ServiceError` → `AppError`），所以既有
    `except ServiceError` 的调用点语义不变，`code` 仍是 `service_unavailable`。
    """

    def __init__(
        self, message: str = "向量索引不可用", details: dict[str, Any] | None = None
    ):
        super().__init__(message=message, service="vector_store", details=details)


class LazyEmbedder:
    """把 `create_embedder()` 推迟到第一次真正要 embedding 的时候。

    为什么是包装器而不是在容器里直接建模型：`create_embedder()` 里
    "载入 SentenceTransformer" 是秒级 IO，服务不可达时还会抛。把它放进
    `container._vector()` 等于让"嵌入端点没起"变成"应用起不动"，也毁掉容器
    现有的懒加载契约（同理 `app/core/offload.py` 的模块级 `get_settings()`
    曾在生产启动诊断上炸过一次，commit a08d336）。

    建不出来时把异常文本存进 `last_error` 并**继续抛**（`VectorUnavailable`）
    —— "索引死了"必须是读得见的状态，不是启动期的一次崩溃。
    """

    #: 构建失败后的冷却时间（秒）：模型加载是秒级工作，冷却期内直接复用
    #: 上次的失败原因，避免每个请求都重试一遍下载。
    build_retry_cooldown: float = 30.0

    def __init__(self, provider: str = "auto", *, model_name: str | None = None) -> None:
        self._provider = provider or "auto"
        self._model_name = model_name
        self._inner: Any = None
        self._is_semantic: bool | None = None
        self._last_error: str | None = None
        self._retry_after: float = 0.0

    # ─── 可观测属性（state()/health() 读这些，不读 _initialized） ───
    @property
    def provider(self) -> str:
        return self._provider

    @property
    def built(self) -> bool:
        return self._inner is not None

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @property
    def is_semantic(self) -> bool | None:
        """None = 还没建过，语义与否无从谈起（不假装知道）。"""
        if self._inner is None:
            return None
        return bool(self._is_semantic)

    @property
    def provider_label(self) -> str:
        """当前实际服务方的名字。未构建时是 `unbuilt:<provider>`，
        绝不是 `chroma-default` —— 那意味着容器根本没接线。"""
        if self._inner is not None:
            return _embedder_label(self._inner, default=f"lazy:{self._provider}")
        return f"unbuilt:{self._provider}"

    @property
    def dimension(self) -> int:
        return int(getattr(self._inner, "dimension", 0) or 0)

    # ─── 构建 ───
    def _build(self) -> tuple[Any, bool]:
        from app.knowledge.embedder import create_embedder

        return create_embedder(self._model_name, provider=self._provider)

    async def _ensure(self) -> Any:
        if self._inner is not None:
            return self._inner
        loop = asyncio.get_running_loop()
        if self._last_error is not None and loop.time() < self._retry_after:
            raise VectorUnavailable(
                f"嵌入器仍处于构建冷却期（provider={self._provider}）：{self._last_error}；"
                f"{max(0.0, self._retry_after - loop.time()):.0f}s 后重试。",
                details={"provider": self._provider, "embedding": self.provider_label},
            )
        try:
            # 建模型是同步阻塞 IO。实话实说这一步以前长什么样：
            # `await loop.run_in_executor(None, self._build)` —— 借的是**事件循环的默认
            # executor**（Task 1 明确要隔离的那个共享池），而且**没有超时**，
            # 所以模型加载悬挂时请求跟着悬挂，而不是 503。
            # 现在走 run_blocking：专用有界池 + `EMBEDDER_BUILD_TIMEOUT_SECONDS` 上限
            # + 统一错误形状（超时/异常都由调用点决定归属，见 service/what）。
            inner, is_semantic = await run_blocking(
                self._build,
                timeout=EMBEDDER_BUILD_TIMEOUT_SECONDS,
                label=f"embedder.build.{self._provider}",
                service=VECTOR_STORE_SERVICE,
                what="嵌入模型加载",
                remedy=(
                    "请检查嵌入后端（模型文件/Ollama 端点）是否可用后重试；"
                    "服务本身仍在运行。索引会先进入 30s 冷却，不会每个请求重试一次加载。"
                ),
            )

        except VectorUnavailable:
            raise
        except Exception as e:  # noqa: BLE001 - 必须把任意失败变成 503
            self._last_error = f"{type(e).__name__}: {e}"
            self._retry_after = loop.time() + self.build_retry_cooldown
            logger.error(
                "嵌入器构建失败（provider=%s），向量索引进入显式不可用状态: %s",
                self._provider,
                self._last_error,
                exc_info=True,
            )
            raise VectorUnavailable(
                f"嵌入器构建失败（provider={self._provider}）：{self._last_error}",
                details={"provider": self._provider},
            ) from e
        self._inner = inner
        self._is_semantic = bool(is_semantic)
        self._last_error = None
        logger.info("嵌入器已构建: %s (semantic=%s)", self.provider_label, self._is_semantic)
        return inner

    # ─── 调用面（与原 embedder 协议同形，查询侧无需改动） ───
    async def embed(self, text: str) -> list[float]:
        inner = await self._ensure()
        return await inner.embed(text)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        inner = await self._ensure()
        batch = getattr(inner, "embed_batch", None)
        if callable(batch):
            return await batch(texts)
        return [await inner.embed(t) for t in texts]

    async def aclose(self) -> None:
        """回收 `inner` 持有的资源（Phase 2 Task 4 修复轮 1 / F-4）。

        为什么这件事必须有人做：`OllamaEmbedder` 从 Task 4 起持有长命
        `httpx.AsyncClient`（批量重建复用连接），旧实现每次 `async with` 自关，
        所以"连接池谁回收"是本 diff **新引入**的责任。容器把同一个 LazyEmbedder
        同时交给 store 与 knowledge_service（`container.py` 的
        `embedding_fn=container.get("embedder")`），所以回收点放在 store 的
        `aclose()` 里，lifespan 的 `_shutdown_vector_store` 就是那条关停路径。

        关完之后 `_inner` 归 `None`：一个客户端已关闭的嵌入器继续报告
        `built=True` 就是下一次请求的 500，而不是"复用同一个模型"。
        """
        inner, self._inner = self._inner, None
        self._is_semantic = None
        closer = getattr(inner, "aclose", None)
        if not callable(closer):
            return
        try:
            await closer()
        except Exception as e:  # noqa: BLE001 - 回收失败要看得见，但不能带走整个关停
            self._last_error = f"嵌入器资源回收失败: {type(e).__name__}: {e}"
            logger.error(
                "嵌入器 aclose 失败（provider=%s），连接池可能仍未回收: %s",
                self._provider,
                e,
                exc_info=True,
            )


def _embedder_label(embedder: Any, *, default: str = "unknown") -> str:
    """嵌入器自报家门；没有 `provider_label` 时退回类型名，绝不返回空。"""
    label = getattr(embedder, "provider_label", None)
    if isinstance(label, str) and label:
        return label
    return getattr(type(embedder), "__name__", default) or default


class _ExplicitEmbeddingsOnly:
    """交给 Chroma collection 的"哨兵"嵌入函数 —— 本 store 永远显式传 embeddings。

    存在的唯一理由：不给 collection 回落到 `DefaultEmbeddingFunction` 的机会
    （R1 的记录是它会下载 79MB ONNX 模型并在事件循环里同步跑）。一旦被调用，
    说明有调用方绕过了显式 embeddings 契约，那已经是缺陷 —— 立即 503，
    而不是悄悄用一套和仓库 embedder 不同空间的向量把索引污染掉。
    """

    def __init__(self) -> None:
        self.name = "explicit-embeddings-only"

    def __call__(self, input: Sequence[str]) -> list[list[float]]:
        raise VectorUnavailable(
            "向量索引拒绝隐式嵌入：调用方必须显式提供 embeddings。"
            "（回落到 Chroma 默认嵌入函数会让"
            "\"仓库的 embedder\"与\"索引里的向量空间\"不是一回事，且从未被记录。）"
        )


class ChromaVectorStore:
    """Minimal ChromaDB wrapper —— 状态可读、失败显式。

    契约:
      - 构造:仅记录路径与嵌入器,不发任何网络/IO,不加载模型
      - initialize(): 第一次调用时才连接 chroma;失败**不抛**,只把原因写进
        `state()["last_error"]` 并把 `_available` 置 False
      - search/add_documents/delete_documents/update_documents:索引不可用即
        抛 `VectorUnavailable`(503)。返回 `[]` 从此只代表一件事:索引活着且没匹配上
      - state(): {available, initialized, embedding, count, last_error}
        count = -1 表示"读不到"（坏），0 表示"空"（可用但没条目）
    """

    def __init__(
        self,
        persist_dir: str,
        embedding_fn: Callable[[str], Any] | None = None,
        container: Any = None,
    ):
        self._persist_dir = persist_dir
        self._embedding_fn = embedding_fn
        # scripts/import_knowledge_batch.py 仍按位置传第二个参数；保留形参位，
        # 但服务路径上的嵌入器由 `embedding_fn` 单点决定，不从 container 反查。
        self._container = container
        self._collection: Any = None
        self._initialized = False
        self._available = False  # 真实可用性(initialize 成功才 True)
        self._init_lock = asyncio.Lock()  # R9: 保护 initialize
        self._client: Any = None  # R9: 持有 client 引用,供 aclose 使用
        self._last_error: str | None = None
        self._count: int = -1  # -1 = 读不到(索引坏/未初始化), 0 = 空索引

    # ─── 状态 ───
    @property
    def is_ready(self) -> bool:
        """健康检查属性 - 已初始化且可用。"""
        return self._initialized and self._available

    def is_available(self) -> bool:
        """外部可查询真实可用性。"""
        return self._available

    def _embedding_label(self) -> str:
        if self._embedding_fn is None:
            return CHROMA_DEFAULT_EMBEDDING
        return _embedder_label(self._embedding_fn, default="custom")

    def state(self) -> dict[str, Any]:
        """索引的真实状态 —— 全部来自 `_available`/条数/最后错误，不来自旗标。

        键固定为 {available, initialized, embedding, count, last_error}。
        `count` 为 -1 表示读不到（不可用或计数失败），与"空索引"的 0 区分开。
        **`count` 是最近一次 `fresh_count()` 的读数**（写入/删除/初始化路径都会刷新），
        要"此刻的条数"就调 `fresh_count()`，不要在别处再维护第二份新鲜度。
        """
        embedder_error = getattr(self._embedding_fn, "last_error", None)
        return {
            "available": bool(self._available and self._collection is not None),
            "initialized": bool(self._initialized),
            "embedding": self._embedding_label(),
            "count": self._count if self._available else -1,
            "last_error": self._last_error or embedder_error,
        }

    def _fail(self, message: str, *, op: str = "") -> VectorUnavailable:
        """记录原因并返回要抛的异常（调用点 `raise self._fail(...)`）。"""
        self._last_error = message
        logger.error(
            "向量索引故障(op=%s): %s | embedding=%s persist_dir=%s",
            op or "-",
            message,
            self._embedding_label(),
            self._persist_dir,
        )
        return VectorUnavailable(
            message,
            details={"op": op or None, "embedding": self._embedding_label()},
        )

    def _require_available(self, op: str) -> None:
        if self._available and self._collection is not None:
            return
        reason = self._last_error or "向量索引未初始化成功"
        raise VectorUnavailable(
            f"向量索引不可用（{op}）：{reason}。"
            "此时检索结果为空代表\"索引死了\"，不是\"没有匹配\"。",
            details={"op": op, "embedding": self._embedding_label(), "available": False},
        )

    # ─── 初始化 ───
    async def initialize(
        self,
        *,
        env: str | None = None,
        debug: bool | None = None,
        auto_repair: bool = True,
    ):
        """延迟初始化:**永不抛**,失败即 `available=False` 且原因留在 state()。

        启动不该因为索引挂掉而失败（`main.py` 的 lifespan 依赖这一点），
        但"降级"不等于"看不出来"：`last_error` 与 503 就是它的可见性。
        """
        if self._initialized:
            return
        async with self._init_lock:
            # double-check after acquiring lock
            if self._initialized:
                return
            try:
                # chroma schema 自检 + 自动修复 (开发模式)
                if auto_repair:
                    try:
                        from app.core.chroma_health import auto_repair_if_needed

                        if env is None:
                            env = os.environ.get("ENV", "development")
                        if debug is None:
                            debug = os.environ.get("DEBUG", "false").lower() in ("1", "true", "yes")
                        auto_repair_if_needed(self._persist_dir, env=env, debug=debug)
                    except ImportError as e:
                        logger.warning("chroma_health module unavailable, skip self-check (non-fatal): %s", e)
                    except Exception as e:  # noqa: BLE001 - 自检失败不该阻止初始化
                        logger.warning("chroma self-check skipped (non-fatal): %s", e)

                import chromadb

                self._client = await run_blocking(
                    chromadb.PersistentClient,
                    self._persist_dir,
                    timeout=VECTOR_OP_TIMEOUT_SECONDS,
                    label="chroma.client",
                )
                self._collection = await self._chroma_call(
                    "create",
                    self._client.get_or_create_collection,
                    name=COLLECTION_NAME,
                    embedding_function=_ExplicitEmbeddingsOnly(),
                )

                self._initialized = True
                self._available = True
                self._last_error = None
                chromadb_pool.mark_healthy()
                logger.info(
                    "Vector store initialized at %s (embedding=%s)",
                    self._persist_dir,
                    self._embedding_label(),
                )
                await self.fresh_count()
            except Exception as e:  # noqa: BLE001 - 永不抛：失败即显式不可用
                self._initialized = True  # 标记已尝试,避免每次请求重建 client
                self._available = False
                self._collection = None
                self._count = -1
                self._last_error = f"{type(e).__name__}: {e}"
                chromadb_pool.mark_unhealthy()
                logger.error(
                    "Vector store init failed → 显式不可用（search/写入返回 503，"
                    "不再伪装成空结果）: %s | persist_dir=%s",
                    self._last_error,
                    self._persist_dir,
                    exc_info=True,
                )

    async def _chroma_call(self, op: str, fn: Callable[..., Any], **kwargs: Any) -> Any:
        """同步 Chroma 调用统一经 `run_blocking` 出事件循环（Task 1 的出口）。

        收口轮工作项 2：故障归属**在这里就说清**（`service=vector_store`、
        `what=向量索引{op}调用`），所以下面不再重述一份文案 ——
        以前 run_blocking 只会报"文档解析失败/超时"那一族，本方法只能自己改写一遍
        （`store.py` 重述了一份、`ocr/registry.py` 没重述，同一个形状两处说法不一，
        运维对不上账）。这里只保留向量索引自己必须做的事：把状态标成不可用。
        """
        try:
            return await run_blocking(
                functools.partial(fn, **kwargs),
                timeout=VECTOR_OP_TIMEOUT_SECONDS,
                label=f"chroma.{op}",
                service=VECTOR_STORE_SERVICE,
                what=f"向量索引{op}调用",
                remedy="请稍后重试；索引仍在运行，这一项会显式失败而不是返回空结果。",
            )
        except VectorUnavailable:
            raise
        except ServiceError as e:
            # 文案已由 run_blocking 按调用点给出，这里原样传下去，只做状态标记。
            raise self._fail(e.message, op=op) from e


    async def fresh_count(self) -> int:
        """**当场**读 collection 的条数（本仓库唯一的条数新鲜度来源）。

        为什么这是一个公开方法而不是 `_refresh_count()` 这类私有钩子：
        Phase 2 Task 4 修复轮 1 / F-1。核对函数过去用
        `getattr(vs, "_refresh_count")` 去探私有实现细节，而同一份 diff 里
        用户可见的 `index_state` 走的却是 `state()` 的缓存值 —— 于是"条数"这件事
        在同一进程里有两种新鲜度：索引在无写入的情况下被外部掏空或损坏时，
        搜索响应照样说 `healthy`。现在读写两侧都只经这一个口子，
        `state()["count"]` 的含义收窄成"最近一次 `fresh_count()` 的读数"。

        语义（与 `state()` 一致，不许塌成一个值）：
          - 读成功 → 真实条数（0 = 索引空）；
          - 读不出来 → **-1** 并把原因写进 `last_error`，**绝不返回 0 冒充空**；
          - 索引不可用 → -1（同样不是 0）。
        """
        if not (self._available and self._collection is not None):
            self._count = -1
            return -1
        try:
            # 同步 chroma 调用一律经 run_blocking 出事件循环（Task 1/3 的规矩）。
            self._count = int(await self._chroma_call("count", self._collection.count))
        except VectorUnavailable:
            self._count = -1
        return self._count

    # 旧私有名不再保留：留着就等于给"绕过公开读数口"留一条退路。

    # ─── 嵌入：只用仓库自己的嵌入器 ───
    async def _embed(self, texts: Sequence[str], *, op: str) -> list[list[float]]:
        items = list(texts)
        if not items:
            return []
        fn = self._embedding_fn
        if fn is None:
            raise self._fail(
                "向量索引未接线嵌入器（embedding_fn=None）：现在写入会落到 Chroma 的"
                "默认嵌入函数上，检索侧却用仓库的向量空间 —— 拒绝这种混合索引。",
                op=op,
            )
        try:
            batch = getattr(fn, "embed_batch", None)
            if callable(batch):
                raw = await batch(items)
            else:
                raw = [await fn.embed(t) for t in items]
        except VectorUnavailable:
            raise
        except Exception as e:  # noqa: BLE001 - 嵌入端点的任意故障都要变 503
            raise self._fail(
                f"嵌入生成失败（{type(e).__name__}: {e}）；"
                "不允许补零向量继续写入 —— 零向量在索引里产生的距离会伪装成结果。",
                op=op,
            ) from e

        vecs = [list(v) for v in raw]
        if len(vecs) != len(items):
            raise self._fail(
                f"嵌入器返回 {len(vecs)} 条向量，但输入 {len(items)} 条文本", op=op
            )
        dims = {len(v) for v in vecs}
        if dims == {0} or any(not v for v in vecs):
            raise self._fail("嵌入器返回空向量，拒绝写入索引", op=op)
        if len(dims) > 1:
            raise self._fail(f"同一批次向量维度不一致: {sorted(dims)}", op=op)
        if any(all(x == 0.0 for x in v) for v in vecs):
            raise self._fail(
                "嵌入器返回了全零向量（服务不可达时补零的旧降级形态），拒绝写入索引："
                "零向量之间的距离会让每条检索都\"看着像结果\"。",
                op=op,
            )
        return vecs

    # ─── 读写 ───
    async def search(self, query: str, top_k: int = 10) -> list[dict]:
        """检索。

        返回 `[]` 只表示"索引可用且没有匹配"；索引坏了抛 `VectorUnavailable`(503)。
        查询向量必须由仓库的嵌入器生成，保证与写入侧同一向量空间。
        """
        if not self._initialized:
            await self.initialize()
        self._require_available("search")
        query_emb = await self._embed([query], op="search")
        results = await self._chroma_call(
            "query",
            self._collection.query,
            query_embeddings=query_emb,
            n_results=max(1, int(top_k)),
        )
        items: list[dict] = []
        if results and results.get("ids"):
            for i, doc_id in enumerate(results["ids"][0]):
                items.append(
                    {
                        "id": doc_id,
                        "content": results["documents"][0][i] if results.get("documents") else "",
                        "metadata": results["metadatas"][0][i] if results.get("metadatas") else {},
                        "score": results["distances"][0][i] if results.get("distances") else 0,
                    }
                )
        return items

    async def add_documents(self, documents: list[dict]) -> int:
        """写入(upsert 语义),返回**真实写入条数**。

        索引不可用时抛 `VectorUnavailable`(503)。曾经的静默 `return` 让上层把
        "这条知识已经进索引"当成事实,而索引里根本没有它。
        """
        if not self._initialized:
            await self.initialize()
        self._require_available("add_documents")
        if not documents:
            return 0

        ids = [str(d["id"]) for d in documents]
        docs = [d["content"] for d in documents]
        metadatas = [d.get("metadata", {}) for d in documents]
        embeddings = await self._embed(docs, op="add_documents")

        await self._chroma_call(
            "upsert",
            self._collection.upsert,
            ids=ids,
            documents=docs,
            metadatas=metadatas,
            embeddings=embeddings,
        )
        await self.fresh_count()
        return len(ids)

    async def delete_documents(self, ids: list[str]) -> int:
        """R9: 删除文档 —— 同步删掉向量库记录,防止陈旧嵌入。

        索引不可用时抛 `VectorUnavailable`(503)：静默跳过等于让"DB 已删、索引还在"
        这种不一致状态无人可见。返回删除请求的条数。
        """
        if not self._initialized:
            await self.initialize()
        self._require_available("delete_documents")
        if not ids:
            return 0
        str_ids = [str(i) for i in ids]
        await self._chroma_call("delete", self._collection.delete, ids=str_ids)
        await self.fresh_count()
        logger.debug("Deleted %d documents from vector store", len(str_ids))
        return len(str_ids)

    async def update_documents(self, documents: list[dict]) -> int:
        """R9: 更新文档 —— upsert 语义(删除旧 + 写入新)。"""
        return await self.add_documents(documents)

    async def aclose(self) -> None:
        """R9: 关闭资源 —— 释放 ChromaDB client，并回收它**持有**的嵌入器（F-4）。

        在应用关闭时由 lifespan 调用（`app/main.py::_shutdown_vector_store`）。
        重置旗标,让下一次 `initialize()` 真的重来
        （测试与"依赖装好了想热恢复"都走这条路）。

        为什么这里必须管嵌入器：Task 4 起 `OllamaEmbedder` 持有长命
        `httpx.AsyncClient`（批量重建复用连接），而 `embedder.aclose()` 在 app 代码里
        原本**零调用点** —— 那是本 diff 新引入的回收面。容器把同一个嵌入器实例交给
        store 与 knowledge_service，所以 store 的关停就是它的关停路径；
        回收失败不阻断关停，但会留在 `state()["last_error"]` 里读得到。
        """
        fn = self._embedding_fn
        closer = getattr(fn, "aclose", None)
        if callable(closer):
            try:
                await closer()
            except Exception as e:  # noqa: BLE001 - 回收失败要说出来，但不能带走整个关停
                self._last_error = f"嵌入器回收失败: {type(e).__name__}: {e}"
                logger.error(
                    "向量库关停时嵌入器 aclose 失败，连接池可能仍未回收: %s",
                    e,
                    exc_info=True,
                )
        self._collection = None
        self._client = None
        self._initialized = False
        self._available = False
        self._count = -1
        chromadb_pool.mark_unhealthy()
        logger.info("Vector store closed")


__all__ = [
    "CHROMA_DEFAULT_EMBEDDING",
    "ChromaDBPool",
    "ChromaVectorStore",
    "LazyEmbedder",
    "VectorUnavailable",
    "chromadb_pool",
]
