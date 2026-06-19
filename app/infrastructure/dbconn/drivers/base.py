"""DB 驱动抽象基类"""
from abc import ABC, abstractmethod
from typing import Any, Optional

from app.infrastructure.dbconn.models import DBConnection, DBType
from app.core.config import get_settings


class DBDriver(ABC):
    """数据库驱动抽象基类"""
    
    def __init__(self, conn: DBConnection):
        self.conn = conn.with_default_port()
        self._settings = get_settings()
        self._connection: Optional[Any] = None
    
    @abstractmethod
    def connection_string(self) -> str:
        """生成连接字符串"""
        pass
    
    @abstractmethod
    async def connect(self) -> Any:
        """建立连接"""
        pass
    
    async def disconnect(self) -> None:
        """关闭连接"""
        if self._connection is not None:
            await self._close()
            self._connection = None
    
    @abstractmethod
    async def _close(self) -> None:
        """内部关闭连接实现"""
        pass
    
    @abstractmethod
    async def test_connection(self) -> bool:
        """测试连接是否可用"""
        pass
    
    @classmethod
    def create(cls, conn: DBConnection) -> "DBDriver":
        """根据数据库类型创建驱动实例"""
        from app.infrastructure.dbconn.drivers.mysql import MySQLDriver
        from app.infrastructure.dbconn.drivers.postgres import PostgresDriver
        from app.infrastructure.dbconn.drivers.sqlserver import SQLServerDriver
        from app.infrastructure.dbconn.drivers.oracle import OracleDriver
        
        driver_map = {
            DBType.MYSQL: MySQLDriver,
            DBType.POSTGRES: PostgresDriver,
            DBType.SQLSERVER: SQLServerDriver,
            DBType.ORACLE: OracleDriver,
        }
        
        driver_cls = driver_map.get(conn.type)
        if driver_cls is None:
            raise ValueError(f"Unsupported database type: {conn.type}")
        
        return driver_cls(conn)
