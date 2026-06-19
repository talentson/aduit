"""DB 连接管理器测试"""
import pytest
from unittest.mock import AsyncMock, patch

from app.infrastructure.dbconn.models import DBConnection, DBType
from app.infrastructure.dbconn.manager import DBConnectionManager
from app.infrastructure.dbconn.drivers.base import DBDriver


@pytest.fixture
def sample_conn():
    return DBConnection(
        name="test_mysql",
        type=DBType.MYSQL,
        host="localhost",
        port=3306,
        username="test_user",
        password="test_pass",
        database="test_db",
    )


@pytest.fixture
def manager():
    return DBConnectionManager()


def test_db_connection_model():
    """测试 DBConnection 数据模型"""
    conn = DBConnection(
        name="test",
        type=DBType.MYSQL,
        host="localhost",
        port=3306,
        username="user",
        password="pass",
        database="db",
    )
    assert conn.name == "test"
    assert conn.type == DBType.MYSQL
    assert conn.port == 3306


def test_db_connection_default_port():
    """测试默认端口"""
    conn = DBConnection(
        name="test",
        type=DBType.POSTGRES,
        host="localhost",
        port=0,
        username="user",
        password="pass",
        database="db",
    )
    conn_with_port = conn.with_default_port()
    assert conn_with_port.port == 5432


def test_db_driver_factory():
    """测试驱动工厂方法"""
    conn = DBConnection(
        name="test",
        type=DBType.MYSQL,
        host="localhost",
        port=3306,
        username="user",
        password="pass",
        database="db",
    )
    driver = DBDriver.create(conn)
    assert driver.conn.type == DBType.MYSQL


def test_manager_add_connection(manager, sample_conn):
    """测试添加连接"""
    async def _test():
        with patch.object(DBDriver, 'connect', new=AsyncMock()):
            driver = await manager.add_connection(sample_conn)
            assert driver is not None
            assert manager.get_connection("test_mysql") is not None
    
    import asyncio
    asyncio.run(_test())


def test_manager_list_connections(manager, sample_conn):
    """测试列出连接"""
    async def _test():
        with patch.object(DBDriver, 'connect', new=AsyncMock()):
            await manager.add_connection(sample_conn)
            connections = manager.list_connections()
            assert len(connections) == 1
            assert connections[0]["name"] == "test_mysql"
    
    import asyncio
    asyncio.run(_test())


def test_manager_remove_connection(manager, sample_conn):
    """测试移除连接"""
    async def _test():
        with patch.object(DBDriver, 'connect', new=AsyncMock()), \
             patch.object(DBDriver, 'disconnect', new=AsyncMock()):
            await manager.add_connection(sample_conn)
            await manager.remove_connection("test_mysql")
            assert manager.get_connection("test_mysql") is None
    
    import asyncio
    asyncio.run(_test())
