"""
Optimized AI Service with Lazy Loading
Defers AI model and service initialization until first use
"""

import threading
import time
from typing import Any, Dict, List, Optional

from app.core.logger import logger


class LazyAIService:
    """AI service with lazy loading - no models loaded until first use"""

    def __init__(self):
        self._llm_manager = None
        self._audit_assistant = None
        self._document_chat = None
        self._initialized = False
        self._init_lock = threading.Lock()
        self._init_time = 0.0

    def _initialize(self):
        """Initialize AI services on first use"""
        if self._initialized:
            return
        with self._init_lock:
            if self._initialized:
                return
            start = time.time()
            logger.info("Initializing AI services (lazy)...")
            try:
                from app.ai.service import LLMManager, AuditAIAssistant, AuditDocumentChat
                self._llm_manager = LLMManager()
                self._audit_assistant = AuditAIAssistant(self._llm_manager)
                self._document_chat = AuditDocumentChat(self._llm_manager)
                self._initialized = True
                self._init_time = time.time() - start
                logger.info(f"AI services initialized in {self._init_time:.3f}s")
            except Exception as e:
                logger.error(f"Failed to initialize AI services: {e}")
                raise

    def _ensure_initialized(self):
        if not self._initialized:
            self._initialize()

    @property
    def llm_manager(self):
        self._ensure_initialized()
        return self._llm_manager

    @property
    def audit_assistant(self):
        self._ensure_initialized()
        return self._audit_assistant

    @property
    def document_chat(self):
        self._ensure_initialized()
        return self._document_chat

    def analyze_audit_issues(
        self, issues: List[Dict[str, Any]], project_name: str, audit_target: str, audit_period: str
    ) -> str:
        self._ensure_initialized()
        return self.audit_assistant.analyze_audit_issues(
            issues, project_name, audit_target, audit_period
        )

    def generate_audit_opinion(self, analysis_result: Dict[str, Any]) -> str:
        self._ensure_initialized()
        return self.audit_assistant.generate_audit_opinion(analysis_result)

    def chat_with_document(
        self, document_content: str, user_question: str, history: List[Dict[str, str]] = None
    ) -> str:
        self._ensure_initialized()
        return self.document_chat.chat_with_document(document_content, user_question, history)

    def summarize_document(self, document_content: str) -> str:
        self._ensure_initialized()
        return self.document_chat.summarize_document(document_content)

    def generate_text(
        self,
        prompt: str,
        model: str = None,
        temperature: float = 0.7,
        max_tokens: int = 1000,
    ) -> str:
        self._ensure_initialized()
        from app.ai.service import _get_default_model
        if model is None:
            model = _get_default_model()
        return self.llm_manager.generate(model, prompt, temperature, max_tokens)

    def chat(
        self,
        messages: List[Dict[str, str]],
        model: str = None,
        temperature: float = 0.7,
        max_tokens: int = 1000,
    ) -> str:
        self._ensure_initialized()
        from app.ai.service import _get_default_model
        if model is None:
            model = _get_default_model()
        return self.llm_manager.chat(model, messages, temperature, max_tokens)

    def get_status(self) -> Dict[str, Any]:
        return {
            "initialized": self._initialized,
            "init_time": self._init_time,
            "lazy_loading": True,
        }


lazy_ai_service = LazyAIService()


def get_ai_service():
    """Get lazy AI service instance"""
    return lazy_ai_service
