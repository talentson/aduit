"""
AI响应缓存模块
提供LLM响应的缓存功能，显著提升重复查询的响应速度

v5.0.0 新增模块
"""

import hashlib
import json
import time
import threading
from app.core.logger import logger
from collections import OrderedDict
from typing import Any, Dict, List, Optional

# logger migrated to app.core.logger
class AIResponseCache:
    """AI响应缓存 - 使用LRU策略"""

    def __init__(self, maxsize: int = 1000, ttl: int = 3600):
        """
        初始化缓存

        Args:
            maxsize: 最大缓存条目数
            ttl: 缓存过期时间（秒），默认1小时
        """
        self.maxsize = maxsize
        self.ttl = ttl
        self.cache: OrderedDict = OrderedDict()
        self.lock = threading.RLock()
        self.hits = 0
        self.misses = 0
        self._total_requests = 0

    def _generate_key(self, model: str, messages: List[Dict[str, str]]) -> str:
        """
        生成缓存键

        Args:
            model: 模型名称
            messages: 消息列表

        Returns:
            str: MD5哈希键
        """
        content = json.dumps({
            "model": model,
            "messages": messages
        }, sort_keys=True)
        return hashlib.md5(content.encode()).hexdigest()

    def get(self, model: str, messages: List[Dict[str, str]]) -> Optional[str]:
        """
        获取缓存响应

        Args:
            model: 模型名称
            messages: 消息列表

        Returns:
            str or None: 缓存的响应，如果未命中或已过期则返回None
        """
        key = self._generate_key(model, messages)
        self._total_requests += 1

        with self.lock:
            if key in self.cache:
                entry = self.cache[key]
                # 检查是否过期
                if time.time() - entry["timestamp"] < self.ttl:
                    self.hits += 1
                    # 移动到末尾（最近使用）
                    self.cache.move_to_end(key)
                    logger.debug(f"缓存命中: {model}")
                    return entry["response"]
                else:
                    # 已过期，删除
                    del self.cache[key]
                    logger.debug(f"缓存过期: {model}")

            self.misses += 1
            return None

    def set(self, model: str, messages: List[Dict[str, str]], response: str):
        """
        设置缓存

        Args:
            model: 模型名称
            messages: 消息列表
            response: 响应内容
        """
        key = self._generate_key(model, messages)

        with self.lock:
            # 如果已存在，删除
            if key in self.cache:
                del self.cache[key]

            # 如果缓存满，删除最旧的
            if len(self.cache) >= self.maxsize:
                self.cache.popitem(last=False)
                logger.debug("缓存已满，删除最旧条目")

            # 添加新条目
            self.cache[key] = {
                "model": model,
                "response": response,
                "timestamp": time.time()
            }
            logger.debug(f"缓存已设置: {model}")

    def invalidate(self, model: Optional[str] = None):
        """
        使缓存失效

        Args:
            model: 模型名称，如果为None则清除所有缓存
        """
        with self.lock:
            if model is None:
                count = len(self.cache)
                self.cache.clear()
                logger.info(f"已清除所有缓存，共 {count} 条")
            else:
                keys_to_delete = []
                for key, entry in self.cache.items():
                    if entry.get("model") == model:
                        keys_to_delete.append(key)
                for key in keys_to_delete:
                    del self.cache[key]
                logger.info(f"已清除模型 {model} 的缓存，共 {len(keys_to_delete)} 条")

    def get_stats(self) -> Dict[str, Any]:
        """
        获取缓存统计

        Returns:
            Dict: 缓存统计信息
        """
        with self.lock:
            total = self.hits + self.misses
            hit_rate = self.hits / total if total > 0 else 0
            return {
                "size": len(self.cache),
                "maxsize": self.maxsize,
                "hits": self.hits,
                "misses": self.misses,
                "total_requests": self._total_requests,
                "hit_rate": round(hit_rate * 100, 2),
                "ttl": self.ttl
            }

    def clear_stats(self):
        """清除统计数据"""
        with self.lock:
            self.hits = 0
            self.misses = 0
            self._total_requests = 0

    def cleanup_expired(self):
        """清理过期缓存"""
        with self.lock:
            current_time = time.time()
            keys_to_delete = []
            for key, entry in self.cache.items():
                if current_time - entry["timestamp"] >= self.ttl:
                    keys_to_delete.append(key)

            for key in keys_to_delete:
                del self.cache[key]

            if keys_to_delete:
                logger.info(f"已清理 {len(keys_to_delete)} 条过期缓存")


class LLMModelPreloader:
    """LLM模型预热管理器"""

    def __init__(self):
        self.preloaded_models: Dict[str, bool] = {}
        self.preload_lock = threading.Lock()
        self.preload_thread: Optional[threading.Thread] = None
        self.warmup_callbacks: List[callable] = []
        self._preloading_models: set = set()

    def register_warmup_callback(self, callback: callable):
        """
        注册预热回调

        Args:
            callback: 回调函数
        """
        self.warmup_callbacks.append(callback)

    def start_background_preload(self, models: List[str]):
        """
        启动后台预热

        Args:
            models: 模型名称列表
        """
        if self.preload_thread and self.preload_thread.is_alive():
            logger.info("预热线程已在运行")
            return

        self.preload_thread = threading.Thread(
            target=self._preload_models,
            args=(models,),
            daemon=True,
            name="LLMModelPreloader"
        )
        self.preload_thread.start()
        logger.info(f"启动后台预热线程: {models}")

    def _preload_models(self, models: List[str]):
        """预热模型"""
        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._async_preload(models))
        finally:
            loop.close()

    async def _async_preload(self, models: List[str]):
        """异步预热"""
        for model_name in models:
            if model_name in self._preloading_models:
                continue

            self._preloading_models.add(model_name)
            try:
                logger.info(f"开始预热模型: {model_name}")
                await self._warmup_single_model(model_name)
                with self.preload_lock:
                    self.preloaded_models[model_name] = True
                logger.info(f"模型预热完成: {model_name}")
            except Exception as e:
                logger.error(f"模型预热失败 {model_name}: {e}")
            finally:
                self._preloading_models.discard(model_name)

    async def _warmup_single_model(self, model_name: str):
        """预热单个模型"""
        try:
            from app.services.llm_service import llm_manager
            warmup_messages = [{"role": "user", "content": "Hi"}]
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: llm_manager.chat(model_name, warmup_messages, max_tokens=5)
            )
        except Exception as e:
            logger.warning(f"预热请求失败: {e}")

    def is_preloaded(self, model_name: str) -> bool:
        """
        检查模型是否已预热

        Args:
            model_name: 模型名称

        Returns:
            bool: 是否已预热
        """
        with self.preload_lock:
            return self.preloaded_models.get(model_name, False)

    def get_preload_status(self) -> Dict[str, bool]:
        """
        获取预热状态

        Returns:
            Dict: 各模型的预热状态
        """
        with self.preload_lock:
            return dict(self.preloaded_models)


# 全局缓存实例
ai_response_cache = AIResponseCache(maxsize=1000, ttl=3600)

# 全局预热管理器
model_preloader = LLMModelPreloader()


def get_cache_stats() -> Dict[str, Any]:
    """获取缓存统计"""
    return ai_response_cache.get_stats()


def get_preload_status() -> Dict[str, bool]:
    """获取预热状态"""
    return model_preloader.get_preload_status()


def warmup_models(models: List[str]):
    """启动模型预热"""
    model_preloader.start_background_preload(models)
