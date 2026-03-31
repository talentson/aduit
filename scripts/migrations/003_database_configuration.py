#!/usr/bin/env python3
"""
Database Configuration and Connection Management for PostgreSQL
Provides unified database access with SQLite fallback
"""

import json
import logging
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Optional

# Try to import PostgreSQL adapter, fallback to SQLite
try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    from psycopg2.pool import SimpleConnectionPool

    POSTGRES_AVAILABLE = True
except ImportError:
    POSTGRES_AVAILABLE = False
    logging.warning("psycopg2 not available, PostgreSQL support disabled")

try:
    import sqlite3

    SQLITE_AVAILABLE = True
except ImportError:
    SQLITE_AVAILABLE = False

logger = logging.getLogger(__name__)


class DatabaseConfig:
    """Database configuration management"""

    def __init__(self, config_path: str = "config/database.json"):
        self.config_path = Path(config_path)
        self.config = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        """Load database configuration from file or environment"""
        default_config = {
            "database_type": os.getenv("DATABASE_TYPE", "sqlite"),
            "connection_pool_min": int(os.getenv("DB_POOL_MIN", "1")),
            "connection_pool_max": int(os.getenv("DB_POOL_MAX", "10")),
            "enable_query_logging": os.getenv("DEBUG_DB", "false").lower() == "true",
            "postgres": {
                "host": os.getenv("POSTGRES_HOST", "localhost"),
                "port": int(os.getenv("POSTGRES_PORT", "5432")),
                "database": os.getenv("POSTGRES_DB", "audit_system"),
                "username": os.getenv("POSTGRES_USER", "audit_user"),
                "password": os.getenv("POSTGRES_PASSWORD", ""),
                "sslmode": os.getenv("POSTGRES_SSLMODE", "disable"),
            },
            "sqlite": {
                "database_path": os.getenv("SQLITE_DB_PATH", "audit_system.db"),
                "enable_wal": True,
                "journal_mode": "WAL",
                "synchronous": "NORMAL",
            },
        }

        # Load from config file if exists
        if self.config_path.exists():
            try:
                with open(self.config_path, "r") as f:
                    file_config = json.load(f)
                    default_config.update(file_config)
            except Exception as e:
                logger.warning(f"Failed to load config file: {e}")

        return default_config

    def save_config(self):
        """Save configuration to file"""
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_path, "w") as f:
            json.dump(self.config, f, indent=2)

    def get_postgres_dsn(self) -> str:
        """Generate PostgreSQL DSN from configuration"""
        pg_config = self.config.get("postgres", {})
        return (
            "postgresql://{username}:{password}@{host}:{port}/{database}?sslmode={sslmode}".format(
                username=pg_config.get("username", "audit_user"),
                password=pg_config.get("password", ""),
                host=pg_config.get("host", "localhost"),
                port=pg_config.get("port", 5432),
                database=pg_config.get("database", "audit_system"),
                sslmode=pg_config.get("sslmode", "disable"),
            )
        )

    def get_sqlite_path(self) -> str:
        """Get SQLite database path"""
        sqlite_config = self.config.get("sqlite", {})
        return sqlite_config.get("database_path", "audit_system.db")


class DatabaseConnectionPool:
    """Database connection pool manager"""

    def __init__(self, config: DatabaseConfig):
        self.config = config
        self.db_type = config.config["database_type"]

        if self.db_type == "postgres" and POSTGRES_AVAILABLE:
            self._init_postgres_pool()
        elif self.db_type == "sqlite" and SQLITE_AVAILABLE:
            self._init_sqlite_connections()
        else:
            raise ValueError(f"Unsupported database type: {self.db_type}")

        logger.info(f"Database pool initialized for {self.db_type}")

    def _init_postgres_pool(self):
        """Initialize PostgreSQL connection pool"""
        dsn = self.config.get_postgres_dsn()
        self.pool_min = self.config.config["connection_pool_min"]
        self.pool_max = self.config.config["connection_pool_max"]

        self.pool = SimpleConnectionPool(minconn=self.pool_min, maxconn=self.pool_max, dsn=dsn)

        # Test connection
        conn = self.pool.getconn()
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.close()
        finally:
            self.pool.putconn(conn)

    def _init_sqlite_connections(self):
        """Initialize SQLite connections (no pooling, just path management)"""
        self.sqlite_path = Path(self.config.get_sqlite_path())
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)

        # Test connection
        conn = sqlite3.connect(self.sqlite_path)
        conn.execute("SELECT 1")
        conn.close()

    @contextmanager
    def get_connection(self, dict_cursor: bool = False):
        """
        Context manager for database connections
        Returns a connection object appropriate for the database type
        """
        if self.db_type == "postgres":
            conn = self.pool.getconn()
            try:
                if dict_cursor:
                    yield conn.cursor(cursor_factory=RealDictCursor)
                else:
                    yield conn.cursor()
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                self.pool.putconn(conn)

        elif self.db_type == "sqlite":
            conn = sqlite3.connect(self.sqlite_path)
            conn.row_factory = sqlite3.Row if dict_cursor else None
            try:
                cursor = conn.cursor()
                yield cursor
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def close_all(self):
        """Close all connections in pool"""
        if self.db_type == "postgres" and hasattr(self, "pool"):
            self.pool.closeall()


