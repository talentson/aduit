"""MySQL 驱动实现"""
from typing import Any, Optional

from app.infrastructure.dbconn.drivers.base import DBDriver
from app.infrastructure.dbconn.models import DBConnection
from app.core.logging import get_logger
logger = get_logger(__name__)


class MySQLDriver(DBDriver):
    """MySQL 数据库驱动"""
    
    def connection_string(self) -> str:
        """生成 MySQL 连接字符串"""
        return (
            f"mysql+aiomysql://{self.conn.username}:{self.conn.password}"
            f"@{self.conn.host}:{self.conn.port}/{self.conn.database}"
        )
    
    async def connect(self) -> Any:
        """建立 MySQL 连接"""
        try:
            import aiomysql
            self._connection = await aiomysql.connect(
                host=self.conn.host,
                port=self.conn.port,
                user=self.conn.username,
                password=self.conn.password,
                db=self.conn.database,
                autocommit=True,
            )
            logger.info(f"MySQL connection established: {self.conn.name}")
            return self._connection
        except Exception as e:
            logger.error(f"Failed to connect to MySQL: {e}")
            raise
    
    async def _close(self) -> None:
        """关闭 MySQL 连接"""
        if self._connection is not None:
            self._connection.close()
            await self._connection.wait_closed()
    
    async def test_connection(self) -> bool:
        """测试 MySQL 连接"""
        try:
            conn = await self.connect()
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
                result = await cur.fetchone()
                await self.disconnect()
                return result is not None and result[0] == 1
        except Exception as e:
            logger.error(f"MySQL connection test failed: {e}")
            return False
