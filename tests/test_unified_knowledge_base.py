import pytest
import asyncio
from unittest.mock import patch, AsyncMock, MagicMock


class TestComponentStatus:
    def test_init(self):
        from app.services.unified_knowledge_base import ComponentStatus

        cs = ComponentStatus("test")
        assert cs.name == "test"
        assert cs.healthy is False
        assert cs.request_count == 0
        assert cs.success_count == 0

    def test_record_success(self):
        from app.services.unified_knowledge_base import ComponentStatus

        cs = ComponentStatus("test")
        cs.record_success(100.5)
        assert cs.success_count == 1
        assert cs.request_count == 1
        assert cs.healthy is True
        assert cs.last_latency_ms == 100.5
        assert cs.avg_latency_ms == 100.5

    def test_record_error(self):
        from app.services.unified_knowledge_base import ComponentStatus

        cs = ComponentStatus("test")
        cs.record_error(Exception("test error"))
        assert cs.error_count == 1
        assert cs.request_count == 1
        assert "test error" in cs.error_message

    def test_success_rate(self):
        from app.services.unified_knowledge_base import ComponentStatus
        
        cs = ComponentStatus("test")
        assert cs.success_rate == 1.0
        cs.record_success(50)
        assert cs.success_rate == 1.0
        cs.record_error(Exception("fail"))
        assert cs.success_rate == 0.5


class TestUnifiedKnowledgeBaseInit:
    @pytest.mark.asyncio
    async def test_initialization(self):
        from app.services.unified_knowledge_base import UnifiedKnowledgeBase
        
        mock_db = AsyncMock()
        mock_vector = MagicMock()
        mock_cache = MagicMock()
        mock_mq = MagicMock()

        ukb = UnifiedKnowledgeBase(mock_db, mock_vector, mock_cache, mock_mq)
        assert ukb.degraded_mode is False
        assert len(ukb.component_status) == 5
        assert ukb._health_check_interval == 60