class DatabaseMigrationHelper:
    """Helper for database schema migrations"""

    def __init__(self, pool: DatabaseConnectionPool):
        self.pool = pool

    def get_current_schema_version(self) -> Optional[str]:
        """Get current schema version from migration_log table"""
        try:
            with self.pool.get_connection() as cursor:
                if self.pool.db_type == "postgres":
                    cursor.execute("""
                        SELECT migration_name FROM migration_log 
                        WHERE status = 'success' 
                        ORDER BY applied_at DESC 
                        LIMIT 1
                    """)
                else:
                    cursor.execute("""
                        SELECT migration_name FROM migration_log 
                        WHERE status = 'success' 
                        ORDER BY applied_at DESC 
                        LIMIT 1
                    """)

                result = cursor.fetchone()
                return result[0] if result else None

        except Exception as e:
            logger.debug(f"No migration table or error: {e}")
            return None

    def run_migration_script(self, script_path: Path):
        """Run a migration script"""
        try:
            with open(script_path, "r", encoding="utf-8") as f:
                sql_content = f.read()

            with self.pool.get_connection() as cursor:
                if self.pool.db_type == "postgres":
                    # PostgreSQL can handle multiple statements in one execute
                    cursor.execute(sql_content)
                else:
                    # SQLite needs to execute statements one by one
                    for statement in sql_content.split(";"):
                        if statement.strip():
                            cursor.execute(statement + ";")

            logger.info(f"Successfully ran migration: {script_path.name}")
            return True

        except Exception as e:
            logger.error(f"Failed to run migration {script_path.name}: {e}")
            return False

    def execute_sql_file(self, sql_file: Path, params: tuple = None):
        """Execute SQL from a file with parameters"""
        try:
            with open(sql_file, "r", encoding="utf-8") as f:
                sql = f.read()

            with self.pool.get_connection() as cursor:
                cursor.execute(sql, params or ())

            logger.info(f"Executed SQL file: {sql_file.name}")
            return True

        except Exception as e:
            logger.error(f"Failed to execute SQL file {sql_file.name}: {e}")
            return False

    def backup_database(self, backup_dir: str = "backups"):
        """Create database backup"""
        backup_dir = Path(backup_dir)
        backup_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        if self.pool.db_type == "sqlite":
            # SQLite backup
            backup_path = backup_dir / f"audit_system_{timestamp}.db"
            import shutil

            shutil.copy2(self.pool.sqlite_path, backup_path)
            logger.info(f"SQLite backup created: {backup_path}")

        elif self.pool.db_type == "postgres":
            # PostgreSQL backup (requires pg_dump)
            backup_path = backup_dir / f"audit_system_{timestamp}.sql"
            dsn = self.config.get_postgres_dsn()

            try:
                import subprocess

                result = subprocess.run(
                    [
                        "pg_dump",
                        "--dbname",
                        dsn,
                        "--file",
                        str(backup_path),
                        "--no-owner",
                        "--no-privileges",
                    ],
                    capture_output=True,
                    text=True,
                )

                if result.returncode == 0:
                    logger.info(f"PostgreSQL backup created: {backup_path}")
                else:
                    logger.error(f"PostgreSQL backup failed: {result.stderr}")

            except Exception as e:
                logger.error(f"PostgreSQL backup failed: {e}")

        return backup_path if backup_path and backup_path.exists() else None


class DatabaseSchemaGenerator:
    """Generate schema for different database types"""

    @staticmethod
    def generate_schema_sql(db_type: str = "postgres") -> str:
        """Generate schema SQL for specified database type"""

        if db_type == "postgres":
            # PostgreSQL schema
            return """
            -- Audit System Database Schema for PostgreSQL
            
            -- Enable UUID extension
            CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
            
            -- Enable full-text search for Chinese
            CREATE EXTENSION IF NOT EXISTS "zhparser";
            
            -- Core tables would be generated here based on ORM models
            -- This is a placeholder for schema generation
            
            /*
            Example table creation:
            
            CREATE TABLE users (
                id SERIAL PRIMARY KEY,
                username VARCHAR(50) UNIQUE NOT NULL,
                email VARCHAR(255) UNIQUE NOT NULL,
                -- ... other columns
            );
            
            CREATE INDEX idx_users_username ON users(username);
            CREATE INDEX idx_users_email ON users(email);
            */
            """

        elif db_type == "sqlite":
            # SQLite schema
            return """
            -- Audit System Database Schema for SQLite
            
            -- Core tables would be generated here based on ORM models
            -- This is a placeholder for schema generation
            
            /*
            Example table creation:
            
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                -- ... other columns
            );
            
            CREATE INDEX idx_users_username ON users(username);
            CREATE INDEX idx_users_email ON users(email);
            */
            """

        else:
            raise ValueError(f"Unsupported database type: {db_type}")


# Example usage and integration with FastAPI/Flask apps
def get_db_pool() -> DatabaseConnectionPool:
    """Factory function to get database pool (for dependency injection)"""
    config = DatabaseConfig()
    pool = DatabaseConnectionPool(config)
    return pool


if __name__ == "__main__":
    # Test the database configuration
    logging.basicConfig(level=logging.DEBUG)

    config = DatabaseConfig()
    print("Database Configuration:")
    print(f"Type: {config.config['database_type']}")

    if config.config["database_type"] == "postgres":
        print(f"PostgreSQL DSN: {config.get_postgres_dsn()}")
    else:
        print(f"SQLite Path: {config.get_sqlite_path()}")

    # Test connection
    try:
        pool = DatabaseConnectionPool(config)

        with pool.get_connection() as cursor:
            if config.config["database_type"] == "postgres":
                cursor.execute("SELECT version()")
            else:
                cursor.execute("SELECT sqlite_version()")

            version = cursor.fetchone()
            print(f"Connected to {config.config['database_type']}, version: {version[0]}")

        pool.close_all()
        print("✅ Database connection successful")

    except Exception as e:
        print(f"❌ Database connection failed: {e}")
