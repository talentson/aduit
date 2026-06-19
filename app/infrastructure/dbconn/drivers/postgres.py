"""PostgreSQL 驱动实现"""
from typing import Any, Optional

from app.infrastructure.dbconn.drivers.base import DBDriver
from app.infrastructure.dbconn.models import DBConnection
from app.core.logging import get_logger
logger = get_logger(__name__)


class PostgresDriver(DBDriver):
    """PostgreSQL 数据库驱动"""
    
    def connection_string(self) -> str:
        """生成 PostgreSQL 连接字符串"""
        return (
            f"postgresql+asyncpg://{self.conn.username}:{self.conn.password}"
            f"@{self.conn.host}:{self.conn.port}/{self.conn.database}"
        )
    
    async def connect(self) -> Any:
        """建立 PostgreSQL 连接"""
        try:
            import asyncpg
            self._connection = await asyncpg.connect(
                host=self.conn.host,
                port=self.conn.port,
                user=self.conn.username,
                password=self.conn.password,
                database=self.conn.database,
            )
            logger.info(f"PostgreSQL connection established: {self.conn.name}")
            return self._connection
        except Exception as e:
            logger.error(f"Failed to connect to PostgreSQL: {e}")
            raise
    
    async def _close(self) -> None:
        """关闭 PostgreSQL 连接"""
        if self._connection is not None:
            await self._connection.close()
    
    async def test_connection(self) -> bool:
        """测试 PostgreSQL 连接"""
        try:
            conn = await self.connect()
            result = await conn.fetchval("SELECT 1")
            await self.disconnect()
            return result == 1
        except Exception as e:
            logger.error(f"PostgreSQL connection test failed: {e}")
            return False
