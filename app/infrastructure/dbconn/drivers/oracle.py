"""Oracle 驱动实现"""
from typing import Any, Optional

from app.infrastructure.dbconn.drivers.base import DBDriver
from app.infrastructure.dbconn.models import DBConnection
from app.core.logging import get_logger
logger = get_logger(__name__)


class OracleDriver(DBDriver):
    """Oracle 数据库驱动"""
    
    def connection_string(self) -> str:
        """生成 Oracle 连接字符串"""
        return (
            f"oracle+oracledb://{self.conn.username}:{self.conn.password}"
            f"@{self.conn.host}:{self.conn.port}/{self.conn.database}"
        )
    
    async def connect(self) -> Any:
        """建立 Oracle 连接"""
        try:
            import oracledb
            oracledb.defaults.fetch_lobs = False
            self._connection = await oracledb.connect_async(
                user=self.conn.username,
                password=self.conn.password,
                dsn=f"{self.conn.host}:{self.conn.port}/{self.conn.database}",
            )
            logger.info(f"Oracle connection established: {self.conn.name}")
            return self._connection
        except Exception as e:
            logger.error(f"Failed to connect to Oracle: {e}")
            raise
    
    async def _close(self) -> None:
        """关闭 Oracle 连接"""
        if self._connection is not None:
            await self._connection.close()
    
    async def test_connection(self) -> bool:
        """测试 Oracle 连接"""
        try:
            conn = await self.connect()
            cursor = await conn.cursor()
            await cursor.execute("SELECT 1 FROM DUAL")
            result = await cursor.fetchone()
            await cursor.close()
            await self.disconnect()
            return result is not None and result[0] == 1
        except Exception as e:
            logger.error(f"Oracle connection test failed: {e}")
            return False
