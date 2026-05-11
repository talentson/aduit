"""统一向量存储管理 (FAISS)"""
import json
import numpy as np
from pathlib import Path
from typing import Optional

from app.core.settings import settings


class VectorStore:
    """FAISS向量存储"""

    def __init__(self, index_path: str = None):
        self.index_path = Path(index_path or settings.FAISS_INDEX_PATH)
        self.index_path.mkdir(parents=True, exist_ok=True)
        self.index = None
        self.id_map: dict = {}
        self._loaded = False

    def _get_index_file(self) -> Path:
        return self.index_path / "knowledge.index"

    def _get_id_map_file(self) -> Path:
        return self.index_path / "id_map.json"

    async def load(self):
        """加载已有索引"""
        try:
            import faiss
            import asyncio

            index_file = self._get_index_file()
            if index_file.exists():
                def _do_load():
                    idx = faiss.read_index(str(index_file))
                    map_file = self._get_id_map_file()
                    id_map = {}
                    if map_file.exists():
                        with open(map_file, "r", encoding="utf-8") as f:
                            id_map = json.load(f)
                    return idx, id_map

                try:
                    loop = asyncio.get_running_loop()
                    self.index, self.id_map = await loop.run_in_executor(None, _do_load)
                except RuntimeError:
                    self.index, self.id_map = _do_load()
                self._loaded = True
        except ImportError as exc:
            logger.warning(f"[utils.vector.store] Unhandled ImportError: {exc}", exc_info=True)
            pass

    async def save(self):
        """保存索引到磁盘"""
        try:
            import faiss
            import asyncio

            if self.index is not None:
                def _do_save():
                    faiss.write_index(self.index, str(self._get_index_file()))
                    with open(self._get_id_map_file(), "w", encoding="utf-8") as f:
                        json.dump(self.id_map, f, ensure_ascii=False, indent=2)

                try:
                    loop = asyncio.get_running_loop()
                    await loop.run_in_executor(None, _do_save)
                except RuntimeError:
                    _do_save()
        except ImportError as exc:
            logger.warning(f"[utils.vector.store] Unhandled ImportError: {exc}", exc_info=True)
            pass

    async def add(self, vectors: list[list[float]], doc_ids: list[str]):
        """添加向量到索引"""
        try:
            import faiss
            vec_array = np.array(vectors).astype("float32")
            dim = vec_array.shape[1]

            if self.index is None:
                self.index = faiss.IndexFlatIP(dim)

            faiss.normalize_L2(vec_array)
            start_id = self.index.ntotal
            self.index.add(vec_array)

            for i, doc_id in enumerate(doc_ids):
                self.id_map[str(start_id + i)] = doc_id
        except ImportError as exc:
            logger.warning(f"[utils.vector.store] Unhandled ImportError: {exc}", exc_info=True)
            pass

    async def search(self, query_vector: list[float], top_k: int = 5) -> list[dict]:
        """向量相似度搜索"""
        if self.index is None or self.index.ntotal == 0:
            return []

        try:
            import faiss
            import asyncio
from app.core.logger import logger
# logger migrated to app.core.logger
            query_array = np.array([query_vector]).astype("float32")
            faiss.normalize_L2(query_array)

            def _do_search():
                return self.index.search(query_array, min(top_k, self.index.ntotal))

            try:
                loop = asyncio.get_running_loop()
                distances, indices = await loop.run_in_executor(None, _do_search)
            except RuntimeError:
                distances, indices = _do_search()

            results = []
            for dist, idx in zip(distances[0], indices[0]):
                if idx != -1:
                    doc_id = self.id_map.get(str(idx), str(idx))
                    results.append({
                        "doc_id": doc_id,
                        "score": float(dist),
                        "distance": float(dist),
                    })
            return results
        except Exception as exc:
            logger.warning(f"[utils.vector.store] Silent Exception: {exc}", exc_info=True)
            return []

    @property
    def size(self) -> int:
        return self.index.ntotal if self.index else 0


vector_store = VectorStore()
