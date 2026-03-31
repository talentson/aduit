"""
AI响应缓存模块
实现LRU缓存策略，减少重复AI调用的响应时间
"""

import hashlib
import json
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Optional, Tuple


class AIResponseCache:
    """AI响应缓存管理器
    
    使用LRU（最近最少使用）淘汰策略
    支持缓存命中率统计
    """
    
    def __init__(self, max_size: int = 1000, ttl: int = 3600):
        """初始化缓存
        
        Args:
            max_size: 最大缓存条目数
            ttl: 缓存过期时间（秒）
        """
        self.max_size = max_size
        self.ttl = ttl
        self._cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._lock = threading.RLock()
        
        # 统计信息
        self._hits = 0
        self._misses = 0
        self._evictions = 0
    
    def _generate_cache_key(
        self, 
        model: str, 
        messages: list, 
        temperature: float, 
        max_tokens: int
    ) -> str:
        """生成缓存键
        
        基于请求参数生成唯一哈希键
        """
        # 构建缓存键数据
        key_data = {
            "model": model,
            "messages": messages,
            "temperature": round(temperature, 2),  # 保留2位小数
            "max_tokens": max_tokens
        }
        
        # 生成JSON字符串并计算哈希
        key_str = json.dumps(key_data, sort_keys=True, ensure_ascii=False)
        return hashlib.md5(key_str.encode('utf-8')).hexdigest()
    
    def get(
        self, 
        model: str, 
        messages: list, 
        temperature: float = 0.7, 
        max_tokens: int = 1000
    ) -> Optional[str]:
        """获取缓存响应
        
        Args:
            model: 模型名称
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大token数
            
        Returns:
            缓存的响应内容，如果不存在或已过期则返回None
        """
        cache_key = self._generate_cache_key(model, messages, temperature, max_tokens)
        
        with self._lock:
            if cache_key not in self._cache:
                self._misses += 1
                return None
            
            entry = self._cache[cache_key]
            
            # 检查是否过期
            if time.time() - entry["timestamp"] > self.ttl:
                del self._cache[cache_key]
                self._misses += 1
                return None
            
            # 移动到末尾（LRU）
            self._cache.move_to_end(cache_key)
            self._hits += 1
            
            return entry["response"]
    
    def set(
        self, 
        model: str, 
        messages: list, 
        response: str,
        temperature: float = 0.7, 
        max_tokens: int = 1000
    ) -> None:
        """设置缓存响应
        
        Args:
            model: 模型名称
            messages: 消息列表
            response: 响应内容
            temperature: 温度参数
            max_tokens: 最大token数
        """
        cache_key = self._generate_cache_key(model, messages, temperature, max_tokens)
        
        with self._lock:
            # 如果已存在，更新并移到末尾
            if cache_key in self._cache:
                self._cache[cache_key] = {
                    "response": response,
                    "timestamp": time.time()
                }
                self._cache.move_to_end(cache_key)
                return
            
            # 检查是否需要淘汰
            if len(self._cache) >= self.max_size:
                # 删除最旧的条目
                self._cache.popitem(last=False)
                self._evictions += 1
            
            # 添加新条目
            self._cache[cache_key] = {
                "response": response,
                "timestamp": time.time()
            }
    
    def invalidate(
        self, 
        model: str, 
        messages: list, 
        temperature: float = 0.7, 
        max_tokens: int = 1000
    ) -> bool:
        """使指定缓存失效
        
        Returns:
            是否成功删除
        """
        cache_key = self._generate_cache_key(model, messages, temperature, max_tokens)
        
        with self._lock:
            if cache_key in self._cache:
                del self._cache[cache_key]
                return True
            return False
    
    def clear(self) -> None:
        """清空所有缓存"""
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0
            self._evictions = 0
    
    def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计信息"""
        with self._lock:
            total_requests = self._hits + self._misses
            hit_rate = self._hits / total_requests if total_requests > 0 else 0
            
            return {
                "size": len(self._cache),
                "max_size": self.max_size,
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "hit_rate": round(hit_rate, 4),
                "ttl": self.ttl
            }
    
    def get_size(self) -> int:
        """获取当前缓存大小"""
        with self._lock:
            return len(self._cache)


class EmbeddingCache:
    """向量嵌入缓存
    
    缓存文本的向量嵌入结果
    """
    
    def __init__(self, max_size: int = 5000, ttl: int = 7200):
        """初始化嵌入缓存
        
        Args:
            max_size: 最大缓存条目数
            ttl: 缓存过期时间（秒），默认2小时
        """
        self.max_size = max_size
        self.ttl = ttl
        self._cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._lock = threading.RLock()
    
    def _generate_key(self, text: str, model: str = "default") -> str:
        """生成缓存键"""
        key_str = f"{model}:{text}"
        return hashlib.md5(key_str.encode('utf-8')).hexdigest()
    
    def get(self, text: str, model: str = "default") -> Optional[list]:
        """获取缓存的嵌入向量"""
        cache_key = self._generate_key(text, model)
        
        with self._lock:
            if cache_key not in self._cache:
                return None
            
            entry = self._cache[cache_key]
            
            if time.time() - entry["timestamp"] > self.ttl:
                del self._cache[cache_key]
                return None
            
            self._cache.move_to_end(cache_key)
            return entry["embedding"]
    
    def set(self, text: str, embedding: list, model: str = "default") -> None:
        """设置嵌入缓存"""
        cache_key = self._generate_key(text, model)
        
        with self._lock:
            if cache_key in self._cache:
                self._cache[cache_key] = {
                    "embedding": embedding,
                    "timestamp": time.time()
                }
                self._cache.move_to_end(cache_key)
                return
            
            if len(self._cache) >= self.max_size:
                self._cache.popitem(last=False)
            
            self._cache[cache_key] = {
                "embedding": embedding,
                "timestamp": time.time()
            }


# 全局缓存实例
ai_response_cache = AIResponseCache()
embedding_cache = EmbeddingCache()
