"""
技能融合系统 - 消息总线
实现技能间异步通信和数据流转
"""

import json
from app.core.logger import logger
from typing import Dict, Any, Callable, Optional, List
from datetime import datetime
import asyncio

# logger migrated to app.core.logger
class SkillMessageBus:
    """技能消息总线，支持多种消息传递模式"""
    
    def __init__(self, backend: str = "memory"):
        """
        初始化消息总线
        
        Args:
            backend: 后端类型，支持 "memory", "redis"
        """
        self.backend = backend
        self.subscribers = {}
        self.message_queue = asyncio.Queue()
        self.message_history = []
        
        if backend == "memory":
            self._init_memory_backend()
        elif backend == "redis":
            self._init_redis_backend()
        else:
            raise ValueError(f"不支持的backend类型: {backend}")
        
        logger.info(f"消息总线初始化完成，backend: {backend}")
    
    def _init_memory_backend(self):
        """初始化内存后端"""
        self.topics = {}
    
    def _init_redis_backend(self):
        """初始化Redis后端"""
        try:
            import redis
            self.redis_client = redis.Redis(
                host="localhost",
                port=6379,
                db=0,
                decode_responses=True
            )
            self.redis_client.ping()
            logger.info("Redis后端连接成功")
        except Exception as e:
            logger.error(f"Redis连接失败: {e}，回退到内存后端")
            self._init_memory_backend()
            self.backend = "memory"
    
    async def publish(
        self,
        topic: str,
        message: Dict[str, Any],
        headers: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        发布消息
        
        Args:
            topic: 主题
            message: 消息内容
            headers: 消息头（可选）
            
        Returns:
            订阅者数量
        """
        # 添加元数据
        message_envelope = {
            "topic": topic,
            "message": message,
            "headers": headers or {},
            "timestamp": datetime.now().isoformat(),
            "message_id": f"{topic}_{datetime.now().timestamp()}"
        }
        
        # 记录历史
        self.message_history.append(message_envelope)
        
        if self.backend == "memory":
            return await self._publish_memory(topic, message_envelope)
        elif self.backend == "redis":
            return await self._publish_redis(topic, message_envelope)
        
        return 0
    
    async def _publish_memory(self, topic: str, message: Dict) -> int:
        """内存后端发布"""
        if topic not in self.topics:
            self.topics[topic] = []
        
        self.topics[topic].append(message)
        
        # 通知订阅者
        count = 0
        for handler in self.subscribers.get(topic, []):
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(message)
                else:
                    handler(message)
                count += 1
            except Exception as e:
                logger.error(f"消息处理失败: {e}")
        
        logger.debug(f"消息已发布到主题 {topic}, 订阅者数: {count}")
        return count
    
    async def _publish_redis(self, topic: str, message: Dict) -> int:
        """Redis后端发布"""
        try:
            message_str = json.dumps(message, ensure_ascii=False)
            count = self.redis_client.publish(topic, message_str)
            logger.debug(f"消息已发布到Redis主题 {topic}, 订阅者数: {count}")
            return count
        except Exception as e:
            logger.error(f"Redis发布失败: {e}")
            return 0
    
    def subscribe(
        self,
        topic: str,
        handler: Callable[[Dict], None],
        filter_func: Optional[Callable[[Dict], bool]] = None
    ) -> str:
        """
        订阅主题
        
        Args:
            topic: 主题
            handler: 消息处理函数
            filter_func: 消息过滤函数（可选）
            
        Returns:
            订阅ID
        """
        subscription_id = f"{topic}_{datetime.now().timestamp()}"
        
        if topic not in self.subscribers:
            self.subscribers[topic] = []
        
        self.subscribers[topic].append({
            "id": subscription_id,
            "handler": handler,
            "filter": filter_func,
            "created_at": datetime.now().isoformat()
        })
        
        logger.info(f"订阅主题: {topic}, 订阅ID: {subscription_id}")
        
        return subscription_id
    
    def unsubscribe(self, topic: str, subscription_id: str) -> bool:
        """
        取消订阅
        
        Args:
            topic: 主题
            subscription_id: 订阅ID
            
        Returns:
            是否成功
        """
        if topic not in self.subscribers:
            return False
        
        # 查找并移除订阅
        for i, sub in enumerate(self.subscribers[topic]):
            if sub["id"] == subscription_id:
                self.subscribers[topic].pop(i)
                logger.info(f"取消订阅: {topic}, 订阅ID: {subscription_id}")
                return True
        
        return False
    
    async def listen(self):
        """监听消息（用于Redis后端）"""
        if self.backend != "redis":
            logger.warning("只有Redis后端需要监听")
            return
        
        import redis.asyncio as aioredis
        
        pubsub = self.redis_client.pubsub()
        
        # 订阅所有主题
        for topic in self.subscribers:
            await pubsub.subscribe(topic)
        
        async for message in pubsub.listen():
            if message["type"] == "message":
                topic = message["channel"]
                data = json.loads(message["data"])
                
                # 调用订阅者的处理函数
                for sub in self.subscribers.get(topic, []):
                    handler = sub["handler"]
                    filter_func = sub.get("filter")
                    
                    # 应用过滤器
                    if filter_func and not filter_func(data):
                        continue
                    
                    try:
                        if asyncio.iscoroutinefunction(handler):
                            await handler(data)
                        else:
                            handler(data)
                    except Exception as e:
                        logger.error(f"处理消息失败: {e}")
    
    def get_message_history(
        self,
        topic: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict]:
        """
        获取消息历史
        
        Args:
            topic: 主题（可选）
            limit: 数量限制
            
        Returns:
            消息历史列表
        """
        history = self.message_history
        
        if topic:
            history = [m for m in history if m["topic"] == topic]
        
        # 按时间倒序排序
        history = sorted(history, key=lambda x: x["timestamp"], reverse=True)
        
        return history[:limit]
    
    def clear_message_history(self):
        """清空消息历史"""
        self.message_history = []
        logger.info("已清空消息历史")
    
    def get_subscriptions(self, topic: Optional[str] = None) -> List[Dict]:
        """
        获取订阅列表
        
        Args:
            topic: 主题（可选）
            
        Returns:
            订阅列表
        """
        subscriptions = []
        
        if topic:
            if topic in self.subscribers:
                subscriptions.extend(self.subscribers[topic])
        else:
            for topic_subs in self.subscribers.values():
                subscriptions.extend(topic_subs)
        
        return subscriptions


class SkillDataFlow:
    """技能数据流管理器"""
    
    def __init__(self, message_bus: SkillMessageBus):
        """
        初始化数据流管理器
        
        Args:
            message_bus: 消息总线实例
        """
        self.message_bus = message_bus
        self.data_streams = {}
        self.transformers = {}
        
        logger.info("数据流管理器初始化完成")
    
    def create_stream(self, stream_id: str, source_topic: str) -> bool:
        """
        创建数据流
        
        Args:
            stream_id: 数据流ID
            source_topic: 源主题
            
        Returns:
            是否创建成功
        """
        if stream_id in self.data_streams:
            logger.warning(f"数据流 {stream_id} 已存在")
            return False
        
        self.data_streams[stream_id] = {
            "source_topic": source_topic,
            "destinations": [],
            "transformers": [],
            "created_at": datetime.now().isoformat()
        }
        
        logger.info(f"创建数据流: {stream_id} -> {source_topic}")
        return True
    
    def add_destination(
        self,
        stream_id: str,
        destination_topic: str,
        transformer: Optional[Callable] = None
    ) -> bool:
        """
        添加目标
        
        Args:
            stream_id: 数据流ID
            destination_topic: 目标主题
            transformer: 数据转换函数（可选）
            
        Returns:
            是否添加成功
        """
        if stream_id not in self.data_streams:
            logger.error(f"数据流 {stream_id} 不存在")
            return False
        
        stream = self.data_streams[stream_id]
        stream["destinations"].append({
            "topic": destination_topic,
            "transformer": transformer
        })
        
        # 注册消息处理器
        async def handler(message):
            # 应用转换器
            if transformer:
                message["message"] = transformer(message["message"])
            
            # 转发到目标主题
            await self.message_bus.publish(destination_topic, message["message"])
        
        self.message_bus.subscribe(stream["source_topic"], handler)
        
        logger.info(f"添加目标: {stream_id} -> {destination_topic}")
        return True
    
    def add_transformer(
        self,
        stream_id: str,
        transformer: Callable,
        position: int = -1
    ) -> bool:
        """
        添加数据转换器
        
        Args:
            stream_id: 数据流ID
            transformer: 转换函数
            position: 位置（-1表示添加到末尾）
            
        Returns:
            是否添加成功
        """
        if stream_id not in self.data_streams:
            logger.error(f"数据流 {stream_id} 不存在")
            return False
        
        stream = self.data_streams[stream_id]
        
        if position == -1:
            stream["transformers"].append(transformer)
        else:
            stream["transformers"].insert(position, transformer)
        
        logger.info(f"添加转换器: {stream_id} 位置 {position}")
        return True
    
    def get_stream(self, stream_id: str) -> Optional[Dict]:
        """获取数据流配置"""
        return self.data_streams.get(stream_id)
    
    def list_streams(self) -> List[Dict]:
        """列出所有数据流"""
        return list(self.data_streams.values())
    
    def delete_stream(self, stream_id: str) -> bool:
        """
        删除数据流
        
        Args:
            stream_id: 数据流ID
            
        Returns:
            是否删除成功
        """
        if stream_id not in self.data_streams:
            return False
        
        del self.data_streams[stream_id]
        logger.info(f"删除数据流: {stream_id}")
        return True
