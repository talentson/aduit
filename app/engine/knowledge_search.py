import json
import os
import pickle
import numpy as np
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logger import logger
from app.engine.config import EngineConfig
from app.engine.knowledge_store import KnowledgeStore


class KnowledgeSearch:
    def __init__(self, store: KnowledgeStore, config: EngineConfig):
        self._store = store
        self._config = config
        self._model = None
        self._index = None
        self._id_map: Dict[int, str] = {}
        self._rev_id_map: Dict[str, int] = {}
        self._tfidf_vectorizer = None
        self._tfidf_matrix = None
        self._engine_mode: str = "uninitialized"

    @property
    def is_loaded(self) -> bool:
        return self._engine_mode in ("faiss", "tfidf")

    def _try_load_sentence_transformers(self) -> bool:
        if self._model is not None:
            return True
        if self._engine_mode == "tfidf":
            return False
        os.environ.setdefault("HF_ENDPOINT", self._config.HF_ENDPOINT)
        os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "3")
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            logger.warning("sentence-transformers 未安装")
            return False

        try:
            self._model = SentenceTransformer(
                self._config.EMBEDDING_MODEL_NAME,
                local_files_only=True,
                trust_remote_code=False,
            )
            _ = self._model.encode(["test"], show_progress_bar=False)
            logger.info(f"模型从本地缓存加载成功: {self._config.EMBEDDING_MODEL_NAME}")
            self._engine_mode = "faiss"
            return True
        except Exception:
            self._model = None

        old_endpoint = os.environ.get("HF_ENDPOINT", "")
        for mirror in self._config.HF_MIRRORS[:2]:
            os.environ["HF_ENDPOINT"] = mirror
            try:
                logger.info(f"尝试在线下载 [{mirror}]: {self._config.EMBEDDING_MODEL_NAME}")
                self._model = SentenceTransformer(
                    self._config.EMBEDDING_MODEL_NAME,
                    local_files_only=False,
                    trust_remote_code=False,
                )
                _ = self._model.encode(["test"], show_progress_bar=False)
                logger.info(f"模型下载成功 via {mirror}")
                return True
            except Exception:
                self._model = None
                continue

        os.environ["HF_ENDPOINT"] = old_endpoint
        return False

    def _init_tfidf_engine(self) -> bool:
        if self._tfidf_vectorizer is not None:
            return True
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
        except ImportError:
            logger.warning("scikit-learn 未安装，TF-IDF 引擎不可用")
            return False

        cache_path = self._config.TFIDF_CACHE_PATH
        if cache_path.exists():
            try:
                with open(cache_path, "rb") as f:
                    cached = pickle.load(f)
                self._tfidf_vectorizer = cached["vectorizer"]
                self._tfidf_matrix = cached["matrix"]
                self._id_map = cached["id_map"]
                self._rev_id_map = cached["rev_id_map"]
                logger.info(
                    f"TF-IDF 缓存加载完成: {self._tfidf_matrix.shape[0]} 条文档, "
                    f"{self._tfidf_matrix.shape[1]} 维特征"
                )
                self._engine_mode = "tfidf"
                return True
            except Exception as e:
                logger.warning(f"TF-IDF 缓存加载失败: {e}")

        entries = self._store.get_active_entries()
        if not entries:
            logger.warning("无活跃条目，跳过 TF-IDF 构建")
            return False

        contents = [e.get("content", "") for e in entries]
        logger.info(f"构建 TF-IDF 索引: {len(contents)} 条文档...")

        self._tfidf_vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(1, 3),
            max_features=self._config.TFIDF_MAX_FEATURES,
            sublinear_tf=True,
            max_df=0.95,
            min_df=1,
        )
        self._tfidf_matrix = self._tfidf_vectorizer.fit_transform(contents)

        self._id_map = {}
        self._rev_id_map = {}
        for i, entry in enumerate(entries):
            self._id_map[i] = entry["id"]
            self._rev_id_map[entry["id"]] = i

        cache_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(cache_path, "wb") as f:
                pickle.dump({
                    "vectorizer": self._tfidf_vectorizer,
                    "matrix": self._tfidf_matrix,
                    "id_map": self._id_map,
                    "rev_id_map": self._rev_id_map,
                }, f)
        except Exception as e:
            logger.warning(f"TF-IDF 缓存写入失败: {e}")

        logger.info(
            f"TF-IDF 构建完成: {self._tfidf_matrix.shape[0]} 条文档, "
            f"{self._tfidf_matrix.shape[1]} 维特征"
        )
        self._engine_mode = "tfidf"
        return True

    def _build_or_load_index(self) -> None:
        if self._index is not None:
            return
        if self._engine_mode == "tfidf":
            return

        if self._try_load_sentence_transformers():
            try:
                import faiss
            except ImportError:
                logger.warning("FAISS 未安装，切换到 TF-IDF 引擎")
                self._init_tfidf_engine()
                return

            index_path = self._config.FAISS_INDEX_PATH
            id_map_path = self._config.ID_MAP_PATH

            if index_path.exists() and id_map_path.exists():
                try:
                    self._index = faiss.read_index(str(index_path))
                    with open(id_map_path, "r", encoding="utf-8") as f:
                        id_map_raw = json.load(f)
                    self._id_map = {int(k): v for k, v in id_map_raw.items()}
                    self._rev_id_map = {v: int(k) for k, v in id_map_raw.items()}
                    if hasattr(self._index, "nprobe"):
                        self._index.nprobe = self._config.FAISS_NPROBE
                    logger.info(f"FAISS 索引加载完成: {self._index.ntotal} 条向量")
                    self._engine_mode = "faiss"
                except Exception as e:
                    logger.warning(f"加载 FAISS 索引失败: {e}，将重建")
                    self._rebuild_faiss_index()
            else:
                self._rebuild_faiss_index()
        else:
            logger.info("sentence-transformers 不可用，使用 TF-IDF 离线引擎")
            self._init_tfidf_engine()

    def _rebuild_faiss_index(self) -> None:
        import faiss

        entries = self._store.get_active_entries()
        if not entries:
            logger.warning("无活跃条目，跳过 FAISS 索引重建")
            return

        contents = [e.get("content", "") for e in entries]
        logger.info(f"开始向量化 {len(contents)} 条知识...")
        embeddings = self._encode_with_st(contents)
        dim = embeddings.shape[1]
        n_entries = len(entries)

        if n_entries < 50:
            self._index = faiss.IndexFlatIP(dim)
        else:
            nlist = min(self._config.FAISS_NLIST, n_entries)
            quantizer = faiss.IndexFlatIP(dim)
            self._index = faiss.IndexIVFFlat(quantizer, dim, nlist)
            if n_entries >= nlist:
                self._index.train(embeddings)

        self._id_map = {}
        self._rev_id_map = {}
        for i, entry in enumerate(entries):
            self._id_map[i] = entry["id"]
            self._rev_id_map[entry["id"]] = i

        if hasattr(self._index, "nprobe"):
            self._index.nprobe = self._config.FAISS_NPROBE

        self._index.add(embeddings)

        config_dir = self._config.FAISS_INDEX_PATH.parent
        config_dir.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self._index, str(self._config.FAISS_INDEX_PATH))
        with open(self._config.ID_MAP_PATH, "w", encoding="utf-8") as f:
            json.dump({str(k): v for k, v in self._id_map.items()}, f, ensure_ascii=False)

        logger.info(f"FAISS 索引重建完成: {n_entries} 条向量, dim={dim}")
        self._engine_mode = "faiss"

    def _encode_with_st(self, texts: List[str]) -> np.ndarray:
        try:
            embeddings = self._model.encode(
                texts,
                convert_to_numpy=True,
                show_progress_bar=False,
                normalize_embeddings=True,
            )
            return embeddings.astype(np.float32)
        except Exception as e:
            logger.error(f"sentence-transformers 向量化失败: {e}")
            raise

    def rebuild_index(self) -> None:
        self._index = None
        self._tfidf_matrix = None
        self._tfidf_vectorizer = None
        self._engine_mode = "uninitialized"
        if self._try_load_sentence_transformers():
            self._rebuild_faiss_index()
        else:
            self._init_tfidf_engine()

    def search(
        self,
        query: str,
        top_k: int = None,
        category: Optional[str] = None,
        min_score: float = 0.0,
    ) -> List[Dict[str, Any]]:
        if top_k is None:
            top_k = self._config.DEFAULT_TOP_K

        self._build_or_load_index()

        if self._engine_mode == "faiss" and self._index is not None:
            return self._search_faiss(query, top_k, category, min_score)
        elif self._engine_mode == "tfidf" and self._tfidf_matrix is not None:
            return self._search_tfidf(query, top_k, category, min_score)
        else:
            return self._fallback_keyword_search(query, category, top_k)

    def _search_faiss(
        self, query: str, top_k: int, category: Optional[str], min_score: float
    ) -> List[Dict[str, Any]]:
        candidate_k = min(
            top_k * self._config.TOP_K_CANDIDATE_MULTIPLIER,
            self._index.ntotal if self._index else top_k,
        )
        query_vec = self._encode_with_st([query])
        scores, indices = self._index.search(query_vec, candidate_k)

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0:
                continue
            entry_id = self._id_map.get(int(idx))
            if not entry_id:
                continue
            entry = self._store.get_entry(entry_id)
            if not entry:
                continue
            if category and entry.get("category") != category:
                continue
            if float(score) < min_score:
                continue
            entry["_score"] = float(score)
            results.append(entry)

        results.sort(key=lambda x: x.get("_score", 0), reverse=True)
        return results[:top_k]

    def _search_tfidf(
        self, query: str, top_k: int, category: Optional[str], min_score: float
    ) -> List[Dict[str, Any]]:
        from sklearn.metrics.pairwise import cosine_similarity

        query_vec = self._tfidf_vectorizer.transform([query])
        sims = cosine_similarity(query_vec, self._tfidf_matrix)[0]

        results = []
        for idx, score in enumerate(sims):
            if float(score) < min_score:
                continue
            entry_id = self._id_map.get(idx)
            if not entry_id:
                continue
            entry = self._store.get_entry(entry_id)
            if not entry:
                continue
            if category and entry.get("category") != category:
                continue
            entry["_score"] = float(score)
            results.append(entry)

        results.sort(key=lambda x: x.get("_score", 0), reverse=True)
        return results[:top_k]

    def hybrid_search(
        self,
        query: str,
        top_k: int = None,
        semantic_weight: float = None,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if top_k is None:
            top_k = self._config.DEFAULT_TOP_K
        if semantic_weight is None:
            semantic_weight = self._config.SEMANTIC_WEIGHT_DEFAULT

        semantic_results = self.search(query, top_k=top_k * 2, category=category)
        keyword_results = self._store.search_by_keyword(
            query, category=category, limit=top_k * 2
        )

        merged: Dict[str, Dict[str, Any]] = {}

        max_semantic = max((r.get("_score", 0) for r in semantic_results), default=1.0)
        for r in semantic_results:
            eid = r["id"]
            norm_score = r.get("_score", 0) / max(max_semantic, 0.001)
            merged[eid] = {
                **r,
                "_combined": norm_score * semantic_weight,
                "_semantic": norm_score,
                "_keyword": 0.0,
            }

        max_kw = len(keyword_results)
        for rank, r in enumerate(keyword_results):
            eid = r["id"]
            kw_score = 1.0 - (rank / max(max_kw, 1))
            if eid in merged:
                merged[eid]["_keyword"] = kw_score
                merged[eid]["_combined"] = (
                    merged[eid].get("_semantic", 0) * semantic_weight
                    + kw_score * (1 - semantic_weight)
                )
            else:
                merged[eid] = {
                    **r,
                    "_score": kw_score,
                    "_combined": kw_score * (1 - semantic_weight),
                    "_semantic": 0.0,
                    "_keyword": kw_score,
                }

        ranked = sorted(
            merged.values(),
            key=lambda x: x.get("_combined", 0),
            reverse=True,
        )
        return ranked[:top_k]

    def add_to_index(self, entry_id: str, content: str) -> bool:
        if self._engine_mode == "faiss" and self._index is not None:
            return self._add_to_faiss(entry_id, content)
        elif self._engine_mode == "tfidf":
            self._invalidate_tfidf_cache()
            return True
        return False

    def _add_to_faiss(self, entry_id: str, content: str) -> bool:
        try:
            vec = self._encode_with_st([content])
            new_idx = self._index.ntotal
            self._index.add(vec)
            self._id_map[new_idx] = entry_id
            self._rev_id_map[entry_id] = new_idx
            import faiss
            faiss.write_index(self._index, str(self._config.FAISS_INDEX_PATH))
            with open(self._config.ID_MAP_PATH, "w", encoding="utf-8") as f:
                json.dump({str(k): v for k, v in self._id_map.items()}, f, ensure_ascii=False)
            return True
        except Exception as e:
            logger.error(f"增量添加 FAISS 失败: {e}")
            return False

    def _invalidate_tfidf_cache(self) -> None:
        cache_path = self._config.TFIDF_CACHE_PATH
        if cache_path.exists():
            cache_path.unlink(missing_ok=True)
        self._tfidf_vectorizer = None
        self._tfidf_matrix = None
        self._engine_mode = "uninitialized"

    def remove_from_index(self, entry_id: str) -> bool:
        self._rev_id_map.pop(entry_id, None)
        if self._engine_mode == "tfidf":
            self._invalidate_tfidf_cache()
        return True

    def get_index_stats(self) -> Dict[str, Any]:
        base = {"engine_mode": self._engine_mode}
        if self._engine_mode == "faiss" and self._index is not None:
            base.update({
                "loaded": True,
                "total_vectors": self._index.ntotal,
                "dimension": self._index.d if hasattr(self._index, "d") else 0,
                "id_map_entries": len(self._id_map),
                "engine": "faiss",
            })
        elif self._engine_mode == "tfidf" and self._tfidf_matrix is not None:
            base.update({
                "loaded": True,
                "total_vectors": self._tfidf_matrix.shape[0],
                "dimension": self._tfidf_matrix.shape[1],
                "id_map_entries": len(self._id_map),
                "engine": "tfidf",
            })
        else:
            base.update({"loaded": False, "total_vectors": 0, "dimension": 0,
                         "engine": "keyword"})
        return base

    def _fallback_keyword_search(
        self, query: str, category: Optional[str], top_k: int
    ) -> List[Dict[str, Any]]:
        results = self._store.search_by_keyword(query, category=category, limit=top_k)
        for r in results:
            r["_score"] = 0.5
        return results
