"""UnifiedKnowledgeBase — composed from domain-specific mixins."""

import asyncio
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

import asyncpg

from app.core.logger import logger
from app.services.cache_manager import RedisCacheManager
from app.services.case_category_service import case_category_service
from app.services.hybrid_search import HybridSearcher, create_hybrid_searcher
from app.services.knowledge.compensator import IndexCompensator
from app.services.knowledge.crud import UnifiedKnowledgeBaseCRUDMixin
from app.services.knowledge.health import UnifiedKnowledgeBaseHealthMixin
from app.services.knowledge.models import (
    INDEX_STATUS_INDEXED,
    INDEX_STATUS_PENDING,
    ComponentStatus,
    KnowledgeItem,
)
from app.services.knowledge.search import UnifiedKnowledgeBaseSearchMixin
from app.services.knowledge.status import UnifiedKnowledgeBaseStatusMixin
from app.services.message_queue import MessageQueueManager
from app.services.regulation_version_service import regulation_version_service
from app.services.vector_index import FAISSVectorIndex


class UnifiedKnowledgeBase(
    UnifiedKnowledgeBaseHealthMixin,
    UnifiedKnowledgeBaseCRUDMixin,
    UnifiedKnowledgeBaseSearchMixin,
    UnifiedKnowledgeBaseStatusMixin,
):
    """统一知识库服务"""

    def __init__(
        self,
        db_connection: asyncpg.Connection,
        vector_index: FAISSVectorIndex,
        cache_manager: RedisCacheManager,
        mq_manager: MessageQueueManager,
    ):
        self.db = db_connection
        self.vector_index = vector_index
        self.cache = cache_manager
        self.mq = mq_manager
        self.index_compensator = IndexCompensator(db_connection)

        self.component_status = {
            "database": ComponentStatus("database"),
            "vector_index": ComponentStatus("vector_index"),
            "cache": ComponentStatus("cache"),
            "message_queue": ComponentStatus("message_queue"),
            "hybrid_search": ComponentStatus("hybrid_search"),
        }

        self.startup_order = ["database", "cache", "vector_index", "message_queue", "hybrid_search"]

        self.degraded_mode = False
        self.degraded_reason = ""

        self._health_check_interval = 60
        self._health_check_task = None
        self._running = False

        self.alert_callbacks = []
