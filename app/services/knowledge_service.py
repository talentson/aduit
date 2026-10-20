"""Knowledge service - 全面使用 Repository (R12 收口) + 混合检索升级。

R12 增强:
  - 移除 service 内的直接 SQL/SQLAlchemy 操作
  - 全部 DB 访问通过 KnowledgeRepository
  - 保留 jieba 分词、相关度打分、向量回退等业务逻辑

知识库升级 (2026-07-02):
  - 混合检索: BM25关键词 + 向量语义, RRF融合
  - 语义嵌入: 支持SentenceTransformer,HashEmbedding降级
  - 向量同步: CRUD自动同步向量索引
  - BM25索引: 内存BM25索引,CRUD增量更新

Phase 2 Task 3 (2026-10-19):
  - 向量侧故障不再"只 log 一行"：`VectorUnavailable` 会被记进
    `self._last_vector_error` 并由 `get_stats()`/`embedding_status()` 报出去；
  - `vector_status` 改由 `vector_store.state()` 推导，不再读 `_initialized` 旗标；
  - `_get_vector_store()` 不再 `except Exception: return None`（配置/接线故障
    不许冒充"没有向量库这回事"）；`sync_all_vectors()` 全批失败时上抛 503，
    不再对管理员回 `{"indexed": 0, "status": "ok"}`。
"""
from __future__ import annotations

import math
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.infrastructure.cache import Cache
from app.infrastructure.vector.store import VectorUnavailable

if TYPE_CHECKING:
    from app.infrastructure.repositories.repository import KnowledgeRepository
    from app.infrastructure.vector.store import ChromaVectorStore

logger = get_logger("audit.knowledge_service")


def _tokenize_chinese(text: str) -> list[str]:
    """简单的中文分词(jieba 优先,fallback 字符级)。

    R15: 修复 fallback 路径 — 不再把每个汉字当独立 token,
    改用双字滑动窗口,与 app.knowledge.tokenizer 行为一致。
    """
    if not text:
        return []
    tokens: list[str] = []
    try:
        import jieba
        tokens = [t.strip() for t in jieba.cut(text) if t.strip() and len(t.strip()) > 1]
    except Exception:
        # R15: fallback — 英文/数字 token + 中文双字滑动窗口(非单字)
        import re
        tokens = re.findall(r"[a-zA-Z0-9]+", text.lower())
        cn_chars = [ch for ch in text if "\u4e00" <= ch <= "\u9fff"]
        for i in range(len(cn_chars) - 1):
            bigram = cn_chars[i] + cn_chars[i + 1]
            tokens.append(bigram)
    return tokens


def _score_item(item, tokens: list[str]) -> int:
    """根据 tokens 在 title/content 出现次数计算相关度。"""
    score = 0
    title_lower = (item.title or "").lower()
    content_lower = (item.content or "").lower()
    for tok in tokens:
        t = tok.lower()
        if t in title_lower:
            score += 2
        if t in content_lower:
            score += 1
    return score


def reindex_status(counts: dict[str, int]) -> str:
    """把 `sync_all_vectors()` 的四个数翻成一句**状态**（修复轮 1 / F-3）。

    旧行为：库里 0 条时 `/reindex` 报 200 + `status: "ok"`、脚本退出码 0，
    四个数全是 0 —— "空库也算重建成功"。在 N66（同一进程里第二条 `client` 用例
    拿到空临时库）与换机清单第①步（"播种 3524 条"）的对照下，
    这四个 0 是本轮最容易被读成验收通过的一盏灯。

    取值（`ok` 只留给"真的建完了而且核对得上"）：
      - `unverified`：`collection_count < 0` —— 条数根本读不出来（含 `repo is None`
        的早退，那里就是 -1），不许读成"空库成功"；
      - `empty`：核对得动，但这一轮 `requested == 0` —— 库里没东西可建；
      - `mismatch`：`mismatch > 0`，或部分写成；
      - `ok`：`requested > 0` 且四个数自洽。

    这里**不**决定 HTTP 状态码与退出码：503 与非零退出仍然由调用方按
    `mismatch > 0 or collection_count < 0` 判（口径不变，本轮不动判据），
    本函数只负责"这一轮到底算什么"这句话不再含糊。
    """
    collection_count = int(counts.get("collection_count", -1))
    requested = int(counts.get("requested", 0))
    mismatch = int(counts.get("mismatch", 0))
    if collection_count < 0:
        return "unverified"
    if requested == 0:
        return "empty"
    if mismatch > 0:
        return "mismatch"
    return "ok"


@dataclass
class VectorOutcome:
    """**本次请求**里向量那一路的真实结果（调用方的局部值，不挂在单例上）。

    为什么要有这个类型（Phase 2 收口轮工作项 3，整枝 Important #2）：
    `_last_vector_hits` / `_last_vector_error` 挂在服务实例上，而实例是容器单例；
    消费点 `app/api/knowledge.py::_do_search` 又在读它之前还夹着一个
    `await vector_index_state()`。两个并发检索因此会互相顶掉 ——
    A 请求（走向量、有命中）在 await 期间被 B 请求（向量失败）写脏，
    A 的响应就说出 `vector_used=False`；反向则是**假阳性**。
    F-2 治的是"跨请求残留"（复位点），不是这个"交错"，那是本轮新引入的形状。

    `hits`：`None` = 这一路没走到（未注入/不可用/显式失败）；`0` = 索引活着但没匹配上；
    `>0` = 有候选。`error` = 这一路失败的原因（同一个对象里带着，不需要再读实例）。
    """

    hits: int | None = None
    error: str | None = None


