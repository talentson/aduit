import os
import time
import hashlib
import threading
from typing import Any, Callable, Dict, List, Optional, TypeVar, Generic
from functools import wraps
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
import numpy as np

T = TypeVar('T')


@dataclass
class PerformanceMetrics:
    operation_name: str
    duration_seconds: float
    memory_used_mb: float
    cpu_percent: float
    timestamp: datetime


class PerformanceMonitor:
    def __init__(self):
        self.metrics: List[PerformanceMetrics] = []
        self._lock = threading.Lock()

    def record(self, metrics: PerformanceMetrics):
        with self._lock:
            self.metrics.append(metrics)

    def get_metrics(self, operation_name: str = None) -> List[PerformanceMetrics]:
        with self._lock:
            if operation_name:
                return [m for m in self.metrics if m.operation_name == operation_name]
            return list(self.metrics)

    def get_average_duration(self, operation_name: str) -> float:
        metrics = self.get_metrics(operation_name)
        if not metrics:
            return 0.0
        return sum(m.duration_seconds for m in metrics) / len(metrics)

    def clear(self):
        with self._lock:
            self.metrics.clear()


_global_monitor = PerformanceMonitor()


def get_global_monitor() -> PerformanceMonitor:
    return _global_monitor


def timing_decorator(operation_name: str = None):
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            name = operation_name or func.__name__
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                duration = time.time() - start_time
                _global_monitor.record(PerformanceMetrics(
                    operation_name=name,
                    duration_seconds=duration,
                    memory_used_mb=0.0,
                    cpu_percent=0.0,
                    timestamp=datetime.now()
                ))
        return wrapper
    return decorator


class LRUCache(Generic[T]):
    def __init__(self, max_size: int = 1000):
        self.max_size = max_size
        self._cache: Dict[str, tuple] = {}
        self._access_order: List[str] = []
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[T]:
        with self._lock:
            if key in self._cache:
                self._access_order.remove(key)
                self._access_order.append(key)
                return self._cache[key][0]
            return None

    def put(self, key: str, value: T, metadata: Dict[str, Any] = None):
        with self._lock:
            if key in self._cache:
                self._access_order.remove(key)
            elif len(self._cache) >= self.max_size:
                oldest = self._access_order.pop(0)
                del self._cache[oldest]

            self._cache[key] = (value, metadata or {}, time.time())
            self._access_order.append(key)

    def invalidate(self, key: str):
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                self._access_order.remove(key)

    def clear(self):
        with self._lock:
            self._cache.clear()
            self._access_order.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._cache)


class VectorCache:
    def __init__(self, max_size: int = 5000, dimension: int = 384):
        self.max_size = max_size
        self.dimension = dimension
        self._cache: Dict[str, np.ndarray] = {}
        self._lock = threading.Lock()

    def _generate_key(self, text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()[:32]

    def get(self, text: str) -> Optional[np.ndarray]:
        key = self._generate_key(text)
        with self._lock:
            if key in self._cache:
                return self._cache[key]
            return None

    def put(self, text: str, vector: np.ndarray):
        if vector.shape[0] != self.dimension:
            raise ValueError(f"Vector dimension {vector.shape[0]} does not match expected {self.dimension}")

        key = self._generate_key(text)
        with self._lock:
            if len(self._cache) >= self.max_size:
                first_key = next(iter(self._cache))
                del self._cache[first_key]

            self._cache[key] = vector

    def invalidate(self, text: str):
        key = self._generate_key(text)
        with self._lock:
            if key in self._cache:
                del self._cache[key]

    def clear(self):
        with self._lock:
            self._cache.clear()


class ParallelProcessor:
    def __init__(self, max_workers: int = 4, use_processes: bool = False):
        self.max_workers = max_workers
        self.use_processes = use_processes

    def map(self, func: Callable, items: List[Any], **kwargs) -> List[Any]:
        results = []

        if self.use_processes:
            executor = ProcessPoolExecutor(max_workers=self.max_workers)
        else:
            executor = ThreadPoolExecutor(max_workers=self.max_workers)

        futures = []
        for item in items:
            future = executor.submit(func, item, **kwargs)
            futures.append(future)

        for future in as_completed(futures):
            try:
                result = future.result()
                results.append(result)
            except Exception as e:
                results.append(None)

        executor.shutdown(wait=True)
        return results


class ChunkedParallelProcessor:
    def __init__(self, chunk_size: int = 100, max_workers: int = 4):
        self.chunk_size = chunk_size
        self.max_workers = max_workers

    def process_in_chunks(
        self,
        func: Callable,
        items: List[Any],
        progress_callback: Callable[[int, int], None] = None
    ) -> List[Any]:
        total = len(items)
        results = [None] * total
        completed = 0

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            for chunk_start in range(0, total, self.chunk_size):
                chunk_end = min(chunk_start + self.chunk_size, total)
                chunk_items = items[chunk_start:chunk_end]

                futures = {
                    executor.submit(func, item): idx
                    for idx, item in enumerate(chunk_items, chunk_start)
                }

                for future in as_completed(futures):
                    idx = futures[future]
                    try:
                        results[idx] = future.result()
                    except Exception:
                        results[idx] = None

                    completed += 1
                    if progress_callback:
                        progress_callback(completed, total)

        return results


class DocumentParserOptimizer:
    @staticmethod
    def parallel_page_parsing(pdf_path: str, max_workers: int = 4) -> List[str]:
        try:
            import fitz
        except ImportError:
            try:
                import PyMuPDF as fitz
            except ImportError:
                return []

        doc = fitz.open(pdf_path)
        total_pages = len(doc)

        def extract_page(page_num: int) -> tuple:
            page = doc[page_num]
            text = page.get_text()
            return page_num, text

        processor = ParallelProcessor(max_workers=max_workers, use_processes=False)
        page_texts = processor.map(extract_page, list(range(total_pages)))

        results = [None] * total_pages
        for page_num, text in page_texts:
            results[page_num] = text

        doc.close()
        return results


class SimilarityCalculator:
    @staticmethod
    def batch_cosine_similarity_batch_optimized(
        vectors1: List[np.ndarray],
        vectors2: List[np.ndarray],
        batch_size: int = 100
    ) -> np.ndarray:
        n1 = len(vectors1)
        n2 = len(vectors2)
        results = np.zeros((n1, n2))

        for i in range(0, n1, batch_size):
            batch_end = min(i + batch_size, n1)
            batch1 = np.array(vectors1[i:batch_end])

            for j in range(0, n2, batch_size):
                batch_end_j = min(j + batch_size, n2)
                batch2 = np.array(vectors2[j:batch_end_j])

                batch1_normalized = batch1 / (np.linalg.norm(batch1, axis=1, keepdims=True) + 1e-8)
                batch2_normalized = batch2 / (np.linalg.norm(batch2, axis=1, keepdims=True) + 1e-8)

                similarities = np.dot(batch1_normalized, batch2_normalized.T)
                results[i:batch_end, j:batch_end_j] = similarities

        return results


class IncrementalHasher:
    def __init__(self, algorithm: str = "sha256"):
        self.algorithm = algorithm
        self._hash = hashlib.new(algorithm)

    def update(self, data: bytes):
        self._hash.update(data)

    def finalize(self) -> str:
        return self._hash.hexdigest()

    @staticmethod
    def file_hash(file_path: str, chunk_size: int = 8192) -> str:
        hasher = IncrementalHasher()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(chunk_size), b''):
                hasher.update(chunk)
        return hasher.finalize()


