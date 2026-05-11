import json
from app.core.logger import logger
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

import pymysql
import psycopg2
import sqlite3

# logger migrated to app.core.logger
class DatabaseDataCollector:
    """数据库数据采集器"""

    MAX_QUERY_LENGTH = 10000
    FORBIDDEN_PATTERNS = [
        r";\s*(DROP|DELETE|TRUNCATE|ALTER|CREATE|GRANT|REVOKE)\s",
        r"(--|/\*|\*/|xp_cmdshell)",
        r"(UNION\s+ALL\s+SELECT|INTO\s+OUTFILE|LOAD_FILE)",
    ]

    def __init__(self):
        self._compiled_patterns = [
            re.compile(p, re.IGNORECASE) for p in self.FORBIDDEN_PATTERNS
        ]

    def _validate_query(self, query: str) -> None:
        """验证SQL查询安全性"""
        if not query or not query.strip():
            raise ValueError("查询语句不能为空")

        if len(query) > self.MAX_QUERY_LENGTH:
            raise ValueError(f"查询语句长度超过限制({self.MAX_QUERY_LENGTH}字符)")

        # 增强的SQL注入防护 - 扩展禁止模式列表
        enhanced_forbidden_patterns = [
            r";\s*(DROP|DELETE|TRUNCATE|ALTER|CREATE|GRANT|REVOKE)\s",
            r"(--|/\*|\*/|xp_cmdshell)",
            r"(UNION\s+ALL\s+SELECT|INTO\s+OUTFILE|LOAD_FILE)",
            r"(EXEC\s*\(|EXECUTE\s*\(|CALL\s+)",  # 存储过程调用
            r"(WAITFOR\s+DELAY|SLEEP\s*\(|BENCHMARK\s*\()",  # 时间盲注
            r"(SELECT\s*.*\s+FROM\s*.*\s+WHERE\s*.*=\s*.*\s+OR\s*.*)",  # 基本OR注入
            r"(\'|\"|\`)\s*OR\s*[\'\"\]\s*[\'\"\]\s*=\s*[\'\"\]",  # 引号闭合注入
            r"(;|\s+)\s*(SELECT|INSERT|UPDATE|DELETE|DROP|CREATE|ALTER)\s+",  # 多语句注入
            r"(ORDER\s+BY\s+[0-9]+|GROUP\s+BY\s+[0-9]+)",  # 基于位置的注入
        ]
        
        # 合并原有模式和增强模式
        all_patterns = self.FORBIDDEN_PATTERNS + enhanced_forbidden_patterns
        compiled_patterns = [re.compile(p, re.IGNORECASE) for p in all_patterns]
        
        for pattern in compiled_patterns:
            if pattern.search(query):
                logger.warning(f"检测到可疑SQL查询: {query[:100]}...")
                raise ValueError("查询包含禁止的SQL操作")

    def collect(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """采集数据库数据"""
        try:
            db_type = config.get("db_type")
            connection_string = config.get("connection_string")
            query = config.get("query")
            output_format = config.get("output_format", "JSON")
            output_path = config.get("output_path")

            if not db_type:
                raise ValueError("缺少db_type参数")

            if not connection_string:
                raise ValueError("缺少connection_string参数")

            if not query:
                raise ValueError("缺少query参数")

            self._validate_query(query)

            logger.info(f"开始从{db_type}数据库采集数据")
            start_time = datetime.now()

            # 连接数据库并执行查询
            data = self._execute_query(db_type, connection_string, query)

            # 如果指定了输出路径，导出数据
            if output_path:
                try:
                    self._export_data(data, output_path, output_format)
                    logger.info(f"数据已导出到: {output_path}")
                except Exception as e:
                    logger.error(f"导出数据失败: {str(e)}")

            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            logger.info(f"数据库数据采集完成，耗时: {duration:.2f}秒")

            return {
                "success": True,
                "db_type": db_type,
                "query": query[:100] + "..." if len(query) > 100 else query,
                "data": data,
                "row_count": len(data),
                "duration": duration,
                "timestamp": end_time.isoformat(),
            }

        except Exception as e:
            logger.error(f"数据库数据采集失败: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "timestamp": datetime.now().isoformat(),
            }

    def _execute_query(
        self, db_type: str, connection_string: str, query: str
    ) -> List[Dict[str, Any]]:
        """执行数据库查询"""
        if db_type.lower() == "mysql":
            return self._execute_mysql_query(connection_string, query)
        elif db_type.lower() == "postgresql":
            return self._execute_postgresql_query(connection_string, query)
        elif db_type.lower() == "sqlite":
            return self._execute_sqlite_query(connection_string, query)
        else:
            raise ValueError(f"不支持的数据库类型: {db_type}")

    def _execute_mysql_query(
        self, connection_string: str, query: str
    ) -> List[Dict[str, Any]]:
        """执行MySQL查询"""
        conn = None
        try:
            # 解析连接字符串
            # 格式: host=localhost;port=3306;user=root;password=password;database=test
            config = {}
            for part in connection_string.split(";"):
                if "=" in part:
                    key, value = part.split("=", 1)
                    config[key.strip()] = value.strip()

            conn = pymysql.connect(
                host=config.get("host", "localhost"),
                port=int(config.get("port", "3306")),
                user=config.get("user"),
                password=config.get("password"),
                database=config.get("database"),
                charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor,
            )

            with conn.cursor() as cursor:
                cursor.execute(query)
                result = cursor.fetchall()
            return result
        finally:
            if conn:
                conn.close()

    def _execute_postgresql_query(
        self, connection_string: str, query: str
    ) -> List[Dict[str, Any]]:
        """执行PostgreSQL查询"""
        conn = None
        try:
            conn = psycopg2.connect(connection_string)
            with conn.cursor() as cursor:
                cursor.execute(query)
                columns = [desc[0] for desc in cursor.description]
                result = []
                for row in cursor.fetchall():
                    result.append(dict(zip(columns, row)))
            return result
        finally:
            if conn:
                conn.close()

    def _execute_sqlite_query(
        self, connection_string: str, query: str
    ) -> List[Dict[str, Any]]:
        """执行SQLite查询"""
        conn = None
        try:
            conn = sqlite3.connect(connection_string)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(query)
            result = []
            for row in cursor.fetchall():
                result.append(dict(row))
            return result
        finally:
            if conn:
                conn.close()

    def _export_data(
        self, data: List[Dict[str, Any]], output_path: str, output_format: str
    ):
        """导出数据到文件"""
        if output_format.upper() == "JSON":
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        elif output_format.upper() == "CSV":
            if data:
                import csv

                with open(output_path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=data[0].keys())
                    writer.writeheader()
                    writer.writerows(data)
        else:
            raise ValueError(f"不支持的输出格式: {output_format}")

    def test_connection(self, db_type: str, connection_string: str) -> Dict[str, Any]:
        """测试数据库连接"""
        try:
            if db_type.lower() == "mysql":
                return self._test_mysql_connection(connection_string)
            elif db_type.lower() == "postgresql":
                return self._test_postgresql_connection(connection_string)
            elif db_type.lower() == "sqlite":
                return self._test_sqlite_connection(connection_string)
            else:
                return {"success": False, "message": f"不支持的数据库类型: {db_type}"}
        except Exception as e:
            return {"success": False, "message": f"连接测试失败: {str(e)}"}

    def _test_mysql_connection(self, connection_string: str) -> Dict[str, Any]:
        """测试MySQL连接"""
        conn = None
        try:
            config = {}
            for part in connection_string.split(";"):
                if "=" in part:
                    key, value = part.split("=", 1)
                    config[key.strip()] = value.strip()

            conn = pymysql.connect(
                host=config.get("host", "localhost"),
                port=int(config.get("port", "3306")),
                user=config.get("user"),
                password=config.get("password"),
                database=config.get("database"),
                charset="utf8mb4",
            )
            return {"success": True, "message": "成功连接到MySQL数据库"}
        finally:
            if conn:
                conn.close()

    def _test_postgresql_connection(self, connection_string: str) -> Dict[str, Any]:
        """测试PostgreSQL连接"""
        conn = None
        try:
            conn = psycopg2.connect(connection_string)
            return {"success": True, "message": "成功连接到PostgreSQL数据库"}
        finally:
            if conn:
                conn.close()

    def _test_sqlite_connection(self, connection_string: str) -> Dict[str, Any]:
        """测试SQLite连接"""
        conn = None
        try:
            conn = sqlite3.connect(connection_string)
            return {"success": True, "message": "成功连接到SQLite数据库"}
        finally:
            if conn:
                conn.close()

    def get_supported_databases(self) -> List[str]:
        """获取支持的数据库类型"""
        return ["mysql", "postgresql", "sqlite"]

    def get_supported_formats(self) -> List[str]:
        """获取支持的输出格式"""
        return ["JSON", "CSV"]
