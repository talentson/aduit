"""SQL Server 驱动实现"""
from typing import Any, Optional

from app.infrastructure.dbconn.drivers.base import DBDriver
from app.infrastructure.dbconn.models import DBConnection
from app.core.logging import get_logger
logger = get_logger(__name__)


class SQLServerDriver(DBDriver):
    """SQL Server 数据库驱动"""
    
    def connection_string(self) -> str:
        """生成 SQL Server 连接字符串"""
        return (
            f"mssql+aioodbc://{self.conn.username}:{self.conn.password}"
            f"@{self.conn.host}:{self.conn.port}/{self.conn.database}"
            f"?driver=ODBC+Driver+17+for+SQL+Server"
        )
    
    async def connect(self) -> Any:
        """建立 SQL Server 连接"""
        try:
            import aioodbc
            conn_str = (
                f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                f"SERVER={self.conn.host},{self.conn.port};"
                f"DATABASE={self.conn.database};"
                f"UID={self.conn.username};"
                f"PWD={self.conn.password}"
            )
            self._connection = await aioodbc.connect(conn_str=conn_str)
            logger.info(f"SQL Server connection established: {self.conn.name}")
            return self._connection
        except Exception as e:
            logger.error(f"Failed to connect to SQL Server: {e}")
            raise
    
    async def _close(self) -> None:
        """关闭 SQL Server 连接"""
        if self._connection is not None:
            await self._connection.close()
    
    async def test_connection(self) -> bool:
        """测试 SQL Server 连接"""
        try:
            conn = await self.connect()
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
                result = await cur.fetchone()
                await self.disconnect()
                return result is not None and result[0] == 1
        except Exception as e:
            logger.error(f"SQL Server connection test failed: {e}")
            return False
