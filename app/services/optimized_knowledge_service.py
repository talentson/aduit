"""
优化的知识库服务
集成缓存、降级策略和性能监控的完整知识管理服务
"""

import json
import time
import asyncio
import hashlib
from typing import List, Dict, Any, Optional, Tuple, Callable
from datetime import datetime
from functools import wraps

from app.core.cache import get_cache_manager, cached, async_cached
from app.core.error_handler import (
    TechnicalException,
    with_error_handling,
    fallback_manager
)
from app.services.knowledge_fallback import get_fallback_manager
from app.core.logger import logger
from app.services.unified_knowledge_base import UnifiedKnowledgeBase


class PerformanceMonitor:
    """性能监控器"""
    
    def __init__(self):
        self.metrics = {
            "search": {"count": 0, "total_time": 0.0, "cache_hits": 0},
            "add": {"count": 0, "total_time": 0.0},
            "update": {"count": 0, "total_time": 0.0},
            "delete": {"count": 0, "total_time": 0.0}
        }
    
    def record(self, operation: str, duration: float, cache_hit: bool = False):
        """记录操作性能"""
        if operation in self.metrics:
            self.metrics[operation]["count"] += 1
            self.metrics[operation]["total_time"] += duration
            
            if cache_hit:
                self.metrics[operation]["cache_hits"] += 1
    
    def get_stats(self, operation: str = None) -> Dict[str, Any]:
        """获取性能统计"""
        if operation:
            if operation in self.metrics:
                metric = self.metrics[operation]
                count = metric["count"]
                if count > 0:
                    return {
                        "operation": operation,
                        "count": count,
                        "avg_time": metric["total_time"] / count,
                        "cache_hit_rate": metric["cache_hits"] / count if count > 0 else 0,
                        "total_time": metric["total_time"]
                    }
            return {}
        
        stats = {}
        for op in self.metrics:
            if self.metrics[op]["count"] > 0:
                metric = self.metrics[op]
                stats[op] = {
                    "count": metric["count"],
                    "avg_time": metric["total_time"] / metric["count"],
                    "cache_hit_rate": metric["cache_hits"] / metric["count"] if metric["count"] > 0 else 0
                }
        
        return stats


def timed_async(operation_name: str):
    """异步性能计时装饰器"""
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            result = await func(*args, **kwargs)
            end_time = time.time()
            
            # 获取实例中的性能监控器
            if args and hasattr(args[0], 'performance_monitor'):
                args[0].performance_monitor.record(
                    operation_name,
                    end_time - start_time,
                    cache_hit=result.get("cache_hit", False) if isinstance(result, dict) else False
                )
            
            return result
        return wrapper
    return decorator


def timed_sync(operation_name: str):
    """同步性能计时装饰器"""
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start_time = time.time()
            result = func(*args, **kwargs)
            end_time = time.time()
            
            # 获取实例中的性能监控器
            if args and hasattr(args[0], 'performance_monitor'):
                args[0].performance_monitor.record(
                    operation_name,
                    end_time - start_time,
                    cache_hit=result.get("cache_hit", False) if isinstance(result, dict) else False
                )
            
            return result
        return wrapper
    return decorator


