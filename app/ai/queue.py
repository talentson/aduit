"""
AI请求队列管理模块
实现并发控制和请求统计
"""

import asyncio
import time
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from app.core.logger import logger


@dataclass
class RequestStats:
    """请求统计信息"""
    total_requests: int = 0
    active_requests: int = 0
    completed_requests: int = 0
    failed_requests: int = 0
    total_wait_time: float = 0.0
    total_process_time: float = 0.0
    avg_wait_time: float = 0.0
    avg_process_time: float = 0.0


class AIRequestQueue:
    """AI请求队列管理器
    
    使用信号量控制并发请求数量
    提供请求统计和超时处理
    """
    
    def __init__(self, max_concurrent: int = 10, timeout: float = 60.0):
        """初始化请求队列
        
        Args:
            max_concurrent: 最大并发请求数
            timeout: 请求超时时间（秒）
        """
        self.max_concurrent = max_concurrent
        self.timeout = timeout
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._lock = threading.Lock()
        
        # 请求统计
        self._stats = RequestStats()
        
        # 请求历史（最近100个）
        self._request_history: deque = deque(maxlen=100)
        
        # 活跃请求跟踪
        self._active_requests: Dict[str, Dict[str, Any]] = {}
    
    async def process_request(
        self,
        request_id: str,
        request_func: Callable,
        *args,
        **kwargs
    ) -> Any:
        """处理请求
        
        Args:
            request_id: 请求ID
            request_func: 请求处理函数
            *args, **kwargs: 请求参数
            
        Returns:
            请求结果
            
        Raises:
            asyncio.TimeoutError: 请求超时
        """
        wait_start = time.time()
        
        # 获取信号量
        async with self._semaphore:
            wait_time = time.time() - wait_start
            process_start = time.time()
            
            # 更新统计
            with self._lock:
                self._stats.total_requests += 1
                self._stats.active_requests += 1
                self._stats.total_wait_time += wait_time
            
            # 记录活跃请求
            self._active_requests[request_id] = {
                "start_time": process_start,
                "wait_time": wait_time
            }
            
            try:
                # 执行请求（带超时）
                result = await asyncio.wait_for(
                    request_func(*args, **kwargs),
                    timeout=self.timeout
                )
                
                process_time = time.time() - process_start
                
                # 更新成功统计
                with self._lock:
                    self._stats.completed_requests += 1
                    self._stats.total_process_time += process_time
                    self._update_averages()
                
                # 记录历史
                self._record_history(request_id, wait_time, process_time, True)
                
                return result
                
            except asyncio.TimeoutError:
                process_time = time.time() - process_start
                
                with self._lock:
                    self._stats.failed_requests += 1
                    self._stats.total_process_time += process_time
                
                self._record_history(request_id, wait_time, process_time, False, "Timeout")
                raise
                
            except Exception as e:
                process_time = time.time() - process_start
                
                with self._lock:
                    self._stats.failed_requests += 1
                    self._stats.total_process_time += process_time
                
                self._record_history(request_id, wait_time, process_time, False, str(e))
                raise
                
            finally:
                # 清理活跃请求
                if request_id in self._active_requests:
                    del self._active_requests[request_id]
                
                with self._lock:
                    self._stats.active_requests -= 1
    
    def _update_averages(self) -> None:
        """更新平均值"""
        if self._stats.completed_requests > 0:
            self._stats.avg_wait_time = (
                self._stats.total_wait_time / self._stats.total_requests
            )
            self._stats.avg_process_time = (
                self._stats.total_process_time / self._stats.completed_requests
            )
    
    def _record_history(
        self,
        request_id: str,
        wait_time: float,
        process_time: float,
        success: bool,
        error: Optional[str] = None
    ) -> None:
        """记录请求历史"""
        self._request_history.append({
            "request_id": request_id,
            "wait_time": wait_time,
            "process_time": process_time,
            "success": success,
            "error": error,
            "timestamp": time.time()
        })
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        with self._lock:
            return {
                "total_requests": self._stats.total_requests,
                "active_requests": self._stats.active_requests,
                "completed_requests": self._stats.completed_requests,
                "failed_requests": self._stats.failed_requests,
                "avg_wait_time": round(self._stats.avg_wait_time, 4),
                "avg_process_time": round(self._stats.avg_process_time, 4),
                "max_concurrent": self.max_concurrent,
                "timeout": self.timeout
            }
    
    def get_active_requests(self) -> Dict[str, Dict[str, Any]]:
        """获取活跃请求"""
        return self._active_requests.copy()
    
    def get_recent_history(self, limit: int = 20) -> list:
        """获取最近的请求历史"""
        history = list(self._request_history)
        return history[-limit:] if limit else history
    
    def reset_stats(self) -> None:
        """重置统计信息"""
        with self._lock:
            self._stats = RequestStats()
            self._request_history.clear()


