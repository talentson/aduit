from abc import ABC, abstractmethod
from typing import Any, AsyncGenerator, Optional
import asyncpg


class IDatabaseConnection(ABC):
    """Database connection interface"""
    
    @abstractmethod
    async def get_connection(self) -> asyncpg.Connection:
        """Get a database connection"""
        pass
    
    @abstractmethod
    async def release_connection(self, connection: asyncpg.Connection) -> None:
        """Release a database connection back to the pool"""
        pass
    
    @abstractmethod
    async def close(self) -> None:
        """Close all database connections"""
        pass