class KnowledgeService:
    """Service for knowledge base operations.

    所有 DB 操作委托给 KnowledgeRepository,service 只保留业务编排。

    重构要点:
      - 移除懒加载 property,改为统一通过容器注入
      - search 方法要求 session 参数必传
      - 简化向量搜索 fallback 逻辑
    """

    def __init__(
        self,
        repo: KnowledgeRepository | None = None,
        vector_store: ChromaVectorStore | None = None,
        ai=None,
        cache: Cache | None = None,
        container=None,
    ):
        self.repo = repo
        self.vector_store = vector_store
        self.ai = ai
        self.cache = cache
        self._container = container  # 仅用于从容器补全未注入的依赖(初始化时)
        self._stats_cache: dict | None = None
        self._stats_cache_time: float = 0.0
        self._semantic_hint = False  # set_embedder()/create_embedder 报告的语义标志
        self._last_vector_error: str | None = None
        #: **带外诊断**（收口轮工作项 3）：最近一次检索里向量一路的候选条数。
        #: `/stats`、`/health`、`/init-status` 可以读它；**响应体里的字段不许读它** ——
        #: 实例是容器单例，两个并发检索会在 await 之间互相顶掉，
        #: 每请求真值走 `search_with_provenance()` 返回的 `VectorOutcome`。
        self._last_vector_hits: int | None = None
        self._bm25_index: dict[str, Any] = {
            "docs": [],
            "doc_ids": [],
            "df": defaultdict(int),
            "doc_len": [],
            "avgdl": 0.0,
            "total_docs": 0,
            "initialized": False,
        }
        self._rrf_k = 60
        self._bm25_weight = 0.4
        self._vector_weight = 0.6
        self._embedder = None

        # 初始化时从容器补全未注入的依赖(一次性,不再每次 property 调用时懒加载)
        if self._container is not None:
            if self.ai is None:
                try:
                    self.ai = self._container.ai_service()
                except Exception as e:
                    logger.debug("AI service unavailable: %s", e)
            if self.cache is None:
                try:
                    self.cache = self._container.cache()
                except Exception as e:
                    logger.debug("Cache service unavailable: %s", e)
            if self.vector_store is None:
                try:
                    self.vector_store = self._container.vector_store()
                except Exception as e:
                    logger.debug("Vector store unavailable: %s", e)

    # -------- vector / hybrid search --------

    async def _try_vector_search(
        self, query: str, top_k: int, *, outcome: VectorOutcome | None = None
    ) -> list[dict]:
        """尝试向量检索;不可用或失败时返回 []，**并把原因留在 `_last_vector_error`**。

        这里保留"回退到 BM25+DB"是刻意的：混合检索端点不该因为索引挂掉而 503。
        但回退必须留下痕迹 —— `get_stats()` / `embedding_status()` / `/health`
        读的就是这个记录，否则"检索结果全来自关键词匹配"这件事没人看得见。

        Task 4 同时把"向量这一路给了几条候选"记在 `_last_vector_hits`：
        `None` = 这一路根本没走到（未注入/不可用/显式失败），`0` = 索引活着但没匹配上，
        `>0` = 有候选。`None` 与 `0` 是两种答案 —— 端点把它们翻译成响应里的
        `vector_used` + `index_state`，调用方才不用靠轮询 `/stats` 猜。

        收口轮工作项 3 的分工（整枝 Important #2）：实例上的这两个字段是**带外诊断**
        —— 服务实例是容器单例，并发检索下不保证与本次请求一一对应，所以它们只用于
        `/stats`、`/health`、`/init-status` 这类"最近怎么样"的读点，不作授权/计费依据，
        **也不再是响应字段的来源**。响应要的每请求真值走 `outcome`（调用方的局部值），
        形状上就不可能读到别的请求写的数。

        **复位不在这里做**（修复轮 1 / F-2）：本函数曾经是第一现场，于是
        `search()` 的早退路径（空 query）根本走不到它，单例上的旧值被下一位请求读走。
        复位点现在在 `search()` 入口。
        """
        if self.vector_store is None:
            self._last_vector_error = "vector_store 未注入"
            if outcome is not None:
                outcome.hits, outcome.error = None, self._last_vector_error
            logger.warning("向量检索跳过：%s（本次检索只有关键词/BM25 一路）", self._last_vector_error)
            return []
        if not getattr(self.vector_store, "is_available", lambda: False)():
            state = self._vector_state()
            self._last_vector_error = state.get("last_error") or "向量索引不可用"
            if outcome is not None:
                outcome.hits, outcome.error = None, self._last_vector_error
            logger.warning(
                "向量检索跳过：索引不可用（embedding=%s, count=%s, last_error=%s）",
                state.get("embedding"),
                state.get("count"),
                self._last_vector_error,
            )
            return []
        try:
            hits = await self.vector_store.search(query, top_k)
        except VectorUnavailable as e:
            self._last_vector_error = e.message
            if outcome is not None:
                outcome.hits, outcome.error = None, e.message
            logger.error("向量检索显式失败,回退到 BM25+DB: %s", e.message)
            return []
        except Exception as e:  # noqa: BLE001 - 兜底，但一定要 log + 记账
            self._last_vector_error = f"{type(e).__name__}: {e}"
            if outcome is not None:
                outcome.hits, outcome.error = None, self._last_vector_error
            logger.warning("向量搜索失败,回退到 BM25+DB: %s", e, exc_info=True)
            return []
        self._last_vector_hits = len(hits)
        if outcome is not None:
            outcome.hits, outcome.error = len(hits), None
        return hits

    async def fresh_vector_state(self) -> dict[str, Any]:
        """**当场读到的** `state()` —— 全仓库条数的唯一新鲜度来源（修复轮 1 / F-1）。

        为什么必须有这一个口子：`state()["count"]` 是"最近一次写后刷新"的缓存值，
        而一致性核对曾经靠 `getattr(vs, "_refresh_count")` 去探**私有**钩子。
        同一个数字因此有两种说法：索引在无写入的情况下被外部掏空/损坏时，
        用户可见的 `index_state` 与 `/stats` 照旧报 `healthy`。现在凡是"用条数做
        用户可见判断"的地方都必须走这里，缓存值不再单独对外。

        句柄不提供公开读数口时**不退回缓存值**：那等于"照缓存报一致"，
        在核对里就是 `missing=0/extra=0/mismatch=0` 的假验收。此时把 `count`
        记成 -1（= 不可核对），上层因此 mismatch 非零、`/reindex` 走 503。
        """
        vs = self.vector_store
        if vs is None:
            return self._vector_state()
        reader = getattr(vs, "fresh_count", None)
        if not callable(reader):
            state = dict(self._vector_state())
            reason = "向量库未提供公开的新鲜读数口 fresh_count()，条数无法当场核对"
            state["count"] = -1
            state["last_error"] = "; ".join(
                str(x) for x in (state.get("last_error"), reason) if x
            )
            self._last_vector_error = state["last_error"]
            logger.error("%s", reason)
            return state
        try:
            await reader()
        except Exception as e:  # noqa: BLE001 - 读数失败也要给出可读形状，但必须留痕
            logger.error("当场读取 collection 条数失败: %s", e, exc_info=True)
            self._last_vector_error = f"fresh_count() 失败: {type(e).__name__}: {e}"
            state = dict(self._vector_state())
            state["count"] = -1
            return state
        return self._vector_state()

    async def vector_index_state(self) -> str:
        """向量索引**此刻**的状态标签：`healthy|empty|degraded|unavailable`。

        这条是 async 而且是刻意的（修复轮 1 / F-1）：它是用户可见的判断
        （搜索响应的 `index_state`），必须先 `fresh_count()` 当场读一次条数再贴标签。
        以前它是同步方法直读 `state()` 的缓存值，于是"索引被外部掏空"这件事
        在响应里仍然长成 `healthy` —— 同一条数有两种新鲜度。
        仓库里**不留**同步版本：留了就等于留了一条不需要接线新鲜度的退路。
        """
        return self._vector_status_label(await self.fresh_vector_state())

    def last_search_vector_hits(self) -> int | None:
        """最近一次检索里向量一路给出的候选条数（语义见 `_try_vector_search`）。"""
        return self._last_vector_hits

    def _vector_state(self) -> dict[str, Any]:
        """向量索引的真实状态；拿不到就说拿不到，不编一个"healthy"。"""
        vs = self.vector_store
        if vs is None:
            return {
                "available": False,
                "initialized": False,
                "embedding": "none",
                "count": -1,
                "last_error": "vector_store 未注入",
            }
        state_fn = getattr(vs, "state", None)
        if callable(state_fn):
            try:
                return dict(state_fn())
            except Exception as e:  # noqa: BLE001 - 状态读取失败本身也要可见
                self._last_vector_error = f"state() 读取失败: {type(e).__name__}: {e}"
                logger.error("%s", self._last_vector_error, exc_info=True)
        # 兜底：老式对象没有 state()，只能读旗标，且把这一点写在 last_error 里。
        return {
            "available": bool(getattr(vs, "is_available", lambda: False)()),
            "initialized": bool(getattr(vs, "_initialized", False)),
            "embedding": "unknown",
            "count": -1,
            "last_error": self._last_vector_error or f"{type(vs).__name__} 未提供 state()",
        }

    def _embedding_status(self, state: dict[str, Any]) -> dict[str, Any]:
        """由**给定的一份** `state()` 生成嵌入/索引快照（供 /stats、/init-status、health 消费）。

        `state` 由调用方决定新鲜度：`get_stats()` 传的是 `fresh_vector_state()`，
        所以这里的 `count` 与响应里的 `vector_status` 永远来自同一次当场读数。
        """
        embedder = self.get_embedder()
        label = getattr(embedder, "provider_label", None) or state.get("embedding") or "unknown"
        built = getattr(embedder, "built", None)
        semantic = self._is_semantic
        return {
            "embedding": label,
            "available": state["available"],
            "count": state["count"],
            "built": built,
            "semantic": bool(semantic),
            "last_error": state.get("last_error") or self._last_vector_error,
        }

    def embedding_status(self) -> dict[str, Any]:
        """快照（**最近一次读数**的条数，不保证当场）。

        要"此刻的条数"请 `await fresh_vector_state()` 后调 `_embedding_status()`；
        这个同步版本留给后台/日志类读点（F-1 的口径：对外承诺新鲜度的只有
        `get_stats()` 与搜索响应两处，它们都是 async 的）。
        """
        return self._embedding_status(self._vector_state())

    async def _db_search(
        self, session: AsyncSession, query: str, top_k: int, category: str | None
    ) -> list[dict]:
        """数据库关键词搜索(分词 + LIKE OR),通过 Repository 实现。"""
        if self.repo is None:
            logger.warning("repo not injected, skip DB search")
            return []
        tokens = _tokenize_chinese(query)
        if not tokens:
            return []
        items = await self.repo.search_keyword(session, tokens, category=category, top_k=max(top_k * 2, 20))
        return [
            {
                "id": str(item.id),
                "content": item.content,
                "metadata": {"title": item.title, "category": item.category},
                "score": -_score_item(item, tokens),
                "_score": _score_item(item, tokens),
            }
            for item in items
        ]

    async def _ensure_bm25_index(self, session: AsyncSession) -> bool:
        """确保BM25内存索引已构建。"""
        if self._bm25_index["initialized"]:
            return True
        if self.repo is None:
            return False
        try:
            items = await self.repo.list_all(session, order_desc=False)
            self._build_bm25_index(items)
            logger.info("BM25索引构建完成: %d 篇文档", len(items))
            return True
        except Exception as e:
            logger.warning("BM25索引构建失败: %s", e)
            return False

    def _build_bm25_index(self, items: list) -> None:
        """从条目列表构建BM25索引。"""
        docs: list[list[str]] = []
        doc_ids: list[str] = []
        df: dict[str, int] = defaultdict(int)
        doc_lens: list[int] = []
        total_len = 0
        for item in items:
            text = f"{getattr(item, 'title', '')} {getattr(item, 'content', '')}"
            tokens = _tokenize_chinese(text)
            docs.append(tokens)
            doc_ids.append(str(getattr(item, "id", "")))
            doc_lens.append(len(tokens))
            total_len += len(tokens)
            seen: set[str] = set()
            for tok in tokens:
                if tok not in seen:
                    df[tok] += 1
                    seen.add(tok)
        self._bm25_index = {
            "docs": docs,
            "doc_ids": doc_ids,
            "df": dict(df),
            "doc_len": doc_lens,
            "avgdl": total_len / len(docs) if docs else 0.0,
            "total_docs": len(docs),
            "initialized": True,
        }

    def _bm25_search(self, query: str, top_k: int, category: str | None = None) -> list[tuple[str, float]]:
        """BM25检索,返回 [(doc_id, score)]。"""
        if not self._bm25_index["initialized"]:
            return []
        idx = self._bm25_index
        query_tokens = _tokenize_chinese(query)
        if not query_tokens:
            return []
        k1 = 1.5
        b = 0.75
        scores: dict[str, float] = defaultdict(float)
        N = idx["total_docs"]
        avgdl = idx["avgdl"]
        for qt in query_tokens:
            df = idx["df"].get(qt, 0)
            if df == 0:
                continue
            idf = math.log((N - df + 0.5) / (df + 0.5) + 1.0)
            for i, doc_tokens in enumerate(idx["docs"]):
                doc_id = idx["doc_ids"][i]
                tf = doc_tokens.count(qt)
                if tf == 0:
                    continue
                dl = idx["doc_len"][i]
                denom = tf + k1 * (1 - b + b * dl / avgdl) if avgdl > 0 else tf + k1
                scores[doc_id] += idf * tf * (k1 + 1) / denom
        sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return sorted_scores[:top_k * 2]

    def _rrf_fuse(
        self,
        bm25_results: list[tuple[str, float]],
        all_results: list[dict],
        top_k: int,
    ) -> list[dict]:
        """RRF(Reciprocal Rank Fusion)融合BM25和向量结果。

        bm25_results: [(doc_id, bm25_score)] 按分数排序
        all_results: 包含bm25和vector的完整结果列表(用于取content/metadata)
        """
        k = self._rrf_k
        fused_scores: dict[str, float] = {}
        content_map: dict[str, str] = {}
        meta_map: dict[str, dict] = {}

        bm25_rank: dict[str, int] = {did: rank for rank, (did, _) in enumerate(bm25_results)}

        vec_rank: dict[str, int] = {}
        vec_pos = 0
        for vr in all_results:
            vid = vr.get("id", "")
            if vid and vid not in vec_rank and vid not in bm25_rank:
                vec_rank[vid] = vec_pos
                vec_pos += 1
            if vid and vid not in content_map:
                content_map[vid] = vr.get("content", "")
                meta_map[vid] = vr.get("metadata", {})
            elif vid:
                existing_meta = meta_map.get(vid, {})
                new_meta = vr.get("metadata", {})
                for kk, vv in new_meta.items():
                    if kk not in existing_meta or not existing_meta[kk]:
                        existing_meta[kk] = vv
                if not content_map.get(vid):
                    content_map[vid] = vr.get("content", "")

        for doc_id, rank in bm25_rank.items():
            fused_scores[doc_id] = self._bm25_weight / (k + rank + 1)
            if doc_id not in content_map:
                for vr in all_results:
                    if vr.get("id") == doc_id:
                        content_map[doc_id] = vr.get("content", "")
                        meta_map[doc_id] = vr.get("metadata", {})
                        break

        vec_pos = 0
        for vr in all_results:
            vid = vr.get("id", "")
            if vid and vid in vec_rank:
                rank = vec_pos
                fused_scores[vid] = fused_scores.get(vid, 0.0) + self._vector_weight / (k + rank + 1)
                vec_pos += 1

        sorted_docs = sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)[:top_k]
        results = []
        for doc_id, score in sorted_docs:
            meta = meta_map.get(doc_id, {})
            content = content_map.get(doc_id, "")
            if not content:
                for vr in all_results:
                    if vr.get("id") == doc_id:
                        content = vr.get("content", "")
                        meta = vr.get("metadata", {})
                        break
            results.append({
                "id": doc_id,
                "content": content,
                "metadata": {"title": meta.get("title", ""), "category": meta.get("category", "")},
                "score": score,
            })
        return results

    async def search(
        self,
        query: str,
        top_k: int = 10,
        category: str | None = None,
        mode: str = "hybrid",
        threshold: float = 0.3,
        highlight: bool = False,
        session: AsyncSession | None = None,
    ) -> list[dict]:
        """混合搜索知识库（只要结果）。

        需要**本次请求**的向量真值（`vector_used` 这类响应字段）的调用方请用
        `search_with_provenance()`：本包装把 `VectorOutcome` 丢掉了，而丢掉之后
        再去单例上读 `(svc.last_search_vector_hits() or 0) > 0` 就是收口轮工作项 3
        修的那个假阳性/假阴性形状（容器单例 + 跨 await 读实例属性）。
        """
        results, _outcome = await self.search_with_provenance(
            query,
            top_k=top_k,
            category=category,
            mode=mode,
            threshold=threshold,
            highlight=highlight,
            session=session,
        )
        return results

    async def search_with_provenance(
        self,
        query: str,
        top_k: int = 10,
        category: str | None = None,
        mode: str = "hybrid",
        threshold: float = 0.3,
        highlight: bool = False,
        session: AsyncSession | None = None,
    ) -> tuple[list[dict], VectorOutcome]:
        """混合搜索知识库，并把**本次请求**的向量一路一起交回去。

        策略:
          1. 向量检索(ChromaDB,语义匹配)
          2. BM25检索(内存索引,关键词匹配)
          3. RRF融合排序
          4. DB兜底(当BM25索引为空时)

        复位点（修复轮 1 / F-2）：单例上的 `_last_vector_hits` / `_last_vector_error`
        在**这条请求进入时**就清零，任何早退路径（含下面那条空 query 的 `return []`）
        都在复位之后才返回 —— 否则带外诊断会读到上一位请求的旧值。

        每请求真值（收口轮工作项 3 / 整枝 Important #2）走 `outcome`：它是**调用方的
        局部值**，从第一次 await 之前就跟着这次调用一起走，所有 return 路径都带上它，
        所以响应字段不再需要跨 await 去读容器单例上的属性。
        """
        outcome = VectorOutcome()
        self._last_vector_error = None
        self._last_vector_hits = None
        if not query or not query.strip():
            return [], outcome

        results: list[dict] = []

        vector_results = await self._try_vector_search(query, top_k, outcome=outcome)

        bm25_hits: list[tuple[str, float]] = []
        if session:
            await self._ensure_bm25_index(session)
        bm25_hits = self._bm25_search(query, top_k, category)

        if bm25_hits and vector_results:
            if session and self.repo:
                from sqlalchemy import select

                from app.infrastructure.models import KnowledgeItem
                bm25_ids = [did for did, _ in bm25_hits]
                bm25_items = (await session.execute(
                    select(KnowledgeItem).where(KnowledgeItem.id.in_(bm25_ids[:top_k * 2]))
                )).scalars().all()
                item_map = {str(it.id): it for it in bm25_items}
                bm25_results_for_fuse = []
                bm25_id_score = {}
                for doc_id, score in bm25_hits:
                    item = item_map.get(doc_id)
                    if item:
                        if category and item.category != category:
                            continue
                        bm25_results_for_fuse.append({
                            "id": doc_id,
                            "content": item.content,
                            "metadata": {"title": item.title, "category": item.category},
                            "score": score,
                        })
                        bm25_id_score[doc_id] = score

                vec_results_for_fuse = []
                for vr in vector_results:
                    vr.get("id", "")
                    if category and vr.get("metadata", {}).get("category") != category:
                        continue
                    vec_results_for_fuse.append(vr)

                all_bm25 = [(did, sc) for did, sc in bm25_hits if did in item_map]
                results = self._rrf_fuse(all_bm25, bm25_results_for_fuse + vec_results_for_fuse, top_k)
            else:
                results = self._format_vector_results(vector_results, top_k, category)
        elif vector_results:
            results = self._format_vector_results(vector_results, top_k, category)
        elif bm25_hits:
            results = await self._format_bm25_results(bm25_hits, session, top_k, category)
        elif self.repo is not None and session is not None:
            results = await self._db_search(session, query, top_k, category)
        elif session is None:
            logger.warning("KnowledgeService.search() session 为 None,BM25索引无法构建")

        if category:
            results = [
                r for r in results
                if r.get("metadata", {}).get("category") == category
            ]

        return results[:top_k], outcome

    def _format_vector_results(self, vector_results: list[dict], top_k: int, category: str | None) -> list[dict]:
        """格式化向量搜索结果。"""
        results = []
        for vr in vector_results[:top_k]:
            meta = vr.get("metadata", {})
            if category and meta.get("category") != category:
                continue
            results.append({
                "id": vr.get("id", ""),
                "content": vr.get("content", ""),
                "metadata": meta,
                "score": vr.get("score", 0),
            })
        return results

    async def _format_bm25_results(
        self, bm25_hits: list[tuple[str, float]], session: AsyncSession | None,
        top_k: int, category: str | None,
    ) -> list[dict]:
        """根据BM25结果ID从DB取详情。"""
        if not session or not self.repo:
            return []
        from sqlalchemy import select

        from app.infrastructure.models import KnowledgeItem
        ids = [did for did, _ in bm25_hits[:top_k]]
        items = (await session.execute(
            select(KnowledgeItem).where(KnowledgeItem.id.in_(ids))
        )).scalars().all()
        item_map = {str(it.id): it for it in items}
        results = []
        for doc_id, score in bm25_hits[:top_k]:
            item = item_map.get(doc_id)
            if not item:
                continue
            if category and item.category != category:
                continue
            results.append({
                "id": doc_id,
                "content": item.content,
                "metadata": {"title": item.title, "category": item.category},
                "score": score,
            })
        return results

    async def search_with_context(
        self,
        question: str,
        context_limit: int = 5,
        category: str | None = None,
        mode: str = "hybrid",
        highlight: bool = False,
        session: AsyncSession | None = None,
    ) -> dict[str, Any]:
        context_results = await self.search(
            query=question, top_k=context_limit, category=category, mode=mode, highlight=highlight,
            session=session,
        )
        context_text = "\n\n".join([
            f"[文档{i+1}] {r.get('content', '')[:500]}"
            for i, r in enumerate(context_results)
        ])

        answer = ""
        if self.ai and getattr(self.ai, "llm", None) and context_text:
            try:
                answer = await self.ai.chat([{
                    "role": "user",
                    "content": f"根据以下参考资料回答问题。如果资料不足请说明。\n\n资料：\n{context_text}\n\n问题：{question}",
                }], temperature=0.2)
            except Exception as e:
                logger.warning("RAG 回答生成失败: %s", e)
                answer = "（AI 生成失败，请参考检索结果）"
        else:
            answer = "RAG功能需要配置 LLM 才能生成 AI 回答。"

        return {
            "answer": answer,
            "context": context_results,
            "context_text": context_text,
            "sources": [r.get("id", "") for r in context_results],
        }

    # -------- stats / export / cursor --------

    def _vector_status_label(self, state: dict[str, Any]) -> str:
        """把 `state()` 翻成 vector_status：healthy / empty / degraded / unavailable。

        "empty"（索引可用但没有条目）与 "unavailable"（索引死了）是两种答案，
        以前两者都被写成 "unavailable"，而 "已初始化" 又被写成 "healthy"。
        """
        if not state.get("available"):
            return "unavailable"
        count = state.get("count", -1)
        if not isinstance(count, int) or count < 0:
            return "degraded"
        return "healthy" if count > 0 else "empty"

    async def get_stats(self, session: AsyncSession) -> dict:
        now = time.time()

        # F-1：条数只有一种新鲜度。缓存的是 DB 侧聚合（total_items/categories），
        # 向量侧的三项（vector_status / vector_detail / vector_count）每次调用都按
        # 当场读到的 state() 重算 —— 否则 `/stats` 会把"5 分钟前索引里还有 3524 条"
        # 当成现在的事实，而它正是运维判断"要不要重建"的依据。
        state = await self.fresh_vector_state()
        detail = self._embedding_status(state)
        vector_status = self._vector_status_label(state)
        if self._stats_cache and (now - self._stats_cache_time) < 300:
            return {
                **self._stats_cache,
                "vector_status": vector_status,
                "vector_detail": detail,
                "vector_count": detail["count"],
                "embedding": detail["embedding"],
                "semantic_embedding": detail["semantic"],
            }

        if self.repo is None:
            return {
                "total_items": 0,
                "categories": [],
                "vector_status": vector_status,
                "vector_detail": detail,
                "vector_count": detail["count"],
                "embedding": detail["embedding"],
                "semantic_embedding": detail["semantic"],
            }

        total = await self.repo.count(session)
        cat_counts = await self.repo.get_category_counts(session)
        categories = [{"name": k, "count": v} for k, v in cat_counts.items()]

        stats = {
            "total_items": total,
            "categories": categories,
            "vector_status": vector_status,
            "vector_detail": detail,
            "vector_count": detail["count"],
            "embedding": detail["embedding"],
            "semantic_embedding": detail["semantic"],
        }
        self._stats_cache = stats
        self._stats_cache_time = now
        return stats

    async def export_items(self, session: AsyncSession, category: str | None = None, format: str = "json") -> list[dict]:
        """Export knowledge items from database (通过 Repository)。"""
        if self.repo is None:
            return []
        items = await self.repo.list_all(session, category=category, order_desc=True)
        return [
            {
                "id": str(item.id),
                "title": item.title,
                "content": item.content,
                "category": item.category,
                "created_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in items
        ]

    async def list_items_cursor(
        self, session: AsyncSession, limit: int = 20, cursor: str | None = None, category: str | None = None
    ) -> dict:
        """Cursor-based pagination (通过 Repository)。"""
        if self.repo is None:
            return {"items": [], "next_cursor": None, "has_more": False, "total": 0}

        items, total = await self.repo.cursor_paginate(session, limit=limit, cursor=cursor, category=category)
        has_more = len(items) > limit
        if has_more:
            items = items[:limit]
        next_cursor = None
        if has_more and items:
            last = items[-1]
            ts = last.created_at.isoformat() if last.created_at else ""
            next_cursor = f"{ts}|{last.id}"

        return {
            "items": [
                {
                    "id": str(item.id),
                    "title": item.title,
                    "content": (item.content[:200] + "...") if (item.content and len(item.content) > 200) else item.content,
                    "category": item.category,
                    "created_at": item.created_at.isoformat() if item.created_at else None,
                }
                for item in items
            ],
            "next_cursor": next_cursor,
            "has_more": has_more,
            "total": total,
        }

    # -------- CRUD (已通过 repo) --------

    async def create_item(self, session: AsyncSession, title: str, content: str, category: str = "general") -> Any:
        if not self.repo:
            raise RuntimeError("KnowledgeRepository not initialized")
        item = await self.repo.create(session, title, content, category)
        self._stats_cache = None
        self._invalidate_bm25_index()
        await self._sync_vector_add(item)
        return item

    async def get_item(self, session: AsyncSession, item_id: str) -> Any:
        if not self.repo:
            raise RuntimeError("KnowledgeRepository not initialized")
        return await self.repo.get_by_id(session, item_id)

    async def list_items(self, session: AsyncSession, category: str | None = None, limit: int = 20, offset: int = 0) -> tuple[list, int]:
        if not self.repo:
            raise RuntimeError("KnowledgeRepository not initialized")
        return await self.repo.list_by_category(session, category, limit, offset)

    async def update_item(
        self, session: AsyncSession, item: Any, title: str | None = None, content: str | None = None, category: str | None = None
    ) -> Any:
        if not self.repo:
            raise RuntimeError("KnowledgeRepository not initialized")
        updated = await self.repo.update(session, item, title, content, category)
        self._stats_cache = None
        self._invalidate_bm25_index()
        await self._sync_vector_update(updated)
        return updated

    async def delete_item(self, session: AsyncSession, item_id: str) -> bool:
        if not self.repo:
            raise RuntimeError("KnowledgeRepository not initialized")
        ok = await self.repo.delete(session, item_id)
        if ok:
            self._stats_cache = None
            self._invalidate_bm25_index()
            await self._sync_vector_delete(item_id)
        return ok

    # ─── R10: 向量库同步辅助方法 ───

    def _record_vector_failure(self, op: str, reason: str) -> None:
        """向量侧失败的记账：日志 + `_last_vector_error`（/stats、/health 读它）。

        CRUD 路径上向量失败**不**回滚数据库写入，也**不**向上抛 503（条目已经存好了），
        但"这条只在 DB 里、不在索引里"必须看得见 —— 以前是一行 warning 就过。
        """
        self._last_vector_error = f"{op}: {reason}"
        state = self._vector_state()
        logger.error(
            "向量同步失败(%s): %s | embedding=%s available=%s count=%s",
            op,
            reason,
            state.get("embedding"),
            state.get("available"),
            state.get("count"),
        )

    async def _sync_vector_add(self, item: Any) -> None:
        """创建条目后同步写入向量库。失败不阻塞主流程，但必须记账。"""
        try:
            vs = self._get_vector_store()
            written = await vs.add_documents([{
                "id": str(getattr(item, "id", "")),
                "content": f"{getattr(item, 'title', '')}\n{getattr(item, 'content', '')}",
                "metadata": {"category": getattr(item, "category", "general")},
            }])
            if written != 1:
                raise VectorUnavailable(f"向量写入返回 {written} 条，期望 1 条")
            self._last_vector_error = None
        except VectorUnavailable as e:
            self._record_vector_failure("add", e.message)
        except Exception as e:  # noqa: BLE001 - DB 已落条目，此处只记账不上抛
            self._record_vector_failure("add", f"{type(e).__name__}: {e}")

    async def _sync_vector_update(self, item: Any) -> None:
        """更新条目后同步更新向量库。失败不阻塞主流程，但必须记账。"""
        try:
            vs = self._get_vector_store()
            written = await vs.update_documents([{
                "id": str(getattr(item, "id", "")),
                "content": f"{getattr(item, 'title', '')}\n{getattr(item, 'content', '')}",
                "metadata": {"category": getattr(item, "category", "general")},
            }])
            if written != 1:
                raise VectorUnavailable(f"向量更新返回 {written} 条，期望 1 条")
            self._last_vector_error = None
        except VectorUnavailable as e:
            self._record_vector_failure("update", e.message)
        except Exception as e:  # noqa: BLE001
            self._record_vector_failure("update", f"{type(e).__name__}: {e}")

    async def _sync_vector_delete(self, item_id: str) -> None:
        """删除条目后同步删除向量库记录。失败不阻塞主流程，但必须记账
        （索引里留着一条已删除的知识 = 陈旧嵌入继续被检索到）。"""
        try:
            vs = self._get_vector_store()
            await vs.delete_documents([str(item_id)])
            self._last_vector_error = None
        except VectorUnavailable as e:
            self._record_vector_failure("delete", e.message)
        except Exception as e:  # noqa: BLE001
            self._record_vector_failure("delete", f"{type(e).__name__}: {e}")

    def _get_vector_store(self):
        """返回向量库句柄；拿不到句柄就是故障（503），不再 `return None` 让调用方静默跳过。

        可用性本身交给 store 的方法去判（`search`/`add_documents` 等在不可用时抛
        `VectorUnavailable`），这里只负责"有没有句柄"这一件事。以前的
        `except Exception: return None` 把"容器接线坏了"降级成"当作物法库不存在"。
        """
        if self.vector_store is None and self._container is not None:
            try:
                self.vector_store = self._container.vector_store()
            except Exception as e:  # noqa: BLE001 - 容器故障也要变成可读的 503
                raise VectorUnavailable(
                    f"向量库句柄创建失败（{type(e).__name__}: {e}）"
                ) from e
        if self.vector_store is None:
            raise VectorUnavailable(
                "向量库未注入且容器里没有 vector_store：知识条目只会存在于数据库里，"
                "语义检索侧永远看不到它。"
            )
        return self.vector_store

    def set_embedder(self, embedder: Any, is_semantic: bool | None = None) -> None:
        """注入嵌入器。由容器初始化时调用（Task 3 起容器交的是 LazyEmbedder）。"""
        self._embedder = embedder
        hint = bool(is_semantic) if is_semantic is not None else bool(getattr(embedder, "is_semantic", False))
        self._semantic_hint = hint
        if getattr(embedder, "built", None) is False:
            logger.info(
                "嵌入器已注入但尚未构建: %s（语义与否要等第一次 .embed() 才知道，"
                "/stats 的 semantic_embedding 在此之前为 false）",
                getattr(embedder, "provider_label", type(embedder).__name__),
            )
        else:
            logger.info("Embedding模型已设置: semantic=%s", self._is_semantic)

    @property
    def _is_semantic(self) -> bool:
        """实际服务方的语义性 —— 嵌入器已构建时以它为准，否则退回注入时的提示值。

        做成 property 是因为 `app/core/knowledge_init.py:79` 与 API 层都按属性读它，
        而"旗标"在延迟构建下会永远停在 false（那是另一种谎）。
        """
        real = getattr(self._embedder, "is_semantic", None)
        if real is not None:
            return bool(real)
        return bool(self._semantic_hint)

    @_is_semantic.setter
    def _is_semantic(self, value: bool) -> None:
        self._semantic_hint = bool(value)

    def get_embedder(self) -> Any:
        """嵌入器访问点。

        Task 3 起容器一定会注入 `LazyEmbedder`；这里只在**直接构造** KnowledgeService
        （脚本/测试）时兜底，兜底对象同样是延迟构建的包装器，不会在取用点加载模型，
        也不会静默换成哈希嵌入。
        """
        if self._embedder is None and self._container is not None:
            try:
                self._embedder = self._container.embedder()
            except Exception as e:  # noqa: BLE001 - 容器缺注册时自建延迟包装器
                logger.warning("容器的 embedder 服务不可用，改用延迟包装器: %s", e)
        if self._embedder is None:
            from app.core.config import get_settings
            from app.infrastructure.vector.store import LazyEmbedder

            self._embedder = LazyEmbedder(get_settings().embedding_provider)
        return self._embedder

    def _invalidate_bm25_index(self) -> None:
        """标记BM25索引需要重建。CRUD操作后调用。"""
        self._bm25_index["initialized"] = False

    async def sync_all_vectors(self) -> dict[str, int]:
        """重建向量索引，交出**四个真值**（Phase 2 Task 4 / N15）。

        返回的键固定为 `{requested, written, collection_count, mismatch}`：

          - `requested`：这一轮从 DB 读到的条数 —— "打算写几条"；
          - `written`：`add_documents()` 返回值之和 —— "存储侧承认收下几条"。
            旧实现这里是 `count += len(docs)`，于是"一条没写"和"全写完了"
            在 `/reindex` 的响应里长成同一个数字（brief 记录的 3524 条假报告）。
          - `collection_count`：**当场**读的 collection 条数（`fresh_vector_state()`，
            即 store 的公开读数口 `fresh_count()`）。
            **-1 = 条数读不出来（索引坏）**，0 = 索引空。这是两个不同答案，
            所以下面任何一处都不许写 `if not count`。
          - `mismatch`：**核对不上号的条数**，取两个方向里最坏的：
            写入侧 `requested - written`（存储没承认收下的），
            索引侧 `requested - collection_count`（collection 实际少的）。
            `collection_count < 0` 时全部条目都算没核对过 —— 条数读不出来，
            "一致"这个结论不能下，所以 mismatch 非零，而不是被当成 0。

        索引不可用（`state()["available"] is False`）时仍然抛 `VectorUnavailable`(503)：
        连"打算写几条"都无从谈起，返回一堆 0 只是另一种谎。
        """
        if self.repo is None:
            logger.warning(
                "repo 未注入，向量同步无事可做：交出的 collection_count=-1（读不出），"
                "调用方按\"不可核对\"处理，别把这一轮读成重建完成"
            )
            return {"requested": 0, "written": 0, "collection_count": -1, "mismatch": 0}
        vs = self._get_vector_store()
        state = self._vector_state()
        if not state["available"]:
            raise VectorUnavailable(
                f"向量索引不可用，重建无法开始：{state['last_error'] or '未知原因'}",
                details={
                    "embedding": state.get("embedding"),
                    "count": state.get("count"),
                    "op": "sync_all_vectors",
                },
            )

        from sqlalchemy import select

        from app.infrastructure.database import get_session_context
        from app.infrastructure.models import KnowledgeItem

        written = 0
        failed_batches = 0
        last_failure: str | None = None
        async with get_session_context() as session:
            result = await session.execute(select(KnowledgeItem))
            items = list(result.scalars().all())

            batch_size = 50
            for i in range(0, len(items), batch_size):
                batch = items[i:i + batch_size]
                docs = []
                for item in batch:
                    docs.append({
                        "id": str(item.id),
                        "content": f"{item.title}\n{item.content}",
                        "metadata": {"title": item.title, "category": item.category},
                    })
                try:
                    accepted = await vs.add_documents(docs)
                except VectorUnavailable as e:
                    failed_batches += 1
                    last_failure = e.message
                    logger.error("向量批量写入失败(batch %d): %s", i // batch_size, e.message)
                    continue
                except Exception as e:  # noqa: BLE001 - 逐批容错，但记账后可见
                    failed_batches += 1
                    last_failure = f"{type(e).__name__}: {e}"
                    logger.error(
                        "向量批量写入失败(batch %d): %s", i // batch_size, e, exc_info=True
                    )
                    continue
                written += accepted
                if accepted != len(docs):
                    last_failure = (
                        f"batch {i // batch_size}: 期望 {len(docs)} 条，实际 {accepted} 条"
                    )
                    logger.error("向量批量写入数量不符: %s", last_failure)

        self._invalidate_bm25_index()
        requested = len(items)
        # 条数一律**当场**读（F-1：`fresh_count()` 是唯一新鲜度，缓存值不再对外说话）。
        # 读不出来时是 -1（坏），不是 0（空）。句柄没有公开读数口时同样记 -1。
        collection_count = int((await self.fresh_vector_state()).get("count", -1))
        if collection_count < 0:
            # 一条都没核对上：索引里实际有几条根本读不出来。
            index_shortfall = max(requested, written)
        else:
            index_shortfall = requested - collection_count
        mismatch = max(0, requested - written, index_shortfall)

        if failed_batches and written == 0:
            self._last_vector_error = last_failure
            raise VectorUnavailable(
                f"向量索引重建失败：{failed_batches} 个批次全部失败，0 条写入。"
                f"最后原因：{last_failure}",
                details={
                    "failed_batches": failed_batches,
                    "op": "sync_all_vectors",
                    "requested": requested,
                    "collection_count": collection_count,
                },
            )
        self._last_vector_error = last_failure if failed_batches else None
        logger.info(
            "向量索引同步完成: 打算写 %d 条 / 存储收下 %d 条 / collection 实际 %d 条"
            "（核对不上的 %d 条，失败批次 %d）",
            requested,
            written,
            collection_count,
            mismatch,
            failed_batches,
        )
        return {
            "requested": requested,
            "written": written,
            "collection_count": collection_count,
            "mismatch": mismatch,
        }

    @staticmethod
    def _spread_sample(rows: list[tuple[str, str]], sample_size: int) -> list[tuple[str, str]]:
        """按**确定性步长**均匀跨全库取样（修复轮 1 / 评审 Minor 8）。

        旧写法 `rows[:sample_size]` 恒取按 id 排序后的**前几条**：3524 条的真语料里
        中段坏掉永远采不到，而抽样这一路存在的唯一理由就是条数级看不见的中段问题
        （内容错位、写串 id、局部段丢失）。有 `test_sampling_reaches_the_middle_of_the_corpus`
        证伪它。

        不用随机数：核对结果必须可复现（同一份库跑两次给出同一批条目），
        否则失败无法被复现、也无法被写成断言。
        """
        n = len(rows)
        k = max(0, int(sample_size))
        if n == 0 or k == 0:
            return []
        if k >= n:
            return list(rows)
        if k == 1:
            return [rows[n // 2]]
        return [rows[(i * (n - 1)) // (k - 1)] for i in range(k)]

    async def verify_vector_consistency(
        self, *, sample_size: int = 5, top_k: int = 5
    ) -> dict[str, int]:
        """DB ↔ 向量索引 的一致性核对（Task 4 / N15，修复轮 1 / F-1 收口）。

        返回 `{db_count, collection_count, missing, extra, sampled, sample_missing, mismatch}`：

          - `db_count`：`knowledge_items` 的实际条数；
          - `collection_count`：collection 的条数，**当场读**（走 store 的公开读数口
            `fresh_count()`；`state()["count"]` 是写后刷新的缓存值，核对时信它就是把
            "上次写入时的样子"当成"现在"）。-1 = 读不出来（索引坏），0 = 索引空，
            仍是两个不同答案；句柄**没有**公开读数口时同样记 -1 —— 那叫"不可核对"，
            不叫"照缓存报一致"（旧实现 `getattr(vs, "_refresh_count")` 探私有钩子探不到时，
            只往 `_last_vector_error` 写一句话、数字照旧交缓存值，于是 mismatch=0 而
            `/reindex` 与响应体都不读那句警告）；
          - `missing`：DB 有而索引没有的条数；`collection_count < 0` 时 = `db_count`
            （条数都读不出来，没有任何一条核对得上，不许写成 0）；
          - `extra`：索引有而 DB 没有的条数（陈旧向量，方向与 missing 相反）；
          - `sampled` / `sample_missing`：按 id 排序后**均匀跨全库**取 `sample_size` 条
            （确定性步长，不用随机数），用**每条自己的文本**去检索，看它自己有没有
            出现在结果里（自检索命中）。条数对得上但内容错位/写串了 id 时，只有这一项
            能发现。取"自己的文本"而不是随机查询，是为了让这条判断在哈希嵌入与语义嵌入
            下都成立：同一串文本的向量必然离自己最近。
            口径改过的理由：恒取**前** N 条在 3524 条的真语料里永远采不到中段。
          - `mismatch`：**同一批条目只数一次**的不一致条数。口径写死在这里：
              1. 条数级有缺口（`missing + extra > 0`）时 `mismatch = missing + extra`。
                 `missing` 与 `extra` 互斥（一个 = max(0, db-col)，一个 = max(0, col-db)），
                 所以这条本身不会双计；
              2. 条数级没缺口时 `mismatch = sample_missing` —— 这时逐条抽样是唯一还能
                 发现问题的信号，把它算进 `mismatch` 才有意义；
              3. **任何情况下都不把 `sample_missing` 与 `missing` 相加**：抽样的那几条
                 就是 `missing` 覆盖的同一批条目（`collection_count < 0` 时更是全部条目
                 一起算），旧口径 `missing + extra + sample_missing` 会让 3 行的库报出
                 "不一致 6 条" —— 大于 DB 总条数的不一致数在本任务的主题下不成立。
            因此 `missing` 方向上恒有 `mismatch <= db_count`；`extra` 方向上
            `mismatch = extra`（陈旧向量本来就比 DB 条数多出来）。
            `sample_missing` 作为**独立信号**仍然原样返回，`scripts/reindex_only.py`
            的退出码单独判它，所以把它从 `mismatch` 里摘出去不会让任何失败变得看不见。

        核对通过的判据是 **`mismatch == 0` 且 `collection_count >= 0`**，只看 `mismatch`
        会把"条数根本读不出来"当成"全对"。失败原因写进 `_last_vector_error`
        （`/stats`、`/health` 读得到），本函数只报告数字，不抛 —— 它存在的意义就是把
        "到底差几条"摊开给人看。
        """
        from sqlalchemy import select

        from app.infrastructure.database import get_session_context
        from app.infrastructure.models import KnowledgeItem

        result = {
            "db_count": 0,
            "collection_count": -1,
            "missing": 0,
            "extra": 0,
            "sampled": 0,
            "sample_missing": 0,
            "mismatch": 0,
        }
        failures: list[str] = []

        try:
            vs = self._get_vector_store()
        except VectorUnavailable as e:
            vs = None
            failures.append(f"向量库句柄不可得：{e.message}")

        # ─── 索引条数：当场读（唯一新鲜度 = store 的公开读数口）───
        # 旧代码在这里 `getattr(vs, "_refresh_count")` 探私有钩子，探不到就只记一句
        # 警告、数字照旧交缓存值。现在探不到就是**不可核对**：count 记 -1，
        # 下面 missing=db_count、mismatch 非零，`/reindex` 因此 503。
        state = await self.fresh_vector_state() if vs is not None else self._vector_state()
        result["collection_count"] = int(state.get("count", -1))
        if vs is not None and not callable(getattr(vs, "fresh_count", None)):
            failures.append(
                "向量库未提供公开的新鲜读数口 fresh_count()：条数无法当场核对，本轮按"
                "\"不可核对\"上报（collection_count=-1），不拿缓存值冒充一致"
            )

        # ─── DB 条数与抽样 ───
        rows: list[tuple[str, str]] = []
        async with get_session_context() as session:
            db_result = await session.execute(
                select(KnowledgeItem.id, KnowledgeItem.title, KnowledgeItem.content).order_by(
                    KnowledgeItem.id
                )
            )
            for ki_id, title, content in db_result.all():
                rows.append((str(ki_id), f"{title}\n{content or ''}"))

        result["db_count"] = len(rows)
        if result["collection_count"] < 0:
            result["missing"] = result["db_count"]
            failures.append(
                f"collection 条数读不出来（-1）：{result['db_count']} 条全部无法核对"
            )
        else:
            result["missing"] = max(0, result["db_count"] - result["collection_count"])
            result["extra"] = max(0, result["collection_count"] - result["db_count"])

        for ki_id, text in self._spread_sample(rows, sample_size):
            if vs is None:
                result["sampled"] += 1
                result["sample_missing"] += 1
                continue
            result["sampled"] += 1
            try:
                hits = await vs.search(text, top_k=max(1, int(top_k)))
            except VectorUnavailable as e:
                result["sample_missing"] += 1
                failures.append(f"抽样检索不可用（id={ki_id}）：{e.message}")
                logger.error("一致性核对抽样失败(id=%s): %s", ki_id, e.message)
                continue
            except Exception as e:  # noqa: BLE001 - 单条抽样失败不中断核对，但必须记账
                result["sample_missing"] += 1
                failures.append(f"抽样检索异常（id={ki_id}）：{type(e).__name__}: {e}")
                logger.error("一致性核对抽样异常(id=%s): %s", ki_id, e, exc_info=True)
                continue
            if ki_id not in {str(h.get("id", "")) for h in hits}:
                result["sample_missing"] += 1
                failures.append(f"抽样条目没被自己检索到（id={ki_id}）：索引里可能缺它或串了内容")
                logger.error("%s", failures[-1])

        # 口径见本函数 docstring 的 `mismatch` 一节（修复轮 1 / F-1）：
        # 条数级与逐条级覆盖的是同一批条目，永远只数一次。
        count_gap = result["missing"] + result["extra"]
        result["mismatch"] = count_gap if count_gap > 0 else result["sample_missing"]
        self._last_vector_error = "; ".join(failures) if failures else None
        logger.info(
            "向量索引一致性核对: db=%d collection=%d 缺=%d 多=%d 抽样=%d 抽样落空=%d → 不一致 %d 条",
            result["db_count"],
            result["collection_count"],
            result["missing"],
            result["extra"],
            result["sampled"],
            result["sample_missing"],
            result["mismatch"],
        )
        return result
