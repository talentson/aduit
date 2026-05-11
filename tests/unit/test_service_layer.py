"""
Test cases for Service Layer - Phase 3 refactoring.
"""
import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from app.services.base_service import BaseService, CRUDService
from app.services.audit_project_service import AuditProjectService


class MockEntity:
    """Mock entity for testing."""
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


class ConcreteService(BaseService):
    """Concrete implementation for testing BaseService."""
    async def initialize(self) -> None:
        pass


class TestBaseService:
    """Test cases for BaseService."""
    
    def test_base_service_init(self):
        service = ConcreteService()
        assert service.db_session is None
        assert service._created_at is not None
    
    def test_base_service_with_session(self):
        mock_session = MagicMock()
        service = ConcreteService(db_session=mock_session)
        assert service.db_session == mock_session
    
    @pytest.mark.asyncio
    async def test_base_service_is_initialized(self):
        service = ConcreteService()
        assert service.is_initialized() is True


class TestCRUDService:
    """Test cases for CRUDService abstract methods."""
    
    def test_crud_service_is_abstract(self):
        with pytest.raises(TypeError):
            CRUDService()


class TestAuditProjectService:
    """Test cases for AuditProjectService."""
    
    @pytest.fixture
    def service(self):
        return AuditProjectService()
    
    def test_service_init(self, service):
        assert service._initialized is False
    
    @pytest.mark.asyncio
    async def test_service_initialize(self, service):
        await service.initialize()
        assert service._initialized is True
    
    def test_format_project(self, service):
        mock_project = MockEntity(
            id=1,
            project_id="PRJ-TEST001",
            name="Test Project",
            description="Test Description",
            status=MagicMock(),
            records=[MagicMock(), MagicMock()],
            created_at=MagicMock(),
            extra_data={
                "fiscalYear": "2024",
                "leadAuditor": "John Doe",
                "teamMembers": ["Alice", "Bob"]
            }
        )
        mock_project.created_at.strftime.return_value = "2024-01-01"
        
        result = service.format_project(mock_project)
        
        assert result["id"] == "PRJ-TEST001"
        assert result["name"] == "Test Project"
        assert result["description"] == "Test Description"
        assert result["issue_count"] == 2
        assert result["fiscalYear"] == "2024"
        assert result["leadAuditor"] == "John Doe"
        assert result["teamMembers"] == ["Alice", "Bob"]
    
    def test_format_project_no_extra_data(self, service):
        mock_project = MockEntity(
            id=1,
            project_id=None,
            name=None,
            description=None,
            status=MagicMock(),
            records=None,
            created_at=None,
            extra_data=None
        )
        
        result = service.format_project(mock_project)
        
        assert result["id"].startswith("PRJ-")
        assert result["name"] == "无名称"
        assert result["description"] == ""
        assert result["issue_count"] == 0
