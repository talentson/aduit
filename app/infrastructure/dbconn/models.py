"""DB 连接数据模型"""
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class DBType(str, Enum):
    """数据库类型"""
    MYSQL = "mysql"
    POSTGRES = "postgres"
    SQLSERVER = "sqlserver"
    ORACLE = "oracle"


@dataclass
class DBConnection:
    """数据库连接配置"""
    name: str
    type: DBType
    host: str
    port: int
    username: str
    password: str
    database: str
    schema: Optional[str] = None
    
    # 默认端口映射
    DEFAULT_PORTS = {
        DBType.MYSQL: 3306,
        DBType.POSTGRES: 5432,
        DBType.SQLSERVER: 1433,
        DBType.ORACLE: 1521,
    }
    
    def with_default_port(self) -> "DBConnection":
        """如果端口为 0，使用默认端口"""
        if self.port == 0:
            return DBConnection(
                name=self.name,
                type=self.type,
                host=self.host,
                port=self.DEFAULT_PORTS.get(self.type, 0),
                username=self.username,
                password=self.password,
                database=self.database,
                schema=self.schema,
            )
        return self
