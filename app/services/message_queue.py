"""
RabbitMQ消息队列配置模块
实现知识更新事件的发布和订阅
"""

import json
from typing import Any, Dict, Optional, Callable, Awaitable, List
from datetime import datetime, timezone
from app.core.logger import logger

# 延迟导入aio_pika，避免依赖问题
_aio_pika = None
_ExchangeType = None
_Message = None
_DeliveryMode = None
_AbstractIncomingMessage = None


def _import_aio_pika():
    """延迟导入aio_pika"""
    global _aio_pika, _ExchangeType, _Message, _DeliveryMode, _AbstractIncomingMessage
    if _aio_pika is None:
        try:
            import aio_pika
            _aio_pika = aio_pika
            _ExchangeType = aio_pika.ExchangeType
            _Message = aio_pika.Message
            _DeliveryMode = aio_pika.DeliveryMode
            _AbstractIncomingMessage = aio_pika.abc.AbstractIncomingMessage
        except ImportError:
            logger.warning("aio_pika未安装，消息队列功能将不可用")
            raise
    return _aio_pika


class EventConfig:
    """事件配置"""
    
    # Exchange名称
    EXCHANGE_NAME = "knowledge.events"
    
    @property
    def EXCHANGE_TYPE(self):
        _import_aio_pika()
        return _ExchangeType.TOPIC
    
    # 队列名称
    QUEUES = {
        "ai_update": "knowledge.update.ai",
        "cache_invalidate": "knowledge.update.cache",
        "monitor": "knowledge.update.monitor"
    }
    
    # 路由键
    ROUTING_KEYS = {
        "created": "knowledge.created",
        "updated": "knowledge.updated",
        "deleted": "knowledge.deleted",
        "all": "knowledge.*",
        "any": "knowledge.#"
    }


class CloudEvent:
    """CloudEvents规范事件"""
    
    def __init__(
        self,
        event_type: str,
        source: str,
        data: Dict[str, Any],
        event_id: Optional[str] = None,
        time: Optional[datetime] = None
    ):
        self.specversion = "1.0"
        self.type = event_type
        self.source = source
        self.id = event_id or self._generate_id()
        self.time = time or datetime.now(timezone.utc)
        self.data = data
    
    def _generate_id(self) -> str:
        """生成事件ID"""
        import uuid
        return str(uuid.uuid4())
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "specversion": self.specversion,
            "type": self.type,
            "source": self.source,
            "id": self.id,
            "time": self.time.isoformat(),
            "data": self.data
        }
    
    def to_json(self) -> str:
        """转换为JSON字符串"""
        return json.dumps(self.to_dict())
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CloudEvent":
        """从字典创建事件"""
        event = cls(
            event_type=data["type"],
            source=data["source"],
            data=data["data"],
            event_id=data["id"],
            time=datetime.fromisoformat(data["time"])
        )
        event.specversion = data.get("specversion", "1.0")
        return event
    
    @classmethod
    def from_json(cls, json_str: str) -> "CloudEvent":
        """从JSON字符串创建事件"""
        return cls.from_dict(json.loads(json_str))


