"""Vector store - consolidated.

重构要点:
  - 移除 numpy monkey-patch,改为在 requirements 中锁定兼容版本
  - 简化 add_documents,移除复杂的 embedding 懒加载逻辑
  - initialize() 中确保 ChromaDB 使用默认 embedding 函数(all-MiniLM-L6-v2)
  - 添加 is_ready 属性
  - 保留懒初始化、自动修复、降级等核心功能
"""
from __future__ import annotations

import os
from typing import Any, Callable, Optional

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

    重构要点:
      - 构造:仅记录路径、container,不发任何网络/IO
      - initialize(): 第一次调用时才尝试连接 chroma
      - 任何步骤失败 → self._available=False,后续操作透明降级
      - is_ready 属性供健康检查使用
    """

    def __init__(
        self,
        persist_dir: str,
        embedding_fn: Optional[Callable[[str], Any]] = None,
        container: Any = None,
    ):
        self._persist_dir = persist_dir
        self._embedding_fn = embedding_fn
        self._container = container
        self._collection = None
        self._initialized = False
        self._available = False  # 真实可用性(initialize 成功才 True)

    @property
    def is_ready(self) -> bool:
        """健康检查属性 - 已初始化且可用。"""
        return self._initialized and self._available

    def is_available(self) -> bool:
        """外部可查询真实可用性。"""
        return self._available

    async def initialize(self, *, env: str | None = None, debug: bool | None = None, auto_repair: bool = True):
        """延迟初始化:失败不抛,标记 _available=False。

        重构要点:
          - 移除 numpy monkey-patch(应在 requirements 中锁定兼容版本)
          - 确保 ChromaDB 使用默认 embedding 函数(all-MiniLM-L6-v2)
        """
        if self._initialized:
            return
        try:
            # 注意:已移除 numpy monkey-patch。
            # numpy 2.0+ 兼容性应通过 requirements.txt 锁定 numpy<2.0 或
            # 安装 chromadb>=0.4.22(已适配 numpy 2.0)来解决。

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
                    # chroma_health 模块缺失 — 非致命,跳过自检
                    logger.warning("chroma_health 模块不可用,跳过自检(非致命): %s", e)
                except Exception as e:
                    logger.warning("chroma 自检跳过 (非致命): %s", e)

            import chromadb
            # 使用默认 embedding 函数(all-MiniLM-L6-v2)
            # ChromaDB 默认使用 sentence-transformers 的 all-MiniLM-L6-v2 模型
            # 如果未安装 sentence-transformers,ChromaDB 会使用自身的默认实现
            try:
                from chromadb.utils import embedding_functions
                default_ef = embedding_functions.DefaultEmbeddingFunction()
            except Exception as e:
                logger.debug("加载默认 embedding 函数失败,使用 ChromaDB 内置: %s", e)
                default_ef = None

            client = chromadb.PersistentClient(path=self._persist_dir)
            if default_ef is not None:
                self._collection = client.get_or_create_collection(
                    "audit_knowledge",
                    embedding_function=default_ef,
                )
            else:
                self._collection = client.get_or_create_collection("audit_knowledge")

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
                "Vector store 初始化失败 (已降级): %s | persist_dir=%s",
                e, self._persist_dir,
            )

    async def search(self, query: str, top_k: int = 10) -> list[dict]:
        """检索 — 不可用时返回空列表,不抛异常。"""
        if not self._initialized:
            await self.initialize()
        if not self._available or not self._collection:
            return []
        try:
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

        重构要点:
          - 简化 embedding 逻辑:如果初始化时已配置默认 embedding 函数,
            ChromaDB 会自动处理 embedding,无需手动生成
          - 仅在显式注入了自定义 embedding_fn 时才手动生成 embedding
        """
        if not self._initialized:
            await self.initialize()
        if not self._available or not self._collection:
            return
        try:
            ids = [d["id"] for d in documents]
            docs = [d["content"] for d in documents]
            metadatas = [d.get("metadata", {}) for d in documents]

            # 仅在显式注入了自定义 embedding 函数时手动生成 embedding
            # 否则依赖 ChromaDB 初始化时配置的默认 embedding 函数自动处理
            if self._embedding_fn is not None:
                try:
                    embeddings = []
                    for doc in documents:
                        emb = await self._embedding_fn.embed(doc["content"])
                        embeddings.append(emb)
                    self._collection.add(ids=ids, documents=docs, metadatas=metadatas, embeddings=embeddings)
                    return
                except Exception as e:
                    logger.warning("自定义 Embedding 生成失败,回退到默认: %s", e)
                    # 回退到默认 embedding(不传 embeddings,让 ChromaDB 用默认函数)

            # 使用 ChromaDB 默认 embedding 函数
            self._collection.add(ids=ids, documents=docs, metadatas=metadatas)
        except Exception as e:
            logger.error("Vector add failed: %s", e)