class PriorityRequestQueue:
    """优先级请求队列
    
    支持按优先级处理请求
    """
    
    def __init__(self, max_concurrent: int = 10):
        """初始化优先级队列
        
        Args:
            max_concurrent: 最大并发数
        """
        self.max_concurrent = max_concurrent
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._queues: Dict[int, asyncio.Queue] = {
            0: asyncio.Queue(),  # 高优先级
            1: asyncio.Queue(),  # 中优先级
            2: asyncio.Queue(),  # 低优先级
        }
        self._stats = RequestStats()
    
    async def enqueue(
        self,
        request_func: Callable,
        priority: int = 1,
        *args,
        **kwargs
    ) -> Any:
        """入队请求
        
        Args:
            request_func: 请求处理函数
            priority: 优先级 (0=高, 1=中, 2=低)
            *args, **kwargs: 请求参数
            
        Returns:
            请求结果
        """
        if priority not in self._queues:
            priority = 1  # 默认中优先级
        
        # 创建结果Future
        result_future = asyncio.Future()
        
        # 入队
        await self._queues[priority].put({
            "func": request_func,
            "args": args,
            "kwargs": kwargs,
            "future": result_future
        })
        
        # 等待结果
        return await result_future
    
    async def process_queue(self) -> None:
        """处理队列中的请求"""
        async with self._semaphore:
            # 按优先级顺序检查队列
            for priority in [0, 1, 2]:
                if not self._queues[priority].empty():
                    request = await self._queues[priority].get()
                    try:
                        result = await request["func"](
                            *request["args"],
                            **request["kwargs"]
                        )
                        request["future"].set_result(result)
                    except Exception as e:
                        request["future"].set_exception(e)
                    return


class RateLimiter:
    """速率限制器
    
    使用令牌桶算法实现速率限制
    """
    
    def __init__(self, rate: float = 10.0, burst: int = 20):
        """初始化速率限制器
        
        Args:
            rate: 每秒允许的请求数
            burst: 突发请求数上限
        """
        self.rate = rate
        self.burst = burst
        self._tokens = burst
        self._last_update = time.time()
        self._lock = threading.Lock()
    
    def acquire(self, tokens: int = 1) -> bool:
        """获取令牌
        
        Args:
            tokens: 需要的令牌数
            
        Returns:
            是否成功获取
        """
        with self._lock:
            now = time.time()
            elapsed = now - self._last_update
            
            # 补充令牌
            self._tokens = min(
                self.burst,
                self._tokens + elapsed * self.rate
            )
            self._last_update = now
            
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            
            return False
    
    async def wait_and_acquire(self, tokens: int = 1) -> None:
        """等待并获取令牌
        
        Args:
            tokens: 需要的令牌数
        """
        while not self.acquire(tokens):
            await asyncio.sleep(0.1)


# 全局请求队列实例
ai_request_queue = AIRequestQueue()
rate_limiter = RateLimiter()


class BatchRequestQueue:
    """批量请求处理器
    
    允许批量提交AI请求并并行处理
    """
    
    def __init__(self, max_concurrent: int = 10, timeout: float = 60.0):
        self.max_concurrent = max_concurrent
        self.timeout = timeout
        self._semaphore = asyncio.Semaphore(max_concurrent)
    
    async def process_batch(
        self,
        requests: list[dict]
    ) -> list:
        """批量处理请求
        
        Args:
            requests: 请求列表 [{"id": "...", "func": async_callable, "args": (), "kwargs": {}}, ...]
            
        Returns:
            结果列表 [{"id": "...", "success": bool, "result": ..., "error": ...}, ...]
        """
        async def process_single(req):
            async with self._semaphore:
                try:
                    result = await asyncio.wait_for(
                        req["func"](*req.get("args", ()), **req.get("kwargs", {})),
                        timeout=self.timeout
                    )
                    return {"id": req["id"], "success": True, "result": result, "error": None}
                except Exception as e:
                    return {"id": req["id"], "success": False, "result": None, "error": str(e)}
        
        tasks = [process_single(req) for req in requests]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        return [
            r if isinstance(r, dict) else {"id": "unknown", "success": False, "result": None, "error": str(r)}
            for r in results
        ]
