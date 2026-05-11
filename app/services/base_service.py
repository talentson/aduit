"""
Service layer base classes and interfaces.
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Generic, TypeVar
from datetime import datetime

T = TypeVar('T')

class BaseService(ABC):
    """Base class for all services."""
    
    def __init__(self, db_session: Optional[Any] = None):
        self.db_session = db_session
        self._created_at = datetime.utcnow()
    
    @abstractmethod
    async def initialize(self) -> None:
        """Initialize service resources."""
        pass
    
    async def cleanup(self) -> None:
        """Clean up service resources."""
        pass
    
    def is_initialized(self) -> bool:
        """Check if service is initialized."""
        return True


class CRUDService(BaseService, Generic[T]):
    """Base service with CRUD operations."""
    
    @abstractmethod
    async def get_by_id(self, entity_id: str) -> Optional[T]:
        """Get entity by ID."""
        pass
    
    @abstractmethod
    async def list_entities(self, skip: int = 0, limit: int = 100, **filters) -> List[T]:
        """List entities with pagination and filters."""
        pass
    
    @abstractmethod
    async def create_entity(self, data: Dict[str, Any]) -> T:
        """Create a new entity."""
        pass
    
    @abstractmethod
    async def update_entity(self, entity_id: str, data: Dict[str, Any]) -> Optional[T]:
        """Update an existing entity."""
        pass
    
    @abstractmethod
    async def delete_entity(self, entity_id: str) -> bool:
        """Delete an entity."""
        pass