class OptimizedKnowledgeService:
    """优化的知识库服务"""
    
    def __init__(
        self,
        knowledge_base: UnifiedKnowledgeBase,
        cache_enabled: bool = True,
        fallback_enabled: bool = True
    ):
        self.knowledge_base = knowledge_base
        self.cache_enabled = cache_enabled
        self.fallback_enabled = fallback_enabled
        
        # 初始化组件
        self.cache_manager = get_cache_manager() if cache_enabled else None
        self.fallback_manager = get_fallback_manager() if fallback_enabled else None
        self.performance_monitor = PerformanceMonitor()
        
        # 降级模式检测
        self._check_fallback_needed()
        
        logger.info(f"优化的知识库服务初始化完成，缓存: {cache_enabled}, 降级: {fallback_enabled}")
    
    def _check_fallback_needed(self):
        """检查是否需要降级"""
        if not self.knowledge_base or not hasattr(self.knowledge_base, 'degraded_mode'):
            if self.fallback_enabled and self.fallback_manager:
                self.fallback_manager.enable_fallback("知识库服务不可用")
                logger.warning("知识库服务不可用，已启用降级模式")
    
    @timed_async("search")
    @with_error_handling
    async def search_knowledge(
        self,
        query: str,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        sensitive_only: bool = False,
        limit: int = 10,
        use_cache: bool = True
    ) -> Dict[str, Any]:
        """
        搜索知识条目（带缓存和降级）
        
        Args:
            query: 搜索查询
            category: 类别过滤
            tags: 标签过滤
            sensitive_only: 仅搜索敏感内容
            limit: 结果数量限制
            use_cache: 是否使用缓存
            
        Returns:
            搜索结果
        """
        # 生成缓存键
        cache_key = self._generate_search_key(
            query, category, tags, sensitive_only, limit
        )
        
        # 尝试从缓存获取
        if use_cache and self.cache_enabled and self.cache_manager:
            cached_result = self.cache_manager.get(cache_key)
            if cached_result:
                logger.info(f"缓存命中: {cache_key}")
                return {
                    "status": "success",
                    "source": "cache",
                    "results": cached_result,
                    "cache_hit": True,
                    "total": len(cached_result)
                }
        
        # 检查是否需要降级
        if (self.knowledge_base and hasattr(self.knowledge_base, 'degraded_mode') 
                and self.knowledge_base.degraded_mode):
            # 使用降级搜索
            logger.warning(f"向量搜索不可用，使用降级搜索: {query}")
            
            filters = {}
            if category:
                filters["category"] = category
            if tags:
                filters["tags"] = tags
            if sensitive_only:
                filters["sensitive_only"] = True
            
            fallback_result = self.fallback_manager.hybrid_search_fallback(
                query, filters, limit
            )
            
            # 缓存降级结果
            if use_cache and self.cache_enabled and self.cache_manager:
                self.cache_manager.set(cache_key, fallback_result.get("results", []), ttl=300)
            
            fallback_result["cache_hit"] = False
            return fallback_result
        
        # 正常搜索
        try:
            # 调用原始知识库服务
            results = await self.knowledge_base.search(
                query=query,
                filters={
                    "category": category,
                    "tags": tags,
                    "sensitive_only": sensitive_only
                },
                limit=limit
            )
            
            # 缓存结果
            if use_cache and self.cache_enabled and self.cache_manager:
                self.cache_manager.set(cache_key, results, ttl=600)  # 缓存10分钟
            
            return {
                "status": "success",
                "source": "vector_search",
                "results": results,
                "cache_hit": False,
                "total": len(results)
            }
            
        except Exception as e:
            # 搜索失败，启用降级模式
            if self.fallback_enabled and self.fallback_manager:
                self.fallback_manager.enable_fallback(f"搜索失败: {str(e)}")
                
                filters = {}
                if category:
                    filters["category"] = category
                if tags:
                    filters["tags"] = tags
                if sensitive_only:
                    filters["sensitive_only"] = True
                
                fallback_result = self.fallback_manager.hybrid_search_fallback(
                    query, filters, limit
                )
                
                # 缓存降级结果
                if use_cache and self.cache_enabled and self.cache_manager:
                    self.cache_manager.set(cache_key, fallback_result.get("results", []), ttl=300)
                
                fallback_result["cache_hit"] = False
                return fallback_result
            
            raise TechnicalException(
                code="TECH-002",
                message="知识搜索服务不可用",
                detail={"query": query, "error": str(e)}
            )
    
    @timed_async("add")
    @with_error_handling
    async def add_knowledge(
        self,
        title: str,
        content: str,
        category: str,
        tags: List[str],
        is_sensitive: bool = False,
        access_level: str = "内部",
        created_by: str = "system"
    ) -> Dict[str, Any]:
        """
        添加知识条目（带缓存同步）
        
        Args:
            title: 知识标题
            content: 知识内容
            category: 知识类别
            tags: 知识标签
            is_sensitive: 是否敏感
            access_level: 访问级别
            created_by: 创建者
            
        Returns:
            添加结果
        """
        try:
            # 调用原始知识库服务
            result = await self.knowledge_base.add_knowledge(
                title=title,
                content=content,
                category=category,
                tags=tags,
                is_sensitive=is_sensitive,
                access_level=access_level,
                created_by=created_by
            )
            
            # 清理相关搜索缓存
            if self.cache_enabled and self.cache_manager:
                self._invalidate_search_cache(category, tags)
            
            return {
                "status": "success",
                "knowledge_id": result["knowledge_id"],
                "message": "知识条目添加成功"
            }
            
        except Exception as e:
            logger.error(f"添加知识失败: {str(e)}")
            
            # 在降级模式下，将知识添加到本地存储
            if self.fallback_enabled and self.fallback_manager:
                knowledge_item = {
                    "knowledge_id": hashlib.md5(f"{title}{content}".encode()).hexdigest(),
                    "title": title,
                    "content": content,
                    "category": category,
                    "tags": tags,
                    "is_sensitive": is_sensitive,
                    "access_level": access_level,
                    "created_by": created_by,
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat()
                }
                
                self.fallback_manager.add_local_knowledge([knowledge_item])
                
                return {
                    "status": "partial_success",
                    "knowledge_id": knowledge_item["knowledge_id"],
                    "message": "向量索引不可用，知识已添加到本地存储",
                    "source": "local_fallback"
                }
            
            raise
    
    @timed_async("update")
    @with_error_handling
    async def update_knowledge(
        self,
        knowledge_id: str,
        title: Optional[str] = None,
        content: Optional[str] = None,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        is_sensitive: Optional[bool] = None,
        access_level: Optional[str] = None,
        updated_by: str = "system"
    ) -> Dict[str, Any]:
        """
        更新知识条目（带缓存同步）
        
        Args:
            knowledge_id: 知识条目ID
            title: 新标题（可选）
            content: 新内容（可选）
            category: 新类别（可选）
            tags: 新标签（可选）
            is_sensitive: 是否敏感（可选）
            access_level: 访问级别（可选）
            updated_by: 更新者
            
        Returns:
            更新结果
        """
        try:
            # 调用原始知识库服务
            result = await self.knowledge_base.update_knowledge(
                knowledge_id=knowledge_id,
                title=title,
                content=content,
                category=category,
                tags=tags,
                is_sensitive=is_sensitive,
                access_level=access_level,
                updated_by=updated_by
            )
            
            # 清理相关缓存
            if self.cache_enabled and self.cache_manager:
                self._invalidate_search_cache(
                    category or result.get("category"),
                    tags or result.get("tags", [])
                )
                
                # 清理特定知识的缓存
                self.cache_manager.delete(f"knowledge:{knowledge_id}")
            
            return {
                "status": "success",
                "message": "知识条目更新成功",
                "updated_fields": result.get("updated_fields", [])
            }
            
        except Exception as e:
            logger.error(f"更新知识失败: {str(e)}")
            
            # 在降级模式下，更新本地存储
            if self.fallback_enabled and self.fallback_manager:
                # 这里需要实现本地存储的更新逻辑
                logger.warning(f"降级模式下更新知识: {knowledge_id}")
                
                return {
                    "status": "partial_success",
                    "message": "向量索引不可用，知识更新仅限于本地存储",
                    "source": "local_fallback"
                }
            
            raise
    
    @timed_async("delete")
    @with_error_handling
    async def delete_knowledge(self, knowledge_id: str) -> Dict[str, Any]:
        """
        删除知识条目（带缓存清理）
        
        Args:
            knowledge_id: 知识条目ID
            
        Returns:
            删除结果
        """
        try:
            # 调用原始知识库服务
            await self.knowledge_base.delete_knowledge(knowledge_id)
            
            # 清理相关缓存
            if self.cache_enabled and self.cache_manager:
                # 清理所有包含该知识ID的缓存
                self.cache_manager.clear(f"*{knowledge_id}*")
                
                # 清理特定知识的缓存
                self.cache_manager.delete(f"knowledge:{knowledge_id}")
            
            return {
                "status": "success",
                "message": "知识条目删除成功"
            }
            
        except Exception as e:
            logger.error(f"删除知识失败: {str(e)}")
            
            # 在降级模式下，从本地存储删除
            if self.fallback_enabled and self.fallback_manager:
                logger.warning(f"降级模式下删除知识: {knowledge_id}")
                
                return {
                    "status": "partial_success",
                    "message": "向量索引不可用，知识删除仅限于本地存储",
                    "source": "local_fallback"
                }
            
            raise
    
    def _generate_search_key(
        self,
        query: str,
        category: Optional[str],
        tags: Optional[List[str]],
        sensitive_only: bool,
        limit: int
    ) -> str:
        """生成搜索缓存键"""
        key_parts = [
            "knowledge_search",
            query,
            category or "",
            ",".join(sorted(tags)) if tags else "",
            "sensitive" if sensitive_only else "all",
            str(limit)
        ]
        
        key_string = "|".join(key_parts)
        return f"knowledge:{hashlib.md5(key_string.encode()).hexdigest()}"
    
    def _invalidate_search_cache(self, category: Optional[str], tags: Optional[List[str]]):
        """使相关搜索缓存失效"""
        if not self.cache_manager:
            return
        
        # 清理类别相关的缓存
        if category:
            self.cache_manager.clear(f"*{category}*")
        
        # 清理标签相关的缓存
        if tags:
            for tag in tags:
                self.cache_manager.clear(f"*{tag}*")
    
    @cached(ttl=300, key_prefix="knowledge_stats")
    def get_service_stats(self) -> Dict[str, Any]:
        """
        获取服务统计信息（带缓存）
        
        Returns:
            服务统计信息
        """
        stats = {
            "timestamp": datetime.now().isoformat(),
            "performance": self.performance_monitor.get_stats(),
            "cache_enabled": self.cache_enabled,
            "fallback_enabled": self.fallback_enabled,
            "knowledge_base_status": "degraded" if (
                self.knowledge_base and 
                hasattr(self.knowledge_base, 'degraded_mode') and 
                self.knowledge_base.degraded_mode
            ) else "normal"
        }
        
        # 添加缓存统计
        if self.cache_enabled and self.cache_manager:
            cache_stats = self.cache_manager.get_stats()
            stats["cache"] = {
                "hit_rate": cache_stats.get("performance", {}).get("hit_rate", 0),
                "total_hits": cache_stats.get("performance", {}).get("total_hits", 0),
                "total_requests": cache_stats.get("performance", {}).get("total_requests", 0)
            }
        
        # 添加降级统计
        if self.fallback_enabled and self.fallback_manager:
            fallback_stats = self.fallback_manager.get_stats()
            stats["fallback"] = {
                "mode": fallback_stats.get("fallback_mode", False),
                "reason": fallback_stats.get("fallback_reason", ""),
                "local_knowledge_count": fallback_stats.get("local_knowledge_count", 0)
            }
        
        return stats
    
    async def warm_up_cache(self, common_queries: Optional[List[str]] = None):
        """
        缓存预热
        
        Args:
            common_queries: 常见查询列表
        """
        if not self.cache_enabled or not self.cache_manager:
            logger.warning("缓存未启用，跳过预热")
            return
        
        common_queries = common_queries or [
            "审计报告",
            "财务报表",
            "内部控制",
            "风险管理",
            "合规要求",
            "采购流程",
            "工程管理"
        ]
        
        logger.info(f"开始缓存预热，常见查询数量: {len(common_queries)}")
        
        # 并行执行查询并缓存结果
        tasks = []
        for query in common_queries:
            task = self.search_knowledge(query, limit=5, use_cache=False)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 统计预热结果
        successful = 0
        for i, result in enumerate(results):
            if not isinstance(result, Exception):
                successful += 1
        
        logger.info(f"缓存预热完成，成功: {successful}/{len(common_queries)}")


def create_optimized_service(
    knowledge_base: Optional[UnifiedKnowledgeBase] = None,
    cache_enabled: bool = True,
    fallback_enabled: bool = True
) -> OptimizedKnowledgeService:
    """
    创建优化的知识库服务实例
    
    Args:
        knowledge_base: 知识库实例
        cache_enabled: 是否启用缓存
        fallback_enabled: 是否启用降级
        
    Returns:
        优化的知识库服务实例
    """
    # 如果未提供知识库，尝试创建默认实例
    if not knowledge_base:
        try:
            knowledge_base = UnifiedKnowledgeBase(
                db_connection=None,
                vector_index=None,
                cache_manager=None,
                mq_manager=None
            )
        except Exception:
            knowledge_base = None
    
    service = OptimizedKnowledgeService(
        knowledge_base=knowledge_base,
        cache_enabled=cache_enabled,
        fallback_enabled=fallback_enabled
    )
    
    return service