class RequestBatcher:
    def __init__(self, batch_size: int = 50, max_wait_ms: int = 100):
        self.batch_size = batch_size
        self.max_wait_ms = max_wait_ms
        self._pending: List[Any] = []
        self._callbacks: List[Callable] = []
        self._lock = threading.Lock()
        self._last_flush = time.time()
        self._timer_thread: Optional[threading.Thread] = None

    def add(self, item: Any, callback: Callable):
        with self._lock:
            self._pending.append(item)
            self._callbacks.append(callback)

            if len(self._pending) >= self.batch_size:
                self._flush()

    def _flush(self):
        if not self._pending:
            return

        pending = self._pending
        callbacks = self._callbacks
        self._pending = []
        self._callbacks = []
        self._last_flush = time.time()

        for item, callback in zip(pending, callbacks):
            try:
                callback(item)
            except Exception:
                pass

    def _start_timer(self):
        if self._timer_thread and self._timer_thread.is_alive():
            return

        def timer_loop():
            while True:
                time.sleep(self.max_wait_ms / 1000)
                with self._lock:
                    if self._pending and (time.time() - self._last_flush) * 1000 >= self.max_wait_ms:
                        self._flush()

        self._timer_thread = threading.Thread(target=timer_loop, daemon=True)
        self._timer_thread.start()


class PerformanceOptimizer:
    def __init__(self):
        self.lru_cache = LRUCache()
        self.vector_cache = VectorCache()
        self.document_cache = LRUCache()
        self.request_batcher = RequestBatcher()

    def optimize_pdf_parsing(self, pdf_path: str, use_cache: bool = True) -> List[str]:
        cache_key = f"pdf:{hashlib.md5(pdf_path.encode()).hexdigest()}"

        if use_cache:
            cached = self.document_cache.get(cache_key)
            if cached:
                return cached

        texts = DocumentParserOptimizer.parallel_page_parsing(pdf_path)

        if use_cache:
            self.document_cache.put(cache_key, texts)

        return texts

    def optimize_text_vectorization(
        self,
        texts: List[str],
        vectorizer: Callable
    ) -> List[np.ndarray]:
        vectors = []
        for text in texts:
            cached = self.vector_cache.get(text)
            if cached is not None:
                vectors.append(cached)
            else:
                vector = vectorizer(text)
                self.vector_cache.put(text, vector)
                vectors.append(vector)
        return vectors

    def optimize_similarity_calculation(
        self,
        vectors1: List[np.ndarray],
        vectors2: List[np.ndarray]
    ) -> np.ndarray:
        return SimilarityCalculator.batch_cosine_similarity_batch_optimized(vectors1, vectors2)


_global_optimizer = PerformanceOptimizer()


def get_global_optimizer() -> PerformanceOptimizer:
    return _global_optimizer