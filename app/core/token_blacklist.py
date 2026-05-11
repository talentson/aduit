"""
Token黑名单管理模块
实现Token的主动吊销和黑名单检查
"""

import os
from datetime import datetime, timedelta
from typing import Optional
from app.core.logger import logger


class TokenBlacklist:
    """Token黑名单管理器"""
    
    def __init__(self, redis_client=None):
        """
        初始化Token黑名单
        
        Args:
            redis_client: Redis客户端实例(可选)
        """
        self.redis_client = redis_client
        self._use_redis = redis_client is not None
        
        # 如果没有Redis,使用内存存储(仅用于开发环境)
        if not self._use_redis:
            self._memory_blacklist = {}
            logger.warning("未配置Redis,使用内存存储Token黑名单(仅适用于开发环境)")
    
    async def add(self, token: str, expires_in: int = 3600) -> bool:
        """
        将Token加入黑名单
        
        Args:
            token: JWT Token
            expires_in: 过期时间(秒),默认1小时
        
        Returns:
            是否成功加入黑名单
        """
        try:
            if self._use_redis:
                # 使用Redis存储
                key = f"token_blacklist:{token}"
                await self.redis_client.setex(key, expires_in, "1")
                logger.info(f"Token已加入黑名单,过期时间:{expires_in}秒")
                return True
            else:
                # 使用内存存储
                expire_time = datetime.now() + timedelta(seconds=expires_in)
                self._memory_blacklist[token] = expire_time
                logger.info(f"Token已加入黑名单(内存),过期时间:{expires_in}秒")
                return True
        except Exception as e:
            logger.error(f"Token加入黑名单失败:{e}")
            return False
    
    async def is_blacklisted(self, token: str) -> bool:
        """
        检查Token是否在黑名单中
        
        Args:
            token: JWT Token
        
        Returns:
            是否在黑名单中
        """
        try:
            if self._use_redis:
                # 使用Redis检查
                key = f"token_blacklist:{token}"
                result = await self.redis_client.exists(key)
                return bool(result)
            else:
                # 使用内存检查
                if token in self._memory_blacklist:
                    expire_time = self._memory_blacklist[token]
                    # 检查是否过期
                    if datetime.now() < expire_time:
                        return True
                    else:
                        # 已过期,从黑名单中移除
                        del self._memory_blacklist[token]
                        return False
                return False
        except Exception as e:
            logger.error(f"Token黑名单检查失败:{e}")
            return False
    
    async def remove(self, token: str) -> bool:
        """
        从黑名单中移除Token
        
        Args:
            token: JWT Token
        
        Returns:
            是否成功移除
        """
        try:
            if self._use_redis:
                key = f"token_blacklist:{token}"
                await self.redis_client.delete(key)
                logger.info("Token已从黑名单中移除")
                return True
            else:
                if token in self._memory_blacklist:
                    del self._memory_blacklist[token]
                    logger.info("Token已从黑名单中移除(内存)")
                    return True
                return False
        except Exception as e:
            logger.error(f"Token从黑名单移除失败:{e}")
            return False
    
    async def cleanup_expired(self) -> int:
        """
        清理过期的Token(仅用于内存存储)
        
        Returns:
            清理的Token数量
        """
        if self._use_redis:
            # Redis会自动清理过期键
            return 0
        
        now = datetime.now()
        expired_tokens = [
            token for token, expire_time in self._memory_blacklist.items()
            if now >= expire_time
        ]
        
        for token in expired_tokens:
            del self._memory_blacklist[token]
        
        if expired_tokens:
            logger.info(f"清理了{len(expired_tokens)}个过期Token")
        
        return len(expired_tokens)
    
    async def get_blacklist_size(self) -> int:
        """
        获取黑名单大小
        
        Returns:
            黑名单中的Token数量
        """
        try:
            if self._use_redis:
                # 使用Redis扫描
                keys = await self.redis_client.keys("token_blacklist:*")
                return len(keys)
            else:
                # 清理过期Token
                await self.cleanup_expired()
                return len(self._memory_blacklist)
        except Exception as e:
            logger.error(f"获取黑名单大小失败:{e}")
            return 0


# 全局Token黑名单实例
token_blacklist: Optional[TokenBlacklist] = None


def get_token_blacklist() -> TokenBlacklist:
    """获取Token黑名单实例"""
    global token_blacklist
    if token_blacklist is None:
        # 尝试初始化Redis连接
        try:
            import redis.asyncio as aioredis
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
            redis_client = aioredis.from_url(redis_url, decode_responses=True)
            token_blacklist = TokenBlacklist(redis_client)
            logger.info("Token黑名单已初始化(Redis)")
        except Exception as e:
            logger.warning(f"Redis连接失败,使用内存存储:{e}")
            token_blacklist = TokenBlacklist()
    return token_blacklist


async def initialize_token_blacklist():
    """初始化Token黑名单"""
    global token_blacklist
    token_blacklist = get_token_blacklist()
    logger.info("Token黑名单初始化完成")
