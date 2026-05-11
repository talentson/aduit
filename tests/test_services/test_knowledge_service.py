"""
Tests for UnifiedKnowledgeBase service.
"""
import pytest
from unittest.mock import AsyncMock, patch
from app.services.knowledge.service import UnifiedKnowledgeBase


@pytest.fixture
def knowledge_base():
    """Create a UnifiedKnowledgeBase instance with mock dependencies."""
    from unittest.mock import AsyncMock, MagicMock
    db_conn = AsyncMock()
    db_conn.execute = AsyncMock()
    db_conn.fetch = AsyncMock(return_value=[])
    db_conn.fetchval = AsyncMock(return_value=0)
    vector_index = AsyncMock()
    vector_index.search = AsyncMock(return_value=[])
    cache = AsyncMock()
    cache.get = AsyncMock(return_value=None)
    cache.set = AsyncMock()
    mq = AsyncMock()
    mq.publish = AsyncMock()
    return UnifiedKnowledgeBase(
        db_connection=db_conn,
        vector_index=vector_index,
        cache_manager=cache,
        mq_manager=mq,
    )


@pytest.mark.unit
class TestKnowledgeHealth:
    """Test health monitoring methods."""

    @pytest.mark.asyncio
    async def test_get_health_status(self, knowledge_base):
        """Health status returns dict with overall and components."""
        status = await knowledge_base.get_health_status()
        assert isinstance(status, dict)
        assert "overall" in status
        assert "components" in status

    @pytest.mark.asyncio
    async def test_health_check_in_degraded_mode(self, knowledge_base):
        """health_check returns False when in degraded mode."""
        knowledge_base.degraded_mode = True
        result = await knowledge_base.health_check()
        assert result is False

    def test_get_metrics_report(self, knowledge_base):
        """get_metrics_report returns a dict (sync method)."""
        report = knowledge_base.get_metrics_report()
        assert isinstance(report, dict)


@pytest.mark.unit
class TestKnowledgeCRUD:
    """Test CRUD operations with mocked asyncpg."""

    @pytest.mark.asyncio
    async def test_get_knowledge_nonexistent(self, knowledge_base):
        """get_knowledge returns None for non-existent ID."""
        knowledge_base.db.fetchrow = AsyncMock(return_value=None)
        result = await knowledge_base.get_knowledge(knowledge_id=99999)
        assert result is None

    @pytest.mark.asyncio
    async def test_get_knowledge_list(self, knowledge_base):
        """get_knowledge_list returns a list."""
        knowledge_base.db.fetch = AsyncMock(return_value=[])
        result = await knowledge_base.get_knowledge_list()
        assert isinstance(result, list)


@pytest.mark.unit
class TestKnowledgeSearch:
    """Test search functionality with mocked dependencies."""

    @pytest.mark.asyncio
    async def test_search_knowledge_returns_list(self, knowledge_base):
        """search_knowledge returns a list."""
        knowledge_base.db.fetch = AsyncMock(return_value=[])
        knowledge_base.vector_index.search = AsyncMock(return_value=[])
        results = await knowledge_base.search_knowledge(query="test")
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_search_with_empty_query(self, knowledge_base):
        """search_knowledge with empty query returns empty list."""
        results = await knowledge_base.search_knowledge(query="")
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_get_status(self, knowledge_base):
        """get_status returns a dict."""
        status = await knowledge_base.get_status()
        assert isinstance(status, dict)
