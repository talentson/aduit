"""
知识更新传播服务
监听知识变更事件，触发缓存失效和AI引擎通知
"""

import asyncio
from typing import Optional, Dict, Any, List
from datetime import datetime
from app.core.logger import logger

from .message_queue import get_mq_manager, MessageQueueManager, CloudEvent
from .cache_manager import get_cache_manager, RedisCacheManager
from .unified_knowledge_base import get_knowledge_base, UnifiedKnowledgeBase


class UpdatePropagationConfig:
    """更新传播配置"""
    
    # 缓存失效延迟（秒）
    CACHE_INVALIDATE_DELAY = 0
    
    # AI引擎通知重试次数
    AI_NOTIFY_RETRY = 3
    
    # 事件处理超时（秒）
    EVENT_PROCESS_TIMEOUT = 30


class KnowledgeUpdatePropagation:
    """知识更新传播服务"""
    
    def __init__(
        self,
        mq_manager: MessageQueueManager,
        cache_manager: RedisCacheManager,
        knowledge_base: UnifiedKnowledgeBase
    ):
        self.mq = mq_manager
        self.cache = cache_manager
        self.kb = knowledge_base
        self.config = UpdatePropagationConfig()
        self._running = False
    
    async def start(self):
        """启动更新传播服务"""
        logger.info("启动知识更新传播服务...")
        
        # 订阅知识更新事件
        await self.mq.subscribe(
            queue_name="knowledge.update.cache",
            callback=self._handle_cache_invalidation
        )
        
        await self.mq.subscribe(
            queue_name="knowledge.update.ai",
            callback=self._handle_ai_notification
        )
        
        await self.mq.subscribe(
            queue_name="knowledge.update.monitor",
            callback=self._handle_monitor_event
        )
        
        self._running = True
        logger.info("知识更新传播服务启动成功")
    
    async def stop(self):
        """停止更新传播服务"""
        logger.info("停止知识更新传播服务...")
        self._running = False
    
    async def _handle_cache_invalidation(self, event: CloudEvent):
        """
        处理缓存失效事件
        
        Args:
            event: CloudEvent事件
        """
        logger.info(f"处理缓存失效事件: {event.id}")
        
        try:
            data = event.data
            knowledge_id = data.get("knowledge_id")
            event_type = event.type.split(".")[-1]  # created, updated, deleted
            
            # 构建缓存键
            cache_key = f"knowledge:{knowledge_id}"
            
            # 根据事件类型处理
            if event_type == "deleted":
                # 删除事件：清除缓存
                await self.cache.delete(cache_key)
                logger.info(f"缓存已清除: {knowledge_id}")
                
            elif event_type in ["created", "updated"]:
                # 创建/更新事件：清除旧缓存，新数据会在下次访问时自动缓存
                await self.cache.delete(cache_key)
                logger.info(f"缓存已失效: {knowledge_id}")
                
                # 可选：立即预热缓存
                # knowledge = await self.kb.get_knowledge(knowledge_id, use_cache=False)
                # if knowledge:
                #     await self.cache.set(cache_key, knowledge.to_dict(), is_sensitive=knowledge.is_sensitive)
            
            logger.info(f"缓存失效处理完成: {knowledge_id}")
            
        except Exception as e:
            logger.error(f"缓存失效处理失败: {e}")
    
    async def _handle_ai_notification(self, event: CloudEvent):
        """
        处理AI引擎通知事件
        
        Args:
            event: CloudEvent事件
        """
        logger.info(f"处理AI引擎通知事件: {event.id}")
        
        try:
            data = event.data
            knowledge_id = data.get("knowledge_id")
            version = data.get("version")
            event_type = event.type.split(".")[-1]
            
            # 通知AI引擎更新知识上下文
            # 这里需要调用AI引擎的接口，暂时用日志记录
            logger.info(
                f"通知AI引擎: knowledge_id={knowledge_id}, "
                f"version={version}, event_type={event_type}"
            )
            
            # TODO: 实际调用AI引擎接口
            # await self._notify_ai_engine(knowledge_id, version, event_type)
            
            logger.info(f"AI引擎通知完成: {knowledge_id}")
            
        except Exception as e:
            logger.error(f"AI引擎通知失败: {e}")
    
    async def _handle_monitor_event(self, event: CloudEvent):
        """
        处理监控事件
        
        Args:
            event: CloudEvent事件
        """
        logger.info(f"处理监控事件: {event.id}")
        
        try:
            data = event.data
            
            # 记录监控指标
            logger.info(
                f"监控指标: event_type={event.type}, "
                f"knowledge_id={data.get('knowledge_id')}, "
                f"version={data.get('version')}"
            )
            
            # TODO: 发送到监控系统
            # await self._send_to_monitoring(event)
            
        except Exception as e:
            logger.error(f"监控事件处理失败: {e}")
    
    async def _notify_ai_engine(
        self,
        knowledge_id: str,
        version: int,
        event_type: str
    ) -> bool:
        """
        通知AI引擎更新知识上下文
        
        Args:
            knowledge_id: 知识ID
            version: 知识版本
            event_type: 事件类型
            
        Returns:
            是否通知成功
        """
        # TODO: 实现实际的AI引擎通知逻辑
        # 这里可以调用AI引擎的API或发送消息到AI引擎的消息队列
        
        for attempt in range(self.config.AI_NOTIFY_RETRY):
            try:
                # 模拟调用AI引擎
                await asyncio.sleep(0.1)  # 模拟网络延迟
                
                logger.info(
                    f"AI引擎通知成功: knowledge_id={knowledge_id}, "
                    f"version={version}, attempt={attempt + 1}"
                )
                return True
                
            except Exception as e:
                logger.error(
                    f"AI引擎通知失败 (attempt {attempt + 1}/{self.config.AI_NOTIFY_RETRY}): {e}"
                )
                if attempt < self.config.AI_NOTIFY_RETRY - 1:
                    await asyncio.sleep(2 ** attempt)  # 指数退避
        
        return False
    
    async def propagate_update(
        self,
        knowledge_id: str,
        event_type: str,
        version: int,
        updated_fields: Optional[List[str]] = None,
        updated_by: Optional[str] = None
    ) -> bool:
        """
        手动触发更新传播
        
        Args:
            knowledge_id: 知识ID
            event_type: 事件类型
            version: 知识版本
            updated_fields: 更新的字段
            updated_by: 更新者
            
        Returns:
            是否传播成功
        """
        logger.info(f"手动触发更新传播: {knowledge_id}, event_type={event_type}")
        
        # 发布事件
        success = await self.mq.publish_knowledge_event(
            knowledge_id=knowledge_id,
            event_type=event_type,
            version=version,
            updated_fields=updated_fields,
            updated_by=updated_by
        )
        
        return success
    
    async def get_propagation_stats(self) -> Dict[str, Any]:
        """获取传播统计信息"""
        # TODO: 实现统计信息收集
        return {
            "events_processed": 0,
            "cache_invalidations": 0,
            "ai_notifications": 0,
            "errors": 0
        }


