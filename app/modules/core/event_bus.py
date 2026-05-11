from typing import Dict, List, Callable, Any, Optional
import threading
from app.core.logger import logger
# logger migrated to app.core.logger
class Event:
    """事件基类"""
    def __init__(self, event_type: str, data: Any):
        self.event_type = event_type
        self.data = data
        self.timestamp = threading.Event().time()


class EventBus:
    """事件总线"""

    def __init__(self):
        self.subscribers: Dict[str, List[Callable]] = {}
        self.lock = threading.RLock()

    def subscribe(self, event_type: str, callback: Callable) -> None:
        """订阅事件"""
        with self.lock:
            if event_type not in self.subscribers:
                self.subscribers[event_type] = []
            if callback not in self.subscribers[event_type]:
                self.subscribers[event_type].append(callback)
                logger.debug(f"Subscriber added for event type: {event_type}")

    def unsubscribe(self, event_type: str, callback: Callable) -> None:
        """取消订阅"""
        with self.lock:
            if event_type in self.subscribers:
                if callback in self.subscribers[event_type]:
                    self.subscribers[event_type].remove(callback)
                    logger.debug(f"Subscriber removed for event type: {event_type}")

    def publish(self, event: Event) -> None:
        """发布事件"""
        event_type = event.event_type
        with self.lock:
            if event_type in self.subscribers:
                # 创建回调列表的副本以避免在迭代时修改
                callbacks = self.subscribers[event_type].copy()
        
        # 不在锁内执行回调，避免死锁
        for callback in callbacks:
            try:
                callback(event)
            except Exception as e:
                # 记录错误但不中断其他回调
                logger.error(f"Error in event callback for {event_type}: {e}")

    def publish_async(self, event: Event) -> None:
        """异步发布事件"""
        def _publish():
            self.publish(event)
        
        thread = threading.Thread(target=_publish, daemon=True)
        thread.start()

    def get_subscribers(self, event_type: str) -> List[Callable]:
        """获取事件的所有订阅者"""
        with self.lock:
            return self.subscribers.get(event_type, []).copy()

    def list_events(self) -> List[str]:
        """列出所有事件类型"""
        with self.lock:
            return list(self.subscribers.keys())

    def clear_subscribers(self, event_type: Optional[str] = None) -> None:
        """清除订阅者"""
        with self.lock:
            if event_type:
                if event_type in self.subscribers:
                    del self.subscribers[event_type]
                    logger.debug(f"All subscribers removed for event type: {event_type}")
            else:
                self.subscribers.clear()
                logger.debug("All subscribers removed")


# 全局事件总线实例
event_bus = EventBus()
