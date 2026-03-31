from typing import Dict, List, Callable, Any, Optional, Tuple
import threading
import asyncio
import time
from dataclasses import dataclass

from app.core.logger import logger


@dataclass
class Event:
    """事件数据类"""
    event_type: str
    data: Any
    timestamp: float = None
    priority: int = 0  # 优先级，数值越大优先级越高
    event_id: str = None


class EventBus:
    """事件总线"""

    def __init__(self):
        self.subscribers: Dict[str, List[Tuple[Callable, int, Optional[Callable]]]] = {}  # (callback, priority, filter)
        self.lock = threading.RLock()
        self.event_history: List[Event] = []
        self.max_history = 1000  # 最大历史记录数
        self.async_loop = None

    def subscribe(self, event_type: str, callback: Callable, priority: int = 0, event_filter: Optional[Callable] = None) -> None:
        """订阅事件"""
        with self.lock:
            if event_type not in self.subscribers:
                self.subscribers[event_type] = []
            # 检查回调是否已存在
            for i, (cb, _, _) in enumerate(self.subscribers[event_type]):
                if cb == callback:
                    # 更新现有订阅
                    self.subscribers[event_type][i] = (callback, priority, event_filter)
                    break
            else:
                # 添加新订阅
                self.subscribers[event_type].append((callback, priority, event_filter))
                # 按优先级排序，优先级高的先执行
                self.subscribers[event_type].sort(key=lambda x: x[1], reverse=True)

    def unsubscribe(self, event_type: str, callback: Callable) -> None:
        """取消订阅"""
        with self.lock:
            if event_type in self.subscribers:
                self.subscribers[event_type] = [(cb, p, f) for cb, p, f in self.subscribers[event_type] if cb != callback]

    def publish(self, event_type: str, data: Any, priority: int = 0) -> None:
        """发布事件"""
        # 创建事件对象
        event = Event(
            event_type=event_type,
            data=data,
            timestamp=time.time(),
            priority=priority,
            event_id=f"{event_type}_{int(time.time() * 1000)}"
        )
        
        # 记录事件历史
        self._add_to_history(event)
        
        # 获取订阅者
        with self.lock:
            if event_type in self.subscribers:
                # 创建订阅者列表的副本以避免在迭代时修改
                subscribers = self.subscribers[event_type].copy()
            else:
                subscribers = []
        
        # 执行回调
        for callback, _, event_filter in subscribers:
            # 应用事件过滤器
            if event_filter and not event_filter(event):
                continue
            
            try:
                # 检查是否是异步回调
                if asyncio.iscoroutinefunction(callback):
                    # 如果是异步回调，在事件循环中执行
                    self._run_async_callback(callback, event)
                else:
                    # 同步回调直接执行
                    callback(event)
            except Exception as e:
                # 记录错误但不中断其他回调
                logger.error(f"Error in event callback: {e}")

    async def publish_async(self, event_type: str, data: Any, priority: int = 0) -> None:
        """异步发布事件"""
        # 创建事件对象
        event = Event(
            event_type=event_type,
            data=data,
            timestamp=time.time(),
            priority=priority,
            event_id=f"{event_type}_{int(time.time() * 1000)}"
        )
        
        # 记录事件历史
        self._add_to_history(event)
        
        # 获取订阅者
        with self.lock:
            if event_type in self.subscribers:
                # 创建订阅者列表的副本以避免在迭代时修改
                subscribers = self.subscribers[event_type].copy()
            else:
                subscribers = []
        
        # 执行回调
        for callback, _, event_filter in subscribers:
            # 应用事件过滤器
            if event_filter and not event_filter(event):
                continue
            
            try:
                # 检查是否是异步回调
                if asyncio.iscoroutinefunction(callback):
                    # 异步回调直接await
                    await callback(event)
                else:
                    # 同步回调在默认执行器中执行
                    loop = asyncio.get_event_loop()
                    await loop.run_in_executor(None, callback, event)
            except Exception as e:
                # 记录错误但不中断其他回调
                logger.error(f"Error in async event callback: {e}")

    def _run_async_callback(self, callback: Callable, event: Event) -> None:
        """运行异步回调"""
        if not self.async_loop:
            try:
                self.async_loop = asyncio.get_event_loop()
            except RuntimeError:
                # 如果没有事件循环，创建一个新的
                self.async_loop = asyncio.new_event_loop()
                threading.Thread(target=self.async_loop.run_forever, daemon=True).start()
        
        # 将异步回调提交到事件循环
        asyncio.run_coroutine_threadsafe(callback(event), self.async_loop)

    def _add_to_history(self, event: Event) -> None:
        """添加事件到历史记录"""
        with self.lock:
            self.event_history.append(event)
            # 保持历史记录在最大数量以内
            if len(self.event_history) > self.max_history:
                self.event_history = self.event_history[-self.max_history:]

    def get_subscribers(self, event_type: str) -> List[Tuple[Callable, int, Optional[Callable]]]:
        """获取事件的所有订阅者"""
        with self.lock:
            return self.subscribers.get(event_type, []).copy()

    def list_events(self) -> List[str]:
        """列出所有事件类型"""
        with self.lock:
            return list(self.subscribers.keys())

    def get_event_history(self, event_type: Optional[str] = None, limit: int = 100) -> List[Event]:
        """获取事件历史"""
        with self.lock:
            if event_type:
                history = [event for event in self.event_history if event.event_type == event_type]
            else:
                history = self.event_history.copy()
            return history[-limit:]

    def clear_event_history(self) -> None:
        """清除事件历史"""
        with self.lock:
            self.event_history.clear()

    def clear_all_subscriptions(self) -> None:
        """清除所有订阅"""
        with self.lock:
            self.subscribers.clear()


# 全局事件总线实例
event_bus = EventBus()