class MessageQueueManager:
    """消息队列管理器"""
    
    def __init__(self, amqp_url: str):
        self.amqp_url = amqp_url
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.exchange: Optional[aio_pika.Exchange] = None
        self._connected = False
        self._consumers: Dict[str, Callable] = {}
    
    async def connect(self):
        """连接RabbitMQ"""
        try:
            self.connection = await aio_pika.connect_robust(self.amqp_url)
            self.channel = await self.connection.channel()
            
            # 声明Exchange
            self.exchange = await self.channel.declare_exchange(
                EventConfig.EXCHANGE_NAME,
                EventConfig.EXCHANGE_TYPE,
                durable=True
            )
            
            self._connected = True
            logger.info("RabbitMQ连接成功")
            
        except Exception as e:
            logger.error(f"RabbitMQ连接失败: {e}")
            self._connected = False
            raise
    
    async def disconnect(self):
        """断开RabbitMQ连接"""
        if self.connection:
            await self.connection.close()
            self._connected = False
            logger.info("RabbitMQ连接已关闭")
    
    async def declare_queues(self):
        """声明队列"""
        if not self._connected:
            raise RuntimeError("RabbitMQ未连接")
        
        # AI更新队列
        await self.channel.declare_queue(
            EventConfig.QUEUES["ai_update"],
            durable=True,
            auto_delete=False
        )
        
        # 缓存失效队列
        await self.channel.declare_queue(
            EventConfig.QUEUES["cache_invalidate"],
            durable=True,
            auto_delete=False
        )
        
        # 监控队列
        await self.channel.declare_queue(
            EventConfig.QUEUES["monitor"],
            durable=True,
            auto_delete=False
        )
        
        logger.info("队列声明完成")
    
    async def bind_queues(self):
        """绑定队列到Exchange"""
        if not self._connected:
            raise RuntimeError("RabbitMQ未连接")
        
        # 获取队列
        ai_queue = await self.channel.get_queue(EventConfig.QUEUES["ai_update"])
        cache_queue = await self.channel.get_queue(EventConfig.QUEUES["cache_invalidate"])
        monitor_queue = await self.channel.get_queue(EventConfig.QUEUES["monitor"])
        
        # 绑定队列到Exchange
        await ai_queue.bind(self.exchange, routing_key=EventConfig.ROUTING_KEYS["updated"])
        await cache_queue.bind(self.exchange, routing_key=EventConfig.ROUTING_KEYS["all"])
        await monitor_queue.bind(self.exchange, routing_key=EventConfig.ROUTING_KEYS["any"])
        
        logger.info("队列绑定完成")
    
    async def publish_event(
        self,
        event: CloudEvent,
        routing_key: Optional[str] = None,
        retry_count: int = 3
    ) -> bool:
        """
        发布事件
        
        Args:
            event: CloudEvent事件
            routing_key: 路由键，None则从事件类型推断
            retry_count: 重试次数
            
        Returns:
            是否发布成功
        """
        if not self._connected:
            logger.error("RabbitMQ未连接")
            return False
        
        # 推断路由键
        if routing_key is None:
            event_type = event.type.split(".")[-1]  # 例如: knowledge.updated -> updated
            routing_key = EventConfig.ROUTING_KEYS.get(event_type, event.type)
        
        # 创建消息
        message = Message(
            body=event.to_json().encode(),
            delivery_mode=DeliveryMode.PERSISTENT,  # 持久化消息
            content_type="application/json",
            content_encoding="utf-8",
            message_id=event.id,
            timestamp=event.time
        )
        
        # 发布消息（带重试）
        for attempt in range(retry_count):
            try:
                await self.exchange.publish(message, routing_key=routing_key)
                logger.info(f"事件发布成功: {event.type}, ID: {event.id}")
                return True
                
            except Exception as e:
                logger.error(f"事件发布失败 (尝试 {attempt + 1}/{retry_count}): {e}")
                if attempt < retry_count - 1:
                    await asyncio.sleep(2 ** attempt)  # 指数退避
        
        return False
    
    async def subscribe(
        self,
        queue_name: str,
        callback: Callable[[CloudEvent], Awaitable[None]]
    ):
        """
        订阅队列
        
        Args:
            queue_name: 队列名称
            callback: 回调函数
        """
        if not self._connected:
            raise RuntimeError("RabbitMQ未连接")
        
        # 获取队列
        queue = await self.channel.get_queue(queue_name)
        
        # 设置消费者
        async def process_message(message: AbstractIncomingMessage):
            async with message.process():
                try:
                    # 解析事件
                    event_json = message.body.decode()
                    event = CloudEvent.from_json(event_json)
                    
                    # 调用回调
                    await callback(event)
                    
                except Exception as e:
                    logger.error(f"处理消息失败: {e}")
        
        await queue.consume(process_message)
        self._consumers[queue_name] = callback
        logger.info(f"订阅队列成功: {queue_name}")
    
    async def publish_knowledge_event(
        self,
        knowledge_id: str,
        event_type: str,
        version: int,
        updated_fields: Optional[List[str]] = None,
        updated_by: Optional[str] = None
    ) -> bool:
        """
        发布知识更新事件
        
        Args:
            knowledge_id: 知识ID
            event_type: 事件类型 (created, updated, deleted)
            version: 知识版本号
            updated_fields: 更新的字段列表
            updated_by: 更新者ID
            
        Returns:
            是否发布成功
        """
        event = CloudEvent(
            event_type=f"knowledge.{event_type}",
            source="kb-ai-optimization",
            data={
                "knowledge_id": knowledge_id,
                "version": version,
                "update_type": f"{event_type}_change",
                "updated_fields": updated_fields or [],
                "updated_by": updated_by
            }
        )
        
        routing_key = EventConfig.ROUTING_KEYS.get(event_type, f"knowledge.{event_type}")
        return await self.publish_event(event, routing_key)


# 全局消息队列管理器实例
_mq_manager: Optional[MessageQueueManager] = None


async def get_mq_manager() -> MessageQueueManager:
    """获取消息队列管理器实例"""
    global _mq_manager
    
    if _mq_manager is None:
        import os
        amqp_url = os.getenv("AMQP_URL", "amqp://guest:guest@localhost/")
        _mq_manager = MessageQueueManager(amqp_url)
        await _mq_manager.connect()
        await _mq_manager.declare_queues()
        await _mq_manager.bind_queues()
    
    return _mq_manager


async def close_mq_manager():
    """关闭消息队列管理器"""
    global _mq_manager
    
    if _mq_manager:
        await _mq_manager.disconnect()
        _mq_manager = None


if __name__ == "__main__":
    import asyncio
    
    async def test_mq():
        """测试消息队列功能"""
        mq = await get_mq_manager()
        
        # 发布事件
        success = await mq.publish_knowledge_event(
            knowledge_id="test-id",
            event_type="updated",
            version=2,
            updated_fields=["content", "tags"],
            updated_by="user-123"
        )
        logger.info(f"事件发布: {'成功' if success else '失败'}")
        
        await close_mq_manager()
    
    asyncio.run(test_mq())