# 全局更新传播服务实例
_propagation_service: Optional[KnowledgeUpdatePropagation] = None


async def get_propagation_service() -> KnowledgeUpdatePropagation:
    """获取更新传播服务实例"""
    global _propagation_service
    
    if _propagation_service is None:
        mq_manager = await get_mq_manager()
        cache_manager = await get_cache_manager()
        knowledge_base = await get_knowledge_base()
        
        _propagation_service = KnowledgeUpdatePropagation(
            mq_manager=mq_manager,
            cache_manager=cache_manager,
            knowledge_base=knowledge_base
        )
    
    return _propagation_service


async def start_propagation_service():
    """启动更新传播服务"""
    service = await get_propagation_service()
    await service.start()


async def stop_propagation_service():
    """停止更新传播服务"""
    global _propagation_service
    
    if _propagation_service:
        await _propagation_service.stop()
        _propagation_service = None


if __name__ == "__main__":
    import asyncio
    
    async def test_propagation():
        """测试更新传播服务"""
        service = await get_propagation_service()
        await service.start()
        
        # 手动触发更新传播
        success = await service.propagate_update(
            knowledge_id="test-id",
            event_type="updated",
            version=2,
            updated_fields=["content", "tags"],
            updated_by="user-123"
        )
        logger.info(f"传播结果: {'成功' if success else '失败'}")
        
        # 等待事件处理
        await asyncio.sleep(2)
        
        await service.stop()
    
    asyncio.run(test_propagation())
