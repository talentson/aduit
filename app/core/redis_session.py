"""
Redis会话存储
提供会话的Redis持久化存储功能
"""

import json
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional

from app.core.optional_deps import redis, REDIS_AVAILABLE

from app.core.logger import logger
from app.core.settings import settings
from app.core.logger import logger
# logger migrated to app.core.logger
@dataclass
class SessionData:
    """会话数据结构"""

    session_id: str
    created_at: float
    last_accessed: float
    data: Dict[str, Any]
    max_age: int = 3600


class RedisSessionStore:
    """
    Redis会话存储

    功能：
    - 会话持久化到Redis
    - 自动过期（利用Redis TTL）
    - 高性能读写
    - 支持分布式部署
    """

    def __init__(
        self,
        redis_url: Optional[str] = None,
        key_prefix: str = "audit:session:",
        default_max_age: int = 3600,
    ):
        """
        初始化Redis会话存储

        Args:
            redis_url: Redis连接URL
            key_prefix: 键前缀
            default_max_age: 默认过期时间（秒）
        """
        self.redis_url = redis_url or settings.CACHE_REDIS_URL
        self.key_prefix = key_prefix
        self.default_max_age = default_max_age
        self._redis: Optional[redis.Redis] = None

    @property
    def redis(self) -> redis.Redis:
        """获取Redis连接（懒加载）"""
        if not REDIS_AVAILABLE:
            raise RuntimeError("Redis模块未安装，无法使用Redis会话存储")
        if self._redis is None:
            self._redis = redis.from_url(
                self.redis_url, decode_responses=True, socket_connect_timeout=5, socket_timeout=5
            )
        return self._redis

    def _with_redis(self, func, default=None):
        try:
            return func(self.redis)
        except RuntimeError as e:
            logger.warning(f"Redis不可用: {e}")
            return default

    def _get_key(self, session_id: str) -> str:
        """获取完整的Redis键"""
        return f"{self.key_prefix}{session_id}"

    def create(
        self, session_id: str, data: Optional[Dict[str, Any]] = None, max_age: Optional[int] = None
    ) -> SessionData:
        """
        创建新会话

        Args:
            session_id: 会话ID
            data: 会话数据
            max_age: 过期时间（秒）

        Returns:
            SessionData: 会话数据
        """
        now = time.time()
        max_age = max_age or self.default_max_age

        session = SessionData(
            session_id=session_id,
            created_at=now,
            last_accessed=now,
            data=data or {},
            max_age=max_age,
        )

        # 存储到Redis
        key = self._get_key(session_id)
        try:
            self.redis.setex(key, max_age, json.dumps(asdict(session)))
        except RuntimeError as e:
            logger.warning(f"Redis不可用，会话持久化失败: {e}")

        logger.debug(f"创建Redis会话: {session_id}")
        return session

    def get(self, session_id: str) -> Optional[SessionData]:
        """
        获取会话

        Args:
            session_id: 会话ID

        Returns:
            SessionData: 会话数据，不存在返回None
        """
        key = self._get_key(session_id)
        try:
            value = self.redis.get(key)
        except RuntimeError as e:
            logger.warning(f"Redis不可用，会话获取失败: {e}")
            return None

        if value is None:
            return None

        try:
            data = json.loads(value)
            session = SessionData(**data)

            # 更新最后访问时间
            session.last_accessed = time.time()
            try:
                self.redis.setex(key, session.max_age, json.dumps(asdict(session)))
            except RuntimeError as exc:
                logger.warning(f"[core.redis_session] Unhandled RuntimeError: {exc}", exc_info=True)
                pass

            return session
        except (json.JSONDecodeError, TypeError) as e:
            logger.error(f"解析会话数据失败: {session_id}, error: {e}")
            return None

    def update(self, session_id: str, data: Dict[str, Any], extend_ttl: bool = True) -> bool:
        """
        更新会话数据

        Args:
            session_id: 会话ID
            data: 要更新的数据
            extend_ttl: 是否延长TTL

        Returns:
            bool: 更新成功返回True
        """
        session = self.get(session_id)
        if session is None:
            return False

        # 合并数据
        session.data.update(data)
        session.last_accessed = time.time()

        key = self._get_key(session_id)
        try:
            ttl = session.max_age if extend_ttl else self.redis.ttl(key)
            self.redis.setex(key, ttl if ttl > 0 else session.max_age, json.dumps(asdict(session)))
        except RuntimeError as e:
            logger.warning(f"Redis不可用，会话更新失败: {e}")
            return False

        return True

    def delete(self, session_id: str) -> bool:
        """
        删除会话

        Args:
            session_id: 会话ID

        Returns:
            bool: 删除成功返回True
        """
        key = self._get_key(session_id)
        try:
            result = self.redis.delete(key)
        except RuntimeError as e:
            logger.warning(f"Redis不可用，会话删除失败: {e}")
            return False

        if result:
            logger.debug(f"删除Redis会话: {session_id}")

        return result > 0

    def exists(self, session_id: str) -> bool:
        """
        检查会话是否存在

        Args:
            session_id: 会话ID

        Returns:
            bool: 存在返回True
        """
        key = self._get_key(session_id)
        try:
            return self.redis.exists(key) > 0
        except RuntimeError as e:
            logger.warning(f"Redis不可用: {e}")
            return False

    def get_ttl(self, session_id: str) -> int:
        """
        获取会话剩余TTL

        Args:
            session_id: 会话ID

        Returns:
            int: 剩余秒数，-1表示不存在，-2表示永不过期
        """
        key = self._get_key(session_id)
        try:
            return self.redis.ttl(key)
        except RuntimeError as e:
            logger.warning(f"Redis不可用: {e}")
            return -2

    def extend(self, session_id: str, additional_seconds: int = 3600) -> bool:
        """
        延长会话过期时间

        Args:
            session_id: 会话ID
            additional_seconds: 延长的秒数

        Returns:
            bool: 成功返回True
        """
        key = self._get_key(session_id)
        try:
            return self.redis.expire(key, additional_seconds)
        except RuntimeError as e:
            logger.warning(f"Redis不可用: {e}")
            return False

    def get_all_session_ids(self) -> list:
        """
        获取所有会话ID

        Returns:
            list: 会话ID列表
        """
        pattern = f"{self.key_prefix}*"
        try:
            keys = self.redis.keys(pattern)
        except RuntimeError as e:
            logger.warning(f"Redis不可用: {e}")
            return []
        prefix_len = len(self.key_prefix)
        return [key[prefix_len:] for key in keys]

    def get_stats(self) -> Dict[str, Any]:
        session_ids = self.get_all_session_ids()

        total = len(session_ids)
        total_memory = 0

        for sid in session_ids:
            key = self._get_key(sid)
            try:
                memory = self.redis.memory_usage(key) or 0
            except RuntimeError:
                break
            total_memory += memory

        return {
            "total_sessions": total,
            "total_memory_bytes": total_memory,
            "total_memory_mb": round(total_memory / 1024 / 1024, 2),
            "key_prefix": self.key_prefix,
        }

    def clear_all(self) -> int:
        """
        清除所有会话

        Returns:
            int: 删除的数量
        """
        pattern = f"{self.key_prefix}*"
        try:
            keys = self.redis.keys(pattern)
        except RuntimeError as e:
            logger.warning(f"Redis不可用: {e}")
            return 0

        if keys:
            try:
                deleted = self.redis.delete(*keys)
                logger.info(f"清除所有会话: {deleted}个")
                return deleted
            except RuntimeError as e:
                logger.warning(f"Redis不可用: {e}")
                return 0

        return 0


# 全局Redis会话存储实例
redis_session_store = RedisSessionStore()
