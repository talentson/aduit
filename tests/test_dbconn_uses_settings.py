"""测试 DB 驱动复用 Database settings"""
from app.core.config import get_settings
from app.infrastructure.dbconn.drivers.base import DBDriver
from app.infrastructure.dbconn.models import DBConnection, DBType


def test_driver_reads_settings():
    """测试驱动读取全局 settings"""
    settings = get_settings()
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
    assert driver._settings is settings


def test_driver_connection_string_mysql():
    """测试 MySQL 连接字符串生成"""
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
    conn_str = driver.connection_string()
    assert "mysql+aiomysql://" in conn_str
    assert "localhost:3306" in conn_str


def test_driver_connection_string_postgres():
    """测试 PostgreSQL 连接字符串生成"""
    conn = DBConnection(
        name="test",
        type=DBType.POSTGRES,
        host="localhost",
        port=5432,
        username="user",
        password="pass",
        database="db",
    )
    driver = DBDriver.create(conn)
    conn_str = driver.connection_string()
    assert "postgresql+asyncpg://" in conn_str
    assert "localhost:5432" in conn_str


def test_driver_connection_string_sqlserver():
    """测试 SQL Server 连接字符串生成"""
    conn = DBConnection(
        name="test",
        type=DBType.SQLSERVER,
        host="localhost",
        port=1433,
        username="user",
        password="pass",
        database="db",
    )
    driver = DBDriver.create(conn)
    conn_str = driver.connection_string()
    assert "mssql+aioodbc://" in conn_str
    assert "localhost:1433" in conn_str


def test_driver_connection_string_oracle():
    """测试 Oracle 连接字符串生成"""
    conn = DBConnection(
        name="test",
        type=DBType.ORACLE,
        host="localhost",
        port=1521,
        username="user",
        password="pass",
        database="db",
    )
    driver = DBDriver.create(conn)
    conn_str = driver.connection_string()
    assert "oracle+oracledb://" in conn_str
    assert "localhost:1521" in conn_str
