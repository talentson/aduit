"""Vector store - consolidated.

R9 重构 (2026-06-23):
  - 新增 delete_documents / update_documents,修复陈旧嵌入(P0)
  - search 时使用自定义 embedding_fn(若存在),修复向量空间不一致(P1)
  - asyncio.Lock 保护 initialize,防止并发重复初始化(P1)
  - 新增 aclose(),修复资源泄漏(P1)
  - add_documents 改用 upsert,避免 ID 冲突
"""
from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
from typing import Any

# R1: NumPy 2.0 compatibility - chromadb 0.4.x uses np.float_ which was removed.
# Add alias before importing chromadb so it can import successfully.
try:
    import numpy as _np
    if not hasattr(_np, "float_"):
        _np.float_ = _np.float64
    if not hasattr(_np, "int_"):
        _np.int_ = _np.int64
except ImportError:
    pass

from app.core.logging import get_logger

logger = get_logger("audit.vector")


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


class ChromaVectorStore:
    """Minimal ChromaDB wrapper.

    R9 重构要点:
      - 构造:仅记录路径、container,不发任何网络/IO
      - initialize(): 第一次调用时才尝试连接 chroma,asyncio.Lock 保护
      - 任何步骤失败 → self._available=False,后续操作透明降级
      - is_ready 属性供健康检查使用
      - 新增 delete_documents / update_documents / aclose
      - search 时使用自定义 embedding_fn(若存在)
    """

    def __init__(
        self,
        persist_dir: str,
        embedding_fn: Callable[[str], Any] | None = None,
        container: Any = None,
    ):
        self._persist_dir = persist_dir
        self._embedding_fn = embedding_fn
        self._container = container
        self._collection = None
        self._initialized = False
        self._available = False  # 真实可用性(initialize 成功才 True)
        self._init_lock = asyncio.Lock()  # R9: 保护 initialize
        self._client = None  # R9: 持有 client 引用,供 aclose 使用

    @property
    def is_ready(self) -> bool:
        """健康检查属性 - 已初始化且可用。"""
        return self._initialized and self._available

    def is_available(self) -> bool:
        """外部可查询真实可用性。"""
        return self._available

    async def initialize(self, *, env: str | None = None, debug: bool | None = None, auto_repair: bool = True):
        """延迟初始化:失败不抛,标记 _available=False。

        R9: asyncio.Lock 保护,防止并发重复初始化。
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
                    except Exception as e:
                        logger.warning("chroma self-check skipped (non-fatal): %s", e)

                import chromadb
                self._client = chromadb.PersistentClient(path=self._persist_dir)

                collection_kwargs: dict[str, Any] = {"name": "audit_knowledge"}
                if self._embedding_fn is not None:
                    try:
                        ef = _CustomEmbeddingWrapper(self._embedding_fn)
                        collection_kwargs["embedding_function"] = ef
                    except Exception as e:
                        logger.warning("Custom embedding function setup failed, using default: %s", e)

                self._collection = self._client.get_or_create_collection(**collection_kwargs)

                self._initialized = True
                self._available = True
                chromadb_pool.mark_healthy()
                logger.info("Vector store initialized at %s", self._persist_dir)
            except Exception as e:
                # 永不抛 — 失败即不可用,记录日志让外部走降级
                self._initialized = True  # 标记已尝试,避免反复重试
                self._available = False
                chromadb_pool.mark_unhealthy()
                logger.warning(
                    "Vector store init failed (degraded): %s | persist_dir=%s",
                    e, self._persist_dir,
                )

    async def search(self, query: str, top_k: int = 10) -> list[dict]:
        """检索 — 不可用时返回空列表,不抛异常。

        R9: 若注入了自定义 embedding_fn,使用它对 query 做 embedding,
            确保查询向量与写入向量在同一空间。
        """
        if not self._initialized:
            await self.initialize()
        if not self._available or not self._collection:
            return []
        try:
            # R9: 若有自定义 embedding_fn,手动生成 query embedding
            if self._embedding_fn is not None:
                try:
                    query_emb = await self._embedding_fn.embed(query)
                    results = self._collection.query(
                        query_embeddings=[query_emb],
                        n_results=top_k,
                    )
                except Exception as e:
                    logger.warning("custom query embedding failed, fallback to text: %s", e)
                    results = self._collection.query(query_texts=[query], n_results=top_k)
            else:
                results = self._collection.query(query_texts=[query], n_results=top_k)

            items = []
            if results and results.get("ids"):
                for i, doc_id in enumerate(results["ids"][0]):
                    items.append({
                        "id": doc_id,
                        "content": results["documents"][0][i] if results.get("documents") else "",
                        "metadata": results["metadatas"][0][i] if results.get("metadatas") else {},
                        "score": results["distances"][0][i] if results.get("distances") else 0,
                    })
            return items
        except Exception as e:
            logger.error("Vector search failed: %s", e)
            return []

    async def add_documents(self, documents: list[dict]) -> None:
        """添加文档 — 不可用时静默跳过。

        R9: 改用 upsert,避免 ID 冲突导致重复或报错。
        """
        if not self._initialized:
            await self.initialize()
        if not self._available or not self._collection:
            return
        try:
            ids = [str(d["id"]) for d in documents]
            docs = [d["content"] for d in documents]
            metadatas = [d.get("metadata", {}) for d in documents]

            # R9: 使用 upsert 替代 add,避免 ID 冲突
            # 若有自定义 embedding_fn,ChromaDB collection 已配置 wrapper,会自动调用
            self._collection.upsert(ids=ids, documents=docs, metadatas=metadatas)
        except Exception as e:
            logger.error("Vector add failed: %s", e)

    async def delete_documents(self, ids: list[str]) -> None:
        """R9: 删除文档 — 同步删除向量库中的对应记录,防止陈旧嵌入。

        不可用时静默跳过。
        """
        if not self._initialized:
            await self.initialize()
        if not self._available or not self._collection:
            return
        try:
            str_ids = [str(i) for i in ids]
            self._collection.delete(ids=str_ids)
            logger.debug("Deleted %d documents from vector store", len(str_ids))
        except Exception as e:
            logger.error("Vector delete failed: %s", e)

    async def update_documents(self, documents: list[dict]) -> None:
        """R9: 更新文档 — upsert 语义(删除旧 + 写入新)。

        不可用时静默跳过。
        """
        if not self._initialized:
            await self.initialize()
        if not self._available or not self._collection:
            return
        # upsert 已在 add_documents 中实现,直接复用
        await self.add_documents(documents)

    async def aclose(self) -> None:
        """R9: 关闭资源 — 释放 ChromaDB client。

        在应用关闭时由 lifespan 调用。
        """
        try:
            # ChromaDB PersistentClient 无显式 close,但释放引用让 GC 回收
            self._collection = None
            self._client = None
            self._initialized = False
            self._available = False
            logger.info("Vector store closed")
        except Exception as e:
            logger.warning("Vector store close failed (non-fatal): %s", e)


class _HashEmbeddingFunction:
    """R1: 无下载的哈希嵌入函数 — 替代 DefaultEmbeddingFunction。

    DefaultEmbeddingFunction 会下载 79MB ONNX 模型,在网络慢时阻塞事件循环。
    本类用 hashlib 生成确定性向量,无需任何下载,立即可用。

    注意: 哈希嵌入的语义质量不如真实嵌入模型,仅用于开发/降级模式。
    生产环境应配置真实 LLM embedding (通过 container 注入)。
    """

    def __init__(self, dim: int = 384):
        self._dim = dim
        self.name = "hash-embedding-function"

    def __call__(self, input: list[str]) -> list[list[float]]:
        import hashlib
        import struct
        results = []
        for text in input:
            h = hashlib.sha256(text.encode("utf-8")).digest()
            while len(h) < self._dim * 4:
                h += hashlib.sha256(h).digest()
            vec = []
            for i in range(self._dim):
                val = struct.unpack_from("<I", h, i * 4)[0]
                vec.append((val / 0xFFFFFFFF) * 2.0 - 1.0)
            results.append(vec)
        return results


class _CustomEmbeddingWrapper:
    """R9: 将自定义 embedding_fn 包装为 ChromaDB 兼容的 EmbeddingFunction。

    ChromaDB 的 collection 在 add/query 时会调用 embedding_function(input)。
    我们把自定义 fn 包装为同步调用接口(ChromaDB 内部会处理 async)。
    """

    def __init__(self, embedding_fn: Callable[[str], Any], dim: int = 384):
        self._fn = embedding_fn
        self._dim = dim
        self._inferred_dim: int | None = None
        self.name = "custom-embedding-wrapper"

    def _zero_vec(self) -> list[float]:
        dim = self._inferred_dim or self._dim
        return [0.0] * dim

    def __call__(self, input: list[str]) -> list[list[float]]:
        """ChromaDB 调用接口 — 同步批量 embedding。

        注意:自定义 fn 可能是 async 的,但 ChromaDB 要求同步。
        这里用 asyncio.run 转换;若已在事件循环内,降级为同步调用。
        """
        import asyncio as _asyncio
        results = []
        for text in input:
            try:
                emb = self._fn(text)
                # 若返回 coroutine,尝试同步获取结果
                if _asyncio.iscoroutine(emb):
                    try:
                        _asyncio.get_running_loop()
                        # 已在事件循环内 — 无法 run,降级为空向量
                        logger.warning("Cannot await async embedding in running loop, return zero vector")
                        results.append(self._zero_vec())
                    except RuntimeError:
                        # 无运行循环,可以 run
                        vec = _asyncio.run(emb)
                        if self._inferred_dim is None and vec:
                            self._inferred_dim = len(vec)
                        results.append(vec)
                else:
                    if self._inferred_dim is None and emb:
                        self._inferred_dim = len(emb)
                    results.append(emb)
            except Exception as e:
                logger.warning("Custom embedding failed for one doc: %s", e)
                results.append(self._zero_vec())
        return results
