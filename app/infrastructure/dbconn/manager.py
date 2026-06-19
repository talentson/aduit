"""DB 连接管理器"""
from typing import Dict, Optional, Any
from contextlib import asynccontextmanager

from app.infrastructure.dbconn.models import DBConnection, DBType
from app.infrastructure.dbconn.drivers.base import DBDriver
from app.core.logging import get_logger
logger = get_logger(__name__)


class DBConnectionManager:
    """数据库连接管理器
    
    管理多个数据库连接的生命周期，提供连接池复用。
    """
    
    def __init__(self):
        self._drivers: Dict[str, DBDriver] = {}
    
    async def add_connection(self, conn: DBConnection) -> DBDriver:
        """添加数据库连接"""
        if conn.name in self._drivers:
            logger.warning(f"Connection {conn.name} already exists, replacing...")
            await self.remove_connection(conn.name)
        
        driver = DBDriver.create(conn)
        self._drivers[conn.name] = driver
        logger.info(f"Connection {conn.name} added")
        return driver
    
    async def remove_connection(self, name: str) -> None:
        """移除数据库连接"""
        if name in self._drivers:
            driver = self._drivers[name]
            await driver.disconnect()
            del self._drivers[name]
            logger.info(f"Connection {name} removed")
    
    def get_connection(self, name: str) -> Optional[DBDriver]:
        """获取数据库连接驱动"""
        return self._drivers.get(name)
    
    async def test_connection(self, conn: DBConnection) -> bool:
        """测试数据库连接"""
        driver = DBDriver.create(conn)
        try:
            return await driver.test_connection()
        finally:
            await driver.disconnect()
    
    async def close_all(self) -> None:
        """关闭所有连接"""
        for name in list(self._drivers.keys()):
            await self.remove_connection(name)
        logger.info("All connections closed")
    
    def list_connections(self) -> list:
        """列出所有连接"""
        return [
            {
                "name": name,
                "type": driver.conn.type.value,
                "host": driver.conn.host,
                "port": driver.conn.port,
                "database": driver.conn.database,
            }
            for name, driver in self._drivers.items()
        ]


# 全局连接管理器实例
_manager: Optional[DBConnectionManager] = None


def get_db_manager() -> DBConnectionManager:
    """获取全局数据库连接管理器"""
    global _manager
    if _manager is None:
        _manager = DBConnectionManager()
    return _manager
