import asyncpg
import os
from typing import Optional
from app.core.container import injectable
from app.services.interfaces.database_connection import IDatabaseConnection
from app.core.logger import logger


@injectable(lifetime="singleton")
class DatabaseConnectionService(IDatabaseConnection):
    """Database connection service that manages asyncpg connection pool"""
    
    def __init__(self):
        self._pool: Optional[asyncpg.Pool] = None
        self._database_url: str = ""
        self._initialize_database_url()
    
    def _initialize_database_url(self) -> None:
        """Initialize database URL from environment"""
        database_url = os.getenv("DATABASE_URL")
        
        if database_url:
            # Convert postgresql:// to postgresql+asyncpg:// for asyncpg
            if database_url.startswith("postgresql://"):
                database_url = database_url.replace(
                    "postgresql://", "postgresql://"
                )
            self._database_url = database_url
        else:
            # Default local PostgreSQL configuration
            self._database_url = "postgresql://postgres:postgres@localhost:5432/audit_system"
        
        logger.info(f"Database URL configured: {self._database_url.split('@')[0] if '@' in self._database_url else self._database_url}...")
    
    async def _ensure_pool(self) -> None:
        """Ensure connection pool is initialized"""
        if self._pool is None:
            try:
                self._pool = await asyncpg.create_pool(
                    self._database_url,
                    min_size=5,
                    max_size=20,
                    max_queries=50000,
                    max_inactive_connection_lifetime=300,
                    command_timeout=60
                )
                logger.info("Database connection pool initialized")
            except Exception as e:
                logger.error(f"Failed to initialize database connection pool: {e}")
                raise
    
    async def get_connection(self) -> asyncpg.Connection:
        """Get a database connection from the pool"""
        await self._ensure_pool()
        if self._pool is None:
            raise RuntimeError("Database connection pool not initialized")
        
        return await self._pool.acquire()
    
    async def release_connection(self, connection: asyncpg.Connection) -> None:
        """Release a database connection back to the pool"""
        if self._pool is not None:
            await self._pool.release(connection)
    
    async def close(self) -> None:
        """Close all database connections in the pool"""
        if self._pool is not None:
            await self._pool.close()
            self._pool = None
            logger.info("Database connection pool closed")